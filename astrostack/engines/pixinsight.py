"""Shared helpers for starting PixInsight in automation mode.

PixInsight is started as ``PixInsight.exe -n --automation-mode -r="<script>,arg,…" --force-exit``. PixInsight
splits the ``-r`` value at every comma and knows no escaping, so arguments must not contain commas or quotes. The
stacking itself (route B, see ``handover.py``) passes everything else in a JSON job file.
"""
from __future__ import annotations

import os
import sys

from ..i18n import tr

# CosmeticCorrection (auto detect) when no darks are available – used by pjsr/cc_builder.js
CC_HOT_SIGMA = 3.0
CC_COLD_SIGMA = 3.0


class StackError(Exception):
    pass


def pi_path(p: str) -> str:
    return os.path.abspath(p).replace("\\", "/")


def check_item(item: str):
    key, _, val = item.partition("=")
    if "," in item:
        raise StackError(tr("Path contains a comma – PixInsight does not allow that in automation mode: ") + val)
    if "=" in val:
        raise StackError(tr("Path contains an equals sign – WBPP does not allow that: ") + val)
    if '"' in item:
        raise StackError(tr("Path contains quotation marks: ") + val)


def build_command(exe: str, script: str, items: list[str]) -> str:
    for it in items:
        check_item(it)
    r = '-r="' + pi_path(script) + "," + ",".join(items) + '"'
    return '"%s" -n --automation-mode %s --force-exit' % (exe, r)


def is_remote_path(path: str) -> bool:
    """UNC share (\\\\server\\share) or mapped network drive."""
    if str(path).startswith(("\\\\", "//")):
        return True
    p = os.path.abspath(path)
    if sys.platform == "win32":
        drive = os.path.splitdrive(p)[0]
        if drive and len(drive) == 2:
            try:
                import ctypes
                return ctypes.windll.kernel32.GetDriveTypeW(drive + "\\") == 4     # DRIVE_REMOTE
            except Exception:  # noqa: BLE001
                return False
    return False
