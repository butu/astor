"""MCP protocol core and the stdio bridge for AI assistants (e.g. Claude).

Start: ``b2stacker.exe mcp`` or ``python -m astrostack mcp`` – speaks MCP (JSON-RPC 2.0) over stdin/stdout.
The bridge forwards tool lists and tool calls to ``/mcp`` of the running b2stacker app (``mcp_http`` +
``web/mcp_tools``): one queue, one PixInsight instance, and the program window shows live what the AI started.
If the app is not running it is started. Tool list and behaviour therefore always come from the running app,
even if the registered exe is older.

No extra packages: the protocol is small enough, and the exe stays small.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from . import __version__
from .appclient import AppError, Client

PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
MAX_WAIT = 120                       # longest wait inside one tool call (s)

RO = {"readOnlyHint": True, "openWorldHint": False}
RW = {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}

INSTRUCTIONS = """b2stacker reviews astro raw data (FITS/XISF), rates every frame and stacks with PixInsight (WBPP).
The tools come from the running b2stacker app; call status first."""


class ToolError(Exception):
    pass


def _trim(x, depth=0, max_list=40, max_str=1500):
    """Shorten large answers so the AI stays fast (long lists, logs, base64)."""
    if depth > 6:
        return "…"
    if isinstance(x, dict):
        return {k: _trim(v, depth + 1, max_list, max_str) for k, v in x.items()
                if not (isinstance(v, str) and v.startswith("data:image"))}
    if isinstance(x, list):
        out = [_trim(v, depth + 1, max_list, max_str) for v in x[:max_list]]
        if len(x) > max_list:
            out.append("… %d more" % (len(x) - max_list))
        return out
    if isinstance(x, str) and len(x) > max_str:
        return x[:max_str] + "…"
    return x


# ------------------------------------------------------------------ protocol

class Server:
    """JSON-RPC handling. ``tools`` answers ``tools/call`` locally (the app's ``/mcp``); with ``forward`` every
    tool list and tool call goes to the running app instead (stdio bridge)."""

    def __init__(self, tools=None, out=None, forward=None, known: set | None = None):
        self.tools = tools
        self.forward = forward
        self.out = out
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="mcp")
        self.known = set(known or ())

    def send(self, msg: dict) -> None:
        data = (json.dumps(msg, ensure_ascii=False, default=str) + "\n").encode("utf-8")
        with self.lock:
            self.out.write(data)
            self.out.flush()

    def call_tool(self, name: str, args: dict) -> dict:
        from . import logbook
        t0 = time.time()
        try:
            res = getattr(self.tools, name)(args or {})
            text = json.dumps(res, ensure_ascii=False, default=str, separators=(",", ":"))
            ok, err = True, None
            result = {"content": [{"type": "text", "text": text}], "isError": False}
        except (ToolError, AppError, ValueError) as e:
            ok, err = False, str(e)
            result = {"content": [{"type": "text", "text": "Error: %s" % e}], "isError": True}
        except Exception as e:  # noqa: BLE001 – never let the server die
            ok, err = False, "%s: %s" % (type(e).__name__, e)
            try:
                logbook.error("MCP tool %s" % name)
            except Exception:  # noqa: BLE001
                traceback.print_exc(file=sys.stderr)
            result = {"content": [{"type": "text", "text": "Internal error: %s (details: logs kind=error)" % err}],
                      "isError": True}
        try:
            logbook.event("mcp_call", tool=name, ok=ok, ms=int((time.time() - t0) * 1000), error=err,
                          project=(args or {}).get("project") or (args or {}).get("name"))
        except Exception:  # noqa: BLE001
            pass
        return result

    def handle(self, msg: dict) -> dict | None:
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if self.forward is not None and method in ("tools/list", "tools/call") and mid is not None:
            self.pool.submit(self._answer_forwarded, msg)
            return None
        if method is None:                    # a client's answer – we never send requests
            return None
        if method == "initialize":
            want = params.get("protocolVersion")
            return self._ok(mid, {"protocolVersion": want if want in PROTOCOLS else PROTOCOLS[0],
                                  "capabilities": {"tools": {"listChanged": False}},
                                  "serverInfo": {"name": "b2stacker", "title": "b2stacker", "version": __version__},
                                  "instructions": INSTRUCTIONS})
        if method.startswith("notifications/"):
            return None
        if method == "ping":
            return self._ok(mid, {})
        if method == "tools/list":
            return self._ok(mid, {"tools": []})
        if method == "resources/list":
            return self._ok(mid, {"resources": []})
        if method == "prompts/list":
            return self._ok(mid, {"prompts": []})
        if method == "tools/call":
            name = params.get("name")
            if name not in self.known:
                return self._err(mid, -32602, "Unknown tool: %s" % name)
            args = params.get("arguments") or {}
            if not isinstance(args, dict):
                return self._err(mid, -32602, "arguments must be an object")
            self.pool.submit(self._answer, mid, name, args)
            return None
        return self._err(mid, -32601, "Method not supported: %s" % method) if mid is not None else None

    def _answer(self, mid, name, args) -> None:
        """Every request is guaranteed an answer – otherwise the client waits forever."""
        try:
            res = self.call_tool(name, args)
        except BaseException as e:  # noqa: BLE001
            res = {"content": [{"type": "text", "text": "Internal error: %s: %s" % (type(e).__name__, e)}],
                   "isError": True}
        try:
            self.send(self._ok(mid, res))
        except Exception:  # noqa: BLE001 – stdout closed: the client is gone
            traceback.print_exc(file=sys.stderr)

    def _answer_forwarded(self, msg: dict) -> None:
        try:
            r = self.forward(msg)
            if r is None:
                r = self._err(msg["id"], -32603, "b2stacker does not answer on /mcp (update b2stacker).")
        except Exception as e:  # noqa: BLE001
            r = self._err(msg["id"], -32603, "b2stacker not reachable: %s" % e)
        try:
            self.send(r)
        except Exception:  # noqa: BLE001
            traceback.print_exc(file=sys.stderr)

    @staticmethod
    def _ok(mid, result):
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    @staticmethod
    def _err(mid, code, message):
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}

    def serve(self, inp) -> None:
        for raw in iter(inp.readline, b""):
            line = raw.strip()
            if not line:
                continue
            try:
                msg = json.loads(line.decode("utf-8", errors="replace"))
            except ValueError:
                self.send(self._err(None, -32700, "Invalid JSON"))
                continue
            for m in (msg if isinstance(msg, list) else [msg]):
                if not isinstance(m, dict):
                    self.send(self._err(None, -32600, "Invalid request"))
                    continue
                try:
                    r = self.handle(m)
                except Exception as e:  # noqa: BLE001
                    traceback.print_exc(file=sys.stderr)
                    r = self._err(m.get("id"), -32603, str(e))
                if r is not None:
                    self.send(r)
        self.pool.shutdown(wait=True)        # stdin closed: send pending answers, then end


# ------------------------------------------------------------------ stdio bridge

def app_forwarder(client: Client, timeout: float = MAX_WAIT + 30):
    """Forward a JSON-RPC message to ``/mcp`` of the running app (same key from the settings; the app is started
    if needed). → answer, or None when the app does not know the endpoint or the key does not match."""
    import urllib.error
    import urllib.request
    lock = threading.Lock()                   # calls arrive in parallel; start the app and create the key once

    def forward(msg: dict):
        from .mcp_http import ensure_token
        from .settings import Settings
        with lock:
            base = client.base()
            tok = ensure_token(Settings.load())
        req = urllib.request.Request(base.rstrip("/") + "/mcp", data=json.dumps(msg).encode("utf-8"),
                                     method="POST", headers={"Content-Type": "application/json",
                                                             "Authorization": "Bearer " + tok})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404, 405):
                return None
            raise
        return json.loads(raw) if raw else None
    return forward


def main() -> None:
    """stdin/stdout belong to the protocol; everything else goes to stderr or the log."""
    from . import logbook
    from .settings import Settings
    out = sys.stdout.buffer
    inp = sys.stdin.buffer
    sys.stdout = sys.stderr                   # stray print() output must not disturb the protocol
    try:
        logbook.setup(Settings.load().workdir)
        logbook.event("mcp_start", version=__version__, pid=os.getpid())
    except Exception:  # noqa: BLE001
        pass
    Server(out=out, forward=app_forwarder(Client())).serve(inp)
