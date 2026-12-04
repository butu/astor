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


LOCK_PX = 0.5          # a shift below 0.5 px between different nights/pier sides is impossible


_SUFFIX = re.compile(r"(_(c|cc|d|r|a|n|cfa))+$", re.I)


def stem(path: str) -> str:
    """Name of an intermediate product → name of the original light (…_0034_c_d_r.xisf → …_0034)."""
    b = os.path.splitext(os.path.basename(path.replace("\\", "/")))[0]
    return _SUFFIX.sub("", b)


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


