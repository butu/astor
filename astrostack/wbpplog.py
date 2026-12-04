"""Evaluate the WBPP log – above all: did registration (StarAlignment) get every frame right?

Background (NGC 1999, 2026-11-01): StarAlignment reported “Registration successful” for a completely normal
frame, although RANSAC only found 18 of 527 star pairs (inliers 3 %, scale 0.953 – physically impossible). The
distortion correction then bent the image wildly; bright stars ended up in another corner. Pixel rejection
removed the star cores, halos and spikes stayed → dark “holes” with spikes in the stack.
WBPP itself does not abort in such a case – so we check the log ourselves.
"""
from __future__ import annotations

import glob
import os
import re
from .i18n import tr

# limits: good frames have scale 0.999–1.001 (same optics!), quality > 0.7, inliers > 0.3
SCALE_TOL = 0.01
MIN_INLIERS = 0.05
MIN_QUALITY = 0.40

_NUM = r"([-+]?\d+(?:\.\d+)?)"
_PATTERNS = {
    "matches": re.compile(r"(\d+) star pair matches in \d+ RANSAC"),
    "inliers": re.compile(r"Inliers\s*:\s*" + _NUM),
    "quality": re.compile(r"Quality\s*:\s*" + _NUM),
    "rotation": re.compile(r"rotation\s*:\s*" + _NUM + r"\s*deg"),
    "scale": re.compile(r"\bscale\s*:\s*" + _NUM),
    "tx": re.compile(r"translation_x\s*:\s*" + _NUM),
    "ty": re.compile(r"translation_y\s*:\s*" + _NUM),
}
_LOAD = re.compile(r"\* Loading target file: (.+?)\s*$")
_REF = re.compile(r"^Reference image: (.+?)\s*$")
_FAIL = re.compile(r"(Unable to find an initial set of putative star pair matches|Registration failed|"
                   r"\*\*\* Error.*StarAlignment)", re.I)


def newest_log(logdir: str) -> str | None:
    files = [f for f in glob.glob(os.path.join(logdir, "*.log")) if os.path.isfile(f)]
    return max(files, key=os.path.getmtime) if files else None


def registrations(text: str) -> list[dict]:
    """Key figures per registered frame from the StarAlignment part of the WBPP log."""
    out: list[dict] = []
    cur: dict | None = None
    in_sa = False
    for raw in text.splitlines():
        line = re.sub(r"^\[[^\]]*\]\s?", "", raw)        # drop the timestamp
        if "Begin registration of light frames" in line:
            in_sa = True
            continue
        if not in_sa:
            continue
        m = _REF.search(line)
        if m and not any(r.get("reference") for r in out):
            out.append({"reference": m.group(1).strip()})
            continue
        if "===== StarAlignment:" in line or "End registration of light frames" in line:
            break
        m = _LOAD.search(line)
        if m:
            cur = {"file": m.group(1).strip()}
            out.append(cur)
            continue
        if cur is None:
            continue
        if "matches" not in cur:
            m = _PATTERNS["matches"].search(line)
            if m:
                cur["matches"] = int(m.group(1))
                continue
        for k in ("inliers", "quality", "rotation", "scale", "tx", "ty"):
            if k not in cur:
                m = _PATTERNS[k].search(line)
                if m:
                    cur[k] = float(m.group(1))
                    break
        if _FAIL.search(line):
            cur["failed"] = True
        if "Registration successful" in line:
            cur["ok"] = True
    return [r for r in out if r.get("reference") or "scale" in r or r.get("failed")]


def reference_of(regs: list[dict]) -> str | None:
    for r in regs:
        if r.get("reference"):
            return r["reference"]
    return None


LOCK_PX = 0.5          # a shift below 0.5 px between different nights/pier sides is impossible


