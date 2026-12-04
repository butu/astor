"""MCP tools of the server – directly on the service layer ``Core`` (no detour via HTTP).

Used by ``/mcp`` of the server (``web/server.py``); the stdio bridge ``astrostack/mcp.py`` forwards to it.
Rules:
- No tool deletes, moves or changes image files (not even stacks); frame decisions and plan changes are
  reversible.
- Tasks started via MCP carry “· via Claude” in their title (``origin="mcp"``).
- Answers stay compact (long lists shortened) so that the AI stays fast.
"""
from __future__ import annotations

import os
import time

from .. import __version__, logbook, mcp

ToolError = mcp.ToolError
MAX_WAIT = mcp.MAX_WAIT

INSTRUCTIONS = "Astor reviews astro raw data (FITS/XISF), rates every frame and stacks with PixInsight (WBPP).\nEverything automatic (finding new files, reading headers, measuring, rating, plan) runs by itself in the background;\nonly stacking needs a task. Typical flow: status → list_projects → project (runs, notes, stacks)\n→ frames (problem cases) → set_frames / change_plan → stack → job (wait with wait_s). New data: create_project\nor add_folders. History in plain language: history. Stacks with quality values: stacks. Original files are never\nchanged, moved or deleted. Ask the human before stacking if the plan is unclear. Texts follow the user's UI language."


def _task(t: dict | None) -> dict | None:
    if not t:
        return None
    keep = ("id", "kind", "title", "state", "step", "done", "total", "eta_s", "message", "error", "project_id",
            "origin", "created", "finished")
    return {k: t.get(k) for k in keep if t.get(k) not in (None, "", 0) or k in ("done", "state")}


def _run(r: dict) -> dict:
    return dict(id=r.get("id"), name=r.get("name"), enabled=r.get("enabled"), filter=r.get("filter"),
                lights=r.get("lights"), hours=r.get("hours"), nights=len(r.get("nights") or []),
                why_off=r.get("why_off") or None, problems=r.get("problems") or None,
                flats=[dict(night=f.get("night"), n=len(f.get("file_ids") or []), verdict=f.get("verdict"),
                            reason=f.get("reason"), findings=[x["title"] for x in f.get("findings") or []] or None,
                            master=(f.get("master") or {}).get("label"), manual=f.get("manual") or None)
                       for f in r.get("flats") or []],
                settings={s["key"]: s["value"] for s in r.get("settings") or []},
                edited=[s["key"] for s in r.get("settings") or [] if s.get("edited")] or None)


def _stack(s: dict) -> dict:
    q = s.get("quality") or {}
    return dict(id=s["id"], name=s["name"], status=s["status"], created_at=s["created_at"], run=s.get("run_label"),
                lights=s.get("frames"), hours=s.get("hours"), size_bytes=s.get("size_bytes"), note=s.get("note") or None,
                error=s.get("error"), files=s.get("files"), missing=s.get("missing") or None,
                quality={k: q.get(k) for k in ("fwhm", "fwhm_unit", "noise", "stars", "ecc", "gradient_pct", "error")
                         if q.get(k) is not None} or None)


