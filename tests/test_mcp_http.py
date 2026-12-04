"""MCP over HTTP: key, origin, JSON-RPC, and the stdio bridge forwarding to the running app."""
import io
import json
import urllib.error
import urllib.request

import pytest

from astrostack import appclient, mcp, mcp_http

from .test_web import TOKEN, bare  # noqa: F401


def _post(url, body, token=None, origin=None):
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
    if origin:
        h["Origin"] = origin
    req = urllib.request.Request(url + "mcp", data=json.dumps(body).encode(), method="POST", headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return r.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        raw = e.read()
        return e.code, json.loads(raw) if raw else None


def test_auth_and_origin(bare):  # noqa: F811
    url = bare.url
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}
    assert _post(url, init)[0] == 401
    assert _post(url, init, token="wrong")[0] == 401
    assert _post(url, init, token=TOKEN, origin="https://evil.example")[0] == 403
    code, r = _post(url, init, token=TOKEN, origin="http://localhost:3000")
    assert code == 200 and r["result"]["serverInfo"]["name"] == "b2stacker"


def test_tools_list_call_batch_and_notifications(bare):  # noqa: F811
    url = bare.url
    code, r = _post(url, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, token=TOKEN)
    names = {t["name"] for t in r["result"]["tools"]}
    assert code == 200 and {"status", "run_pixinsight_script"} <= names
    code, r = _post(url, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                          "params": {"name": "status", "arguments": {}}}, token=TOKEN)
    assert code == 200 and r["result"]["isError"] is False
    assert json.loads(r["result"]["content"][0]["text"])["version"]
    code, r = _post(url, {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                          "params": {"name": "does_not_exist", "arguments": {}}}, token=TOKEN)
    assert r["error"]["code"] == -32602
    code, r = _post(url, [{"jsonrpc": "2.0", "id": 5, "method": "ping"},
                          {"jsonrpc": "2.0", "method": "notifications/initialized"}], token=TOKEN)
    assert code == 200 and isinstance(r, list) and len(r) == 1 and r[0]["id"] == 5
    assert _post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, token=TOKEN)[0] == 202


def test_stdio_bridge_forwards_to_app(bare, monkeypatch):  # noqa: F811
    monkeypatch.setenv("B2_APP_URL", bare.url)
    out = io.BytesIO()
    client = appclient.Client(autostart=False)
    s = mcp.Server(out=out, forward=mcp.app_forwarder(client))
    msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "status", "arguments": {}}}]
    s.serve(io.BytesIO(b"".join(json.dumps(m).encode() + b"\n" for m in msgs)))
    res = {r["id"]: r for r in (json.loads(x) for x in out.getvalue().splitlines())}
    assert res[0]["result"]["serverInfo"]["name"] == "b2stacker"
    assert any(t["name"] == "run_pixinsight_script" for t in res[1]["result"]["tools"])
    assert res[2]["result"]["isError"] is False


def test_stdio_bridge_reports_unreachable_app():
    out = io.BytesIO()

    def broken(msg):
        raise appclient.AppError("b2stacker is not running.")
    s = mcp.Server(out=out, forward=broken)
    s.serve(io.BytesIO(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode() + b"\n"))
    r = json.loads(out.getvalue())
    assert r["id"] == 1 and "not running" in r["error"]["message"]


def test_stdio_bridge_without_endpoint():
    out = io.BytesIO()
    s = mcp.Server(out=out, forward=lambda m: None)
    s.serve(io.BytesIO(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                   "params": {"name": "status"}}).encode() + b"\n"))
    r = json.loads(out.getvalue())
    assert r["error"]["code"] == -32603


@pytest.mark.parametrize("origin,ok", [(None, True), ("http://127.0.0.1:8775", True), ("http://localhost", True),
                                       ("http://127.0.0.1.evil.com", False), ("https://evil.example", False)])
def test_origin_rules(origin, ok):
    assert mcp_http.origin_ok({"Origin": origin} if origin else {}) is ok


def test_authorized_needs_a_token():
    assert not mcp_http.authorized({"Authorization": "Bearer x"}, "")
    assert mcp_http.authorized({"Authorization": "Bearer abc"}, "abc")
