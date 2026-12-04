"""Ablauf für ein Ziel: Scan → Kalibrier-Prüfung → Vermessung → Bericht + Plan."""
from __future__ import annotations

import json
import os
import re
import threading
import time

from . import discover, selection
from .settings import Settings
from .i18n import tr


_STATE_LOCK = threading.RLock()   # sources.json/overrides.json read-modify-write between UI threads and analyses


_WIN_RESERVED = {"con", "prn", "aux", "nul"} | {"com%d" % i for i in range(1, 10)} | {"lpt%d" % i for i in range(1, 10)}
MAX_NAME = 100          # Ordnername; lange Pfade sind für PixInsight ohnehin ein Risiko


def safe_name(target: str) -> str:
    n = re.sub(r"[^\w\- ]+", "_", target or "").strip()[:MAX_NAME].strip() or tr("unnamed")
    if n.lower() in _WIN_RESERVED:          # Windows-Gerätenamen sind als Ordner unmöglich
        n = "_" + n
    return n


def project_dir(settings: Settings, target: str) -> str:
    return os.path.join(settings.workdir, "projects", safe_name(target))


def catalog_dir(settings: Settings) -> str:
    """Keep reusable measurements independent of project-specific selection state."""
    return os.path.join(settings.workdir, "cache", "catalog")


def scan(roots, settings: Settings, progress=None, target_map: dict | None = None):
    opt = discover.ScanOptions(custom_filters=settings.custom_filters, target_map=dict(target_map or {}),
                               catalog_dir=catalog_dir(settings))
    return discover.scan(roots, opt, progress)


def targets(inv) -> list[str]:
    seen = []
    for g in inv.lights:
        if g.target not in seen:
            seen.append(g.target)
    return seen


# ------------------------------------------------------------ Projekte (für Oberfläche/KI)
#
# Langlebigkeit: Jedes Projekt hat eine project.json mit Schema-Version. Alle Dateien werden tolerant
# gelesen (fehlende Felder = Standardwerte), Pfade zu eigenen Ergebnissen werden relativ zum Projektordner
# gespeichert – so lässt sich ein Projekt auch nach Jahren, mit neuer Programmversion oder nach dem
# Verschieben des Arbeitsverzeichnisses öffnen und weiterführen.

SCHEMA = 2


def meta(pdir: str) -> dict:
    """project.json lesen (oder aus älteren Dateien ableiten)."""
    m = _read(os.path.join(pdir, "project.json"), None)
    if not isinstance(m, dict):
        src = _read(os.path.join(pdir, "sources.json"), {})
        plan = _read(os.path.join(pdir, "plan.json"), {})
        tgt = src.get("target") or plan.get("target") or os.path.basename(pdir)
        m = dict(schema=SCHEMA, name=tgt, target=tgt, description="",
                 created=plan.get("created") or _mtime_iso(pdir), checklist={})
        try:
            _write(os.path.join(pdir, "project.json"), m)
        except OSError:
            pass
    m.setdefault("name", m.get("target") or os.path.basename(pdir))
    m.setdefault("target", m["name"])
    m.setdefault("description", "")
    m.setdefault("checklist", {})
    return m


def _write(path: str, data):
    tmp = "%s.%s.%s.%s.tmp" % (path, os.getpid(), threading.get_ident(), time.time_ns())
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False, default=str)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _mtime_iso(p: str) -> str:
    import datetime
    try:
        return datetime.datetime.fromtimestamp(os.path.getmtime(p)).isoformat(timespec="seconds")
    except OSError:
        return ""


