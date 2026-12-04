"""Dev instance next to the release (dev/start-dev.ps1, .mcp.json "b2stacker-dev") and robust start.

- B2_PORT: own port of the user interface (outside 8765–8785, which the release and its MCP bridge search)
- B2_APP_URL + B2_AUTOSTART=1: the MCP server starts the app itself at a fixed address
- B2_APP_URL detects the app (/api/ping) – before, only the old one (/api/sys)
- the app is never started in the launcher's working folder (Claude app: System32)
- settings with a UTF-8 BOM (PowerShell 5.1, editor) do not count as broken

"""
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from astrostack import appclient
from astrostack.settings import Settings


@pytest.fixture
def ping_server():
    """Small server that, like the app, only knows /api/ping (old route /api/sys: 404)."""
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/api/ping":
                body = json.dumps({"app": "b2stacker", "ui": "neu", "version": "test"}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_error(404)

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/" % srv.server_address[1]
    srv.shutdown()


def test_fixed_url_finds_new_app(ping_server, monkeypatch):
    monkeypatch.setenv("B2_APP_URL", ping_server)
    assert appclient._alive(ping_server)
    assert appclient.find() == ping_server
    c = appclient.Client()
    assert c.base() == ping_server and c.base() == ping_server     # second call: the remembered address is alive


def test_fixed_url_autostart_only_when_asked(monkeypatch):
    monkeypatch.setenv("B2_APP_URL", "http://127.0.0.1:9/")
    started = []
    monkeypatch.setattr(appclient, "start", lambda *a, **k: started.append(1) or "http://127.0.0.1:9/")
    monkeypatch.delenv("B2_AUTOSTART", raising=False)
    with pytest.raises(appclient.AppError, match="not running at"):
        appclient.Client().base()
    assert not started
    monkeypatch.setenv("B2_AUTOSTART", "1")
    c = appclient.Client()
    assert c.base() == "http://127.0.0.1:9/" and started and c.started


def test_app_start_uses_own_folder(monkeypatch, tmp_path):
    cwd = appclient.start_cwd()
    assert os.path.isfile(os.path.join(cwd, "astrostack", "__init__.py"))   # source: repo folder
    seen = {}
    monkeypatch.setattr(appclient.subprocess, "Popen", lambda cmd, **kw: seen.update(kw))
    monkeypatch.setattr(appclient, "find", lambda: "http://127.0.0.1:9/")
    monkeypatch.chdir(tmp_path)
    appclient.start(window=False, timeout=1)
    assert seen["cwd"] == cwd and seen["cwd"] != str(tmp_path)


def test_port_from_environment():
    code = "from astrostack.web import server; print(server.PORT)"
    env = dict(os.environ, B2_PORT="18999")
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120)
    assert out.stdout.strip() == "18999", out.stderr
    env.pop("B2_PORT")
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120)
    assert out.stdout.strip() == "8775", out.stderr


def test_settings_with_bom(tmp_path, monkeypatch):
    p = tmp_path / "settings.json"
    p.write_bytes(b"\xef\xbb\xbf" + json.dumps({"workdir": str(tmp_path / "w"), "analysis_workers": 3}).encode())
    monkeypatch.setenv("ASTROSTACK_SETTINGS", str(p))
    s = Settings.load()
    assert s.workdir == str(tmp_path / "w") and s.analysis_workers == 3
    assert not list(tmp_path.glob("settings.json.kaputt-*"))


def test_mcp_config_for_dev_instance():
    """.mcp.json in the repo: b2stacker-dev only talks to the dev instance, never to the release."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg = json.load(open(os.path.join(root, ".mcp.json"), encoding="utf-8"))["mcpServers"]["b2stacker-dev"]
    env = cfg["env"]
    port = int(env["B2_PORT"])
    assert port not in appclient.PORTS and env["B2_APP_URL"] == "http://127.0.0.1:%d/" % port
    assert env["B2_AUTOSTART"] == "1" and env["B2_NO_UPDATE_CHECK"] == "1"
    assert cfg["args"] == ["-m", "astrostack", "mcp"]
