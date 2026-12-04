"""Desktop integration shared by the program window and the HTTP server.

Holds the pywebview window handle (``STATE["window"]``), native folder/file dialogs (in the window directly,
otherwise through a helper process), the PixInsight check and the validation of settings entered in the UI.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser

from ..settings import Settings
from ..i18n import tr

STATE = {"window": None}
TITLE = "b2stacker"


def _post(url: str, path: str):
    req = urllib.request.Request(url + path, data=b"{}", method="POST",
                                 headers={"X-Astrostack": "1", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=2) as r:
        return json.loads(r.read() or b"{}")


def _window_pick_folder(initial: str = "") -> str | None | bool:
    """Native folder dialog in the program window. False = no window (the server then takes its own way)."""
    w = STATE["window"]
    if w is None:
        return False
    import webview
    kind = getattr(getattr(webview, "FileDialog", None), "FOLDER", None)
    if kind is None:
        kind = webview.FOLDER_DIALOG
    res = w.create_file_dialog(kind, directory=initial or "")
    if not res:
        return None
    p = res[0] if isinstance(res, (list, tuple)) else res
    return os.path.normpath(p)


def _window_pick_folders(initial: str = "") -> list[str] | None | bool:
    """Several folders at once (Ctrl/Shift in the Windows dialog). False = no window."""
    w = STATE["window"]
    if w is None:
        return False
    import webview
    kind = getattr(getattr(webview, "FileDialog", None), "FOLDER", None)
    if kind is None:
        kind = webview.FOLDER_DIALOG
    try:
        res = w.create_file_dialog(kind, directory=initial or "", allow_multiple=True)
    except TypeError:                               # older pywebview without multiple selection for folders
        res = w.create_file_dialog(kind, directory=initial or "")
    if not res:
        return None
    items = list(res) if isinstance(res, (list, tuple)) else [res]
    return [os.path.normpath(p) for p in items if p]


def _window_pick_file(initial: str = "", file_types=("Programme (*.exe)", tr("All files (*.*)"))) -> str | None | bool:
    """Native file dialog in the program window. False = no window."""
    w = STATE["window"]
    if w is None:
        return False
    import webview
    kind = getattr(getattr(webview, "FileDialog", None), "OPEN", None)
    if kind is None:
        kind = webview.OPEN_DIALOG
    d = initial if os.path.isdir(initial or "") else os.path.dirname(initial or "")
    res = w.create_file_dialog(kind, directory=d if d and os.path.isdir(d) else "", allow_multiple=False,
                               file_types=tuple(file_types))
    if not res:
        return None
    p = res[0] if isinstance(res, (list, tuple)) else res
    return os.path.normpath(p)


def focus() -> bool:
    w = STATE["window"]
    if w is None:
        return False
    try:
        w.restore()
        w.show()
        w.on_top = True
        time.sleep(0.3)
        w.on_top = False
    except Exception:  # noqa: BLE001
        pass
    return True


def _storage_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or os.path.expanduser("~")
    port = os.environ.get("B2_PORT")                       # development instance: own folder next to the release
    d = os.path.join(base, "b2stacker", "webview-%s" % port if port else "webview")
    os.makedirs(d, exist_ok=True)
    return d


def _edge_app(url: str) -> bool:
    """Fallback: Edge in app mode (own window without an address bar)."""
    if sys.platform != "win32":
        return False
    for exe in (os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
                os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe")):
        if os.path.exists(exe):
            subprocess.Popen([exe, "--app=" + url, "--window-size=1440,920"], creationflags=0x08000000)
            return True
    return False


def _fallback(url: str):
    """Without WebView2: Edge app window or browser – the server keeps running until the process ends."""
    if not _edge_app(url):
        webbrowser.open(url)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


SITE_LIMITS = {"site_lat": (-90, 90, "Latitude"), "site_lon": (-180, 180, "Longitude"),
               "site_elev": (-500, 9000, "Elevation")}


def _site_value(k: str, v):
    """Fallback location: empty = none; comma allowed as decimal separator; check the limits."""
    if v is None or str(v).strip() == "":
        return None
    try:
        f = float(str(v).strip().replace(",", "."))
    except ValueError:
        raise ValueError(tr("%s: “%s” is not a number") % (tr(SITE_LIMITS[k][2]), v)) from None
    lo, hi, label = SITE_LIMITS[k]
    if not lo <= f <= hi:
        raise ValueError(tr("%s must be between %g and %g") % (tr(label), lo, hi))
    return f


SETTING_LIMITS = {"analysis_workers": (1, 32, "Simultaneous measurements"), "min_free_ram_gb": (0, 1024, "Free RAM"),
                  "watch_interval_s": (10, 3600, "Interval for new files (seconds)"),
                  "lan_port": (1024, 65535, "Port for the home network")}


def _setting_value(k: str, cur, v):
    """Check values from the user interface before they are stored (otherwise only the next analysis fails)."""
    if isinstance(cur, bool):
        if isinstance(v, str):
            if v.strip().lower() not in ("true", "false", "1", "0", "ja", "nein"):
                raise ValueError(tr("%s: “%s” is not a yes/no value") % (k, v))
            return v.strip().lower() in ("true", "1", "ja")
        return bool(v)
    if isinstance(cur, (int, float)):
        try:
            num = float(str(v).strip().replace(",", ".")) if isinstance(v, str) else float(v)
        except (TypeError, ValueError):
            raise ValueError(tr("%s: “%s” is not a number") % (tr(SETTING_LIMITS.get(k, (0, 0, k))[2]), v)) from None
        if num != num:
            raise ValueError(tr("%s: not a valid number") % k)
        if k in SETTING_LIMITS:
            lo, hi, label = SETTING_LIMITS[k]
            if not lo <= num <= hi:
                raise ValueError(tr("%s must be between %g and %g") % (tr(label), lo, hi))
        return int(num) if isinstance(cur, int) else num
    if isinstance(cur, str):
        if not isinstance(v, str):
            raise ValueError(tr("%s: text expected") % k)
        return v.strip()
    if isinstance(cur, list) and not isinstance(v, list):
        raise ValueError(tr("%s: list expected") % k)
    if isinstance(cur, dict) and not isinstance(v, dict):
        raise ValueError(tr("%s: mapping expected") % k)
    return v


def _pick_folder_dialog(initial: str = ""):
    """Runs in a process of its own (tkinter does not get along with server threads)."""
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    p = filedialog.askdirectory(initialdir=initial or None, title=tr("Choose folder"))
    sys.stdout.write(p or "")
    sys.stdout.flush()


IMAGE_PATTERNS = "*.psd *.tif *.tiff *.jpg *.jpeg *.png *.xisf *.fits *.fit"


def _pick_file_dialog(initial: str = "", kind: str = ""):
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    d = initial if os.path.isdir(initial) else os.path.dirname(initial)
    if kind == "image":
        title, types = tr("Choose image"), [(tr("images"), IMAGE_PATTERNS), (tr("All files"), "*.*")]
    else:
        title, types = tr("Choose PixInsight.exe"), [("Programme", "*.exe"), (tr("All files"), "*.*")]
    p = filedialog.askopenfilename(initialdir=d or None, title=title, filetypes=types)
    sys.stdout.write(p or "")
    sys.stdout.flush()


def pick_file(initial: str = "", kind: str = "") -> str | None:
    """Choose a file (PixInsight.exe or with kind="image" an image): directly in the program window, otherwise via a helper process."""
    kind = "image" if kind == "image" else ""
    try:
        # pywebview expects the extensions separated by semicolons, otherwise it rejects the filter
        r = _window_pick_file(initial, (tr("Images (%s)") % IMAGE_PATTERNS.replace(" ", ";"), tr("All files (*.*)"))) \
            if kind else _window_pick_file(initial)
    except Exception:  # noqa: BLE001 - broken window dialog: helper process with the normal file dialog
        r = False
    if r is not False:
        return r
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "_pick-file", initial or "", kind]
    else:
        cmd = [sys.executable, "-m", "astrostack", "_pick-file", initial or "", kind]
    out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
                         env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"),
                         creationflags=0x08000000 if sys.platform == "win32" else 0)
    if out.returncode != 0:
        raise RuntimeError(tr("File dialog not available – please type the path."))
    p = out.stdout.strip()
    return os.path.normpath(p) if p else None


def check_pixinsight(path: str) -> dict:
    """Is this really PixInsight? Folder chosen instead of a file → look for PixInsight.exe in it."""
    p = (path or "").strip().strip('"')
    if p and os.path.isdir(p):
        for cand in (os.path.join(p, "PixInsight.exe"), os.path.join(p, "bin", "PixInsight.exe"),
                     os.path.join(p, "PixInsight"), os.path.join(p, "bin", "PixInsight")):
            if os.path.isfile(cand):
                p = cand
                break
    s = Settings(pixinsight=p)
    exists = os.path.isfile(p)
    name_ok = os.path.basename(p).lower().startswith("pixinsight")
    wbpp = os.path.exists(s.wbpp_script)
    if not exists:
        msg = tr("File not found.")
    elif not name_ok:
        msg = tr("This does not seem to be PixInsight (expected: PixInsight.exe in the folder …\\PixInsight\\bin).")
    elif not wbpp:
        msg = tr("PixInsight found, but the WBPP script next to it is missing – check the PixInsight installation.")
    else:
        msg = tr("PixInsight and WBPP found.")
    return dict(path=p, ok=exists and name_ok and wbpp, exists=exists, wbpp=wbpp, message=msg)


def _pick_folder_powershell(initial: str):
    """Fallback on Windows: the system's folder dialog."""
    ps = ("Add-Type -AssemblyName System.Windows.Forms;"
          "$d=New-Object System.Windows.Forms.FolderBrowserDialog;$d.Description=$env:AS_TITLE;"
          "$d.SelectedPath=$env:AS_INITIAL;"
          "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
          "if($d.ShowDialog((New-Object System.Windows.Forms.Form -Property @{TopMost=$true})) -eq 'OK'){[Console]::Out.Write($d.SelectedPath)}")
    env = dict(os.environ, AS_INITIAL=initial or "", AS_TITLE=tr("Choose folder"))
    return subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900, env=env, creationflags=0x08000000)


