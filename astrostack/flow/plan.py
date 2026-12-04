"""Step 5: update the plan – runs, WBPP settings with reasons, space and memory needed.

Principle: b2stacker passes **all** settings to WBPP explicitly, each with a plain-language reason. Stored
WBPP dialog settings do not apply in automation mode anyway.

The plan is stored in ``plans.plan_json``. The user's changes are kept separately in ``plans.edits_json``
(``{"options": {...}, "runs": {"<run-id>": {"enabled": false, ...}}}``) and applied again after every
recalculation – a recalculation never overwrites what the user has set.
"""
from __future__ import annotations

import json
import statistics as st

from .. import db as dbm
from .. import filters as flt
from .. import system
from ..fmt import dm
from ..plan import light_stats, star_detection
from .calib import match_project
from ..i18n import tr

PLAN_VERSION = 1
MIN_LIGHTS = 3                 # below this, rejection removes no satellites and hot pixels
DRIZZLE_MAX_SAMPLING = 2.0     # FWHM in pixels: below this the image is undersampled → drizzle pays off
FEW_STARS = 80                 # median number of stars below this → distortion correction off (too few anchor points)
HOT_PIXELS_CC = 200            # hot pixels per frame above this → cosmetic correction when there are no darks

# WBPP numbers (BPP-automation.js, WBPP 3.2.0)
REJECTION = {"percentile": 0, "winsorized": 1, "linear_fit": 2, "esd": 3, "rcr": 4, "auto": 5}
WEIGHTS = {"psf_signal": 0, "psf_snr": 1, "snr": 2}

DEFAULT_OPTIONS = dict(fast_integration=False, local_normalization=None, distortion_correction=None,
                       cosmetic_correction=None, drizzle=None, weighting="psf_signal", rejection=None,
                       large_scale_rejection=True, autocrop=False)


def _med(vals):
    v = [x for x in vals if x is not None]
    return st.median(v) if v else None


def rejection_for(n: int) -> tuple[str, str]:
    """Pixel rejection matching the frame count (as WBPP 3.1.1 does automatically, but set explicitly)."""
    if n <= 6:
        return "percentile", tr("%d frames: Percentile Clipping (for very few frames)") % n
    if n <= 14:
        return "winsorized", "%d Frames: Winsorized Sigma Clipping" % n
    return "esd", tr("%d frames: Generalized ESD (most accurate with many frames)") % n


def _lights(db: dbm.Database, ids: list[int]) -> list[dict]:
    if not ids:
        return []
    q = ",".join("?" * len(ids))
    out = []
    for r in db.query("SELECT f.id, f.path, f.night, f.date_obs, f.width, f.height, f.exposure, m.nstars, m.fwhm, m.ecc, "
                      "m.snr, m.data_json FROM files f LEFT JOIN frame_metrics m ON m.file_id = f.id WHERE f.id IN (%s)"
                      % q, ids):
        d = json.loads(r["data_json"]) if r["data_json"] else {}
        out.append(dict(id=r["id"], name=r["path"].replace("\\", "/").rsplit("/", 1)[-1], night=r["night"],
                        date_obs=r["date_obs"], width=r["width"], height=r["height"], exp=r["exposure"],
                        nstars=r["nstars"], fwhm=r["fwhm"], ecc=r["ecc"], snr=r["snr"], pixscale=d.get("pixscale"),
                        hot=d.get("hotpixels")))
    return out


def rank_lights(lights: list[dict]) -> list[dict]:
    """Lights by quality, best first: signal/noise (background ÷ noise) times sharpness (1/FWHM²) – like
    “only the best X %” in 0.10. Frames without measurements come last."""
    def score(x):
        if not x.get("fwhm") or not x.get("snr"):
            return -1.0
        return float(x["snr"]) / float(x["fwhm"]) ** 2
    return sorted(lights, key=lambda x: (-score(x), x.get("date_obs") or ""))


