"""Scan folders: find all FITS/XISF, translate headers, group lights and calibration sets."""
from __future__ import annotations

import os
import re
from collections import defaultdict
from dataclasses import dataclass, field

from . import fitsmeta as fm
from .catalog import canonical

DEFAULT_SKIP_DIRS = ("work", "final", "_claude", "$recycle.bin", ".git", "__pycache__")
# NINA snapshot folder: ignore test lights, but use calibration frames (e.g. bias)
SNAPSHOT_DIRS = ("snapshot", "snapshots")
FLAT_SESSION_GAP_MIN = 10        # new flat session after a pause of this many minutes …
FLAT_SESSION_EXP_JUMP = 2.5      # … or when the exposure jumps (panel series)
DEFAULT_EXCLUDE_DIRS = ("_rejected", "_verworfen", "_alt", "_bad", "rejected")


@dataclass
class ScanOptions:
    skip_dirs: tuple[str, ...] = DEFAULT_SKIP_DIRS
    exclude_dirs: tuple[str, ...] = DEFAULT_EXCLUDE_DIRS   # are read, but marked as excluded
    custom_filters: dict[str, str] = field(default_factory=dict)
    workers: int = 8
    target_map: dict[str, str] = field(default_factory=dict)   # target key → project (confirmed by the user)
    catalog_dir: str | None = None


# catalogue prefixes: different spellings → one key ("Sh2-82", "Sh 2-82", "SH2_82" → "sh2-82")
_CATALOGS = [
    (r"(?:m|messier)", "m"), (r"ngc", "ngc"), (r"ic", "ic"), (r"(?:sh\s*2|sharpless)", "sh2-"),
    (r"(?:vdb|van\s*den\s*bergh)", "vdb"), (r"ldn", "ldn"), (r"lbn", "lbn"), (r"(?:abell|ab|pn\s*a66)", "abell"),
    (r"(?:c|caldwell)", "c"), (r"(?:b|barnard)", "b"), (r"ced", "ced"), (r"rcw", "rcw"), (r"gum", "gum"),
    (r"(?:cr|collinder)", "cr"), (r"(?:mel|melotte)", "mel"), (r"ugc", "ugc"), (r"pgc", "pgc"), (r"arp", "arp"),
    (r"(?:hcg|hickson)", "hcg"), (r"lynds", "ldn"), (r"dwb", "dwb"), (r"(?:vdb-?ha|vdbh)", "vdbha"),
]


def normalize_roots(roots) -> list[str]:
    """Canonical roots (realpath, no trailing separator); duplicates removed."""
    out, seen = [], set()
    for r in roots or []:
        if not r:
            continue
        c = os.path.realpath(os.path.expanduser(str(r)))
        k = os.path.normcase(c)
        if k not in seen:
            seen.add(k)
            out.append(c)
    return out


def find_files(roots: list[str], opt: ScanOptions) -> list[tuple[str, bool]]:
    """→ [(path, excluded)]. Files reached via overlapping roots are kept once, keyed by canonical path."""
    out = []
    seen = set()
    for root in normalize_roots(roots):
        for dirpath, dirnames, filenames in os.walk(root):
            low = os.path.basename(dirpath).lower()
            dirnames[:] = [d for d in dirnames if d.lower() not in opt.skip_dirs and not d.startswith(".")]
            rel_parts = [p.lower() for p in os.path.relpath(dirpath, root).split(os.sep)]
            excluded = any(any(p.startswith(x) or x in p for x in opt.exclude_dirs) for p in rel_parts) or \
                any(x in low for x in opt.exclude_dirs)
            for fn in filenames:
                if fn.lower().endswith(fm.FITS_EXT + fm.XISF_EXT):
                    p = os.path.abspath(os.path.join(dirpath, fn))
                    ck = canonical(p)
                    if ck not in seen:
                        seen.add(ck)
                        out.append((p, excluded))
    return sorted(out)