def _linux_initial_dir(initial: str) -> str:
    """Existing folder for a Linux dialog; empty input starts at home, never at the file system root."""
    raw = (initial or "").strip().strip('"')
    if not raw:
        return os.path.expanduser("~")
    path = os.path.abspath(os.path.expanduser(raw))
    while not os.path.isdir(path):
        parent = os.path.dirname(path)
        if parent == path:
            break
        path = parent
    return path if os.path.isdir(path) else os.path.expanduser("~")


def _linux_folder_command(initial: str):
    start = _linux_initial_dir(initial)
    if shutil.which("zenity"):
        folder = start if start.endswith(os.sep) else start + os.sep
        return ["zenity", "--file-selection", "--directory", "--title=" + tr("Choose folder"),
                "--filename=%s" % folder]
    if shutil.which("kdialog"):
        return ["kdialog", "--getexistingdirectory", start, "--title", tr("Choose folder")]
    return None


def _linux_pick_folder(initial: str):
    """Native Linux folder dialog; False lets the caller use the Tk helper when no tool is installed."""
    cmd = _linux_folder_command(initial)
    if not cmd:
        return False
    name = os.path.basename(cmd[0])
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(tr("Folder dialog did not start (%s): timeout.") % name) from e
    except OSError as e:
        raise RuntimeError(tr("Folder dialog did not start (%s): %s") % (name, e)) from e
    if out.returncode == 1:                    # cancel: no second dialog, no implicit path
        return None
    if out.returncode != 0:
        detail = (out.stderr or "").strip() or ("Exit-Code %d" % out.returncode)
        raise RuntimeError(tr("Folder dialog did not start (%s): %s") % (name, detail))
    selected = (out.stdout or "").strip()
    return os.path.normpath(selected) if selected else None


