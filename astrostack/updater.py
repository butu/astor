"""Self-update of the exe via GitHub releases.

Flow: "Update x.y.z" appears in the top right as soon as a newer version is on GitHub (checked at startup and
every 6 h). Click → the new exe is downloaded next to the running one and verified → a small helper script waits
until Astor has exited, swaps the file and starts the new version. The old one stays as
Astor.old.exe until the new one runs successfully (fallback on errors).
Does not run during stacking or from source (there: git pull).
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

from . import __version__, logbook
from .i18n import tr

REPO = "butu/astor"                     # renamed from butu/b2stacker; GitHub redirects the old name
API = "https://api.github.com/repos/%s/releases/latest" % REPO
ASSET = "Astor.exe"
CHECK_EVERY_S = 6 * 3600

_STATE = {"checked": 0.0, "info": None, "dl": None}
_LOCK = threading.Lock()


def _ver(v: str) -> tuple:
    v = (v or "").strip().lstrip("vV")
    out = []
    for p in v.split("."):
        num = "".join(c for c in p if c.isdigit())
        out.append(int(num) if num else 0)
    return tuple(out + [0] * (3 - len(out)))


def is_newer(latest: str, current: str = __version__) -> bool:
    return _ver(latest) > _ver(current)


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def exe_path() -> str | None:
    return os.path.abspath(sys.executable) if frozen() else None


def _get_json(url: str, timeout=10) -> dict:
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "astor/" + __version__})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def check(force: bool = False, fetch=_get_json) -> dict:
    """Newest version on GitHub (cached). Error → newer=False with error."""
    with _LOCK:
        if not force and _STATE["info"] and time.time() - _STATE["checked"] < CHECK_EVERY_S:
            return dict(_STATE["info"], download=_STATE["dl"])
    info = {"current": __version__, "latest": None, "newer": False, "can_install": frozen()}
    try:
        rel = fetch(API)
        tag = rel.get("tag_name") or ""
        asset = next((a for a in rel.get("assets", []) if a.get("name") == ASSET), None)
        info.update(latest=tag.lstrip("vV"), notes=(rel.get("body") or "")[:20000], page=rel.get("html_url"),
                    published=rel.get("published_at"), url=asset and asset.get("browser_download_url"),
                    size=asset and asset.get("size"))
        info["newer"] = bool(asset) and is_newer(tag)
    except Exception as e:  # noqa: BLE001 – being offline or similar is not an error for the program
        info["error"] = str(e)[:200]
    with _LOCK:
        _STATE.update(checked=time.time(), info=info)
        return dict(info, download=_STATE["dl"])


def status() -> dict:
    """For the user interface; checks again in the background if the last check is too old."""
    with _LOCK:
        stale = time.time() - _STATE["checked"] > CHECK_EVERY_S
        out = dict(_STATE["info"] or {"current": __version__, "newer": False, "can_install": frozen()},
                   download=_STATE["dl"], updated_from=_STATE.get("updated_from"),
                   update_failed=_STATE.get("failed"), killed_old=_STATE.get("killed_old"))
    if stale and not _STATE.get("checking"):
        _STATE["checking"] = True

        def bg():
            try:
                check(force=True)
            finally:
                _STATE["checking"] = False
        threading.Thread(target=bg, daemon=True, name="update-check").start()
    return out


# ------------------------------------------------------------ Installation

SWAP_CMD = r"""@echo off
setlocal
title {t_title}
echo.
echo   {t_updating}
echo   {t_keep_open}
echo.
set "EXE={exe}"
set "NEW={new}"
set "OLD={old}"
set "CUR={cur_exe}"
set "WHY={t_no_exit}"
set N=0
:wait
tasklist /FI "PID eq {pid}" 2>nul | find "{pid}" >nul
if not errorlevel 1 goto again
tasklist /FI "PID eq {ppid}" 2>nul | find "{ppid}" >nul
if not errorlevel 1 goto again
goto swap
:again
set /a N+=1
if %N% geq 120 goto fail
ping -n 2 127.0.0.1 >nul
goto wait
:swap
ping -n 2 127.0.0.1 >nul
if exist "%OLD%" del /f /q "%OLD%" >nul 2>&1
rem old exe still in use (e.g. MCP server of an earlier version) - then a name of its own
if exist "%OLD%" set "OLD={old_alt}"
if not exist "%EXE%" goto place
set "WHY={t_rename}"
move /y "%EXE%" "%OLD%" >nul 2>&1
if errorlevel 1 goto fail
:place
set "WHY={t_place}"
move /y "%NEW%" "%EXE%" >nul 2>&1
if errorlevel 1 (
  move /y "%OLD%" "%EXE%" >nul 2>&1
  goto fail
)
set "B2_UPDATED_FROM={cur}"
echo   {t_done}
start "" "%EXE%"
ping -n 3 127.0.0.1 >nul
goto end
:fail
echo   {t_failed}
>"{failfile}" echo %WHY%
ping -n 4 127.0.0.1 >nul
if exist "%EXE%" goto startexe
start "" "%CUR%"
goto end
:startexe
start "" "%EXE%"
:end
del "%~f0"
"""


def _cmd_texts(new_version: str, exe_name: str) -> dict:
    """Texts of the swap script in the current language (plain characters only: they end up in a batch file)."""
    clean = lambda t: "".join(c for c in t if c not in '&|<>^%"()')   # noqa: E731 – special characters in cmd.exe
    return dict(t_title=clean(tr("Astor is being updated")),
                t_updating=clean(tr("Astor is being updated to version %s.") % new_version),
                t_keep_open=clean(tr("Please keep this window open - Astor restarts by itself in a moment.")),
                t_no_exit=clean(tr("Astor did not exit")),
                t_rename=clean(tr("%s could not be renamed") % exe_name),
                t_place=clean(tr("the new version could not be put in place")),
                t_done=clean(tr("Done. Astor is starting ...")),
                t_failed=clean(tr("Update failed - the previous version is started.")) + " %WHY%")


def _onefile() -> bool:
    mei = getattr(sys, "_MEIPASS", None)
    return bool(mei) and os.path.normcase(os.path.abspath(mei)) != os.path.normcase(os.path.dirname(exe_path() or ""))


def _write_cmd(path: str, text: str):
    """cmd.exe reads batch files in the OEM code page (DE: 850) – encode umlauts in paths accordingly."""
    if sys.platform == "win32":
        try:
            data = text.replace("\n", "\r\n").encode("oem")
        except (UnicodeEncodeError, LookupError):
            data = ("@chcp 65001 >nul\r\n" + text.replace("\n", "\r\n")).encode("utf-8")
    else:
        data = text.encode("utf-8")
    with open(path, "wb") as fh:
        fh.write(data)


def _download(url: str, dst: str, size: int | None, progress) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "astor/" + __version__})
    tmp = dst + ".part"
    got = 0
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as fh:
        total = size or int(r.headers.get("Content-Length") or 0)
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            fh.write(b)
            got += len(b)
            progress(got, total)
    with open(tmp, "rb") as fh:
        if fh.read(2) != b"MZ":
            os.remove(tmp)
            raise RuntimeError(tr("The download is not a Windows program file."))
    if size and got != size:
        os.remove(tmp)
        raise RuntimeError(tr("Download incomplete (%d of %d bytes).") % (got, size))
    os.replace(tmp, dst)


def start_install(quit_fn, busy_fn=lambda: None, downloader=_download) -> dict:
    """Download the new version and start the swap. quit_fn() then exits Astor."""
    exe = exe_path()
    if not exe:
        raise RuntimeError(tr("Started from source code – please update with “git pull”."))
    if busy_fn():
        raise RuntimeError(tr("A task is running. Please wait until it has finished."))
    info = check()
    if not info.get("newer") or not info.get("url"):
        raise RuntimeError(tr("No newer version found."))
    if sys.platform == "win32":                 # always to the fixed location (installed or not)
        from . import install as inst
        exe = inst.install_exe()
        os.makedirs(os.path.dirname(exe), exist_ok=True)
    folder = os.path.dirname(exe)
    if not os.access(folder, os.W_OK):
        raise RuntimeError(tr("No write permission in %s – please put Astor.exe into a folder of its own.") % folder)
    with _LOCK:
        if _STATE["dl"] and _STATE["dl"].get("state") in ("download", "restart"):
            return dict(_STATE["dl"])
        _STATE["dl"] = {"state": "download", "done": 0, "total": info.get("size") or 0, "version": info["latest"]}

    base = os.path.splitext(exe)[0]
    new, old = base + ".new.exe", base + ".old.exe"

    def prog(d, t):
        with _LOCK:
            _STATE["dl"].update(done=d, total=t)

    def work():
        try:
            logbook.event("update_start", current=__version__, latest=info["latest"], exe=exe)
            downloader(info["url"], new, info.get("size"), prog)
            cmd = os.path.join(tempfile.gettempdir(), "b2stacker_update_%d.cmd" % os.getpid())
            # onefile: the launcher (parent process) keeps the exe open – wait for both
            ppid = os.getppid() if _onefile() else os.getpid()
            text = SWAP_CMD.format(exe=exe, new=new, old=old, pid=os.getpid(), ppid=ppid, cur=__version__,
                                   new_version=info["latest"], cur_exe=exe_path() or exe,
                                   old_alt="%s.old-%d.exe" % (base, int(time.time())), failfile=fail_file(),
                                   **_cmd_texts(info["latest"], os.path.basename(exe)))
            _write_cmd(cmd, text)
            flags = 0x00000010 if sys.platform == "win32" else 0   # own visible window with a notice
            from .appclient import independent_env
            subprocess.Popen(["cmd.exe", "/c", cmd], creationflags=flags, close_fds=True,
                             cwd=tempfile.gettempdir(), env=independent_env())   # new exe on its own
            with _LOCK:
                _STATE["dl"].update(state="restart")
            logbook.event("update_restart", latest=info["latest"])
            quit_fn()
        except Exception as e:  # noqa: BLE001
            with _LOCK:
                _STATE["dl"].update(state="error", error=str(e)[:300])
            logbook.error("Update failed")
            try:
                os.remove(new)
            except OSError:
                pass

    threading.Thread(target=work, daemon=True, name="update").start()
    return dict(_STATE["dl"])


def fail_file() -> str:
    return os.path.join(tempfile.gettempdir(), "b2stacker_update_failed.txt")


def cleanup_after_update():
    """At startup: remove update leftovers (old exe), log a successful update."""
    exe = exe_path()
    if not exe:
        return
    frm = os.environ.pop("B2_UPDATED_FROM", None)
    if frm:
        logbook.event("update_done", previous=frm, current=__version__)
        with _LOCK:
            _STATE["updated_from"] = frm
    try:                                        # reason of a failed swap (from the update script)
        with open(fail_file(), encoding="oem" if sys.platform == "win32" else "utf-8", errors="replace") as fh:
            why = fh.read().strip()
        os.remove(fail_file())
        logbook.event("update_failed", reason=why, current=__version__)
        with _LOCK:
            _STATE["failed"] = why
    except OSError:
        pass
    base = os.path.splitext(exe)[0]
    olds = glob.glob(glob.escape(base) + ".old*.exe")
    if olds and sys.platform == "win32":
        # end processes of the previous version (e.g. the Claude connection that Claude Desktop started from the old exe)
        # – otherwise they keep running as "Astor.old…" and hold the file
        killed = []
        for old in olds:
            name = os.path.basename(old)
            try:
                r = subprocess.run(["taskkill", "/F", "/T", "/IM", name], capture_output=True, timeout=15,
                                   creationflags=0x08000000)
                if r.returncode == 0:
                    killed.append(name)
            except (OSError, subprocess.SubprocessError):
                pass
        if killed:
            logbook.event("update_killed_old", processes=killed)
            with _LOCK:
                _STATE["killed_old"] = killed
            time.sleep(1)
    for _ in range(5):
        left = []
        for old in olds:
            try:
                os.remove(old)
            except OSError:
                left.append(old)       # still running (e.g. old MCP server) – try again at the next start
        if not left:
            return
        olds = left
        time.sleep(1)
