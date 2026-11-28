"""Selbsttest mit echtem PixInsight über den ganzen Weg, den Claude nimmt: MCP-Server → App → PixInsight/WBPP.

Startet den MCP-Server (Quellcode oder fertige exe) mit eigenem Port, eigenen Einstellungen und eigenem
Arbeitsverzeichnis – absichtlich aus ``C:\\Windows\\System32`` wie unter der Claude-Desktop-App. Der MCP-Server
startet die App selbst (B2_AUTOSTART), der Selbsttest läuft, danach wird die App wieder beendet (wenn dieses Skript
sie gestartet hat). Das installierte Release und seine Daten bleiben unberührt.

    .venv\\Scripts\\python dev\\mcp_selftest.py                                   # Quellcode, Port 18777
    .venv\\Scripts\\python dev\\mcp_selftest.py --exe dist\\b2stacker.exe --port 18776

Exit-Code 0 = alles grün.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ping(url: str) -> bool:
    try:
        with urllib.request.urlopen(url + "api/ping", timeout=1.5) as r:
            return (json.loads(r.read() or b"{}") or {}).get("app") == "b2stacker"
    except Exception:  # noqa: BLE001
        return False


def _quit(url: str) -> None:
    req = urllib.request.Request(url + "api/quit", data=b"{}", method="POST",
                                 headers={"X-Astrostack": "1", "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=10).read()
    except Exception:  # noqa: BLE001 – Server beendet sich evtl. vor der Antwort
        pass
    for _ in range(40):
        if not _ping(url):
            return
        time.sleep(0.25)


class Mcp:
    def __init__(self, cmd: list[str], env: dict, cwd: str):
        self.p = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, encoding="utf-8")
        self.n = 0

    def _send(self, msg: dict) -> None:
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()

    def call(self, method: str, params: dict | None = None) -> dict:
        self.n += 1
        self._send({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}})
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("MCP-Server beendet (Exit-Code %s)" % self.p.poll())
            r = json.loads(line)
            if r.get("id") == self.n:
                return r

    def tool(self, name: str, **args) -> dict:
        r = self.call("tools/call", {"name": name, "arguments": args})
        if "error" in r:
            raise RuntimeError("%s: %s" % (name, r["error"]))
        text = r["result"]["content"][0]["text"]
        try:
            return json.loads(text)
        except ValueError:
            raise RuntimeError("%s: %s" % (name, text)) from None

    def close(self) -> None:
        try:
            self.p.stdin.close()
            self.p.wait(10)
        except Exception:  # noqa: BLE001
            self.p.kill()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--exe", help="fertige b2stacker.exe (sonst Quellcode mit diesem Python)")
    ap.add_argument("--port", type=int, default=18777)
    ap.add_argument("--workdir", help="Arbeitsverzeichnis (Standard G:\\b2stackerdev-test-<port>)")
    ap.add_argument("--cwd", default=os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32"),
                    help="Arbeitsordner, aus dem der MCP-Server startet (Standard System32 wie in der Claude-App)")
    ap.add_argument("--window", action="store_true", help="App mit Fenster statt ohne")
    a = ap.parse_args()

    url = "http://127.0.0.1:%d/" % a.port
    if _ping(url):
        print("Auf Port %d läuft schon eine b2stacker-Instanz – anderen --port wählen oder sie beenden." % a.port)
        return 2
    workdir = a.workdir or r"G:\b2stackerdev-test-%d" % a.port
    sdir = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "b2stacker-dev")
    settings = os.path.join(sdir, "settings-test-%d.json" % a.port)
    os.makedirs(sdir, exist_ok=True)
    os.makedirs(workdir, exist_ok=True)
    with open(settings, "w", encoding="utf-8") as fh:            # jedes Mal frisch: nur Arbeitsverzeichnis gesetzt
        json.dump({"workdir": workdir, "open_results": False}, fh)

    env = {k: v for k, v in os.environ.items() if not k.startswith("B2_") and k != "ASTROSTACK_SETTINGS"}
    env.update(B2_APP_URL=url, B2_PORT=str(a.port), B2_AUTOSTART="1", B2_NO_UPDATE_CHECK="1",
               ASTROSTACK_SETTINGS=settings)
    if not a.window:
        env["B2_MCP_HEADLESS"] = "1"
    cmd = [os.path.abspath(a.exe), "mcp"] if a.exe else [sys.executable, "-m", "astrostack", "mcp"]
    if not a.exe:
        env["PYTHONPATH"] = REPO + os.pathsep + env.get("PYTHONPATH", "")
    print("MCP-Server: %s  (Arbeitsordner %s)" % (" ".join(cmd), a.cwd))
    print("App: %s  Arbeitsverzeichnis %s" % (url, workdir), flush=True)

    m = Mcp(cmd, env, a.cwd)
    ok = False
    t0 = time.time()
    try:
        m.call("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                              "clientInfo": {"name": "mcp_selftest", "version": "1"}})
        m._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        st = m.tool("status")
        print("Version %s · PixInsight %s · %s" % (st["version"], "gefunden" if st["pixinsight_ok"] else "FEHLT",
                                                  st["pixinsight"]), flush=True)
        job = m.tool("selftest")["job"]["id"]
        while True:
            j = m.tool("job", id=job, wait_s=120)
            if j.get("state") in ("done", "failed", "cancelled"):
                break
            print("  … %s" % (j.get("step") or j.get("state")), flush=True)
        res = j.get("result") or {}
        for s in res.get("steps", []):
            print("  %s %s – %s" % ("ok" if s["ok"] else ("--" if s.get("optional") else "XX"), s["name"], s["detail"]))
        if j.get("error"):
            print("Fehler: %s" % j["error"])
        ok = bool(res.get("ok"))
        print("%s nach %.0f s (Bericht: %s)" % ("SELBSTTEST OK" if ok else "SELBSTTEST FEHLGESCHLAGEN",
                                                time.time() - t0, res.get("report")))
    except Exception as e:  # noqa: BLE001
        print("FEHLER: %s" % e)
    finally:
        m.close()
        _quit(url)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
