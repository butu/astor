"""Command line. Every command can answer machine-readably with ``--json`` (global, before the command).

Project commands talk to the running b2stacker server with the same working directory (one queue, one
PixInsight). Without a running server they use ``Core`` directly; tasks then run in this process and the command
waits for them to finish. ``B2_WEB_URL`` pins the server address (tests: a dead address → always direct).

    b2stacker projects                    all projects
    b2stacker project NAME                overview (plan, stacks)
    b2stacker refresh NAME [--no-wait]    check for new or changed files now
    b2stacker frames NAME [--type T] [--status use|skip] [--limit N]
    b2stacker stack NAME [--runs ID …] [--no-wait]
    b2stacker stacks NAME                 stacks with quality values
    b2stacker history [NAME] [--limit N]  history in plain language
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from . import __version__
from .settings import Settings


def _out(args, data, text_fn):
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
    else:
        text_fn(data)


# ------------------------------------------------------------------ project access

class Remote:
    """The running server over HTTP."""

    def __init__(self, url: str):
        self.url = url.rstrip("/") + "/"

    def get(self, path: str, **q):
        qs = ("?" + urllib.parse.urlencode({k: v for k, v in q.items() if v is not None})) if q else ""
        return self._req(urllib.request.Request(self.url + path + qs))

    def post(self, path: str, body: dict | None = None):
        return self._req(urllib.request.Request(self.url + path, data=json.dumps(body or {}).encode("utf-8"),
                                                method="POST", headers={"Content-Type": "application/json",
                                                                        "X-Astrostack": "1"}))

    @staticmethod
    def _req(req):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read()).get("error")
            except Exception:  # noqa: BLE001
                msg = None
            raise ValueError(msg or "HTTP %d" % e.code) from None

    def p(self, name) -> str:
        return "api/projects/" + urllib.parse.quote(str(name), safe="")

    def projects(self):
        return self.get("api/projects")

    def project(self, name):
        return self.get(self.p(name))

    def refresh(self, name):
        return self.post(self.p(name) + "/refresh")

    def frames(self, name, type_, status, limit):
        return self.get(self.p(name) + "/frames", type=type_, status=status, limit=limit)

    def stack(self, name, runs):
        return self.post(self.p(name) + "/stack", {"run_ids": runs} if runs else {})

    def stacks(self, name):
        return self.get(self.p(name) + "/stacks")

    def history(self, name, limit):
        return self.get("api/history", project=name, limit=limit)

    def task(self, tid):
        snap = self.get("api/tasks")
        for t in snap["running"] + snap["queued"] + snap["finished"]:
            if t["id"] == tid:
                return t
        return None

    def close(self):
        pass


class Local:
    """``Core`` directly (no server running)."""

    def __init__(self, s):
        from .core import Core
        self.core = Core(s.workdir, pixinsight=s.pixinsight, workers=s.analysis_workers, backup_dir=s.backup_dir)

    def projects(self):
        return self.core.projects()

    def project(self, name):
        return self.core.project(name)

    def refresh(self, name):
        return self.core.refresh(name, reason="command line").as_dict()

    def frames(self, name, type_, status, limit):
        return self.core.frames(name, type_=type_, status=status, limit=limit)

    def stack(self, name, runs):
        return self.core.stack(name, runs or None, origin="cli")

    def stacks(self, name):
        return self.core.stacks(name, measure=False)

    def history(self, name, limit):
        return self.core.timeline(name, limit=limit)

    def task(self, tid):
        t = self.core.tasks.get(tid)
        return t.as_dict() if t else None

    def close(self):
        self.core.tasks.wait_idle(5)
        self.core.close()


def find_server(s) -> str | None:
    """Address of the running server with the same working directory (or None)."""
    from .web import server as web
    fixed = os.environ.get("B2_WEB_URL", "").strip()
    cands = [fixed] if fixed else ["http://127.0.0.1:%d/" % p for p in range(web.PORT, web.PORT + 5)]
    for url in cands:
        try:
            with urllib.request.urlopen(url.rstrip("/") + "/api/bootstrap", timeout=1.5) as r:
                b = json.loads(r.read())
        except Exception:  # noqa: BLE001
            continue
        same = os.path.normcase(os.path.realpath(b.get("workdir") or "")) == \
            os.path.normcase(os.path.realpath(s.workdir))
        if b.get("version") and same:
            return url
    return None


def connect(s):
    url = find_server(s)
    return Remote(url) if url else Local(s)


def _wait(api, task: dict, quiet: bool) -> dict:
    t, last = task, None
    while t and t.get("state") in ("queued", "running"):
        line = "%s  %s%s" % (t.get("state"), t.get("step") or t.get("title"),
                             "  %d/%d" % (t["done"], t["total"]) if t.get("total") else "")
        if not quiet and line != last:
            print(line, flush=True)
            last = line
        time.sleep(0.5)
        t = api.task(task["id"]) or t
    return t


def _h(x) -> str:
    from .history import hours
    return hours(x)


PROJECT_COMMANDS = ("projects", "project", "refresh", "frames", "stack", "stacks", "history")


def run_project_command(args, s) -> None:
    api = connect(s)
    out = None
    try:
        c = args.cmd
        if c == "projects":
            out = api.projects()
            text = lambda d: [print("%-4s %-28s %8s  %5d lights  %s" % (  # noqa: E731
                p["id"], p["name"][:28], _h(p["hours"]), p["lights"],
                ", ".join("%s %s" % (f["filter"], _h(f["hours"])) for f in p["filters"]))) for p in d]
        elif c == "project":
            out = api.project(args.project)
            plan = out.get("plan") or {}

            def text(d):
                print("%s (ID %s)%s" % (d["name"], d["id"], " – " + d["description"] if d.get("description") else ""))
                for f in d.get("folders") or []:
                    print("  Folder: %s%s" % (f["path"], "" if f["online"] else "  (offline)"))
                for r in plan.get("runs") or []:
                    print("  Run %-10s %s  %4d lights  %s%s" % (r["name"], "on " if r["enabled"] else "off",
                                                             r["lights"], _h(r["hours"]),
                                                             "" if r["enabled"] else "  – " + (r.get("why_off") or "")))
                print("  Ready to stack" if plan.get("ready") else "  Not ready yet")
                for st in (d.get("stacks") or [])[:5]:
                    print("  Stack %s  %s  %s" % (st["id"], st["name"], st["status"]))
        elif c == "refresh":
            t = api.refresh(args.project)
            out = t if args.no_wait else _wait(api, t, args.json)
            text = lambda d: print("Result: %s %s" % (d.get("state"), d.get("error") or ""))  # noqa: E731
        elif c == "frames":
            out = api.frames(args.project, args.type, args.status, args.limit)
            text = lambda d: [print("%-6s %-6s %-30s %-8s FWHM %-5s %s" % (  # noqa: E731
                f["id"], f["status"], f["name"][:30], f.get("filter") or "", f.get("fwhm") or "–", f.get("reason") or ""))
                for f in d["frames"]] + [print("%d of %d" % (len(d["frames"]), d["total"]))]
        elif c == "stack":
            t = api.stack(args.project, args.runs)
            out = t if args.no_wait else _wait(api, t, args.json)
            text = lambda d: print("Result: %s %s" % (d.get("state"), d.get("error") or ""))  # noqa: E731
        elif c == "stacks":
            out = api.stacks(args.project)

            def text(d):
                for st in d:
                    q = st.get("quality") or {}
                    print("%-4s %-28s %-9s %5s lights %8s  FWHM %s  stars %s  %s" % (
                        st["id"], st["name"][:28], st["status"], st.get("frames") or 0, _h(st.get("hours")),
                        q.get("fwhm", "–"), q.get("stars", "–"), st.get("note") or ""))
        else:                                  # history
            out = api.history(args.project, args.limit)
            text = lambda d: [print("%s  %-20s %s%s" % (i["at"][:16].replace("T", " "), (i.get("project") or "")[:20],  # noqa: E731
                                                       i["title"], "  (" + i["detail"] + ")" if i.get("detail") else ""))
                              for i in d]
        _out(args, out, text)
    finally:
        api.close()
    if isinstance(out, dict) and out.get("state") == "failed":
        sys.exit(1)


# ------------------------------------------------------------------ other commands

def cmd_web(args, s: Settings):
    from .web import server
    server.main(args.port or server.PORT, not args.no_browser)


def cmd_mcp(args, s: Settings):
    from . import claude_link
    if args.install or args.uninstall or args.check:
        res = claude_link.install() if args.install else claude_link.uninstall() if args.uninstall else claude_link.status()
        _out(args, res, lambda d: print(d["text"] + ("\n" + d["next"] if d.get("next") else "")
                                        + "".join("\n  " + f for f in d.get("changed") or [])))
        return
    from . import mcp
    mcp.main()


def cmd_logs(args, s: Settings):
    from . import logbook
    ev = logbook.read_events(s.workdir, args.last, args.kind, args.project)

    def text(d):
        for e in d:
            extra = {k: v for k, v in e.items() if k not in ("ts", "v", "kind", "trace")}
            print("%s  %-15s %s" % (e["ts"], e["kind"], json.dumps(extra, ensure_ascii=False, default=str)[:300]))
            if e.get("trace") and args.trace:
                print(e["trace"])
    _out(args, ev, text)


def _kv(kv: str, what: str) -> tuple[str, str]:
    if "=" not in kv:
        raise SystemExit("Error: '%s' – expected %s (with =)" % (kv, what))
    k, v = kv.split("=", 1)
    return k.strip(), v.strip()


def cmd_settings(args, s: Settings):
    if args.set:
        from dataclasses import fields
        types = {f.name: f.type for f in fields(Settings)}
        for kv in args.set:
            k, v = _kv(kv, "key=value")
            if k not in types:
                sys.exit("Error: unknown setting '%s'. Available: %s" % (k, ", ".join(types)))
            t = str(types[k])
            try:
                if "bool" in t:
                    if v.lower() not in ("1", "0", "true", "false", "yes", "no", "ja", "nein"):
                        raise ValueError
                    val = v.lower() in ("1", "true", "yes", "ja")
                elif "float" in t:
                    val = None if v == "" and "None" in t else float(v.replace(",", "."))
                elif "int" in t:
                    val = int(v)
                elif "list" in t or "dict" in t:
                    val = json.loads(v)
                else:
                    val = v
            except ValueError:
                sys.exit("Error: '%s' is not a valid value for %s (%s)" % (v, k, t))
            setattr(s, k, val)
        print("saved: " + s.save())
    from dataclasses import asdict
    _out(args, asdict(s) | {"settings_file": Settings.path()}, lambda d: [print("%-22s %s" % (k, v)) for k, v in d.items()])


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="b2stacker", description="Review, rate and stack astro raw data with PixInsight.")
    ap.add_argument("--version", action="version", version="b2stacker " + __version__)
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("app", help="open the program window (default on double-click)")
    for name, help_ in (("web", "open the user interface in the browser"),
                        ("gui", "same as web")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("--port", type=int, default=None, help="default: first free port from 8775")
        p.add_argument("--no-browser", action="store_true", help="only start the server (e.g. for tests)")
    sub.add_parser("projects", help="all projects")
    p = sub.add_parser("project", help="overview of a project")
    p.add_argument("project")
    p = sub.add_parser("refresh", help="check for new or changed files now")
    p.add_argument("project")
    p.add_argument("--no-wait", action="store_true")
    p = sub.add_parser("frames", help="frames with status, reason and measurements")
    p.add_argument("project")
    p.add_argument("--type", default="light", choices=["light", "flat", "bias", "dark", "darkflat", "all"])
    p.add_argument("--status", choices=["use", "skip", "delete"])
    p.add_argument("--limit", type=int, default=200)
    p = sub.add_parser("stack", help="stack with PixInsight")
    p.add_argument("project")
    p.add_argument("--runs", nargs="*", help="only these run IDs")
    p.add_argument("--no-wait", action="store_true")
    p = sub.add_parser("stacks", help="stacks with quality values")
    p.add_argument("project")
    p = sub.add_parser("history", help="history in plain language")
    p.add_argument("project", nargs="?")
    p.add_argument("--limit", type=int, default=30)
    p = sub.add_parser("mcp", help="MCP server for AI assistants (stdin/stdout); --install adds it to Claude")
    p.add_argument("--install", action="store_true", help="register in the Claude desktop app")
    p.add_argument("--uninstall", action="store_true", help="remove from the Claude desktop app")
    p.add_argument("--check", action="store_true", help="only check whether it is registered")
    p = sub.add_parser("logs", help="log: latest events (for troubleshooting)")
    p.add_argument("--last", type=int, default=40)
    p.add_argument("--kind", help="e.g. error, task_end, stack_step")
    p.add_argument("--project")
    p.add_argument("--trace", action="store_true", help="include tracebacks")
    p = sub.add_parser("settings", help="show or change settings")
    p.add_argument("--set", nargs="*", help="key=value")
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    if not args.cmd:                       # no command → program window
        args.cmd = "app"
    s = Settings.load()
    from . import settings as settings_mod
    if args.cmd != "settings":
        from . import logbook
        logbook.setup(s.workdir)
        for msg in settings_mod.LOAD_PROBLEMS:
            logbook.event("settings_problem", msg=msg)
    for msg in settings_mod.LOAD_PROBLEMS:
        print("Note: " + msg, file=sys.stderr)
    if args.cmd == "app":
        from .web import window
        return window.run()
    from .appclient import AppError
    try:
        if args.cmd in PROJECT_COMMANDS:
            return run_project_command(args, s)
        {"settings": cmd_settings, "gui": cmd_web, "web": cmd_web, "logs": cmd_logs, "mcp": cmd_mcp}[args.cmd](args, s)
    except (AppError, FileNotFoundError, ValueError) as e:      # known errors: plain text instead of a traceback
        sys.exit("Error: %s" % e)


if __name__ == "__main__":
    main()
