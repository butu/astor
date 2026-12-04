"""System state: free memory/disk space, sleep mode, PixInsight processes."""
from __future__ import annotations

import ctypes
import os
import shutil
import sys


def free_disk_gb(path: str) -> float | None:
    p = path
    while p and not os.path.exists(p):
        p = os.path.dirname(p)
    try:
        return shutil.disk_usage(p or ".").free / 1024 ** 3
    except OSError:
        return None


def ram_gb() -> tuple[float | None, float | None]:
    """(free, total) in GiB."""
    if sys.platform == "win32":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
        st = MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
        return st.ullAvailPhys / 1024 ** 3, st.ullTotalPhys / 1024 ** 3
    try:
        info = {}
        for line in open("/proc/meminfo"):
            k, v = line.split(":", 1)
            info[k] = float(v.split()[0]) / 1024 ** 2
        return info.get("MemAvailable"), info.get("MemTotal")
    except OSError:
        return None, None


class KeepAwake:
    """Prevents sleep mode while the block runs (Windows)."""

    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001

    def __enter__(self):
        if sys.platform == "win32":
            ctypes.windll.kernel32.SetThreadExecutionState(self.ES_CONTINUOUS | self.ES_SYSTEM_REQUIRED)
        return self

    def __exit__(self, *exc):
        if sys.platform == "win32":
            ctypes.windll.kernel32.SetThreadExecutionState(self.ES_CONTINUOUS)
        return False


def pixinsight_cwd(exe: str) -> str | None:
    r"""Working folder for every PixInsight start: PixInsight's program folder.

    PixInsight 1.9.6 crashes at start (QtWebEngine, ``user_agent_utils.cc NOTREACHED``, code 0x80000003) when
    the working folder is ``C:\Windows\System32``. b2stacker inherits it as soon as it is started by a process
    with this working folder – e.g. through the MCP bridge from the Claude desktop app. So never pass on the own
    working folder. → folder or None (unknown; then as before)"""
    d = os.path.dirname(os.path.abspath(exe)) if exe and os.path.dirname(exe) else ""
    return d if d and os.path.isdir(d) else None


def estimate_disk_gb(n_frames: int, width: int, height: int, osc: bool, mode: str) -> float:
    """Intermediate files of a WBPP run (calibrated + debayered/extracted + registered, float32)."""
    px = width * height
    cal = px * 4
    if mode in ("debayer", "separated"):          # separated: debayered + registered per channel = the same amount
        per = cal + 2 * px * 3 * 4
    elif mode == "extract":
        per = cal + 2 * (px / 4) * 4 * 2
    else:
        per = cal + px * 4
    return n_frames * per / 1024 ** 3 * 1.05 + 3


def estimate_ram_gb(n_frames: int, width: int, height: int, channels: int) -> float:
    """Rough estimate for ImageIntegration (buffers + rejection) – rather generous."""
    return 4 + n_frames * channels * width * height * 4 / 1024 ** 3 * 0.25
