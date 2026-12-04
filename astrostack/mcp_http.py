"""MCP over HTTP ("Streamable HTTP") directly in the running app – for OpenCode, Claude Code and other agents.

- Address: ``http://127.0.0.1:<port>/mcp`` (this computer only).
- Every call needs ``Authorization: Bearer <key>``; the key is shown in the settings
  (AI control) and can be regenerated there. Without the key no web page and no foreign
  program can control b2stacker; requests with a foreign ``Origin`` are rejected as well.
- Responses are plain JSON (no server-sent events needed): one JSON-RPC message or a
  list of them in, the response(s) back. Notifications → 202 without content.
- The same tools and rules as the stdio server (``mcp.Tools``); jobs are marked "· via Claude".

The stdio server that the Claude desktop app starts forwards to this endpoint: the tool list and
behaviour therefore always come from the running app, even if the registered exe is older.
"""
from __future__ import annotations

import hmac
import json
import secrets
from .i18n import tr

PATH = "/mcp"


def ensure_token(settings) -> str:
    """Key from the settings; created and saved the first time."""
    tok = getattr(settings, "mcp_token", "") or ""
    if len(tok) < 24:
        tok = secrets.token_urlsafe(32)
        settings.mcp_token = tok
        settings.save()
    return tok


def new_token(settings) -> str:
    settings.mcp_token = secrets.token_urlsafe(32)
    settings.save()
    return settings.mcp_token


def authorized(headers, token: str) -> bool:
    auth = headers.get("Authorization") or ""
    if not auth.lower().startswith("bearer ") or not token:
        return False
    return hmac.compare_digest(auth[7:].strip().encode(), token.encode())


def origin_ok(headers) -> bool:
    """Protection against DNS rebinding: browsers send Origin – only local pages (or none) are allowed."""
    o = (headers.get("Origin") or "").lower()
    if not o:
        return True
    host = o.split("://", 1)[-1].split("/", 1)[0].rsplit(":", 1)[0]
    return host in ("127.0.0.1", "localhost", "[::1]")


def info(base_url: str, token: str) -> dict:
    """Everything the settings show: URL, key and ready-made config snippets."""
    url = base_url.rstrip("/") + PATH
    header = {"Authorization": "Bearer " + token}
    return dict(
        url=url, token=token,
        opencode=json.dumps({"mcp": {"b2stacker": {"type": "remote", "url": url, "enabled": True,
                                                   "headers": header}}}, indent=2),
        claude_code="claude mcp add --transport http b2stacker %s --header \"Authorization: Bearer %s\"" % (url, token),
        generic=json.dumps({"mcpServers": {"b2stacker": {"type": "http", "url": url, "headers": header}}}, indent=2),
        note=tr("Only reachable on this computer. Treat the key like a password."))


class Handler:
    """Processes an HTTP body with JSON-RPC – synchronously, without its own thread pool."""

    def __init__(self, server):
        self.server = server                      # mcp.Server (liefert handle/call_tool)

    def handle_body(self, raw: bytes) -> tuple[int, object | None]:
        try:
            msg = json.loads(raw.decode("utf-8", errors="replace") or "null")
        except ValueError:
            return 400, self.server._err(None, -32700, "Invalid JSON")
        batch = isinstance(msg, list)
        out = []
        for m in (msg if batch else [msg]):
            if not isinstance(m, dict):
                out.append(self.server._err(None, -32600, "Invalid request"))
                continue
            r = self.one(m)
            if r is not None:
                out.append(r)
        if not out:
            return 202, None
        return 200, (out if batch else out[0])

    def one(self, m: dict):
        if m.get("method") == "tools/call" and m.get("id") is not None:
            p = m.get("params") or {}
            name, args = p.get("name"), p.get("arguments") or {}
            if name not in self.server.known:
                return self.server._err(m["id"], -32602, "Unknown tool: %s" % name)
            if not isinstance(args, dict):
                return self.server._err(m["id"], -32602, "arguments must be an object")
            return self.server._ok(m["id"], self.server.call_tool(name, args))
        try:
            return self.server.handle(m)
        except Exception as e:  # noqa: BLE001
            return self.server._err(m.get("id"), -32603, str(e))