class CoreTools:
    """One tool per method; ``a`` are the arguments of the call (dict)."""

    def __init__(self, get_core, server=None):
        self.get_core = get_core                     # Core can change (restore, working directory)
        self.server = server                         # for settings (saving acts on the running server)

    @property
    def c(self):
        return self.get_core()

    def _pid(self, name) -> int:
        if not isinstance(name, (str, int)) or not str(name).strip():
            raise ToolError("Project missing (see list_projects).")
        return self.c._pid(name)

    # -------- read
    def status(self, a):
        from ..settings import Settings
        c = self.c
        snap = c.tasks.snapshot()
        return dict(version=__version__, workdir=c.ws.root, pixinsight=c.pixinsight,
                    pixinsight_ok=bool(c.pixinsight) and os.path.isfile(c.pixinsight),
                    projects=c.db.value("SELECT COUNT(*) FROM projects"),
                    running=[_task(t) for t in snap["running"]], queued=[_task(t) for t in snap["queued"]],
                    recent=[_task(t) for t in snap["finished"][:5]],
                    settings_file=Settings.path())

    def list_projects(self, a):
        keep = ("id", "name", "object", "description", "hours", "lights", "filters", "first_light", "last_light",
                "stacked_at", "new_since_stack", "offline", "busy")
        return [{k: p.get(k) for k in keep if p.get(k) not in (None, "", [])} for p in self.c.projects()]

    def project(self, a):
        pid = self._pid(a.get("name") or a.get("project"))
        p = self.c.project(pid)
        plan = p.get("plan") or {}
        return dict(id=pid, name=p["name"], description=p.get("description") or None,
                    folders=[dict(path=f["path"], online=bool(f["online"]), files=f["files"]) for f in p["folders"]],
                    counts=p.get("counts"), missing=p.get("missing") or None, decisions=p.get("decisions") or None,
                    ready=plan.get("ready"), runs=[_run(r) for r in plan.get("runs") or []],
                    notes=plan.get("notes") or None, need_gb=plan.get("need_gb"), free_gb=plan.get("free_gb"),
                    stacks=[_stack(s) for s in (p.get("stacks") or [])[:10]] or None,
                    tasks=[_task(t) for t in p.get("tasks") or []] or None)

    def frames(self, a):
        pid = self._pid(a.get("project"))
        typ = a.get("type") or "light"
        status = a.get("status")
        if status not in (None, "", "use", "skip", "delete"):
            raise ToolError("status: use, skip or empty")
        lim = max(1, min(int(a.get("limit") or 100), 500))
        r = self.c.frames(pid, type_=typ, status=status or None, offset=int(a.get("offset") or 0), limit=lim)
        rows = r["frames"]
        sort = a.get("sort")
        if sort in ("fwhm", "ecc", "noise", "bg"):
            rows.sort(key=lambda f: (f.get(sort) is None, -(f.get(sort) or 0)))
        elif sort == "stars":
            rows.sort(key=lambda f: f.get("nstars") or 0)
        keep = ("id", "name", "path", "type", "filter", "night", "date_obs", "exposure", "status", "origin", "reason",
                "fwhm", "ecc", "nstars", "bg", "noise", "header_error")
        return dict(project=pid, total=r["total"], offset=r["offset"],
                    frames=[{k: f.get(k) for k in keep if f.get(k) not in (None, "")} for f in rows],
                    more=max(0, r["total"] - r["offset"] - len(rows)) or None)

    def stacks(self, a):
        pid = self._pid(a.get("project"))
        return [_stack(s) for s in self.c.stacks(pid)]

    def history(self, a):
        project = a.get("project")
        items = self.c.timeline(self._pid(project) if project else None, limit=min(int(a.get("limit") or 30), 200))
        return [{k: i.get(k) for k in ("at", "project", "title", "detail", "kind", "count") if i.get(k)} for i in items]

    logs = history

    def job(self, a):
        c = self.c
        tid = a.get("id")
        if not tid:
            snap = c.tasks.snapshot()
            cand = snap["running"] or snap["queued"] or snap["finished"]
            if not cand:
                return dict(job=None, note="No task since the program started.")
            tid = cand[0]["id"]
        t = c.tasks.get(tid)
        if t is None:
            raise ToolError("Task not found: %s" % tid)
        end = time.monotonic() + max(0.0, min(float(a.get("wait_s") or 0), MAX_WAIT))
        while t.state in ("queued", "running") and time.monotonic() < end:
            time.sleep(0.2)
        out = _task(t.as_dict())
        if t.state in ("queued", "running"):
            out["hint"] = "Still running – call job again with wait_s."
        elif t.result is not None:
            out["result"] = mcp._trim(t.result, max_list=15, max_str=600)
        return out

    # -------- change / trigger
    def create_project(self, a):
        name = (a.get("name") or a.get("title") or "").strip()
        r = self.c.create_project(name, a.get("folders") or [], a.get("description") or "")
        return dict(id=r["id"], job=_task(r["task"]), next="call job with wait_s, then project.")

    def add_folders(self, a):
        pid = self._pid(a.get("project"))
        folders = a.get("folders") or []
        if not folders:
            raise ToolError("folders: at least one folder")
        r = self.c.add_folders(pid, folders, a.get("frame_type") or None)
        return dict(id=pid, job=_task(r["task"]))

    def analyze(self, a):
        pid = self._pid(a.get("project"))
        return dict(id=pid, job=_task(self.c.refresh(pid, reason="per Claude").as_dict()), next="job with wait_s.")

    def set_frames(self, a):
        pid = self._pid(a.get("project"))
        decision = {"in": "use", "out": "skip"}.get(a.get("decision"), a.get("decision"))
        if decision not in ("use", "skip", "auto"):
            raise ToolError("decision must be use (in), skip (out) or auto")
        want = a.get("frames") or []
        if isinstance(want, (str, int)):
            want = [want]
        if not want:
            raise ToolError("frames: at least one frame ID, path or unique file name")
        db = self.c.db
        rows = db.query("SELECT f.id, f.path FROM files f JOIN project_files pf ON pf.file_id = f.id "
                        "WHERE pf.project_id = ?", (pid,))
        by_id = {r["id"]: r["id"] for r in rows}
        by_path = {r["path"]: r["id"] for r in rows}
        by_name: dict[str, list[int]] = {}
        for r in rows:
            by_name.setdefault(os.path.basename(r["path"]).lower(), []).append(r["id"])
        ids, unknown = [], []
        for w in want:
            if isinstance(w, int) or (isinstance(w, str) and w.isdigit()):
                hit = [by_id[int(w)]] if int(w) in by_id else []
            else:
                hit = [by_path[w]] if w in by_path else by_name.get(os.path.basename(str(w)).lower(), [])
            if len(hit) == 1:
                ids.append(hit[0])
            else:
                unknown.append(str(w) + (" (ambiguous)" if hit else ""))
        if unknown:
            raise ToolError("Not found: %s – use IDs or paths from frames. Nothing changed."
                            % ", ".join(unknown))
        r = self.c.decide(pid, ids, decision, a.get("reason") or "per Claude")
        return dict(project=pid, changed=r["changed"], decision=decision, plan_ready=r["plan_ready"])

    def change_plan(self, a):
        pid = self._pid(a.get("project"))
        opts, runs = a.get("options"), a.get("runs")
        if opts is not None and not isinstance(opts, dict) or runs is not None and not isinstance(runs, dict):
            raise ToolError("options and runs must be objects")
        if opts or runs or a.get("reset"):
            plan = self.c.edit_plan(pid, opts or None, runs or None, bool(a.get("reset")))
        else:
            plan = self.c.plan(pid) or {}
        return dict(project=pid, changed=bool(opts or runs or a.get("reset")), ready=plan.get("ready"),
                    runs=[_run(r) for r in plan.get("runs") or []], need_gb=plan.get("need_gb"),
                    free_gb=plan.get("free_gb"))

    def stack(self, a):
        pid = self._pid(a.get("project"))
        runs = a.get("runs") or None
        t = self.c.stack(pid, runs, origin="mcp")
        return dict(project=pid, job=_task(t), next="call job with wait_s; stacking takes minutes to hours.")

    def cancel_job(self, a):
        tid = a.get("id")
        if not tid:
            raise ToolError("id missing (see status/job)")
        t = self.c.tasks.cancel(tid)
        if t is None:
            raise ToolError("Task not found: %s" % tid)
        return dict(ok=True, id=tid, state=t.state)

    def stack_note(self, a):
        pid = self._pid(a.get("project"))
        sid = a.get("stack_id")
        if not isinstance(sid, int):
            raise ToolError("stack_id: number from stacks")
        self.c.note(pid, sid, str(a.get("text") or ""))
        return dict(ok=True, stack_id=sid)

    def insights(self, a):
        pid = self._pid(a.get("project"))
        d = self.c.insights(pid)
        keep = ("night", "filter", "n", "n_used", "hours", "used_h", "eff_h", "fwhm_as", "moon_illum", "moon",
                "alt_min", "alt_max", "grade", "why", "todo")
        return dict(meta=d["meta"], kpi=d["kpi"], nights=[{k: n.get(k) for k in keep} for n in d["nights"]],
                    rig=[dict(level=c["level"], area=c["area"], title=c["title"], text=c["text"]) for c in d["checks"]],
                    recommendations=d["rec"])

    def import_stacks(self, a):
        pid = self._pid(a.get("project"))
        paths = a.get("paths")
        if not isinstance(paths, list) or not paths:
            raise ToolError("paths: list of folders or files")
        return self.c.import_stacks(pid, [str(x) for x in paths])

    def compare_stacks(self, a):
        pid = self._pid(a.get("project"))
        r = self.c.compare(pid, int(a.get("a")), int(a.get("b")))
        return dict(a=r["a"], b=r["b"], metrics=r["metrics"], align=r.get("align"))

    def selftest(self, a):
        t = self.c.selftest(a.get("folder") or "", origin="mcp")
        return dict(job=_task(t), next="call job with wait_s (a few minutes); result: steps with ok/detail.")

    def open_in_pixinsight(self, a):
        pid = self._pid(a.get("project"))
        sid = a.get("stack_id")
        return self.c.open_in_pixinsight(pid, int(sid) if sid is not None else None)

    def settings(self, a):
        from ..settings import Settings
        from . import server as web
        ch = a.get("changes")
        if ch:
            if not isinstance(ch, dict):
                raise ToolError("changes must be an object, e.g. {\"analysis_workers\": 4}")
            if self.server is None:
                raise ToolError("Settings can only be changed in the running program.")
            r = web.save_settings(self.server, ch)
            return dict(settings=r["settings"], restart_needed=r["restart_needed"] or None)
        s = Settings.load()
        return dict(settings=web.public_settings(s), settings_file=Settings.path(),
                    pixinsight_ok=bool(self.c.pixinsight) and os.path.isfile(self.c.pixinsight))

    def calibration_library(self, a):
        out = []
        for m in self.c.calibration_library():
            i = m["info"]
            out.append(dict(id=m["id"], type=m["type"], project=m["project"], exists=m["exists"], size=m["size"],
                            created_at=m["created_at"], stacks=m["stacks"],
                            used_in=[p["name"] for p in m["projects"]] or None,
                            **{k: i.get(k) for k in ("frames", "filter", "exposure", "gain", "offset", "binning",
                                                     "temp", "camera", "nights") if i.get(k) not in (None, [], "")}))
        return dict(masters=out[:200], total=len(out))

    def run_pixinsight_script(self, a):
        args = a.get("args") or []
        if not isinstance(args, list):
            raise ToolError("args must be a list")
        t = self.c.run_script(a.get("script") or "", [str(x) for x in args], a.get("timeout_min"), origin="mcp")
        return dict(job=_task(t), next="call job with wait_s; the result contains exit_code, output_tail, logfile.")


