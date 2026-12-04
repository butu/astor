"""Flow steps with explanation – shared by user interface, CLI and log.

Every step: key, title, icon (name for the user interface), what happens, what it is good for.
"""
from __future__ import annotations

import json
import os

ANALYZE = [
    dict(key="scan", title="Search folders", icon="folder",
         what="All FITS/XISF files are found and their headers read.",
         why="This shows which lights, flats, bias and darks belong together."),
    dict(key="flats", title="Check flats", icon="sun",
         what="Every flat series is measured: brightness per colour channel, colour falloff to the edge, spread.",
         why="Flats that are too bright create colour rings, too few add noise – this should show before stacking."),
    dict(key="measure", title="Measure photos", icon="star",
         what="Every light is checked for star sharpness (FWHM), star shape, star count, background and noise.",
         why="So clouds, blur and tracking errors are detected before they get into the result."),
    dict(key="report", title="Report & plan", icon="doc",
         what="Rating, rig diagnosis and a stacking proposal with reasoning are created.",
         why="Afterwards you decide with all the information what is stacked."),
]

STACK = [
    dict(key="check", title="Prepare", icon="check",
         what="Space, memory, running PixInsight windows and calibration files are checked.",
         why="Prevents crashes in the middle of a run."),
    dict(key="calibrate", title="Calibrate", icon="sliders",
         what="Bias is subtracted and divided by the master flat.",
         why="Removes readout noise patterns, vignetting and dust shadows."),
    dict(key="cosmetic", title="Hotpixel", icon="sparkle",
         what="No darks available: PixInsight (CosmeticCorrection, Auto Detect) replaces single hot and cold pixels.",
         why="Otherwise PixInsight aligns the images on the hot pixels instead of the stars (ghost stars), and without dithering they stay as coloured dots in the stack."),
    dict(key="debayer", title="Debayern", icon="grid",
         what="The camera's colour mosaic becomes a colour image.",
         why="Needed so that the colour channels can be aligned together."),
    dict(key="register", title="Rate & align", icon="target",
         what="Every photo is rated (PSF signal) and laid star by star onto the reference.",
         why="Good photos count more; afterwards all images lie on top of each other to the pixel."),
    dict(key="integrate", title="Normalize & stack", icon="layers",
         what="Brightness gradients are matched, then all photos are averaged with weights, outliers (satellites, aircraft) drop out.",
         why="This creates the low-noise final result."),
    dict(key="finalize", title="Colour fringes & split", icon="palette",
         what="Red and blue are aligned to green; dual-band is split into Ha/OIII or SII/OIII.",
         why="Atmospheric dispersion shifts the colours – without correction coloured star fringes appear."),
    dict(key="quality", title="Measure quality", icon="gauge",
         what="Noise, star sharpness, star shape and gradient of the finished stack are measured.",
         why="So you can see whether the new stack is better than the last one."),
]

BY_KEY = {s["key"]: s for s in ANALYZE + STACK}


def stack_steps(mode: str, osc: bool = True, cosmetic: str | bool = False) -> list[str]:
    """cosmetic: "after" = PixInsight CosmeticCorrection after calibration, "before"/True = own cleaning beforehand."""
    keys = ["check"] + (["cosmetic"] if cosmetic in (True, "before") else []) + ["calibrate"]
    if cosmetic == "after":
        keys.append("cosmetic")
    if osc and mode in ("debayer", "extract"):
        keys.append("debayer")
    keys += ["register", "integrate", "finalize", "quality"]
    return keys


# ------------------------------------------------------------ experience values for the remaining time

def _timing_file(workdir: str) -> str:
    return os.path.join(workdir, "timing.json")


def load_timing(workdir: str) -> dict:
    try:
        return json.load(open(_timing_file(workdir), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def learn_timing(workdir: str, key: str, seconds: float, frames: int):
    """Remember the seconds per frame per step (moving average) – for future remaining-time estimates."""
    if frames <= 0 or seconds <= 0:
        return
    t = load_timing(workdir)
    v = seconds / frames
    t[key] = round(v if key not in t else 0.6 * t[key] + 0.4 * v, 3)
    try:
        os.makedirs(workdir, exist_ok=True)
        json.dump(t, open(_timing_file(workdir), "w", encoding="utf-8"), indent=1)
    except OSError:
        pass