def judge(regs: list[dict], info: dict | None = None) -> list[dict]:
    """Suspicious registrations with a reason. Empty list = everything plausible.

    info: {stem (lower case): {"night": …, "pier": …}} of the original lights – this detects when StarAlignment
    aligned the images on the sensor (hot pixels) instead of the sky: images from another night or from the other
    pier side then lie “perfectly” (0.0 px, 0.0°) on the reference. → lock=True."""
    bad = []
    ref = reference_of(regs)
    rinfo = (info or {}).get(stem(ref).lower()) if ref else None
    for r in regs:
        if r.get("reference"):
            continue
        why = []
        lock = False
        fi = (info or {}).get(stem(r["file"]).lower())
        if rinfo and fi and stem(r["file"]).lower() != stem(ref).lower() and r.get("scale") is not None:
            t = ((r.get("tx") or 0) ** 2 + (r.get("ty") or 0) ** 2) ** 0.5
            other = []
            if fi.get("night") and rinfo.get("night") and fi["night"] != rinfo["night"]:
                other.append(tr("other night"))
            if fi.get("pier") and rinfo.get("pier") and fi["pier"] != rinfo["pier"]:
                other.append(tr("other pier side"))
            if other and t < LOCK_PX and abs(r.get("rotation") or 0) < 1:
                lock = True
                why.append(tr("aligned on the sensor instead of the stars (%s, still %.2f px / %.2f°)") % (
                    " + ".join(other), t, r.get("rotation") or 0))
        if r.get("failed") and not r.get("ok"):
            why.append(tr("not registered"))
        sc = r.get("scale")
        if sc is not None and abs(sc - 1) > SCALE_TOL:
            why.append(tr("scale %.3f instead of 1.000") % sc)
        if r.get("inliers") is not None and r["inliers"] < MIN_INLIERS:
            why.append(tr("only %.0f %% matching stars") % (100 * r["inliers"]))
        if r.get("quality") is not None and r["quality"] < MIN_QUALITY:
            why.append(tr("quality %.2f") % r["quality"])
        if why:
            bad.append(dict(r, why=why, lock=lock))
    return bad


def check_registration(outdir: str, info: dict | None = None) -> dict:
    """Check the log of the latest WBPP run in <outdir>/logs."""
    log = newest_log(os.path.join(outdir, "logs"))
    if not log:
        return {"log": None, "frames": 0, "bad": []}
    try:
        text = open(log, encoding="utf-8", errors="replace").read()
    except OSError:
        return {"log": log, "frames": 0, "bad": []}
    regs = registrations(text)
    frames = [r for r in regs if not r.get("reference")]
    return {"log": log, "frames": len(frames), "bad": judge(regs, info), "regs": frames, "reference": reference_of(regs)}


_SUFFIX = re.compile(r"(_(c|cc|d|r|a|n|cfa))+$", re.I)


def stem(path: str) -> str:
    """Name of an intermediate product → name of the original light (…_0034_c_d_r.xisf → …_0034)."""
    b = os.path.splitext(os.path.basename(path.replace("\\", "/")))[0]
    return _SUFFIX.sub("", b)


def light_info(lights: list[str]) -> dict:
    """{stem: {night, pier}} from the FITS headers of the original lights (headers only, fast)."""
    from .fitsmeta import read_meta
    out = {}
    for p in lights:
        try:
            m = read_meta(p)
        except Exception:  # noqa: BLE001
            continue
        pier = (m.pier_side or "").strip().lower() or None
        out[stem(p).lower()] = {"night": m.night, "pier": pier}
    return out


def map_to_lights(bad: list[dict], lights: list[str]) -> list[str]:
    """Assign suspicious WBPP files to the original lights of the plan."""
    by = {}
    for p in lights:
        by.setdefault(stem(p).lower(), p)
        b = os.path.splitext(os.path.basename(p))[0].lower()
        by.setdefault(b, p)
    out = []
    for r in bad:
        s = stem(r["file"]).lower()
        p = by.get(s)
        if p is None:                                    # staged copies carry a prefix (e.g. 0294b169_name)
            for k, v in by.items():
                if s.endswith("_" + k) or s.endswith(k):
                    p = v
                    break
        if p and p not in out:
            out.append(p)
    return out


# ---------------------------------------------------------------- make errors understandable

