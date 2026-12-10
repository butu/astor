"""Connection to the running Astor app (local HTTP server on 127.0.0.1).

AI tools (MCP server) and the command line queue tasks through the app instead of calculating themselves: one
queue, never two PixInsight instances, and the program window shows live what happens.
If the app is not running, it can be started (program window, or without a window when none is possible).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PORTS = range(8765, 8785)            # the same ports the server tries at start
START_TIMEOUT = 45.0


class AppError(Exception):
    """Error of the app in plain language (e.g. “Project not found”)."""

    def __init__(self, msg: str, status: int | None = None):
        super().__init__(msg)
        self.status = status


def _alive(url: str, timeout: float = 1.5) -> bool:
    """Is Astor answering there (``/api/ping``)?"""
    try:
        with urllib.request.urlopen(url + "api/ping", timeout=timeout) as r:
            return (json.loads(r.read() or b"{}") or {}).get("app") in ("astor", "b2stacker")
    except Exception:  # noqa: BLE001 – no server, another service, timeout
        return False


def find() -> str | None:
    """URL of the running app or None. B2_APP_URL overrides the search (tests, another port)."""
    env = os.environ.get("B2_APP_URL")
    if env:
        url = env.rstrip("/") + "/"
        return url if _alive(url, 2.0) else None
    for port in PORTS:
        url = "http://127.0.0.1:%d/" % port
        if _alive(url, 0.6):
            return url
    return None


def _start_command(window: bool) -> list[str]:
    if getattr(sys, "frozen", False):
        base = [sys.executable]
        try:          # a stray copy (old download, Claude entry to an old file): start the installed, updated Astor
            from . import install
            if sys.platform == "win32" and not install.is_installed() and os.path.exists(install.install_exe()):
                base = [install.install_exe()]
        except Exception:  # noqa: BLE001
            pass
    else:
        base = [sys.executable, "-m", "astrostack"]
    return base if window else base + ["gui", "--no-browser"]


def _can_show_window() -> bool:
    if os.environ.get("B2_MCP_HEADLESS"):
        return False
    if sys.platform == "win32" or sys.platform == "darwin":
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def independent_env() -> dict:
    """Environment for an independent restart of the exe. Without PYINSTALLER_RESET_ENVIRONMENT a one-file exe
    considers itself a subprocess of its starter: it shares its unpacked temp folder, the starter cannot clean up
    when it ends (hangs), and the new program loses its files when the starter ends."""
    env = dict(os.environ)
    if getattr(sys, "frozen", False):
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def start_cwd() -> str:
    """Working folder for starting the app: folder of the exe or of the source code – never that of the starter. The
    MCP bridge runs under the Claude desktop app in ``C:\\Windows\\System32``; otherwise the app and PixInsight
    would inherit it."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def start(window: bool | None = None, timeout: float = START_TIMEOUT) -> str:
    """Start the app in the background (detached: keeps running when the caller ends) and wait for it."""
    window = _can_show_window() if window is None else window
    kw = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
              env=independent_env(), cwd=start_cwd())
    if sys.platform == "win32":
        kw["creationflags"] = 0x00000008 | 0x00000200        # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    subprocess.Popen(_start_command(window), **kw)
    t0 = time.time()
    while time.time() - t0 < timeout:
        url = find()
        if url:
            return url
        time.sleep(0.4)
    raise AppError("Astor could not be started (no answer after %d s). Please open Astor by hand."
                   % timeout)


class Client:
    def __init__(self, url: str | None = None, autostart: bool = True, who: str = "mcp"):
        self.url = url
        self.who = who
        self.autostart = autostart
        self.started = False

    def base(self) -> str:
        if self.url and _alive(self.url, 1.5):
            return self.url
        self.url = find()
        if not self.url:
            if os.environ.get("B2_APP_URL") and os.environ.get("B2_AUTOSTART") != "1":
                # fixed address: nothing runs there – do not start elsewhere (development instance: B2_AUTOSTART=1 + B2_PORT)
                raise AppError("Astor is not running at %s." % os.environ["B2_APP_URL"])
            if not self.autostart:
                raise AppError("Astor is not running. Please open Astor.")
            self.url = start()
            self.started = True
        return self.url

    def _call(self, method: str, path: str, body: dict | None = None, timeout: float = 60.0):
        url = self.base() + path.lstrip("/")
        data = json.dumps(body or {}).encode("utf-8") if method == "POST" else None
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"X-Astrostack": "1", "Content-Type": "application/json",
                                              "X-B2-Client": self.who})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                msg = json.loads(raw or b"{}").get("error") or "HTTP %d" % e.code
            except ValueError:
                msg = "HTTP %d" % e.code
            raise AppError(msg, e.code) from None
        except urllib.error.URLError as e:
            raise AppError("No connection to Astor (%s)" % e.reason) from None
        return json.loads(raw or b"null")

    def get(self, path: str, **query):
        q = {k: v for k, v in query.items() if v is not None}
        return self._call("GET", path + ("?" + urllib.parse.urlencode(q) if q else ""))

    def post(self, path: str, body: dict | None = None, timeout: float = 120.0):
        return self._call("POST", path, body, timeout)