def list_projects(settings: Settings, include_archived: bool = False) -> list[dict]:
    base = os.path.join(settings.workdir, "projects")
    out = []
    if not os.path.isdir(base):
        return out
    for d in sorted(os.listdir(base)):
        pdir = os.path.join(base, d)
        plan_p = os.path.join(pdir, "plan.json")
        if not os.path.exists(plan_p):
            continue
        plan = _read(plan_p, {})
        m = meta(pdir)
        if m.get("archived") and not include_archived:
            continue
        st = stacks(pdir, verify_files=False)
        last = st[-1] if st else None
        facts = project_facts(pdir, plan, st)
        labels = {r.get("filter") or r.get("name"): r["label"] for r in plan.get("runs", []) if r.get("label")}
        out.append(dict(name=d, title=m["name"], target=m["target"], description=m.get("description", ""),
                        archived=bool(m.get("archived")),
                        hours=facts["hours_total"], filters=[labels.get(f["name"], f["name"]) for f in facts["filters"]],
                        last_night=facts["last_night"], created=m.get("created"),
                        frames=plan.get("total_frames"), runs=[r.get("name") for r in plan.get("runs", [])],
                        updated=max(os.path.getmtime(plan_p), os.path.getmtime(os.path.join(pdir, "stacks.json"))
                                    if os.path.exists(os.path.join(pdir, "stacks.json")) else 0),
                        stacks=len(st), last_stack=last and last.get("date"),
                        thumb_v="%s|%s" % (m.get("thumb") or "", (last and last.get("date")) or ""),
                        has_report=os.path.exists(os.path.join(pdir, "report.html"))))
    out.sort(key=lambda p: -p["updated"])
    return out


# ------------------------------------------------------------ Stack-Historie

def _rel(pdir: str, path: str | None) -> str | None:
    if not path:
        return path
    try:
        r = os.path.relpath(path, pdir)
        return path if r.startswith("..") else r.replace("\\", "/")
    except ValueError:            # anderes Laufwerk
        return path


def _abs(pdir: str, path: str | None) -> str | None:
    if not path:
        return path
    return path if os.path.isabs(path) else os.path.normpath(os.path.join(pdir, path))


def stacks(pdir: str, include_removed: bool = False, verify_files: bool = False) -> list[dict]:
    """Retain removed records so legacy discovery cannot resurrect them or touch result files.

    Metadata reads use the persisted last-known output state; only explicit start/requality
    callers should pass verify_files=True to check the originals again.
    """
    p = os.path.join(pdir, "stacks.json")
    lst = _read(p, None)
    if lst is None:
        lst = _legacy_stacks(pdir)
        if lst:
            try:
                _write(p, lst)
            except OSError:
                pass
    out = []
    for r in lst or []:
        if r.get("removed") and not include_removed:
            continue
        r = dict(r)
        rendered = []
        for o in r.get("outputs", []):
            file = _abs(pdir, o.get("file"))
            if verify_files:
                exists = bool(file and os.path.exists(file))
            else:                              # last-known state, never stat a source or stack original
                exists = bool(o.get("exists", True))
            rendered.append(dict(o, file=file, preview=_abs(pdir, o.get("preview")), exists=exists))
        r["outputs"] = rendered
        out.append(r)
    out.sort(key=lambda r: r.get("date") or "")
    return out


def _legacy_stacks(pdir: str) -> list[dict]:
    """Läufe aus Version 0.1 (runs/<zeit>/status.json) in die Historie übernehmen – ohne Kennzahlen."""
    res = []
    rdir = os.path.join(pdir, "runs")
    if not os.path.isdir(rdir):
        return res
    for stamp in sorted(os.listdir(rdir)):
        stj = _read(os.path.join(rdir, stamp, "status.json"), None)
        if not stj or stj.get("state") != "done":
            continue
        plan = _read(os.path.join(rdir, stamp, "plan.json"), {})
        for name, r in (stj.get("runs") or {}).items():
            prun = next((x for x in plan.get("runs", []) if x.get("name") == name), {})
            res.append(dict(id="%s-%s" % (stamp, name), run_id=stamp, date=stj.get("finished"), run=name,
                            filter=prun.get("filter"), mode=prun.get("mode"), lights=prun.get("lightCount"),
                            hours=prun.get("hours") or None, nights=prun.get("nights"), minutes=r.get("minutes"),
                            flats=len(prun.get("flats", [])), bias=len(prun.get("bias", [])), legacy=True,
                            options=plan.get("options", {}), schema=SCHEMA,
                            outputs=[dict(name=os.path.splitext(os.path.basename(f))[0].split("_")[-1], file=_rel(pdir, f),
                                          preview=None, kpi=None, exists=True) for f in r.get("finals", [])]))
    return res