_CAUSES = [
    # (pattern, severity, text) – the text may use {n}, {kind}, {path} from the match
    (re.compile(r"Canceled: Integration \[(Bias|Dark|Flat|Dark ?flat)[^\]]*frames = (\d+)", re.I), "error",
     "PixInsight could not create a master {kind} (only {n} {kind} image{pl}). The file is probably already a finished master (e.g. from Astro Pixel Processor) or calibration images are missing – check the calibration data."),
    (re.compile(r"Numeric parameter value out of range: ([-\d.]+?)\.? Valid range", re.I), "error",
     "PixInsight rejected a parameter value ({path} is outside the valid range) – this is a bug in b2stacker, please report it."),
    (re.compile(r"Registration failed[: ]*(.*)$", re.I | re.M), "error",
     "Aligning (registering) the lights failed."),
    (re.compile(r"No active frames to be integrated", re.I), "error",
     "After alignment no light was left for integration – no stack was created."),
    (re.compile(r"^(?:(?!Diagnostics).)*\*\*\* Error[^\n]*Cannot create files with a path longer than (\d+) characters", re.I | re.M), "error",
     "Windows only allows paths up to {n} characters. Enable long paths in Windows (LongPathsEnabled) or choose a shorter working directory (e.g. D:\\b2)."),
    (re.compile(r"Pipeline builder script failed.*?(TypeError|Error)[: ]*(.*)$", re.I | re.M), "warning",
     "The hot pixel correction in PixInsight failed (the pipeline script does not fit this WBPP version)."),
    (re.compile(r"Cosmetic Correction requires a master dark", re.I), "warning",
     "PixInsight's hot pixel correction needs a master dark."),
    (re.compile(r"(?:File|Directory) not found:\s*(.+)$", re.I | re.M), "error",
     "PixInsight cannot find a file: {path} – is the drive reachable?"),
    (re.compile(r"(\w+)\.(\w+)\(\): Invalid argument type: numeric value expected", re.I), "error",
     "A setting ({path}) was passed to PixInsight as text instead of a number – a bug in b2stacker, not in your data. Please update b2stacker and stack again."),
    (re.compile(r"Invalid argument(?! type: numeric value expected)", re.I), "error",
     "PixInsight did not understand an argument (special characters in the path?)."),
    (re.compile(r"Flat frames not calibrated", re.I), "error",
     "The flats could not be calibrated because a master bias or dark flat is missing."),
    (re.compile(r"Light frames not calibrated", re.I), "error",
     "The lights could not be calibrated because a master (bias/dark/flat) is missing."),
    (re.compile(r"No frames to be measured|(\d+) frame\(s\) excluded", re.I), "error",
     "No light was left for integration."),
]
# real errors during the run → red message. WBPP's pre-run diagnosis (“Problems found before the execution”,
# “Diagnostics: …”) is only a note: it checks e.g. the Windows setting for long paths, not the paths
# of this run.
ALERT = re.compile(r"(!!! Error|\*\*\* Error|\*\*\* Failed|\*\* Canceled|Pipeline builder script failed)", re.I)
HINT = re.compile(r"(Problems found before the execution|Diagnostics:)", re.I)
LONGPATH_HINT = re.compile(r"Diagnostics:.*path longer than (\d+)", re.I)


def classify(line: str) -> str | None:
    """WBPP line → "alert" | "hint" | None. Diagnostic lines are never an alert."""
    if HINT.search(line):
        return "hint"
    if ALERT.search(line):
        return "alert"
    return None


def diagnose_text(text: str) -> list[dict]:
    """Known WBPP errors → understandable causes (order = importance, without duplicates)."""
    out, seen = [], set()
    for rx, level, msg in _CAUSES:
        m = rx.search(text)
        if not m:
            continue
        g = m.groups()
        kind = (g[0] or "").replace("Dark flat", "Dark-Flat").replace("Darkflat", "Dark-Flat").capitalize() if g else ""
        n = next((x for x in g if x and x.isdigit()), "") if g else ""
        from .i18n import language
        pl = "" if n == "1" else ("er" if language() == "de" else "s")
        txt = tr(msg).format(n=n, kind=kind, pl=pl, path=(g[-1] if g else "").strip())
        if txt not in seen:
            seen.add(txt)
            out.append(dict(level=level, text=txt, line=m.group(0)[:200]))
    return out