S_PROJECT = {"type": ["string", "integer"], "description": "Project: ID, name or object (see list_projects)"}
RO, RW = mcp.RO, mcp.RW

TOOLS = [
    ("status", "State: version, working directory, PixInsight found?, running/waiting/latest tasks.",
     {}, [], RO),
    ("list_projects", "All projects with exposure hours per filter, lights, latest stack, new frames since the latest stack, source offline, currently working.", {}, [], RO),
    ("project", "Overview of a project: source folders, counts, decisions, plan (runs per filter with flats, settings, why off), notes, space needed, latest stacks with quality, running tasks.",
     {"name": S_PROJECT}, ["name"], RO),
    ("frames", "Frames with state (use/skip), reason and measurements (FWHM px, eccentricity, stars, background, noise). Filtered and paged.",
     {"project": S_PROJECT, "type": {"type": "string", "enum": ["light", "flat", "bias", "dark", "darkflat", "all"]},
      "status": {"type": "string", "enum": ["use", "skip"]},
      "sort": {"type": "string", "enum": ["fwhm", "ecc", "noise", "bg", "stars"], "description": "worst first"},
      "limit": {"type": "integer", "minimum": 1, "maximum": 500}, "offset": {"type": "integer", "minimum": 0}},
     ["project"], RO),
    ("stacks", "All stacks of a project, newest first: run, lights, hours, size, note, files and quality (FWHM, noise, stars, eccentricity, gradient).", {"project": S_PROJECT}, ["project"], RO),
    ("compare_stacks", "Compare two stacks: quality values side by side, which one is better for each, offset.",
     {"project": S_PROJECT, "a": {"type": "integer"}, "b": {"type": "integer"}}, ["project", "a", "b"], RO),
    ("history", "History in plain language (newest first, summarised): new lights per filter and night, stacks, decisions, plan changes. Without project: all projects.",
     {"project": S_PROJECT, "limit": {"type": "integer", "minimum": 1, "maximum": 200}}, [], RO),
    ("logs", "Same as history (history in plain language).",
     {"project": S_PROJECT, "limit": {"type": "integer", "minimum": 1, "maximum": 200}}, [], RO),
    ("job", "State of a task (check, stack, script): step, progress, remaining time, error, result. Without id: the running or latest one. With wait_s wait up to 120 s for the end.",
     {"id": {"type": "string"}, "wait_s": {"type": "number", "minimum": 0, "maximum": MAX_WAIT}}, [], RO),
    ("create_project", "Create a new project with source folders; reading and measuring start automatically.",
     {"name": {"type": "string"}, "folders": {"type": "array", "items": {"type": "string"}},
      "description": {"type": "string"}}, ["name"], RW),
    ("add_folders", "Add source folders to a project (new nights, flats); they are read automatically. frame_type "
     "(optional): all images of these folders count as this type, e.g. flats from a DSLR without FITS header; "
     "default auto = detect from the header.",
     {"project": S_PROJECT, "folders": {"type": "array", "items": {"type": "string"}},
      "frame_type": {"type": "string", "enum": ["auto", "light", "flat", "dark", "bias"]}}, ["project", "folders"], RW),
    ("analyze", "Check a project for new or changed files now (otherwise automatic). Unchanged frames are not read again; decisions stay.", {"project": S_PROJECT}, ["project"], RW),
    ("set_frames", "Use frames (use), leave them out (skip) or leave them to the automatic (auto). IDs, paths or unique file names from frames. The plan is recalculated at once; reversible.",
     {"project": S_PROJECT, "frames": {"type": "array", "items": {"type": ["string", "integer"]}},
      "decision": {"type": "string", "enum": ["use", "skip", "auto", "in", "out"]}, "reason": {"type": "string"}},
     ["project", "frames", "decision"], RW),
    ("change_plan", "Change the stacking plan (without arguments: only show it). options apply to all runs, runs per run ID: {enabled, rejection, weighting, local_normalization, drizzle, autocrop, large_scale_rejection, distortion_correction, cosmetic_correction, fast_integration}; null = back to automatic. reset: everything back.",
     {"project": S_PROJECT, "options": {"type": "object"}, "runs": {"type": "object"}, "reset": {"type": "boolean"}},
     ["project"], RW),
    ("stack", "Queue stacking with PixInsight (all enabled runs or only runs = run IDs). Progress with job.", {"project": S_PROJECT, "runs": {"type": "array", "items": {"type": "string"}}}, ["project"], RW),
    ("cancel_job", "Cancel a running or waiting task (PixInsight is closed).",
     {"id": {"type": "string"}}, ["id"], RW),
    ("stack_note", "Set a note on a stack (shown in the list and in the comparison).",
     {"project": S_PROJECT, "stack_id": {"type": "integer"}, "text": {"type": "string"}},
     ["project", "stack_id", "text"], RW),
    ("selftest", "Self-test with real PixInsight: creates a small test data set in folder (default: working directory; for a NAS test a folder on the NAS), reads it and stacks twice (the second time with stored masters). Takes a few minutes; progress with job.",
     {"folder": {"type": "string"}}, [], RW),
    ("open_in_pixinsight", "Open the result of a stack (default: newest) in PixInsight.",
     {"project": S_PROJECT, "stack_id": {"type": "integer"}}, ["project"], RW),
    ("settings", "Show settings or change them with changes (e.g. {\"analysis_workers\": 4, \"pixinsight\": \"C:/…/PixInsight.exe\"}). The MCP key cannot be changed.",
     {"changes": {"type": "object"}}, [], RW),
    ("insights", "Night overview and rig notes of a project: per night and filter hours (total/used/effective), FWHM, moon, object altitude, grade A/B/C with reasoning and recommendation; plus checks of sharpness, tracking, focus, dithering, cooling, dew point, offset and exposure.", {"project": S_PROJECT}, ["project"], RO),
    ("import_stacks", "Import existing stacks: folder of a 0.10 project (stacks.json), WBPP output folder (masterLight files) or single XISF/FITS/TIFF. Files stay where they are; preview and quality are calculated afterwards.", {"project": S_PROJECT, "paths": {"type": "array", "items": {"type": "string"}}},
     ["project", "paths"], RW),
    ("calibration_library", "Calibration library: stored master bias/darks/flats of all projects with key data (frames, filter, exposure, gain, temperature, nights) and where they were used. A master is reused automatically when a stack needs exactly the same raw calibration frames.", {}, [], RO),
    ("run_pixinsight_script", "Run your own PixInsight script (.js/.scp) from the working directory in automation mode – for diagnosis. Runs as a task in the stacking lane (never in parallel), output in the result. .js needs “#engine v8” as its first line.",
     {"script": {"type": "string", "description": "Path, absolute or relative to the working directory"},
      "args": {"type": "array", "items": {"type": "string"}, "description": "without commas"},
      "timeout_min": {"type": "number", "minimum": 1, "maximum": 360}}, ["script"], RW),
]