def create_project(settings: Settings, title: str, roots: list[str] | None = None) -> str:
    """Reserve project metadata before any light frames are available."""
    import datetime
    title = (title or "").strip()
    if not title:                             # Name ist optional: "Neues Projekt", "Neues Projekt 2", …
        title, n = tr("New project"), 1
        while os.path.exists(project_dir(settings, title)):
            n += 1
            title = tr("New project %d") % n
    pdir = project_dir(settings, title)
    if os.path.exists(pdir):
        raise ValueError(tr("A project with this name already exists: ") + title)
    roots = _canon_roots([r.strip().strip('"') for r in roots or [] if r and r.strip()])
    os.makedirs(pdir)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    _write(os.path.join(pdir, "project.json"), dict(schema=SCHEMA, name=title, target=title, description="",
                                                    created=now, checklist={}))
    _write(os.path.join(pdir, "plan.json"), dict(target=title, created=now, total_frames=0, options={}, runs=[]))
    _write(os.path.join(pdir, "sources.json"), dict(roots=roots, target=title, analysis_required=bool(roots)))
    return pdir


def _canon_roots(roots) -> list[str]:
    """Resolve source aliases so repeated folders cannot double-count images."""
    return list(discover.normalize_roots(roots or []))


def latest_output(pdir: str, run_name: str) -> str | None:
    """Neuestes vorhandenes Ergebnis eines Laufs (z. B. RGB als Referenz für HaO3)."""
    for r in reversed(stacks(pdir, verify_files=True)):
        if r.get("run") == run_name:
            for o in r.get("outputs", []):
                if o.get("exists"):
                    return o["file"]
    return None


# ------------------------------------------------------------ Arbeitsverzeichnis wechseln


def project_facts(pdir: str, plan: dict | None = None, st: list | None = None) -> dict:
    """Eckdaten für das Dashboard: Belichtung, Lights, Nächte, Filter, Stacks."""
    plan = plan if plan is not None else _read(os.path.join(pdir, "plan.json"), {})
    st = st if st is not None else stacks(pdir, verify_files=False)
    inv = _read(os.path.join(pdir, "inventory.json"), {})
    tgt = (meta(pdir).get("target") or "").lower()
    groups = [g for g in inv.get("lights", []) if (g.get("target") or "").lower() == tgt]
    filters = {}
    nights = set()
    for g in groups:
        f = filters.setdefault(g.get("filter") or "–", dict(name=g.get("filter") or "–", hours=0.0, lights=0, used=0, used_hours=0.0))
        # Older inventories lack the total that includes excluded lights.
        h = g.get("hours_total")
        f["hours"] += (g.get("hours") if h is None else h) or 0
        f["lights"] += g.get("frames") or 0
        nights |= set((g.get("nights") or {}).keys())
    for r in plan.get("runs", []):
        if not r.get("enabled", True):          # the engine skips disabled runs, so they are not used
            continue
        f = filters.setdefault(r.get("filter") or "–", dict(name=r.get("filter") or "–", hours=0.0, lights=0, used=0, used_hours=0.0))
        f["used"] += r.get("lightCount") or 0
        f["used_hours"] += r.get("hours") or 0
    fl = sorted(filters.values(), key=lambda x: -x["hours"])
    ns = sorted(n for n in nights if n and n != "?")
    return dict(hours_total=round(sum(f["hours"] for f in fl), 2), hours_used=round(sum(f["used_hours"] for f in fl), 2),
                lights_total=sum(f["lights"] for f in fl), lights_used=sum(f["used"] for f in fl),
                nights=len(ns), first_night=ns[0] if ns else None, last_night=ns[-1] if ns else None,
                filters=[dict(f, hours=round(f["hours"], 2), used_hours=round(f["used_hours"], 2)) for f in fl],
                stacks=len(st), stacked_hours=round(sum(x.get("hours") or 0 for x in st), 2),
                last_stack=st[-1].get("date") if st else None)