@dataclass
class LightGroup:
    target: str
    filter: str | None
    filter_kind: str
    is_osc: bool
    settings: tuple
    frames: list = field(default_factory=list)
    names: dict = field(default_factory=dict)          # spellings found → count

    def nights(self) -> dict[str, list]:
        d = defaultdict(list)
        for f in self.frames:
            d[f.night or "?"].append(f)
        return dict(sorted(d.items()))

    def summary(self) -> dict:
        used = [f for f in self.frames if not f.excluded]
        return dict(target=self.target, filter=self.filter, filter_kind=self.filter_kind, is_osc=self.is_osc,
                    camera=self.settings[0], gain=self.settings[1], offset=self.settings[2], readout=self.settings[3],
                    binning=self.settings[4], size=[self.settings[5], self.settings[6]],
                    frames=len(self.frames), excluded=len(self.frames) - len(used),
                    hours=round(sum(f.exposure or 0 for f in used) / 3600, 2),
                     hours_total=round(sum(f.exposure or 0 for f in self.frames) / 3600, 2),
                    nights={n: len(v) for n, v in self.nights().items()})


@dataclass
class CalibSet:
    type: str
    filter: str | None
    settings: tuple
    folder: str
    exposure: float | None
    frames: list = field(default_factory=list)
    session: str = ""                 # start time of the session (flats)

    @property
    def id(self) -> str:
        return "%s|%s|%s" % (self.folder, self.exposure, self.session)

    def summary(self) -> dict:
        fr = self.frames
        exps = [f.exposure for f in fr if f.exposure is not None]
        def rng(attr):
            vals = [getattr(f, attr) for f in fr if getattr(f, attr) is not None]
            return [min(vals), max(vals)] if vals else None
        return dict(type=self.type, filter=self.filter, folder=self.folder, frames=len(fr),
                    excluded=sum(1 for f in fr if f.excluded), is_master=any(f.is_master for f in fr),
                    camera=self.settings[0], gain=self.settings[1], offset=self.settings[2], readout=self.settings[3],
                    binning=self.settings[4], size=[self.settings[5], self.settings[6]], exposure=self.exposure,
                    date=rng("date_loc") or rng("date_obs"), ccd_temp=rng("ccd_temp"), focus_pos=rng("focus_pos"),
                    rotator=rng("rotator"), type_reasons=sorted({f.type_reason for f in fr}),
                    warnings=sorted({w for f in fr for w in f.warnings}), id=self.id, session=self.session,
                    exposure_range=[min(exps), max(exps)] if exps else None,
                    sky=bool(exps and max(exps) > 1.15 * min(exps)))


@dataclass
class Inventory:
    roots: list[str]
    lights: list[LightGroup]
    calib: list[CalibSet]
    unknown: list
    errors: list

    def summary(self) -> dict:
        return dict(roots=self.roots, lights=[g.summary() for g in self.lights],
                    calib=[c.summary() for c in self.calib],
                    unknown=[u.path for u in self.unknown], errors=self.errors)


# folders that are never an object name: dates in all common spellings …
_DATE_DIR = re.compile(r"(\d{4}-\d{2}-\d{2}.*|\d{1,2}\.\d{1,2}\.(\d{2}|\d{4})?.*|\d{1,2}\.?-\d{1,2}\.\d{1,2}\.\d{2,4}.*|"
                       r"\d{8}(?:[-_].*)?|\d{4}[._]\d{2}[._]\d{2}.*)")
# … and collective terms for folders with raw data
_GENERIC_DIR = {"lights", "light", "raw", "subs", "frames", "fits", "data", "daten", "aufnahmen", "rohdaten", "autorun",
                "plan", "sessions", "session", "night", "nacht", "c11", "pixinsight", "astro"}
_NAME_OBJECT = re.compile(r"^light[_ -]+([^_]+?)[_ ]", re.I)         # ASIAIR/NINA: Light_IC434_180.0s_…