def pick_folders(initial: str = "") -> list[str]:
    """Choose several folders: in the program window with multiple selection, on Linux with zenity --multiple,
    otherwise one (like ``pick_folder``)."""
    r = _window_pick_folders(initial)
    if r is not False:
        return r or []
    if sys.platform.startswith("linux") and shutil.which("zenity"):
        start = _linux_initial_dir(initial)
        try:
            out = subprocess.run(["zenity", "--file-selection", "--directory", "--multiple", "--separator=\n",
                                  "--title=" + tr("Choose folder"), "--filename=%s" % (start.rstrip(os.sep) + os.sep)],
                                 capture_output=True, text=True, timeout=900)
            if out.returncode in (0, 1):
                return [os.path.normpath(x) for x in out.stdout.splitlines() if x.strip()]
        except Exception:  # noqa: BLE001 – then one at a time
            pass
    one = pick_folder(initial)
    return [one] if one else []


def pick_folder(initial: str = "") -> str | None:
    """Native folder dialog: directly in the program window, otherwise via a helper process."""
    r = _window_pick_folder(initial)
    if r is not False:
        return r
    if sys.platform.startswith("linux"):
        native = _linux_pick_folder(initial)
        if native is not False:
            return native
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "_pick-folder", initial or ""]
    else:
        cmd = [sys.executable, "-m", "astrostack", "_pick-folder", initial or ""]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
                             env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"),
                             creationflags=0x08000000 if sys.platform == "win32" else 0)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(tr("Folder dialog not available (%s) – please type the path.") % e)
    if out.returncode != 0 and sys.platform == "win32":
        out = _pick_folder_powershell(initial)
    if out.returncode != 0:
        if sys.platform.startswith("linux"):
            raise RuntimeError(tr("Folder dialog not available – please install zenity or kdialog."))
        raise RuntimeError(tr("Folder dialog not available – please type the path."))
    p = out.stdout.strip()
    return os.path.normpath(p) if p else None


