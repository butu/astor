"""Fixed installation place for b2stacker on Windows (without administrator rights).

b2stacker used to run straight from the download folder (``b2stacker (13).exe``). Consequences: every new version
was a new file, the entry in the Claude app pointed to an old copy, and updates replaced a file nobody could find.
Now:

- Place: ``%LOCALAPPDATA%\\b2stacker\\b2stacker.exe`` (always the same name).
- If b2stacker starts from elsewhere, it offers “Install”: it copies itself there, creates a Start menu
  shortcut, points an existing Claude entry to the installed file and restarts from there. The downloaded file
  can be deleted afterwards.
- The updater always replaces exactly this one file.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from .i18n import tr

APP = "b2stacker"


def install_dir() -> str:
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
    return os.path.join(local, APP)


def install_exe() -> str:
    return os.path.join(install_dir(), APP + ".exe")


def shortcut_path() -> str:
    appdata = os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming")
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", APP + ".lnk")


def current_exe() -> str | None:
    return sys.executable if getattr(sys, "frozen", False) else None


def is_installed(exe: str | None = None) -> bool:
    exe = exe or current_exe()
    return bool(exe) and os.path.normcase(os.path.abspath(exe)) == os.path.normcase(install_exe())


def status() -> dict:
    exe = current_exe()
    return dict(frozen=bool(exe), exe=exe, target=install_exe(), installed=is_installed(exe),
                target_exists=os.path.exists(install_exe()),
                offer=bool(exe) and sys.platform == "win32" and not is_installed(exe))


def _shortcut(target: str) -> bool:
    """Start menu shortcut through the Windows shell (PowerShell, without extra packages)."""
    lnk = shortcut_path()
    os.makedirs(os.path.dirname(lnk), exist_ok=True)
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');$s.TargetPath='%s';"
          "$s.WorkingDirectory='%s';$s.Description='b2stacker – Astro-Aufnahmen verwalten und stacken';$s.Save()"
          % (lnk.replace("'", "''"), target.replace("'", "''"), os.path.dirname(target).replace("'", "''")))
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                           timeout=30, creationflags=0x08000000 if sys.platform == "win32" else 0)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def install(src: str | None = None, start=None, quit_fn=None) -> dict:
    """Copy b2stacker to the fixed place, create the shortcut, point the Claude entry to it, start from there.

    ``start(path)`` starts the installed exe (default: detached), ``quit_fn()`` ends this instance."""
    src = src or current_exe()
    if not src:
        raise RuntimeError(tr("Started from source code – installing is only for the exe."))
    if is_installed(src):
        return dict(status(), changed=False, text=tr("b2stacker is already installed."))
    dst = install_exe()
    os.makedirs(install_dir(), exist_ok=True)
    tmp = dst + ".neu"
    shutil.copy2(src, tmp)
    try:
        os.replace(tmp, dst)
    except PermissionError:
        os.remove(tmp)
        raise RuntimeError(tr("The installed b2stacker.exe is running (or used by Claude). Please quit this instance and try again.")) from None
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
                text=tr("Installed to %s. b2stacker restarts from there; the file in the download folder can be deleted.") % dst)
