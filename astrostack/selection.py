"""Authoritative frame selection per project.

Analysis captures every scanned light and calibration frame in a local context
once. Toggling a frame afterwards rebuilds the plan from that context, the
measurement cache and the user edits only: no scan, header, pixel or NAS read.
"""
from __future__ import annotations

import datetime
import json
import os
import threading
import time
from .i18n import tr

CONTEXT_FILE = "selection_context.json"
CONTEXT_VERSION = 1

KIND_TYPE = {"flats": "flat", "bias": "bias", "darks": "dark", "darkflats": "darkflat"}
TYPE_KIND = {v: k for k, v in KIND_TYPE.items()}
ERROR_STATUSES = ("error", "rejected", "suggest")


def _read(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(path, data):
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


def load_context(pdir: str) -> dict | None:
    ctx = _read(os.path.join(pdir, CONTEXT_FILE), None)
    return ctx if isinstance(ctx, dict) and ctx.get("version") == CONTEXT_VERSION else None


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


# ------------------------------------------------------------ capture (during analysis)


# ------------------------------------------------------------ plan templates


# ------------------------------------------------------------ selection rules


# ------------------------------------------------------------ plan rebuild (local only)

CALIB_KINDS = {"flats": "flat_set", "bias": "bias_set", "darks": "dark_set", "darkflats": "darkflat_set"}


# ------------------------------------------------------------ index / visible rows

def _assigned(ctx: dict, plan: dict) -> tuple[set, dict]:
    """Assigned (type, folder) sets and paths that are not part of a captured set."""
    folders, paths = set(), {}
    for r in plan.get("runs", []):
        for kind, setkey in CALIB_KINDS.items():
            folder = r.get(setkey)
            if folder:
                folders.add((KIND_TYPE[kind], folder))
            remembered = (r.get("calib_assigned") or {}).get(kind)
            if remembered:
                folders.add((KIND_TYPE[kind], remembered))
            for p in r.get(kind) or []:
                paths.setdefault(p, KIND_TYPE[kind])
        for x in r.get("flat_groups") or []:
            if x.get("flat_set"):
                folders.add(("flat", x["flat_set"]))
            for p in x.get("flats") or []:
                paths.setdefault(p, "flat")
    return folders, paths


def _set_assigned(s: dict, folders: set, extra: dict) -> bool:
    return (s.get("type"), s.get("folder")) in folders or any(
        f.get("path") in extra for f in s.get("frames", []))


def visible_rows(ctx: dict, plan: dict) -> list[dict]:
    """All lights plus the calibration frames of the sets this project uses."""
    rows = [dict(m, type="light", excluded=bool(m.get("excluded"))) for m in ctx.get("lights") or []]
    folders, extra = _assigned(ctx, plan or {})
    known = set()
    for s in ctx.get("calib") or []:
        if ctx.get("has_membership") and not _set_assigned(s, folders, extra):
            continue
        for f in s.get("frames") or []:
            rows.append(dict(f, set_id=s.get("id"), set_type=s.get("type"), set_folder=s.get("folder"),
                             assigned=True))
            known.add(f["path"])
    for path, typ in extra.items():
        if path not in known:
            rows.append(dict(path=path, type=typ, filter=None, night=None, excluded=False, assigned=True,
                             set_id=os.path.dirname(path), set_type=typ, set_folder=os.path.dirname(path)))
    for e in ctx.get("errors") or []:
        rows.append(dict(path=e.get("path"), type="unknown", filter=None, night=None, excluded=True,
                         error=str(e.get("reason") or tr("reason unknown"))))
    return rows


def plan_membership(plan: dict) -> tuple[dict, dict]:
    lights, calib = {}, {}
    for r in plan.get("runs", []):
        state = dict(name=r.get("name"), enabled=bool(r.get("enabled", True)))
        for p in r.get("lights") or []:
            lights.setdefault(p, []).append(state)
        for kind in CALIB_KINDS:
            for p in r.get(kind) or []:
                calib.setdefault(p, []).append(dict(state, kind=kind))
    return lights, calib


# ------------------------------------------------------------ migration from local artifacts

def ensure_context(pdir: str) -> dict:
    ctx = load_context(pdir)
    return ctx if ctx else _bootstrap(pdir)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _metrics_rows(pdir: str) -> dict:
    import csv
    try:
        with open(os.path.join(pdir, "analysis", "metrics.csv"), encoding="utf-8") as fh:
            return {r.get("path"): r for r in csv.DictReader(fh)}
    except OSError:
        return {}


def _bootstrap(pdir: str) -> dict:
    """Rebuild a selection context from local project files only; never scans sources."""
    plan = _read(os.path.join(pdir, "plan.json"), None) or _read(os.path.join(pdir, "plan_base.json"), {}) or {}
    frames = _read(os.path.join(pdir, "analysis", "frames.json"), []) or []
    metrics = _metrics_rows(pdir)
    light_rows = {r["path"]: r for r in frames if r.get("type") == "light" and r.get("path")}
    run_paths = {r["name"]: list(r.get("lights") or []) for r in plan.get("runs", []) if r.get("name")}
    plan_lights = [p for paths in run_paths.values() for p in paths]
    ordered = list(dict.fromkeys(plan_lights + list(light_rows) + list(metrics)))
    lights = []
    for p in ordered:
        m, row = metrics.get(p) or {}, light_rows.get(p) or {}
        lights.append(dict(path=p, type="light", filter=row.get("filter") or m.get("filter"),
                           filter_kind=None, is_osc=None, settings=[], target=plan.get("target"),
                           exposure=_num(m.get("exp")), night=row.get("night") or m.get("night"),
                           excluded=bool(row.get("excluded")), bayer=row.get("bayer"),
                           rawWidth=row.get("rawWidth"), rawHeight=row.get("rawHeight")))
    sets: dict = {}

    def add(kind: str, folder, path: str) -> None:
        typ = KIND_TYPE.get(kind, kind)
        key = (typ, folder or os.path.dirname(path))
        entry = sets.setdefault(key, dict(id=folder or os.path.dirname(path), type=typ, filter=None,
                                          folder=folder or os.path.dirname(path), exposure=None, session="",
                                          settings=[], frames=[]))
        if not any(f["path"] == path for f in entry["frames"]):
            src = next((r for r in frames if r.get("path") == path), {}) or {}
            entry["frames"].append(dict(path=path, type=typ, filter=src.get("filter"), night=src.get("night"),
                                        exposure=None, excluded=bool(src.get("excluded")),
                                        bayer=src.get("bayer"), rawWidth=src.get("rawWidth"),
                                        rawHeight=src.get("rawHeight")))

    for r in plan.get("runs", []):
        for kind, setkey in CALIB_KINDS.items():
            for p in r.get(kind) or []:
                add(kind, r.get(setkey), p)
        for x in r.get("flat_groups") or []:
            for p in x.get("flats") or []:
                add("flats", x.get("flat_set"), p)
    for src in frames:
        if src.get("type") not in (None, "light", "unknown") and src.get("path"):
            add(TYPE_KIND.get(src["type"], src["type"]), None, src["path"])
    errors = [dict(path=r.get("path"), reason=r.get("error")) for r in frames if r.get("type") == "unknown"]
    has_membership = any(run_paths.values())
    ready = bool(plan.get("runs")) and bool(lights or any(s["frames"] for s in sets.values())) and has_membership
    ctx = dict(version=CONTEXT_VERSION, revision=0, captured=_now(), target=plan.get("target"),
               legacy=True, ready=ready, has_membership=has_membership,
               lights=lights, calib=list(sets.values()),
               templates=[dict(r) for r in plan.get("runs", []) if r.get("name")],
               run_paths=run_paths, errors=errors, fingerprints={})
    try:
        _write(os.path.join(pdir, CONTEXT_FILE), ctx)
    except OSError:
        pass
    return ctx
