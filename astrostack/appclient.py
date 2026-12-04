"""Verbindung zur laufenden b2stacker-App (lokaler HTTP-Server auf 127.0.0.1).

KI-Werkzeuge (MCP-Server) und Kommandozeile reihen Aufträge über die App ein, statt selbst zu rechnen:
eine Warteschlange, nie zwei PixInsight-Instanzen, und im Programmfenster sieht man live, was passiert.
Läuft die App nicht, kann sie gestartet werden (Programmfenster bzw. ohne Fenster, wenn keins möglich ist).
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

PORTS = range(8765, 8785)            # dieselben Ports, die der Server beim Start durchprobiert
START_TIMEOUT = 45.0


class AppError(Exception):
    """Fehler der App in Klartext (z. B. „Projekt nicht gefunden“)."""

    def __init__(self, msg: str, status: int | None = None):
        super().__init__(msg)
        self.status = status


def _alive(url: str, timeout: float = 1.5) -> bool:
    """Is b2stacker answering there (``/api/ping``)?"""
    try:
        with urllib.request.urlopen(url + "api/ping", timeout=timeout) as r:
            return (json.loads(r.read() or b"{}") or {}).get("app") == "b2stacker"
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
    """Umgebung für einen eigenständigen Neustart der exe. Ohne PYINSTALLER_RESET_ENVIRONMENT hält sich eine
    Einzeldatei-exe für einen Unterprozess ihres Starters: sie teilt dessen entpackten Temp-Ordner, der Starter kann
    beim Beenden nicht aufräumen (hängt), und das neue Programm verliert seine Dateien, wenn der Starter endet."""
    env = dict(os.environ)
    if getattr(sys, "frozen", False):
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def start_cwd() -> str:
    """Arbeitsordner für den Start der App: Ordner der exe bzw. des Quellcodes – nie der des Starters. Die
    MCP-Brücke läuft unter der Claude-Desktop-App in ``C:\Windows\System32``; das erbten sonst App und PixInsight."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def start(window: bool | None = None, timeout: float = START_TIMEOUT) -> str:
    """App im Hintergrund starten (losgelöst: läuft weiter, wenn der Aufrufer endet) und auf sie warten."""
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
    raise AppError("b2stacker ließ sich nicht starten (nach %d s keine Antwort). Bitte b2stacker von Hand öffnen."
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
                # feste Adresse: dort läuft nichts – nicht woanders starten (Dev-Instanz: B2_AUTOSTART=1 + B2_PORT)
                raise AppError("b2stacker läuft nicht unter %s." % os.environ["B2_APP_URL"])
            if not self.autostart:
                raise AppError("b2stacker läuft nicht. Bitte b2stacker öffnen.")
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
            raise AppError("Keine Verbindung zu b2stacker (%s)" % e.reason) from None
        return json.loads(raw or b"null")

    def get(self, path: str, **query):
        q = {k: v for k, v in query.items() if v is not None}
        return self._call("GET", path + ("?" + urllib.parse.urlencode(q) if q else ""))

    def post(self, path: str, body: dict | None = None, timeout: float = 120.0):
        return self._call("POST", path, body, timeout)