def diagnose(outdir: str) -> list[dict]:
    log = newest_log(os.path.join(outdir, "logs"))
    if not log:
        return []
    try:
        return diagnose_text(open(log, encoding="utf-8", errors="replace").read())
    except OSError:
        return []


# ---------------------------------------------------------------- live progress from the WBPP log

_BEGIN_INT = re.compile(r"\* Begin integration of (Bias|Dark|Flat|Dark ?flat|Light)[^\n]*frames", re.I)
_WRITE_MASTER = re.compile(r"\* Writing master (Bias|Dark|Flat|Dark ?flat|Light)[^\n]*frame", re.I)
_CAL_FRAME = re.compile(r"Calibration frame (\d+)\s*:\s*(.+?)\s*--->\s*(.+)$", re.I)
_KIND_DE = {"bias": "Bias", "dark": "Dark", "flat": "Flat", "darkflat": "Dark-Flat", "light": "Light"}


def _k(word: str) -> str:
    return word.lower().replace(" ", "").replace("-", "")


class CalibTracker:
    """Reads the lines b2stacker follows anyway and turns them into sub-steps of calibration:
    create master bias/dark/flat, calibrate flats (n/N), calibrate lights (n/N)."""

    def __init__(self, n_lights: int, n_flats: int = 0):
        self.n_lights, self.n_flats = n_lights, n_flats
        self.subs: list[dict] = []
        self._cal = {"flat": set(), "light": set()}

    def _sub(self, key, title, total=0):
        for s in self.subs:
            if s["key"] == key:
                return s
        for s in self.subs:                       # a new sub-step ends the previous one
            if s["state"] == "now":
                s["state"] = "done"
        s = dict(key=key, title=title, state="now", done=0, total=total)
        self.subs.append(s)
        return s

    def feed(self, line: str) -> None:
        m = _BEGIN_INT.search(line)
        if m and _k(m.group(1)) != "light":
            k = _k(m.group(1))
            self._sub("master_" + k, tr("Create master %s") % _KIND_DE.get(k, k))
            return
        m = _WRITE_MASTER.search(line)
        if m and _k(m.group(1)) != "light":
            s = self._sub("master_" + _k(m.group(1)), tr("Create master %s") % _KIND_DE.get(_k(m.group(1)), ""))
            s["state"] = "done"
            return
        m = _CAL_FRAME.search(line)
        if m:
            src, dst = m.group(2), m.group(3)
            low = (dst + " " + src).replace("\\", "/").lower()
            kind = "flat" if ("/calibrated/flat" in low or "/flats_" in low or "/f/" in low or
                              "/flat" in os.path.dirname(src.replace("\\", "/")).lower()) else "light"
            if "/calibrated/light" in low:
                kind = "light"
            if kind == "flat":
                s = self._sub("cal_flat", tr("Calibrate flats"), self.n_flats)
            else:
                s = self._sub("cal_light", tr("Calibrate lights"), self.n_lights)
            self._cal[kind].add(m.group(1))
            s["done"] = len(self._cal[kind])
            if s["total"] and s["done"] >= s["total"]:
                s["state"] = "done"

    @property
    def lights_done(self) -> int:
        return len(self._cal["light"])

    def as_list(self) -> list[dict]:
        return [dict(s) for s in self.subs]


def hint_text(line: str, max_path: int | None = None) -> str:
    """WBPP's pre-run diagnosis → short note."""
    m = LONGPATH_HINT.search(line)
    if m:
        lim = int(m.group(1))
        if max_path:
            return (tr("The Windows setting “long paths” is off. For this run %s (longest path about %d of %d characters).")
                    % (tr("not critical") if max_path < lim - 10 else tr("tight"), max_path, lim))
        return tr("The Windows setting “long paths” is off (paths up to %d characters).") % lim
    txt = re.sub(r"^\W*(\[[^\]]*\]\s*)?\**\s*Warning:\s*", "", line).strip()
    return tr("Note from PixInsight: ") + txt