def _local_preview(pdir: str, stored: str | None) -> str | None:
    """Only project-local preview files may be checked on a browser GET."""
    if not stored:
        return None
    p = stored if os.path.isabs(stored) else os.path.normpath(os.path.join(pdir, stored))
    try:
        base = os.path.normcase(os.path.abspath(pdir))
        if os.path.commonpath([os.path.normcase(os.path.abspath(p)), base]) != base:
            return None
    except ValueError:
        return None
    return p


def _cached_stack_preview(pdir: str) -> str | None:
    """Read stack metadata without resolving original outputs or their drives."""
    lst = _read(os.path.join(pdir, "stacks.json"), None)
    if lst is None:
        lst = _legacy_stacks(pdir)
    for r in reversed(sorted([x for x in lst or [] if not x.get("removed")], key=lambda x: x.get("date") or "")):
        for o in r.get("outputs") or []:
            p = _local_preview(pdir, o.get("preview"))
            if p and os.path.isfile(p):
                return p
    return None


def thumbnail(pdir: str) -> str | None:
    """Vorschaubild für die Projekt-Kachel: selbst gewähltes Bild, sonst neuester Stack, sonst ein gutes Rohbild."""
    own = _local_preview(pdir, meta(pdir).get("thumb"))
    if own and os.path.exists(own):
        return own
    cached = _cached_stack_preview(pdir)
    if cached:
        return cached
    out = os.path.join(pdir, "thumb.jpg")
    mcsv = os.path.join(pdir, "analysis", "metrics.csv")
    if not os.path.exists(mcsv):
        return _asset_thumb(pdir)
    if os.path.exists(out) and (not os.path.exists(mcsv) or os.path.getmtime(out) >= os.path.getmtime(mcsv)):
        return out
    try:
        import csv
        import numpy as np
        from PIL import Image
        from .analyze import thumb_name
        from .stackqa import stretch
        rows = list(csv.DictReader(open(mcsv, encoding="utf-8")))
        rows = [r for r in rows if r.get("nstars")]
        best = max(rows, key=lambda r: float(r["nstars"] or 0))
        t = np.load(os.path.join(pdir, "analysis", "thumbs", thumb_name(best["path"]))).astype(np.float32)
        t = (t - t.min()) / max(float(t.max() - t.min()), 1e-6)
        im = Image.fromarray((stretch(t) * 255).astype(np.uint8))
        im.save(out, "JPEG", quality=82)
        return out
    except Exception:  # noqa: BLE001
        return _asset_thumb(pdir)


def _asset_thumb(pdir: str) -> str | None:
    """Allow projects without raw lights to use an already prepared image preview."""
    from . import assets
    for a in assets.discover(pdir):
        p, err = assets.cached_preview(pdir, a["id"])
        if p:
            return p
    return None


def load_plan(pdir: str) -> dict:
    return json.load(open(os.path.join(pdir, "plan.json"), encoding="utf-8"))


