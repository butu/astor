"""Fixed installation place for Astor on Windows (without administrator rights).

Astor used to run straight from the download folder (``b2stacker (13).exe``). Consequences: every new version
was a new file, the entry in the Claude app pointed to an old copy, and updates replaced a file nobody could find.
Now:

- Place: ``%LOCALAPPDATA%\\Astor\\Astor.exe`` (always the same name).
- If Astor starts from elsewhere, it offers “Install”: it copies itself there, creates a Start menu
  shortcut, points an existing Claude entry to the installed file and restarts from there. The downloaded file
  can be deleted afterwards.
- The updater always replaces exactly this one file.

Before 1.0 the program was called b2stacker and lived in ``%LOCALAPPDATA%\\b2stacker\\b2stacker.exe``. The update
from such a version replaces that file with Astor; Astor then offers to move to its new place (``legacy``), and the
installed Astor removes the old file and shortcut (``cleanup_legacy``).
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
from .i18n import tr

APP = "Astor"
LEGACY_APP = "b2stacker"


def install_dir(app: str = APP) -> str:
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
    return os.path.join(local, app)


def install_exe(app: str = APP) -> str:
    return os.path.join(install_dir(app), app + ".exe")


def shortcut_path(app: str = APP) -> str:
    appdata = os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming")
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", app + ".lnk")


def _same(a: str, b: str) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def current_exe() -> str | None:
    return sys.executable if getattr(sys, "frozen", False) else None


def is_installed(exe: str | None = None) -> bool:
    exe = exe or current_exe()
    return bool(exe) and _same(exe, install_exe())


def is_legacy(exe: str | None = None) -> bool:
    """Runs as the old installed b2stacker.exe (after the update to Astor)."""
    exe = exe or current_exe()
    return bool(exe) and _same(exe, install_exe(LEGACY_APP))


def status() -> dict:
    exe = current_exe()
    return dict(frozen=bool(exe), exe=exe, target=install_exe(), installed=is_installed(exe),
                target_exists=os.path.exists(install_exe()), legacy=is_legacy(exe),
                offer=bool(exe) and sys.platform == "win32" and not is_installed(exe))


def _shortcut(target: str) -> bool:
    """Start menu shortcut through the Windows shell (PowerShell, without extra packages)."""
    lnk = shortcut_path()
    os.makedirs(os.path.dirname(lnk), exist_ok=True)
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');$s.TargetPath='%s';"
          "$s.WorkingDirectory='%s';$s.Description='Astor – Astrophotography Organizer';$s.Save()"
          % (lnk.replace("'", "''"), target.replace("'", "''"), os.path.dirname(target).replace("'", "''")))
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                           timeout=30, creationflags=0x08000000 if sys.platform == "win32" else 0)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def install(src: str | None = None, start=None, quit_fn=None) -> dict:
    """Copy Astor to the fixed place, create the shortcut, point the Claude entry to it, start from there.

    ``start(path)`` starts the installed exe (default: detached), ``quit_fn()`` ends this instance."""
    src = src or current_exe()
    if not src:
        raise RuntimeError(tr("Started from source code – installing is only for the exe."))
    if is_installed(src):
        return dict(status(), changed=False, text=tr("Astor is already installed."))
    dst = install_exe()
    os.makedirs(install_dir(), exist_ok=True)
    tmp = dst + ".neu"
    shutil.copy2(src, tmp)
    try:
        os.replace(tmp, dst)
    except PermissionError:
        os.remove(tmp)
        raise RuntimeError(tr("The installed Astor.exe is running (or used by Claude). Please quit this instance and try again.")) from None
    shortcut = _shortcut(dst)
    claude = None
    try:
        from . import claude_link
        st = claude_link.status()
        if st.get("installed"):                       # point an existing entry to the installed file
            claude = claude_link.install(command=dst)
    except Exception as e:  # noqa: BLE001 – the installation counts anyway
        claude = dict(error=str(e))
    from . import logbook
    logbook.event("installed", source=src, target=dst, shortcut=shortcut, claude=bool(claude and not claude.get("error")))
    if start is None:
        from .appclient import independent_env
        start = lambda p: subprocess.Popen([p], close_fds=True, env=independent_env(), cwd=os.path.dirname(p),  # noqa: E731
                                           creationflags=0x00000008 | 0x00000200 if sys.platform == "win32" else 0)
    start(dst)
    if quit_fn:
        quit_fn()
    return dict(status(), changed=True, shortcut=shortcut, claude=claude,
                text=tr("Installed to %s. Astor restarts from there; the file in the download folder can be deleted.") % dst)


def cleanup_legacy() -> list[str]:
    """In the installed Astor: remove the old b2stacker.exe (and its update leftovers) and its Start menu shortcut.
    Files that are still in use (e.g. an old MCP process) are tried again at the next start. → removed paths"""
    if not is_installed():
        return []
    removed = []
    old_dir = install_dir(LEGACY_APP)
    for p in [shortcut_path(LEGACY_APP), install_exe(LEGACY_APP)] + glob.glob(os.path.join(glob.escape(old_dir),
                                                                                         LEGACY_APP + ".*.exe")):
        if os.path.isfile(p):
            try:
                os.remove(p)
                removed.append(p)
            except OSError:
                pass
    try:
        os.rmdir(old_dir)                                  # only if empty (other files of the user stay)
    except OSError:
        pass
    if removed:
        from . import logbook
        logbook.event("legacy_removed", files=removed)
    return removed
