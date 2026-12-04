"""Stacking a project (concept sections 3, 10, 11) – the only step that runs only on a click.

For each active plan run:
1. clear leftovers from ``temp/``,
2. write the job + scripts and start PixInsight/WBPP (``handover``),
3. move the master into a well-named stack folder in the project (``2026-11-04 Ha 12h30``),
4. record the stack with frames, settings, versions and reference image in the database,
5. empty ``temp/``.

Further runs are registered to the master of the first run so that all results line up pixel-exactly.
A failed run is stored with its reason and does not stop the others.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import shutil

import numpy as np

from . import db as dbm
from . import handover
from .flow.plan import load_plan
from .workspace import Workspace, folder_name
from .i18n import tr


def stack_name(run: dict, day: datetime.date | None = None) -> str:
    """Folder name of a stack, e.g. "2026-11-04 Ha 12h30"."""
    day = day or datetime.date.today()
    minutes = int(round((run.get("hours") or 0) * 60))
    return folder_name("%s %s %dh%02d" % (day.isoformat(), run.get("name") or "Stack", minutes // 60, minutes % 60))


def display_name(run: dict, day: datetime.date | None = None) -> str:
    """Name in the stack list: like the result folder, with a suffix when only the best frames were selected – distinguishable."""
    name = stack_name(run, day)
    top = run.get("top_percent") or 100
    return name + (tr(" · best %g %%") % top if top < 100 else "")


def _unique_dir(parent: str, name: str) -> str:
    cand, n = name, 2
    while os.path.exists(os.path.join(parent, cand)):
        cand = "%s (%d)" % (name, n)
        n += 1
    return cand


def _size(paths) -> int:
    total = 0
    for p in paths:
        try:
            total += os.path.getsize(p)
        except OSError:
            pass
    return total


_CHANNEL = re.compile(r"_([RGB])\.xisf$", re.I)
CHANNEL_DIR = "Kanäle"                  # persisted folder name (0.16), stays German


def _light_master(masters: list[str]) -> list[str]:
    """The light master (with autocrop WBPP writes a second variant – the uncropped one counts). With separate
    channels (dual-band on a colour camera) the results (Ha, OIII …) come first, then the channel masters R/G/B."""
    lights = [m for m in masters if os.path.basename(m).lower().startswith("masterlight")]
    plain = [m for m in lights if "autocrop" not in os.path.basename(m).lower()] or lights
    return [m for m in plain if not _CHANNEL.search(m)] + [m for m in plain if _CHANNEL.search(m)]


def combine_channels(chans: list[np.ndarray]) -> tuple[np.ndarray, list[float]]:
    """Combine several channel masters with the same line (e.g. OIII in green and blue) into one image with the best
    signal-to-noise ratio (like the Ha-OIII extraction in Astro Pixel Processor).

    Model per channel: x = s·signal + noise(σ). Signal strength s from nebula and star light above the background (4×4 binned),
    σ aus Nachbarpixel-Differenzen. Optimale Gewichte w ∝ s/σ²; das Ergebnis bleibt in der Helligkeit des
    strongest channel. → (image, shares of the channels, summing to 1)"""
    from .stackqa import _bg_noise
    sig, noise = [], []
    for c in chans:
        bg, n = _bg_noise(c)
        h, w_ = c.shape[0] // 4 * 4, c.shape[1] // 4 * 4
        binned = c[:h, :w_].reshape(h // 4, 4, w_ // 4, 4).mean(axis=(1, 3))   # 4×4 binned: noise barely affects the measure
        sig.append(max(float(np.percentile(binned, 99.5) - np.median(binned)), 1e-6))
        noise.append(n)
    w = [s / (n * n) for s, n in zip(sig, noise)]
    norm = sum(wi * si for wi, si in zip(w, sig)) / max(sig)
    out = np.zeros_like(chans[0], dtype=np.float32)
    for wi, c in zip(w, chans):
        out += (wi / norm) * c
    np.clip(out, 0, 1, out=out)
    share = [wi * si for wi, si in zip(w, sig)]
    return out, [x / sum(share) for x in share]


def extract_lines(run: dict, files: list[str], log=None) -> list[str]:
    """Split the separate channel masters of a narrow-/dual-band run on a colour camera into the lines:
    HaO3 → Ha (red) + OIII (green and blue combined), SII/OIII → SII + OIII, Ha filter → Ha.
    The channel masters R/G/B move to the subfolder "Kanäle". → new list of the stack files (results first)"""
    cmap = run.get("channel_map") or {}
    if run.get("stack_mode") != "separated" or not cmap:
        return files
    by_ch = {}
    for f in files:
        m = _CHANNEL.search(f)
        if m and os.path.basename(f).lower().startswith("masterlight"):
            by_ch.setdefault(m.group(1).upper(), f)
    todo = [(name, code) for name, code in cmap.items() if code and all(c in by_ch for c in code)]
    if not todo:
        return files
    from . import stackqa, xisf
    cache, made = {}, []

    def chan(c):
        if c not in cache:
            cache[c] = stackqa.load_master(by_ch[c])[0]
        return cache[c]
    for name, code in todo:
        src = by_ch[code[0]]
        kw = stackqa.keywords_of(src)
        if len(code) == 1:
            img, note = chan(code[0]), "channel %s" % code
        else:
            img, share = combine_channels([chan(c) for c in code])
            note = " + ".join("%s %d %%" % (c, round(100 * x)) for c, x in zip(code, share))
        kw = dict(kw, FILTER=name, B2LINE="%s from %s" % (name, note))
        dst = _CHANNEL.sub("_%s.xisf" % name, src)
        xisf.write_image(dst, img, kw, color=False)
        made.append(dst)
        if log:
            log("%s: %s" % (name, note))
    chdir = os.path.join(os.path.dirname(made[0]), CHANNEL_DIR)
    os.makedirs(chdir, exist_ok=True)
    moved = []
    for f in files:
        if f in by_ch.values():
            dst = os.path.join(chdir, os.path.basename(f))
            shutil.move(f, dst)
            moved.append(dst)
    rest = [f for f in files if f not in by_ch.values()]
    return made + rest + moved


def _line_run(db: dbm.Database, sid: int) -> dict | None:
    """Finished stack that only consists of channel masters R/G/B (stacked before 0.16) → run data for splitting."""
    row = db.one("SELECT status, run_label FROM stacks WHERE id = ?", (sid,))
    if not row or row["status"] != "done":
        return None
    paths = [r[0] for r in db.query("SELECT path FROM assets WHERE stack_id = ? AND owned = 1 ORDER BY id", (sid,))]
    lights = _light_master(paths)
    if not lights or not all(_CHANNEL.search(p) for p in lights) or not all(os.path.isfile(p) for p in lights):
        return None
    from . import filters as flt
    proc = flt.processing_for(flt.classify(row["run_label"]), True)
    if proc.mode != "extract" or not proc.channel_map:
        return None
    return dict(stack_mode="separated", channel_map=proc.channel_map, outputs=list(proc.outputs), files=paths)


def needs_lines(db: dbm.Database, sid: int) -> bool:
    """Dual-band stack from a version before 0.16 that only has R/G/B channel masters?"""
    return _line_run(db, sid) is not None


def split_existing(db: dbm.Database, sid: int) -> list[str]:
    """Split an older dual-band stack into Ha/OIII (or SII/OIII …) afterwards. → notes (empty: nothing to do)"""
    run = _line_run(db, sid)
    if not run:
        return []
    notes: list[str] = []
    old = run["files"]
    files = extract_lines(run, old, log=notes.append)
    if files == old:
        return []
    pid = db.value("SELECT project_id FROM stacks WHERE id = ?", (sid,))
    with db.transaction():
        for f in old:
            if not os.path.exists(f):                            # moved to "Kanäle"
                db.execute("DELETE FROM assets WHERE stack_id = ? AND path = ?", (sid, f))
        _add_assets(db, pid, sid, files)
        db.execute("UPDATE stacks SET size_bytes = ?, quality_json = NULL WHERE id = ?", (_size(files), sid))
    return notes


def _add_assets(db: dbm.Database, pid: int, sid: int, files: list[str]) -> None:
    for f in files:
        # upsert: the watcher may already have seen the file as a foreign image – it belongs to Astor.
        # Channel masters R/G/B next to Ha/OIII belong to the stack but do not open with it (hidden).
        hidden = int(os.path.basename(os.path.dirname(f)) == CHANNEL_DIR)
        db.execute("INSERT INTO assets (project_id, stack_id, path, size, added_at, owned, hidden) "
                   "VALUES (?, ?, ?, ?, ?, 1, ?) ON CONFLICT (project_id, path) DO UPDATE SET owned = 1, "
                   "stack_id = excluded.stack_id, size = excluded.size, hidden = excluded.hidden, "
                   "missing_since = NULL",
                   (pid, sid, f, _size([f]), dbm.now(), hidden))


def _keep_masters(db: dbm.Database, pid: int, pdir: str, sid: int, job: dict, masters: list[str]) -> list[dict]:
    """Take new master bias/flats from temp/ into the project (``masters/``) and link them to the stack;
    reused masters are only linked. → [{kind, key, path, reused}]"""
    keys, reused = job.get("masterKeys") or {}, job.get("reusedMasters") or {}
    out = []
    mdir = os.path.join(pdir, "masters")
    darks = [m for m in masters if os.path.basename(m).lower().startswith("masterdark")]
    for m in masters:
        name = os.path.basename(m).lower()
        if name.startswith("masterbias"):
            k = "bias"
        elif name.startswith("masterdark") and len(darks) == 1:      # several exposures → ambiguous
            k = "dark"
        elif name.startswith("masterflat") and "b2session-" in name:
            k = name.split("b2session-")[1].split("_")[0].split(".")[0].upper()
        else:
            continue
        key = keys.get(k)
        if not key or k in reused:
            continue
        os.makedirs(mdir, exist_ok=True)
        kind = k if k in ("bias", "dark") else "flat"
        dst = os.path.join(mdir, "%s_%s.xisf" % (kind, key))
        shutil.move(m, dst)
        db.execute("INSERT INTO masters (project_id, type, path, key, key_json, created_at) VALUES (?, ?, ?, ?, ?, ?) "
                   "ON CONFLICT (project_id, key) DO UPDATE SET path = excluded.path",
                   (pid, kind, dst, key, json.dumps(dict((job.get("masterInfo") or {}).get(k) or {}, kind=kind, set=k, stack=sid)), dbm.now()))
        out.append(dict(kind=kind, key=key, path=dst, reused=False))
    for k, path in reused.items():
        out.append(dict(kind=k if k in ("bias", "dark") else "flat", key=keys.get(k), path=path, reused=True))
    for o in out:                                    # also masters from other projects (calibration library)
        mid = db.value("SELECT id FROM masters WHERE key = ? AND path = ?", (o["key"], o["path"])) or \
            db.value("SELECT id FROM masters WHERE key = ? ORDER BY project_id != ?, id DESC", (o["key"], pid))
        if mid:
            db.execute("INSERT OR IGNORE INTO stack_masters (stack_id, master_id) VALUES (?, ?)", (sid, mid))
    return out


def explain_failure(res: dict, out_dir: str) -> str:
    """Why did WBPP not deliver a master? → plain text from the result file and the WBPP log (most important first)."""
    from . import wbpplog
    parts = []
    found = wbpplog.diagnose(out_dir)
    causes = [c["text"] for c in found if c.get("level") == "error"] + \
        [c["text"] for c in found if c.get("level") != "error"]
    not_added = res.get("notAdded") or []
    if not_added:
        parts.append(tr("WBPP did not accept %d file%s (e.g. %s: %s).") % (
            len(not_added), "" if len(not_added) == 1 else "en", os.path.basename(not_added[0].get("path") or ""),
            (not_added[0].get("message") or "").strip()[:160]))
    groups = res.get("groups") or []
    if groups and not any(g.get("mode") == "post" for g in groups):
        parts.append(tr("WBPP formed no light group to integrate."))
    parts += causes
    err = (res.get("error") or "").strip()
    if err and err not in parts:
        parts.append((tr("Error in PixInsight: ") + err) if res.get("phase") == "run" else err)
    if res.get("exit_code") not in (0, None) and not parts:
        parts.append(tr("PixInsight exited with code %s.") % res.get("exit_code"))
    if not parts:
        parts.append(tr("WBPP finished but wrote no light master – details in the WBPP log."))
    return " ".join(parts)


def _keep_diagnostics(pdir: str, name: str, out_dir: str, temp: str) -> str:
    """Keep the logs of a failed run (temp/ is about to be emptied). → folder name in the project"""
    folder = _unique_dir(pdir, name + tr(" – failed"))
    dst = os.path.join(pdir, folder, "logs")
    os.makedirs(dst, exist_ok=True)
    logs = os.path.join(out_dir, "logs")
    if os.path.isdir(logs):
        shutil.copytree(logs, dst, dirs_exist_ok=True)
    for f in (os.path.join(out_dir, "b2-result.json"), os.path.join(out_dir, "b2-status.json"),
              os.path.join(temp, "b2job.json")):
        if os.path.isfile(f):
            shutil.copy2(f, dst)
    return folder


def job_counts(job: dict, run: dict) -> dict:
    """Frames of a WBPP job for the progress window: lights, flats (frames, also those behind a reused master
    flat) and how many master files of each kind are passed instead of the single frames."""
    files = {}
    for f in job.get("files") or []:
        files[f.get("type")] = files.get(f.get("type"), 0) + 1
    flat_ids = {i for fl in run.get("flats") or [] for i in (fl.get("file_ids") or [])}
    return dict(lights=files.get("light", run.get("lights")), flats=len(flat_ids) or files.get("flat", 0),
                flat_files=files.get("flat", 0), darks=files.get("dark", 0), bias=files.get("bias", 0),
                masters=len(job.get("reusedMasters") or {}))


def stack_project(db: dbm.Database, ws: Workspace, pid: int, pixinsight: str, run_ids: list[str] | None = None,
                  progress=None, cancel=None, runner=handover.run, origin: str = "ui") -> list[dict]:
    """Stack all active (or the selected) runs of the saved plan. → result per run"""
    plan = load_plan(db, pid)
    if not plan:
        raise ValueError(tr("This project has no plan yet."))
    proj = db.one("SELECT name, folder FROM projects WHERE id = ?", (pid,))
    runs = [r for r in plan["runs"] if (r["id"] in run_ids if run_ids else r["enabled"])]
    if not runs:
        raise ValueError(tr("No run chosen for stacking."))
    pdir = ws.project_dir(proj["folder"])
    os.makedirs(pdir, exist_ok=True)
    results, align_master = [], None
    for i, run in enumerate(runs):
        if cancel is not None and cancel.is_set():
            break
        if progress:
            progress(step=tr("Stacking: %s (%d of %d)") % (run["name"], i + 1, len(runs)), done=0, total=0,
                     detail=dict(run=run["name"], run_index=i + 1, runs=len(runs), ops=[], current="", started=None,
                                 lights=run["lights"], hours=run["hours"], nights=len(run["nights"]),
                                 flats=None, darks=None, bias=None, logdir=os.path.join(ws.temp, "wbpp", "logs")))
        ws.clear_temp()
        out = os.path.join(ws.temp, "wbpp")
        ref_path = align_master
        if ref_path is None and run.get("reference_id"):
            ref_path = db.value("SELECT path FROM files WHERE id = ?", (run["reference_id"],))
        now = dbm.now()
        with db.transaction():
            cur = db.execute(
                "INSERT INTO stacks (project_id, name, folder, status, created_at, run_label, frames, exposure_s, "
                "nights, settings_json, reference_file_id) VALUES (?, ?, '', 'running', ?, ?, ?, ?, ?, ?, ?)",
                (pid, display_name(run), now, run["name"], run["lights"], run["hours"] * 3600, len(run["nights"]),
                 json.dumps(dict(settings=run["settings"], origin=origin, aligned_to_master=bool(align_master))),
                 None if align_master else run.get("reference_id")))
            sid = int(cur.lastrowid)
            db.executemany("INSERT INTO stack_files (stack_id, file_id) VALUES (?, ?)",
                           [(sid, fid) for fid in run["light_ids"]])
        job = {}
        try:
            job = handover.build_job(db, run, out, ref_path, project_id=pid)
            if progress:                                     # what goes into WBPP – shown in the progress window
                progress(detail=job_counts(job, run))
            launcher, job_path = handover.write_scripts(job, ws.temp, pixinsight)
            res = runner(pixinsight, launcher, job_path, progress=progress, cancel=cancel)
        except Exception as e:  # noqa: BLE001 – the run fails visibly, the others continue
            res = dict(ok=False, error="%s: %s" % (type(e).__name__, e), masters=[])
        masters = _light_master(res.get("masters") or [])
        if res.get("cancelled"):
            status, error = "cancelled", tr("cancelled")
        elif res.get("ok") and masters:
            status, error = "done", None
        else:
            status, error = "failed", explain_failure(res, out)
        folder, files, line_notes = "", [], []
        try:
            from . import logbook
            logbook.event("stack_result", project=pid, run=run["name"], status=status, error=error,
                          **{k: res.get(k) for k in ("phase", "exit_code", "added", "notAdded", "groups", "wbpp",
                                                     "pixinsight", "interrupted", "logFile", "error")})
        except Exception:  # noqa: BLE001
            pass
        if status == "failed":
            try:
                folder = _keep_diagnostics(pdir, stack_name(run), out, ws.temp)
            except OSError:
                folder = ""
        if status == "done":
            folder = _unique_dir(pdir, stack_name(run))
            sdir = os.path.join(pdir, folder)
            os.makedirs(sdir)
            for m in masters:
                dst = os.path.join(sdir, os.path.basename(m))
                shutil.move(m, dst)
                files.append(dst)
            logs = os.path.join(out, "logs")
            if os.path.isdir(logs):
                shutil.copytree(logs, os.path.join(sdir, "logs"))
            if run.get("stack_mode") == "separated":
                if progress:
                    progress(step=tr("Split lines: %s") % " + ".join(run.get("outputs") or []), done=0, total=0)
                try:
                    files = extract_lines(run, files, log=lambda t: line_notes.append(t))
                except Exception as e:  # noqa: BLE001 – the channel masters stay, the stack is still valid
                    line_notes.append(tr("Lines not split (%s: %s) – the channel masters R/G/B are in the stack.") % (
                        type(e).__name__, e))
            if align_master is None:
                align_master = files[0]
        kept = []
        with db.transaction():
            if status == "done":
                kept = _keep_masters(db, pid, pdir, sid, job, res.get("masters") or [])
            db.execute("UPDATE stacks SET status = ?, error = ?, folder = ?, finished_at = ?, pixinsight_version = ?, "
                       "wbpp_version = ?, size_bytes = ? WHERE id = ?",
                       (status, error, folder, dbm.now(), res.get("pixinsight"), res.get("wbpp"), _size(files), sid))
            _add_assets(db, pid, sid, files)
            if status == "done":
                db.execute("UPDATE projects SET stacked_at = ? WHERE id = ?", (dbm.now(), pid))
            db.event("stack_" + status, pid, json.dumps(dict(stack=sid, run=run["name"], lights=run["lights"],
                                                             hours=run["hours"], error=error)))
        ws.clear_temp()
        if line_notes:
            try:
                from . import logbook
                logbook.event("stack_lines", project=pid, run=run["name"], notes=line_notes)
            except Exception:  # noqa: BLE001
                pass
        results.append(dict(stack_id=sid, run=run["name"], status=status, error=error, folder=folder, files=files,
                            masters=kept, lines=line_notes))
    return results


def delete_stack(db: dbm.Database, ws: Workspace, pid: int, sid: int) -> list[str]:
    """Delete a stack: only files created by Astor; foreign files in the stack folder stay. → deleted"""
    row = db.one("SELECT folder, name, settings_json FROM stacks WHERE id = ? AND project_id = ?", (sid, pid))
    if not row:
        raise ValueError(tr("Stack not found."))
    folder = db.value("SELECT folder FROM projects WHERE id = ?", (pid,))
    removed, locked = [], []
    for a in db.query("SELECT id, path FROM assets WHERE stack_id = ? AND owned = 1", (sid,)):
        try:
            os.remove(a["path"])
            removed.append(a["path"])
        except FileNotFoundError:
            pass
        except PermissionError:                              # Windows: file currently open (e.g. in PixInsight)
            locked.append(a)
    if locked:
        with db.transaction():                               # forget what is already gone; the stack stays
            db.execute("DELETE FROM assets WHERE stack_id = ? AND owned = 1 AND id NOT IN (%s)"
                       % ",".join("?" * len(locked)), (sid, *[a["id"] for a in locked]))
        raise ValueError(tr("The file is open and cannot be deleted – please close it and try again: %s") % locked[0]["path"])
    imported = bool(json.loads(row["settings_json"] or "{}").get("imported"))
    if row["folder"] and not imported:                       # imported stacks: foreign folder, never touch
        sdir = os.path.join(ws.project_dir(folder), row["folder"])
        for sub in ("logs", "protokoll"):                   # "protokoll" = name before 1.0
            log = os.path.join(sdir, sub)
            if os.path.isdir(log):
                shutil.rmtree(log, ignore_errors=True)
        try:
            os.rmdir(sdir)                                   # only if nothing foreign is in it
        except OSError:
            pass
    with db.transaction():
        db.execute("UPDATE projects SET cover_asset_id = NULL WHERE id = ? AND cover_asset_id IN "
                   "(SELECT id FROM assets WHERE stack_id = ? AND owned = 1)", (pid, sid))
        db.execute("DELETE FROM assets WHERE stack_id = ? AND owned = 1", (sid,))
        db.execute("UPDATE assets SET stack_id = NULL WHERE stack_id = ?", (sid,))
        db.execute("DELETE FROM stacks WHERE id = ?", (sid,))
        db.event("stack_deleted", pid, json.dumps(dict(stack=sid, name=row["name"], files=len(removed))))
    return removed


def set_note(db: dbm.Database, pid: int, sid: int, text: str) -> None:
    with db.transaction():
        cur = db.execute("UPDATE stacks SET note = ? WHERE id = ? AND project_id = ?", (text or "", sid, pid))
        if not cur.rowcount:
            raise ValueError(tr("Stack not found."))
