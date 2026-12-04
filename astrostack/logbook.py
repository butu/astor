"""Background log – so that a human or an AI agent can later follow what happened.

Location: <working directory>/logs/
  events-YYYY-MM.jsonl   one line per event (JSON): time, version, kind, project, duration, error, details
  b2stacker.log          readable text log incl. tracebacks (rotated, 5 × 5 MB)
  README.md              explanation for agents (created automatically)

Event kinds: app_start, settings, task_start, task_end, analysis, calib_choice, stack_start, stack_step,
stack_run, stack_end, pixinsight_exit, error, http_error …
"""
from __future__ import annotations

import datetime
import json
import logging
import logging.handlers
import os
import sys
import threading
import traceback

_lock = threading.Lock()
_state = {"dir": None}
log = logging.getLogger("b2stacker")

README = """# b2stacker – logs (for humans and AI agents)

This folder is written automatically by b2stacker.

* `events-YYYY-MM.jsonl` – structured events, one JSON line per event:
  `{"ts": "...", "v": "<program version>", "kind": "...", "project": "...", ...}`
  Important kinds:
  - `app_start`, `app_exit`, `settings` – program start and exit, changed settings
  - `stack_step` – duration per step (calibrate, register, integrate …); `stack_run` – result per run
  - `pixinsight_exit` – exit code, command line (shortened), path to the WBPP log
  - `registration_check`, `stack_diagnosis` – checks of the WBPP result
  - `mcp_call` – calls from AI agents
  - `error` – errors with traceback
* `b2stacker.log` – the same as readable text plus complete tracebacks.
* `pixinsight-scripts/` – output of PixInsight scripts run through b2stacker.
* A failed stack keeps the WBPP logs in `projects/<project>/<stack> – failed/logs/`.

Debugging tips:
- Latest errors:   `b2stacker logs --kind error --last 20`
- One project:     `b2stacker logs --project "vdB 15"`
- PixInsight crashes show up as `pixinsight_exit` with a code ≠ 0 (e.g. 0xC000041D = usually memory).
"""


def setup(workdir: str) -> str | None:
    """Set up the log in the working directory (calling it several times is harmless)."""
    d = os.path.join(workdir, "logs")
    if _state["dir"] == d:
        return d
    try:
        os.makedirs(d, exist_ok=True)
        if not os.path.exists(os.path.join(d, "README.md")):
            with open(os.path.join(d, "README.md"), "w", encoding="utf-8") as fh:
                fh.write(README)
    except OSError:
        return None
    for h in list(log.handlers):
        log.removeHandler(h)
        h.close()
    try:
        h = logging.handlers.RotatingFileHandler(os.path.join(d, "b2stacker.log"), maxBytes=5_000_000, backupCount=5,
                                                 encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(threadName)s  %(message)s"))
        log.addHandler(h)
        log.setLevel(logging.INFO)
        log.propagate = False
    except OSError:
        pass
    _state["dir"] = d
    _install_hooks()
    return d


def _install_hooks():
    if getattr(_install_hooks, "done", False):
        return
    _install_hooks.done = True
    old = sys.excepthook

    def hook(t, v, tb):
        error("unhandled error", exc=(t, v, tb))
        old(t, v, tb)
    sys.excepthook = hook

    def thook(args):
        error("unhandled error in thread %s" % (args.thread.name if args.thread else "?"),
              exc=(args.exc_type, args.exc_value, args.exc_traceback))
    threading.excepthook = thook


def event(kind: str, **data) -> dict:
    """Log an event. Never raise exceptions – logging must not break anything."""
    try:
        from . import __version__
    except ImportError:
        __version__ = "?"
    rec = dict(ts=datetime.datetime.now().isoformat(timespec="seconds"), v=__version__, kind=kind)
    rec.update(data)
    d = _state["dir"]
    if d:
        try:
            line = json.dumps(rec, ensure_ascii=False, default=str)
            with _lock, open(os.path.join(d, "events-%s.jsonl" % rec["ts"][:7]), "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass
    try:
        short = {k: v for k, v in data.items() if k not in ("trace",)}
        log.info("%s %s", kind, json.dumps(short, ensure_ascii=False, default=str)[:2000])
    except Exception:  # noqa: BLE001
        pass
    return rec


def error(msg: str, exc=None, **data) -> dict:
    tb = "".join(traceback.format_exception(*exc)) if exc else traceback.format_exc()
    if tb.strip() == "NoneType: None":
        tb = ""
    try:
        log.error("%s\n%s", msg, tb)
    except Exception:  # noqa: BLE001
        pass
    return event("error", message=msg, trace=tb[-6000:], **data)


def text(msg: str):
    try:
        log.info(msg)
    except Exception:  # noqa: BLE001
        pass


def read_events(workdir: str, last: int = 50, kind: str | None = None, project: str | None = None) -> list[dict]:
    d = os.path.join(workdir, "logs")
    if not os.path.isdir(d):
        return []
    out = []
    for f in sorted(x for x in os.listdir(d) if x.startswith("events-") and x.endswith(".jsonl"))[::-1]:
        try:
            lines = open(os.path.join(d, f), encoding="utf-8").read().splitlines()
        except OSError:
            continue
        for ln in reversed(lines):
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if kind and r.get("kind") != kind:
                continue
            if project and (r.get("project") or "").lower() != project.lower():
                continue
            out.append(r)
            if len(out) >= last:
                return out[::-1]
    return out[::-1]
