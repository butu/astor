"""Program window (pywebview).

Used on double-click. Flow:
  1. Is the server already running? → bring its window to the front, done.
  2. Start the server in the background (127.0.0.1), check all projects in the background.
  3. Open the window. Closing quits the program – with a question if a task is running.

Folder/file dialogs go through ``desktop.STATE["window"]``.
"""
from __future__ import annotations

import json
import os
import threading
import time

from .. import __version__, logbook
from . import desktop as oldwin
from ..settings import Settings
from . import server
from ..i18n import tr


def _start(port: int) -> server.WebServer:
    s = Settings.load()
    logbook.setup(s.workdir)
    logbook.event("app_start", ui="web-window", workdir=s.workdir, pixinsight=s.pixinsight)
    srv = server.create(port, s)
    threading.Thread(target=srv.serve_forever, daemon=True, name="http").start()
    return srv


def run(port: int = server.PORT) -> None:
    url = server.already_running(port)
    srv = None
    if url:                                    # already running: bring the existing window to the front …
        try:
            if oldwin._post(url, "api/focus").get("ok"):
                return
        except Exception:  # noqa: BLE001
            pass
    else:
        srv = _start(port)
        url = srv.url
    logbook.event("window_start", url=url, ui="web", attach=srv is None)
    try:
        import webview
    except Exception as e:  # noqa: BLE001
        logbook.error("Program window not available (pywebview): %s" % e)
        oldwin._fallback(url)
        return

    w = webview.create_window(oldwin.TITLE + " " + __version__ + (" DEV" if os.environ.get("B2_PORT") else ""), url, width=1440, height=920, min_size=(900, 600),
                              background_color="#0b0b0c", text_select=True)
    oldwin.STATE["window"] = w

    def on_closing():
        active = [t for t in srv.core.tasks.active() if t.state == "running"] if srv else []
        if not active:
            return True
        ok = w.create_confirmation_dialog(
            tr("Quit b2stacker?"),
            tr("Currently running: %s.\n\nClosing cancels the task. Close anyway?") % active[0].title)
        if not ok:
            return False
        for t in srv.core.tasks.active():
            srv.core.tasks.cancel(t.id)
        for _ in range(40):                    # let PixInsight close cleanly (max. ~10 s)
            if not [t for t in srv.core.tasks.active() if t.state == "running"]:
                break
            time.sleep(0.25)
        return True

    def on_drop(e):
        """Folders dragged from Explorer into the window: pywebview provides the full path (``pywebviewFullPath``),
        which the browser itself never reveals. The page decides where it goes (project or “New project”)."""
        try:
            files = ((e or {}).get("dataTransfer") or {}).get("files") or []
            paths = [f.get("pywebviewFullPath") for f in files if isinstance(f, dict) and f.get("pywebviewFullPath")]
            logbook.event("window_drop", n=len(files), paths=len(paths))
            w.evaluate_js("window.b2Drop && window.b2Drop(%s)" % json.dumps(paths))
        except Exception as ex:  # noqa: BLE001
            logbook.error("Drag & Drop: %s" % ex)

    def on_loaded():
        logbook.event("window_loaded", url=url, ui="web")
        try:                                   # drag & drop with the full path (pywebview ≥ 5)
            from webview.dom import DOMEventHandler
            w.dom.document.events.dragover += DOMEventHandler(lambda e: None, True, True)
            w.dom.document.events.drop += DOMEventHandler(on_drop, True, True)
        except Exception as ex:  # noqa: BLE001 – without it: folders as usual via “Browse”
            logbook.event("window_drop_unavailable", error=str(ex))
        auto = os.environ.get("B2_AUTOCLOSE")
        if auto:                               # for the automatic test on GitHub
            threading.Timer(float(auto), w.destroy).start()

    w.events.closing += on_closing
    w.events.loaded += on_loaded
    try:
        webview.start(private_mode=False, storage_path=oldwin._storage_dir(), debug=bool(os.environ.get("B2_DEBUG")))
    except Exception as e:  # noqa: BLE001
        logbook.error("Program window could not start: %s" % e)
        oldwin.STATE["window"] = None
        oldwin._fallback(url)
        return
    finally:
        oldwin.STATE["window"] = None
    if srv is not None:
        srv.stopping.set()
        if srv.watcher is not None:
            srv.watcher.stop()
        srv.server_close()
        srv.wait_idle(5)                       # let running requests finish before the database closes
        srv.core.close()
    logbook.event("app_exit", ui="web")