def tool_list() -> list[dict]:
    out = []
    for name, desc, props, req, ann in TOOLS:
        schema = {"type": "object", "properties": props, "additionalProperties": False}
        if req:
            schema["required"] = req
        out.append({"name": name, "description": desc, "inputSchema": schema,
                    "annotations": dict(ann, title=name.replace("_", " "))})
    return out


class CoreServer(mcp.Server):
    """JSON-RPC like ``mcp.Server``, but with the tools on ``Core``."""

    def __init__(self, tools: CoreTools):
        super().__init__(tools=tools, out=None, forward=None)
        self.known = {t[0] for t in TOOLS}

    def handle(self, msg: dict):
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if method == "initialize":
            want = params.get("protocolVersion")
            return self._ok(mid, {"protocolVersion": want if want in mcp.PROTOCOLS else mcp.PROTOCOLS[0],
                                  "capabilities": {"tools": {"listChanged": False}},
                                  "serverInfo": {"name": "astor", "title": "Astor", "version": __version__},
                                  "instructions": INSTRUCTIONS})
        if method == "tools/list":
            return self._ok(mid, {"tools": tool_list()})
        return super().handle(msg)


def handler(get_core, server=None):
    """``mcp_http.Handler`` for ``/mcp`` of the server."""
    from .. import mcp_http
    logbook.event("mcp_core_ready")
    return mcp_http.Handler(CoreServer(CoreTools(get_core, server)))
