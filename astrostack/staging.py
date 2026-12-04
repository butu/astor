"""Stage files for PixInsight – in exactly one place.

WBPP gets all images through the command line (``-r="WBPP.js,arg,arg,…"``). Three limits follow from this:

* A **comma** in the path separates arguments – PixInsight knows no escaping.
* **Length**: Windows allows about 32,000 characters; ``dir=`` only works when a folder contains exactly the chosen images.
* **Flat groups** are recognised by WBPP by the keyword ``ASFLAT_<n>`` in the path (grouping keyword).

Only when one of these limits applies does b2stacker create folders of its own under ``<run>/_grp``. Each file in
them is, in this order: a **file symlink** (PixInsight keeps reading the original directly, also from the NAS), a
**hard link** (same local drive) or a **copy** from a cache that reuses copies from the network drive across
runs. Originals are never changed; only these own entries are cleaned up.

Invariants (tested): exactly the chosen lights end up in the working folder, no path passed to PixInsight
contains a comma, groups without chosen lights are dropped together with their flats, groups with the same
flat set are merged.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from .i18n import tr

GROUP_KEYWORD = "ASFLAT"
UNSAFE = ',"'                 # separates or ends the -r="…" argument; '=' is allowed in the value from WBPP 1.9 on
CACHE_DAYS = 21


class StagingError(Exception):
    pass


def norm(p: str) -> str:
    return os.path.normcase(os.path.abspath(p))


def pi_unsafe(p: str) -> bool:
    return any(c in os.path.abspath(p).replace("\\", "/") for c in UNSAFE)


def is_remote(p: str) -> bool:
    from .engines.pixinsight import is_remote_path
    return is_remote_path(p)


def _key(paths) -> str:
    return hashlib.sha1("|".join(sorted(norm(p) for p in paths)).encode("utf-8")).hexdigest()[:10]


def safe_name(name: str) -> str:
    out = "".join("_" if c in ',="' or ord(c) < 32 else c for c in name).strip()
    return out or "bild"


# ---------------------------------------------------------------- system capabilities

_SYMLINK_OK: dict[str, bool] = {}


def symlinks_allowed(base: str) -> bool:
    """May this user create file symlinks? (Windows: developer mode or administrator rights)"""
    base = os.path.abspath(base)
    if base in _SYMLINK_OK:
        return _SYMLINK_OK[base]
    ok = False
    try:
        os.makedirs(base, exist_ok=True)
        d = tempfile.mkdtemp(prefix="symtest_", dir=base)
        src, dst = os.path.join(d, "a"), os.path.join(d, "b")
        open(src, "w").close()
        try:
            os.symlink(src, dst)
            ok = os.path.exists(dst)
        except (OSError, NotImplementedError, AttributeError):
            ok = False
        for p in (dst, src):
            try:
                os.unlink(p)
            except OSError:
                pass
        os.rmdir(d)
    except OSError:
        ok = False
    _SYMLINK_OK[base] = ok
    return ok


def long_paths_enabled() -> bool | None:
    """Windows: LongPathsEnabled in the registry (None = unknown/other system)."""
    if sys.platform != "win32":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem") as k:
            return bool(winreg.QueryValueEx(k, "LongPathsEnabled")[0])
    except OSError:
        return False


# ---------------------------------------------------------------- plan: what is staged how

@dataclass
class Group:
    key: str
    lights: list
    flats: list
    nights: list = field(default_factory=list)
    flat_set: str | None = None


@dataclass
class Layout:
    lights: list                               # paths PixInsight gets (order = selection)
    calib: dict                                # bias/darks/darkflats/flats → paths for PixInsight
    reference: str | None
    grouping: bool = False
    groups: list = field(default_factory=list)
    stats: dict = field(default_factory=lambda: dict(symlink=0, hardlink=0, copy=0, cached=0, direct=0, bytes_copied=0,
                                                       remote=0))
    notes: list = field(default_factory=list)

    def summary(self) -> str:
        s = self.stats
        staged = s["symlink"] + s["hardlink"] + s["copy"] + s["cached"]
        if not staged:
            return tr("All files go straight to PixInsight (no link or copy needed).")
        parts = []
        if s["symlink"]:
            parts.append(tr("%d linked") % s["symlink"])
        if s["hardlink"]:
            parts.append(tr("%d as hard link") % s["hardlink"])
        if s["cached"]:
            parts.append(tr("%d from the copy cache") % s["cached"])
        if s["copy"]:
            parts.append(tr("%d copied (%.1f GB)") % (s["copy"], s["bytes_copied"] / 1024 ** 3))
        return tr("Staged: %s; %d direct.") % (", ".join(parts), s["direct"])


def plan_groups(run: dict, lights: list) -> list[Group]:
    """Limit flat groups to the selection and merge groups with the same flats."""
    sel = {norm(p): p for p in lights}
    out: list[Group] = []
    by_flats: dict[tuple, Group] = {}
    for g in run.get("flat_groups") or []:
        gl = [sel[norm(p)] for p in g.get("lights", []) if norm(p) in sel]
        if not gl:
            continue                                  # no chosen lights → group and its flats are dropped
        fk = tuple(sorted(norm(p) for p in g.get("flats", [])))
        if fk in by_flats:
            m = by_flats[fk]
            m.lights += gl
            m.nights = sorted(set(m.nights) | set(g.get("nights") or []))
            continue
        grp = Group(key=str(g.get("key", len(out) + 1)), lights=gl, flats=list(g.get("flats", [])),
                    nights=list(g.get("nights") or []), flat_set=g.get("flat_set"))
        by_flats[fk] = grp
        out.append(grp)
    covered = {norm(p) for g in out for p in g.lights}
    rest = [p for p in lights if norm(p) not in covered]
    if out and rest:                                  # lights without a group (e.g. a new night): to the first group
        out[0].lights += rest
    for i, g in enumerate(out, 1):                    # consecutive keywords
        g.key = str(i)
    return out


# ---------------------------------------------------------------- execution

class Stager:
    def __init__(self, jobdir: str, cache_root: str, log=None, allow_symlinks: bool | None = None):
        self.base = os.path.join(jobdir, "_grp")
        self.cache = os.path.join(cache_root, "staged")
        self.log = log or (lambda *_a: None)
        self.allow_symlinks = symlinks_allowed(jobdir) if allow_symlinks is None else allow_symlinks
        self.stats = dict(symlink=0, hardlink=0, copy=0, cached=0, direct=0, bytes_copied=0, remote=0)

    def _cache_copy(self, src: str) -> str:
        st = os.stat(src)
        h = hashlib.sha1(("%s|%d|%d" % (norm(src), st.st_size, int(st.st_mtime))).encode("utf-8")).hexdigest()[:16]
        dst = os.path.join(self.cache, h[:2], h + "_" + safe_name(os.path.basename(src)))
        if os.path.exists(dst) and os.path.getsize(dst) == st.st_size:
            self.stats["cached"] += 1
            os.utime(dst)                              # last used (for cleaning up by age)
            return dst
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".part"
        try:
            shutil.copy2(src, tmp)
            os.replace(tmp, dst)
        except OSError as e:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise StagingError(tr("File could not be copied: %s (%s). Is the network drive reachable? Workaround: copy the data to a local disk.") % (src, e)) from e
        self.stats["copy"] += 1
        self.stats["bytes_copied"] += st.st_size
        return dst

    def place(self, src: str, dst: str) -> str:
        """Make a file reachable under dst: symlink → hard link → (cache) copy."""
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.lexists(dst):
            return dst
        if is_remote(src):
            self.stats["remote"] += 1
        if self.allow_symlinks:
            try:
                os.symlink(os.path.abspath(src), dst)
                if os.path.exists(dst):
                    self.stats["symlink"] += 1
                    return dst
                os.unlink(dst)
            except (OSError, NotImplementedError):
                pass
        try:
            os.link(src, dst)
            self.stats["hardlink"] += 1
            return dst
        except OSError:
            pass
        cached = self._cache_copy(src)
        try:
            os.link(cached, dst)                       # the cache lives in the working directory → usually the same drive
        except OSError:
            shutil.copy2(cached, dst)
        return dst

    def place_set(self, paths: list, folder: str) -> list:
        """Several files into a folder of their own; names without special characters, collisions numbered."""
        out, used = [], set()
        for p in paths:
            n = safe_name(os.path.basename(p))
            if n.lower() in used:
                stem, ext = os.path.splitext(n)
                k = 2
                while ("%s_%d%s" % (stem, k, ext)).lower() in used:
                    k += 1
                n = "%s_%d%s" % (stem, k, ext)
            used.add(n.lower())
            out.append(self.place(p, os.path.join(folder, n)))
        return out


def prepare(run: dict, calib: dict, reference: str | None, jobdir: str, cache_root: str, max_cmdline: int,
            log=None, allow_symlinks: bool | None = None, cmd_len=None) -> Layout:
    """Decide the paths for WBPP. Without need the originals stay untouched (PixInsight reads directly)."""
    log = log or (lambda *_a: None)
    lights = list(run["lights"])
    groups = plan_groups(run, lights)
    grouping = len(groups) > 1
    stg = Stager(jobdir, cache_root, log, allow_symlinks)
    lay = Layout(lights=lights, calib={k: list(v or []) for k, v in calib.items()}, reference=reference,
                 grouping=grouping, groups=groups)
    if run.get("flat_groups") and not grouping:
        n = len([g for g in run.get("flat_groups") or [] if g.get("lights")])
        if n > 1:
            lay.notes.append(tr("Flat groups: all chosen lights use the same flat set – no grouping needed."))
    if len(groups) == 1:                              # only the flats of the remaining group
        lay.calib["flats"] = list(groups[0].flats)
    if grouping:
        new_lights, new_flats = [], []
        for g in groups:
            gdir = os.path.join(stg.base, "%s_%s" % (GROUP_KEYWORD, g.key))
            new_lights += stg.place_set(g.lights, os.path.join(gdir, "L"))
            new_flats += stg.place_set(g.flats, os.path.join(gdir, "F"))
        # keep the order of the selection (for mappings light → original)
        lay.lights, lay.calib["flats"] = new_lights, new_flats
    # special characters in the path: affected sets into folders of their own (the same file only once)
    for kind in ("bias", "darks", "darkflats", "flats"):
        ps = lay.calib.get(kind) or []
        if ps and any(pi_unsafe(p) for p in ps) and not (grouping and kind == "flats"):
            lay.calib[kind] = stg.place_set(ps, os.path.join(stg.base, "%s_%s" % (kind, _key(ps))))
    if not grouping and any(pi_unsafe(p) for p in lay.lights):
        lay.lights = stg.place_set(lay.lights, os.path.join(stg.base, "lights_" + _key(lay.lights)))
    if reference and pi_unsafe(reference):
        lay.reference = stg.place(reference, os.path.join(stg.base, "ref", safe_name(os.path.basename(reference))))
    # command line too long: lights into a folder that contains exactly the selection (→ one dir= argument)
    if cmd_len and cmd_len(lay) > max_cmdline and not grouping:
        lay.lights = stg.place_set(lay.lights, os.path.join(stg.base, "lights_" + _key(lay.lights)))
        lay.notes.append(tr("Very many single files – lights passed through a folder of their own."))
    staged = stg.stats["symlink"] + stg.stats["hardlink"] + stg.stats["copy"] + stg.stats["cached"]
    total = len(lay.lights) + sum(len(v or []) for v in lay.calib.values()) + (1 if lay.reference else 0)
    stg.stats["direct"] = max(0, total - staged)
    lay.stats = stg.stats
    if stg.stats["copy"] and not stg.allow_symlinks:
        lay.notes.append(tr("%d files had to be copied (%.1f GB). With Windows developer mode (Settings → System → For developers) b2stacker links them instead – without a copy.")
                         % (stg.stats["copy"], stg.stats["bytes_copied"] / 1024 ** 3))
    for p in lay.lights + [x for v in lay.calib.values() for x in (v or [])]:
        if pi_unsafe(p):                               # last safeguard before PixInsight
            raise StagingError(tr("Path with special characters could not be replaced: ") + p)
    return lay


