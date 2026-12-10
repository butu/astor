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
import subprocess
import sys
import threading
import time

from .. import __version__, logbook
from .. import db as dbm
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


REDIRECTED = "B2_TOO_NEW_REDIRECTED"


def _message_box(text: str, title: str, yes_no: bool = False) -> bool:
    """Native Windows message box (there is no program window yet). → True for “Yes” (or OK)."""
    if sys.platform != "win32":
        print(title + ": " + text, file=sys.stderr)
        return False
    import ctypes
    flags = (0x04 if yes_no else 0x00) | (0x30 if yes_no else 0x10) | 0x00010000   # Yes/No|OK, warning|error, foreground
    return ctypes.windll.user32.MessageBoxW(None, text, title, flags) in (1, 6)        # IDOK, IDYES


def _start_detached(exe: str) -> None:
    from ..appclient import independent_env
    env = dict(independent_env(), **{REDIRECTED: "1"})
    subprocess.Popen([exe], close_fds=True, env=env, cwd=os.path.dirname(exe),
                     creationflags=0x00000008 | 0x00000200 if sys.platform == "win32" else 0)


def database_too_new(err: Exception, ask=_message_box, start=_start_detached, updater=None, install=None,
                     wait_s: float = 600) -> str:
    """This Astor is older than the database in the working directory (another, newer Astor already updated it).

    Never touches the database. Instead of a crash with a traceback:
      1. Started from a copy outside the installation place (e.g. an old download) while the installed Astor.exe
         exists → start that one instead (it is the one the updater keeps current).
      2. Otherwise offer the update right here, without opening the database; or quit with a clear message.
    → what happened: "redirected", "update", "update_failed", "declined" (for tests and the log)."""
    from .. import install as _install, updater as _updater
    install = install or _install
    updater = updater or _updater
    title = "Astor " + __version__
    logbook.error("Database too new: %s" % err)
    try:
        exe, target = install.current_exe(), install.install_exe()
        if (exe and not install.is_installed(exe) and os.path.exists(target) and not os.environ.get(REDIRECTED)):
            logbook.event("too_new_redirect", exe=exe, target=target)
            start(target)
            return "redirected"
    except Exception:  # noqa: BLE001 – then offer the update
        pass
    workdir = ""
    try:
        workdir = Settings.load().workdir
    except Exception:  # noqa: BLE001
        pass
    text = tr("Your Astor data (%s) was already opened by a newer Astor version. This version (%s) cannot read it "
              "and leaves it untouched.\n\n%s") % (workdir or "?", __version__, err)
    if not updater.frozen():
        ask(text + "\n\n" + tr("Started from source code – please update with “git pull”."), title)
        return "declined"
    if not ask(text + "\n\n" + tr("Download and install the newest Astor now?"), title, True):
        return "declined"
    done = threading.Event()
    try:
        updater.check(force=True)
        updater.start_install(done.set)
        while not done.wait(0.5):
            dl = updater.status().get("download") or {}
            if dl.get("state") == "error":
                raise RuntimeError(dl.get("error") or "?")
            wait_s -= 0.5
            if wait_s <= 0:
                raise RuntimeError(tr("The download takes too long."))
        return "update"
    except Exception as e:  # noqa: BLE001
        logbook.error("Update after a too new database failed: %s" % e)
        ask(tr("The update failed: %s\n\nPlease download the newest Astor.exe from %s.")
            % (e, "https://github.com/%s/releases/latest" % updater.REPO), title)
        return "update_failed"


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
        try:
            srv = _start(port)
        except dbm.DatabaseTooNew as e:
            database_too_new(e)
            return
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
            tr("Quit Astor?"),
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