def top_keep(n: int, percent: float) -> int:
    """How many lights “the best X %” keep (at least 3, if available)."""
    if percent >= 100:
        return n
    return min(n, max(min(n, MIN_LIGHTS), int(-(-n * percent // 100))))


def _ref_choices(lights: list[dict], auto_ref) -> list[dict]:
    """Candidates for the reference image: the automatic choice and the sharpest ones with many stars (at most 12)."""
    cand = [x for x in lights if x["nstars"] and x["fwhm"]]
    cand.sort(key=lambda x: (x["id"] != auto_ref, x["fwhm"] / max(1, x["nstars"]) ** 0.5))
    return cand[:12]


def _apply_calib_edits(run: dict, ed: dict, lights: list[dict], lib: dict | None = None) -> None:
    """Calibration by hand: per night another flat set, a master from the calibration library (``m:<id>``) or no
    flats; bias/darks off. Nights chosen by hand count as confirmed: their findings only appear as a note, not
    as a warning."""
    opts = {o["key"]: o for o in run.get("flat_options") or []}
    lib = lib or {}
    for n in run["nights"]:
        choice = (ed.get("flats") or {}).get(n["night"] or "")
        if not choice:
            continue
        if choice == "none":
            n["flats"] = dict(file_ids=[], night=None, reason=tr("by hand: without flats"), quality=None, manual=True,
                              hints=[])
        elif choice in opts:
            o = opts[choice]
            n["flats"] = dict(file_ids=o["ids"], night=o["night"], manual=True, frames=o["n"],
                              quality=dict(verdict="manual", findings=o.get("findings") or []),
                              hints=[dict(h, level="info") for h in o.get("findings") or []],
                              reason=tr("by hand: flats from %s (%s, %d frames)") % (dm(o["night"]), o["filter"] or "–", o["n"]))
        elif choice in lib:
            m = lib[choice]
            n["flats"] = dict(file_ids=[], night=m["night"], manual=True, master_path=m["path"], master_id=m["id"],
                              quality=dict(verdict="manual", findings=[]), hints=[],
                              reason=tr("by hand: %s") % m["label"])
    for kind in ("bias", "darks"):
        if ed.get(kind) == "none":
            run[kind] = dict(file_ids=[], reason=tr("by hand: without %s") % ("Bias" if kind == "bias" else "Darks"))
    run["problems"] = [p for p in run["problems"] if not p.startswith(tr("Night "))] + [
        tr("Night %s: %s") % (dm(n["night"]), n["flats"]["reason"]) for n in run["nights"]
        if not n["flats"]["file_ids"] and not n["flats"].get("manual")]


def flat_sig(f: dict) -> str:
    """Key of a night's flats: “Looks good” only applies to exactly these flats – if others come, it asks again."""
    import hashlib
    src = f.get("master_path") or ",".join(str(i) for i in sorted(f.get("file_ids") or []))
    return hashlib.sha1(src.encode("utf-8")).hexdigest()[:12] if src else ""


def best_reference(lights: list[dict]) -> tuple[int | None, str]:
    """Reference image: the sharpest frame among the 25 % with the most stars."""
    cand = [x for x in lights if x["nstars"] and x["fwhm"]]
    if not cand:
        return None, tr("no measurements – WBPP chooses itself")
    cand.sort(key=lambda x: -x["nstars"])
    top = cand[:max(1, len(cand) // 4)]
    best = min(top, key=lambda x: x["fwhm"])
    return best["id"], tr("sharpest frame among those with the most stars (%d stars, FWHM %.2f px)") % (
        best["nstars"], best["fwhm"])


def _run_id(run: dict) -> str:
    s = run["settings"]
    return "%s|%s|%s|%s|%s" % ((run["filter"] or "?").lower(), s.get("setup_id"), s.get("gain"), s.get("offset"),
                               (s.get("readout") or "").lower())


def build_plan(db: dbm.Database, pid: int, workdir: str, edits: dict | None = None) -> dict:
    edits = edits or {}
    opt_edit = edits.get("options") or {}
    runs_in = match_project(db, pid)
    runs, notes = [], []
    peak_disk = peak_ram = 0.0
    for run in sorted(runs_in, key=lambda r: flt.is_narrowband(r.get("filter_kind") or "")):
        rid = _run_id(run)
        run_edit = (edits.get("runs") or {}).get(rid) or {}
        lights_all = _lights(db, run["light_ids"])
        ranked = rank_lights(lights_all)
        top = float(run_edit.get("top_percent") or 100)
        keep = {x["id"] for x in ranked[:top_keep(len(ranked), top)]}
        lights = [x for x in lights_all if x["id"] in keep]
        try:
            from ..handover import library_flat_masters
            lib = library_flat_masters(db, run)
        except Exception:  # noqa: BLE001 – an extra, must not prevent the plan
            import logging
            logging.getLogger(__name__).exception("Master flats from the library")
            lib = {}
        _apply_calib_edits(run, run_edit, lights, lib)
        is_osc = bool(run.get("bayer"))
        proc = flt.processing_for(run.get("filter_kind") or flt.UNKNOWN, is_osc)
        # dual-band/narrowband on a colour camera: WBPP 3.2.0 separates the channels itself and registers each one
        # (separated debayering; in 2.7.8 this was broken in automation mode, see FINDINGS.md).
        mode = "separated" if (is_osc and proc.mode == "extract") else \
            "debayer" if (is_osc and proc.mode == "debayer") else proc.mode
        w = run["settings"].get("width") or 6000
        h = run["settings"].get("height") or 4000
        n = len(lights)
        nights = sorted({x["night"] for x in lights if x["night"]})
        stats = light_stats(lights)
        ref_id, ref_why = best_reference(lights)
        auto_ref = ref_id
        if run_edit.get("reference") and run_edit["reference"] in keep:
            ref_id, ref_why = run_edit["reference"], tr("chosen by hand")
        has_darks = bool(run["darks"]["file_ids"])
        fwhm_med = stats["fwhm_med"] if stats else None
        stars_med = stats["nstars_med"] if stats else None
        hot_med = _med([x["hot"] for x in lights])
        rej, rej_why = rejection_for(n)
        s = []                                   # (key, value, reason)
        s.append(("fast_integration", False, tr("Full integration in best quality. Otherwise WBPP would silently switch groups of 200 lights or more to fast integration.")))
        s.append(("rejection", rej, rej_why))
        s.append(("large_scale_rejection", True, tr("Removes satellite and aircraft trails.")))
        s.append(("weighting", "psf_signal", tr("PSF Signal Weight: frames with more signal and sharper stars count more; moonlit nights are weighted lower automatically.")))
        ln = len(nights) > 1
        s.append(("local_normalization", ln, (tr("%d nights with different backgrounds.") % len(nights)) if ln
                  else tr("Only one night – no balancing needed.")))
        dc = stars_med is None or stars_med >= FEW_STARS
        s.append(("distortion_correction", dc,
                  tr("Large field of view: stars slightly distorted at the edge.") if dc else
                  tr("Only about %d stars per frame – too few anchor points for a distortion correction.") % stars_med))
        cc = (not has_darks) and (hot_med is None or hot_med >= HOT_PIXELS_CC)
        s.append(("cosmetic_correction", cc,
                  tr("No darks: hot pixels are detected and removed automatically (otherwise PixInsight aligns on hot pixels instead of stars).") if cc else
                  (tr("Darks available – they remove the hot pixels.") if has_darks else
                   tr("Hardly any hot pixels (%d per frame).") % (hot_med or 0))))
        driz = bool(fwhm_med and fwhm_med <= DRIZZLE_MAX_SAMPLING)
        s.append(("drizzle", driz, (tr("FWHM %.1f px: undersampled, drizzle 2× recovers detail.") % fwhm_med)
                  if driz else (tr("FWHM %.1f px: sampled well enough, drizzle brings nothing.") % fwhm_med)
                  if fwhm_med else tr("No FWHM data.")))
        s.append(("autocrop", False, tr("Masters keep the same size and stay aligned; crop during processing.")))
        sd = star_detection(stats)
        s.append(("star_detection", sd["params"] if sd else {},
                  (tr("Star detection adjusted: ") + sd["why"] + ".") if sd else
                  tr("PixInsight's defaults fit the measured stars.")))
        settings = []
        for key, value, why in s:
            user = run_edit.get(key, opt_edit.get(key))
            if key == "star_detection":                 # single values can be overridden, the rest stays automatic
                user = {k: v for k, v in (user or {}).items() if v not in (None, "")}
                merged = dict(value, **user)
                changed = bool(user) and merged != value
                settings.append(dict(key=key, value=merged, auto=value, why=why, edited=changed,
                                     edited_keys=sorted(user)))
                continue
            changed = user is not None and user != value
            # fixed = chosen by the user (even if equal to the automatic) – stays when the automatic changes
            settings.append(dict(key=key, value=user if user is not None else value, auto=value, why=why,
                                 edited=changed, fixed=user is not None))
        disk = system.estimate_disk_gb(n, w, h, is_osc, mode)
        ram = system.estimate_ram_gb(n, w, h, 3 if mode == "debayer" else 1)
        no_flats = run["nights"] and not any(x["flats"]["file_ids"] or x["flats"].get("manual") for x in run["nights"])
        # single nights without flats: note; no flats at all: the run stays off until switched on deliberately
        blocking = [p for p in run["problems"] if not p.startswith(tr("Night ")) or no_flats]
        enabled = run_edit.get("enabled", n >= MIN_LIGHTS and not blocking)
        why_off = None
        if n < MIN_LIGHTS:
            why_off = tr("Only %d light%s – at least %d needed.") % (n, "" if n == 1 else "s", MIN_LIGHTS)
        elif blocking:
            why_off = "; ".join(blocking)
        if enabled:
            peak_disk, peak_ram = max(peak_disk, disk), max(peak_ram, ram)
        runs.append(dict(
            id=rid, name=run_edit.get("label") or run["filter"] or "?", label=run_edit.get("label"),
            filter=run["filter"], filter_kind=run.get("filter_kind"),
            mode=proc.mode, stack_mode=mode, outputs=list(proc.outputs), channel_map=proc.channel_map,
            processing=proc.note, lights=n, light_ids=[x["id"] for x in lights],
            hours=round(sum(x["exp"] or 0 for x in lights) / 3600, 2),
            lights_all=len(lights_all), hours_all=round(run["exposure_s"] / 3600, 2), top_percent=top,
            rank_exp=[round(x["exp"] or 0, 1) for x in ranked],
            nights=nights, reference_id=ref_id, reference_why=ref_why, reference_auto=auto_ref,
            reference_edited=bool(run_edit.get("reference") and ref_id != auto_ref),
            reference_choices=[dict(id=x["id"], name=x["name"], night=x["night"], fwhm=x["fwhm"], nstars=x["nstars"])
                               for x in _ref_choices(lights, auto_ref)],
            flats=[dict(night=x["night"], file_ids=x["flats"]["file_ids"], reason=x["flats"]["reason"],
                        flat_night=x["flats"].get("night"), master_path=x["flats"].get("master_path"),
                        verdict=(x["flats"].get("quality") or {}).get("verdict"), hints=x["flats"].get("hints") or [],
                        days=x["flats"].get("days"), far=bool(x["flats"].get("far")), manual=x["flats"].get("manual"),
                        lights=x.get("lights"), frames=x["flats"].get("frames"), sig=flat_sig(x["flats"]),
                        ok=bool(flat_sig(x["flats"])) and (run_edit.get("flat_ok") or {}).get(x["night"] or "")
                        == flat_sig(x["flats"]),
                        findings=[dict(level="info" if x["flats"].get("manual") else f.get("level"), title=f.get("title"))
                                  for f in (x["flats"].get("quality") or {}).get("findings") or []
                                  if f.get("level") in ("warning", "critical")])
                   for x in run["nights"]],
            flat_options=[{k: o[k] for k in ("key", "filter", "night", "n", "master", "ids")} for o in run.get("flat_options") or []]
            + [dict(key=k, filter=m["filter"], night=m["night"], n=m["frames"], master=True, library=True, label=m["label"])
               for k, m in lib.items()],
            calib_edits={k: run_edit[k] for k in ("flats", "bias", "darks", "flat_ok") if k in run_edit},
            bias=run["bias"], darks=run["darks"], problems=run["problems"], settings=settings,
            enabled=bool(enabled), why_off=why_off, disk_gb=round(disk, 1), ram_gb=round(ram, 1),
            light_stats=stats))
    try:                                                        # make master reuse visible
        from ..handover import annotate_flat_masters, masters_plan
        for r in runs:
            r["masters"] = masters_plan(db, pid, r)
            annotate_flat_masters(db, pid, r)
    except Exception:  # noqa: BLE001 – extra info, must not prevent the plan
        import logging
        logging.getLogger(__name__).exception("Master preview")
    names = [r["name"] for r in runs]
    for r in runs:                                              # same filter, other settings
        if names.count(r["name"]) > 1:
            r["name"] = "%s (Gain %s)" % (r["name"], r["id"].split("|")[2])
    first = next((r for r in runs if r["enabled"] and r["mode"] in ("debayer", "mono")), None)
    for r in runs:
        r["align_to"] = None if (first is None or r is first) else first["id"]
    if first and len([r for r in runs if r["enabled"]]) > 1:
        notes.append(tr("All runs are aligned to the master of %s – the results lie on top of each other to the pixel.") % first["name"])
    free_disk = system.free_disk_gb(workdir)
    try:
        import shutil
        total_disk = shutil.disk_usage(workdir).total / 1024 ** 3
    except OSError:
        total_disk = None
    drive = (__import__("os").path.splitdrive(__import__("os").path.abspath(workdir))[0] or workdir)
    free_ram, total_ram = system.ram_gb()
    return dict(version=PLAN_VERSION, created=dbm.now(), runs=runs, notes=notes,
                need_gb=round(peak_disk + 2, 1) if runs else 0, free_gb=None if free_disk is None else round(free_disk, 1),
                total_gb=None if total_disk is None else round(total_disk, 1), drive=drive,
                need_ram_gb=round(peak_ram, 1), free_ram_gb=None if not free_ram else round(free_ram, 1),
                total_ram_gb=None if not total_ram else round(total_ram, 1),
                ready=any(r["enabled"] for r in runs))


def update_plan(db: dbm.Database, pid: int, workdir: str, progress=None) -> dict:
    """Recalculate the plan (with the stored changes) and store it."""
    if progress:
        progress(step=tr("Update plan"))
    edits = load_edits(db, pid)
    plan = build_plan(db, pid, workdir, edits)
    with db.transaction():
        db.execute("INSERT INTO plans (project_id, version, created_at, plan_json) VALUES (?, ?, ?, ?) "
                   "ON CONFLICT (project_id) DO UPDATE SET version = excluded.version, created_at = excluded.created_at, "
                   "plan_json = excluded.plan_json", (pid, PLAN_VERSION, plan["created"], json.dumps(plan)))
    return plan


def load_plan(db: dbm.Database, pid: int) -> dict | None:
    t = db.value("SELECT plan_json FROM plans WHERE project_id = ?", (pid,))
    return json.loads(t) if t else None


def load_edits(db: dbm.Database, pid: int) -> dict:
    t = db.value("SELECT edits_json FROM plans WHERE project_id = ?", (pid,))
    return json.loads(t) if t else {}


def _star_edit(old: dict | None, new: dict) -> dict:
    """Check star detection values entered by hand and store them as numbers (empty = back to automatic)."""
    from ..wbppschema import star_values
    if not isinstance(new, dict):
        raise ValueError(tr("star_detection: values expected as an object"))
    out = dict(old or {})
    for k, v in star_values(new).items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = v
    return out


def edit_plan(db: dbm.Database, pid: int, workdir: str, options: dict | None = None,
              runs: dict | None = None, reset: bool = False) -> dict:
    """Store the user's changes (``None`` as value = back to automatic) and recalculate the plan."""
    known = set(DEFAULT_OPTIONS) | {"star_detection", "enabled", "top_percent", "reference", "label", "flats",
                                    "bias", "darks", "flat_ok", "ignored_stacks"}
    before = load_edits(db, pid)
    edits = {} if reset else json.loads(json.dumps(before))
    for scope, data in (("options", options), ("runs", runs)):
        if not data:
            continue
        target = edits.setdefault(scope, {})
        items = data.items() if scope == "options" else ((rid, ch) for rid, ch in data.items())
        for k, v in items:
            if scope == "options":
                if k not in known:
                    raise ValueError(tr("unknown setting: %s") % k)
                if k == "star_detection" and v is not None:
                    v = _star_edit(target.get(k), v)
                if v is None:
                    target.pop(k, None)
                else:
                    target[k] = v
            else:
                run = target.setdefault(k, {})
                for kk, vv in (v or {}).items():
                    if kk not in known:
                        raise ValueError(tr("unknown setting: %s") % kk)
                    if kk == "star_detection" and vv is not None:
                        vv = _star_edit(run.get(kk), vv)
                    if kk == "flat_ok" and vv is not None and not (
                            isinstance(vv, dict) and all(isinstance(x, str) for x in vv.values())):
                        raise ValueError(tr("flat_ok: expected {night: key}"))
                    if vv is None:
                        run.pop(kk, None)
                    else:
                        run[kk] = vv
                if not run:
                    target.pop(k)
    now = dbm.now()
    with db.transaction():
        db.execute("INSERT INTO plans (project_id, version, created_at, plan_json, edits_json) VALUES (?, ?, ?, '{}', ?) "
                   "ON CONFLICT (project_id) DO UPDATE SET edits_json = excluded.edits_json",
                   (pid, PLAN_VERSION, now, json.dumps(edits)))
        db.event("plan_edited", pid, json.dumps(dict(changes=plan_changes(before, edits), reset=bool(reset),
                                                     edits=edits), ensure_ascii=False))
    return update_plan(db, pid, workdir)


def plan_changes(before: dict, after: dict) -> list[dict]:
    """What changed in the user's changes – for the history (“old → new”). ``None`` = automatic."""
    out = []
    for scope in ("options", "runs"):
        b, a = before.get(scope) or {}, after.get(scope) or {}
        if scope == "options":
            pairs = [(None, b, a)]
        else:
            pairs = [(rid, b.get(rid) or {}, a.get(rid) or {}) for rid in sorted(set(b) | set(a))]
        for rid, bb, aa in pairs:
            for k in sorted(set(bb) | set(aa)):
                if bb.get(k) != aa.get(k):
                    out.append(dict(run=rid, key=k, old=bb.get(k), new=aa.get(k)))
    return out


def channels(run: dict) -> set[str]:
    """Which Bayer channels a separately debayered run needs (e.g. HaO3: R, G, B; Ha filter: only R)."""
    out = set()
    for src in (run.get("channel_map") or {}).values():
        out |= {c for c in src if c in "RGB"}
    return out or {"R", "G", "B"}


def wbpp_values(run: dict) -> dict:
    """The settings of a run as WBPP parameters (names and values as in BPP-automation.js)."""
    v = {s["key"]: s["value"] for s in run["settings"]}
    p = {
        "autoIntegrationMode": False,
        "localNormalization": bool(v.get("local_normalization")),
        "distortionCorrection": bool(v.get("distortion_correction")),
        "autocrop": bool(v.get("autocrop")),
        "lightsLargeScaleRejectionHigh": bool(v.get("large_scale_rejection", True)),
        "subframeWeightingEnabled": True,
        "subframesWeightsMethod": WEIGHTS.get(v.get("weighting", "psf_signal"), 0),
        "rejection_4": REJECTION.get(v.get("rejection") or "auto", 5),
        "imageRegistration": True,
        "integrate": True,
        "platesolve": False,
        "generateRejectionMaps": True,
        "debayerOutputMethod": 0,
    }
    if run.get("stack_mode") == "separated":
        ch = channels(run)
        p.update(debayerOutputMethod=1, recombineRGB=False, debayerActiveChannelR="R" in ch,
                 debayerActiveChannelG="G" in ch, debayerActiveChannelB="B" in ch)
    if v.get("fast_integration"):
        p["autoIntegrationMode"] = True              # deliberate choice for a quick test stack
    p.update(v.get("star_detection") or {})       # types are checked and converted by ``wbppschema`` in handover._check
    return p