def pick_images(initial: str = "") -> list[str]:
    """Choose several images: natively in the program window, otherwise via a helper process with a file dialog."""
    w = STATE.get("window")
    if w is not None:
        import webview
        kind = getattr(getattr(webview, "FileDialog", None), "OPEN", None) or webview.OPEN_DIALOG
        d = initial if os.path.isdir(initial or "") else os.path.dirname(initial or "")
        res = w.create_file_dialog(kind, directory=d if d and os.path.isdir(d) else "", allow_multiple=True,
                                   file_types=(tr("Images (%s)") % IMAGE_PATTERNS.replace(" ", ";"), tr("All files (*.*)")))
        return [os.path.normpath(p) for p in (res or [])]
    cmd = ([sys.executable, "_pick-files", initial or ""] if getattr(sys, "frozen", False) else
           [sys.executable, "-m", "astrostack", "_pick-files", initial or ""])
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
                             env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"),
                             creationflags=0x08000000 if sys.platform == "win32" else 0)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(tr("File dialog not available (%s) – please type the path.") % e) from None
    if out.returncode != 0:
        raise RuntimeError(tr("File dialog not available – please type the path."))
    return [os.path.normpath(p) for p in out.stdout.splitlines() if p.strip()]


def _pick_files_dialog(initial: str = "") -> None:
    """Helper process (``_pick-files``): tkinter dialog, one line per chosen file on stdout."""
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    d = initial if os.path.isdir(initial) else os.path.dirname(initial)
    ps = filedialog.askopenfilenames(initialdir=d or None, title=tr("Choose images"),
                                     filetypes=[(tr("images"), IMAGE_PATTERNS), (tr("All files"), "*.*")])
    sys.stdout.write("\n".join(ps or ()))
    sys.stdout.flush()
