"""Settings (JSON). Location: %APPDATA%\\AstroStack\\settings.json or ~/.config/astrostack/settings.json."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from .i18n import tr


def _default_dir() -> str:
    if sys.platform == "win32":
        return os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "AstroStack")
    return os.path.join(os.path.expanduser("~"), ".config", "astrostack")


def _default_pixinsight() -> str:
    for p in (r"C:\Program Files\PixInsight\bin\PixInsight.exe", "/opt/PixInsight/bin/PixInsight",
              "/Applications/PixInsight/PixInsight.app/Contents/MacOS/PixInsight"):
        if os.path.exists(p):
            return p
    return r"C:\Program Files\PixInsight\bin\PixInsight.exe"


@dataclass
class Settings:
    workdir: str = ""                          # working directory (intermediate files, masters, reports)
    preview_cache_dir: str = ""                # local preview cache; empty = OS default
    pixinsight: str = field(default_factory=lambda: _default_pixinsight())   # bound late: tests replace the search
    sources: list[str] = field(default_factory=list)   # recently used folders
    custom_filters: dict[str, str] = field(default_factory=dict)
    timezone: str = "Europe/Vienna"
    analysis_workers: int = 2
    keep_awake: bool = True
    cleanup_intermediate: bool = True
    open_results: bool = True                  # open the results in PixInsight at the end
    solo_accordions: bool = False              # UI: only one accordion per group open at a time
    min_free_ram_gb: float = 8.0
    language: str = ""                         # "en", "de" or "" = the system language
    backup_dir: str = ""                       # additional place for database backups; empty = only system/backup
    watch_interval_s: int = 45                 # watcher: how often the folders are checked
    mcp_token: str = ""                        # key for MCP over HTTP (OpenCode, Claude Code …); empty = created when first needed
    lan_access: bool = False                   # also reachable in the home network (phone)
    lan_port: int = 8875                       # port for that (all network adapters); only private addresses may connect
    lan_key: str = ""                          # key of the paired phones (cookie); regenerating it signs all of them out
    # fallback location when the FITS data contain none (moon position, object altitude, night boundary)
    site_lat: float | None = None
    site_lon: float | None = None
    site_elev: float | None = None

    @property
    def wbpp_script(self) -> str:
        base = os.path.dirname(os.path.dirname(self.pixinsight))
        return os.path.join(base, "src", "scripts", "BatchPreprocessing", "WBPP.js")

    @staticmethod
    def path() -> str:
        return os.environ.get("ASTROSTACK_SETTINGS") or os.path.join(_default_dir(), "settings.json")

    @classmethod
    def load(cls) -> "Settings":
        """Load the settings. A broken file (crash while saving, hand editing) must never prevent the start: it is kept
        as ``settings.json.kaputt-<time>`` and the defaults apply."""
        p = cls.path()
        s = cls()
        problems = []
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8-sig") as fh:
                    data = json.load(fh)
                if not isinstance(data, dict):
                    raise ValueError("not a JSON object")
            except (OSError, ValueError) as e:
                data = {}
                problems.append(_Msg("Settings file unreadable (%s)", (e,)))
                _quarantine(p)
            defaults = cls()
            for k, v in data.items():
                if not hasattr(s, k):
                    continue
                want = getattr(defaults, k)
                if v is None and k in _OPTIONAL:
                    setattr(s, k, None)
                elif _type_ok(want, v, k):
                    setattr(s, k, float(v) if isinstance(want, float) or k in _OPTIONAL else v)
                else:
                    problems.append(_Msg("%s=%r invalid, default %r used", (k, v, want)))
        if not s.workdir:
            s.workdir = os.path.join(os.path.expanduser("~"), "AstroStack")
        for msg in problems:
            if msg not in LOAD_PROBLEMS:
                LOAD_PROBLEMS.append(msg)
        return s

    def save(self) -> str:
        p = self.path()
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        tmp = p + ".tmp"
        data = asdict(self)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, p)                      # atomic: never a half-written file
        return p


class _Msg(str):
    """A load problem: text in the current language that can be translated again later (language switch)."""

    def __new__(cls, fmt: str, args: tuple):
        m = super().__new__(cls, tr(fmt) % args)
        m.fmt, m.args = fmt, args
        return m


def load_problems() -> list[str]:
    """``LOAD_PROBLEMS`` in the current language."""
    return [tr(m.fmt) % m.args if isinstance(m, _Msg) else m for m in LOAD_PROBLEMS]


# problems while loading (for the user interface and the log); applies to the whole process.
LOAD_PROBLEMS: list[str] = []
_OPTIONAL = ("site_lat", "site_lon", "site_elev")


def _type_ok(default, v, key) -> bool:
    if key in _OPTIONAL:
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if isinstance(default, bool):
        return isinstance(v, bool)
    if isinstance(default, int):
        return isinstance(v, int) and not isinstance(v, bool)
    if isinstance(default, float):
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    return isinstance(v, type(default))


def _quarantine(p: str) -> None:
    import time
    try:
        os.replace(p, p + ".kaputt-" + time.strftime("%Y%m%d-%H%M%S"))
    except OSError:
        pass