def _read(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default


CALIB_KINDS = selection.CALIB_KINDS


BOOL_OPTIONS = ("fix_fringes", "local_normalization", "drizzle", "autocrop", "large_scale_rejection",
                "distortion_correction", "hot_pixels", "cleanup")
CHOICE_OPTIONS = {"weighting": ("psf_signal", "psf_snr", "snr"), "rejection": ("auto",)}
RUN_KEYS = ("enabled", "reference", "wbpp", "top_percent", "calib", "label")


IMAGE_EXT = (".fits", ".fit", ".fts", ".xisf")


METRIC_KEYS = ("nstars", "ecc", "fwhm", "hfr_name", "bg", "noise", "snr_proxy")
MEASURE_FAILED = "not measured – measurement failed or file not readable (check the analysis log)"


def _measure_errors(pdir: str) -> dict:
    """Accept structured errors and older per-path error mappings."""
    raw = _read(os.path.join(pdir, "analysis", "measure_errors.json"), [])
    if isinstance(raw, dict):
        items = [dict(path=k, reason=v) for k, v in raw.items()]
    else:
        items = raw if isinstance(raw, list) else []
    out = {}
    for e in items:
        if isinstance(e, dict) and e.get("path"):
            out[e["path"]] = (e.get("kind") or "measure", e.get("reason") or "")
    return out


def _measure_text(kind: str | None, reason: str | None) -> str:
    """Distinguish unreadable inputs, concurrent changes and measurement failures."""
    why = reason or tr("reason unknown")
    if kind == "stat":
        return tr("File not readable – ") + why
    if kind == "changed":
        return tr("changed during measurement – ") + why
    if kind == "measure":
        return tr("not measured – ") + why
    from .i18n import tr
    return tr(MEASURE_FAILED)


def frames(pdir: str) -> list[dict]:
    """Keep measured quality separate from selection and retain failed inputs for inspection."""
    met = _metrics_rows(pdir)
    ctx = selection.ensure_context(pdir)
    plan = _read(os.path.join(pdir, "plan.json"), {})
    ov = _read(os.path.join(pdir, "overrides.json"), {})
    if ctx.get("ready"):
        rows = selection.visible_rows(ctx, plan)
    else:
        rows = _read(os.path.join(pdir, "analysis", "frames.json"), None)
        if rows is None:                           # Older projects retain membership in their measurements.
            rows = [dict(path=p, type="light", filter=r.get("filter") or None, night=r.get("night") or None,
                         excluded=r.get("excluded") in ("1", "True", "true")) for p, r in met.items() if p]
    stale_all = bool(sources(pdir).get("plan_stale"))
    assess = _read(os.path.join(pdir, "analysis", "assessment.json"), {})
    errs = _measure_errors(pdir)
    lights_member, calib_member = selection.plan_membership(plan) if ctx.get("ready") else ({}, {})
    membership_known = bool(ctx.get("ready") and ctx.get("has_membership"))
    out = []
    for r in rows:
        p = r["path"]
        a = assess.get(p)
        if isinstance(a, str):                  # Older assessments stored only a status string.
            a = dict(auto=a, status=a, flags=[])
        mrow = met.get(p)
        is_light = r.get("type") == "light"
        kind, reason = errs.get(p, (None, None))
        if r.get("type") == "unknown":                          # Unreadable headers cannot enter a plan.
            measure_error, kind = tr("File not readable – ") + (r.get("error") or tr("reason unknown")), "header"
        elif is_light and mrow is None:
            measure_error = _measure_text(kind, reason)
        else:
            measure_error = None
            kind = None
        if measure_error:
            auto = status = "error"
            flags = [dict(level="error", text=measure_error)]
        elif a:
            auto, status = a.get("auto", "ok"), a.get("status", "ok")
            flags = [dict(level=lvl, text=txt) for lvl, txt in a.get("flags", [])]
        else:
            auto = status = "rejected" if r.get("excluded") else "ok"
            flags = []
        selected_runs = (lights_member if is_light else calib_member).get(p) or []
        active_runs = [x for x in selected_runs if x.get("enabled", True)]
        if p in ov:
            source = "override"
            decision = ov[p] == "in"
        else:
            source = "auto"
            decision = auto not in ("rejected", "suggest", "error")
        if membership_known:
            selected = bool(active_runs) and decision and not measure_error
        else:
            selected = decision
        disabled = bool(selected_runs) and not active_runs
        if measure_error:                      # An override cannot replace a missing measurement.
            selected = False
        metrics = {k: _num(mrow.get(k)) if mrow and mrow.get(k) not in (None, "") else None for k in METRIC_KEYS}
        out.append(dict(r, selected=selected, selection_source=source, auto_status=auto, status=status,
                        flags=flags, stale=bool(source == "override" and stale_all), measure_error=measure_error,
                        measure_kind=kind, assigned_runs=selected_runs, disabled_run=disabled,
                        reason=(tr("Run %s is disabled") % selected_runs[0].get("name")) if disabled else None,
                        attention=status if status in ("error", "suggest", "warn") else None, metrics=metrics))
    return out


def _metrics_rows(pdir: str) -> dict:
    import csv
    try:
        with open(os.path.join(pdir, "analysis", "metrics.csv"), encoding="utf-8") as fh:
            return {r.get("path"): r for r in csv.DictReader(fh)}
    except OSError:
        return {}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return v


def sources(pdir: str) -> dict:
    return _read(os.path.join(pdir, "sources.json"), {})


FRAME_EXT = (".fits", ".fit", ".fts", ".xisf")


