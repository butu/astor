"""Bearbeitungs-Checkliste nach dem Stacken – Reihenfolge für PixInsight (mit RC-Astro-Werkzeugen).

Grundregel: Alles, was das Bild „misst“ (Verläufe, Farbe, Schärfe, Rauschen), passiert LINEAR – also vor dem
Strecken. Erst danach wird gestreckt und gestaltet. Die Schlüssel sind stabil, damit abgehakte Punkte auch mit
neuen Programmversionen erhalten bleiben.
"""
from __future__ import annotations

_COMMON_LINEAR = [
    dict(key="inspect", phase="linear", title="View the result", tool="STF (auto stretch)",
         why="Check briefly: colour rings, dust donuts, edges, satellite remnants? Errors here cannot be processed away later."),
    dict(key="crop", phase="linear", title="Crop the edges", tool="DynamicCrop",
         why="Dithering leaves ragged edges. With several masters use the same crop (drag the process icon onto all of them)."),
    dict(key="gradient", phase="linear", title="Remove gradients", tool="GraXpert or DBE",
         why="Light pollution and the moon create brightness gradients. Remove them before colour calibration, otherwise the calibration is wrong."),
]

_RGB_LINEAR = [
    dict(key="solve", phase="linear", title="Astrometry", tool="ImageSolver",
         why="Assigns each star its position – required for colour calibration with a star catalogue."),
    dict(key="bxt_correct", phase="linear", title="Correct stars", tool="BlurXTerminator – Correct only",
         why="Corrects remaining star deformation and colour fringes without sharpening."),
    dict(key="spcc", phase="linear", title="Farbkalibrierung", tool="SPCC",
         why="Colours from real star spectra – gives natural, neutral colours."),
]

_SHARP_NOISE = [
    dict(key="bxt", phase="linear", title="Sharpen", tool="BlurXTerminator",
         why="Deconvolution only works properly on linear data. Shrink stars a little, sharpen nebulae moderately."),
    dict(key="nxt", phase="linear", title="Denoise (lightly)", tool="NoiseXTerminator",
         why="Denoise gently while linear (about 0.5–0.7). Stronger only after stretching, if needed."),
]

_DUAL = [
    dict(key="combine_hoo", phase="linear", title="Colour image from Ha and OIII", tool="PixelMath (R=Ha, G=OIII, B=OIII)",
         why="HOO blend. First match OIII to Ha with LinearFit so that both channels are similarly bright."),
]

_MIX = [
    dict(key="nb_into_rgb", phase="linear", title="Blend Ha into RGB (optional)", tool="NBRGBCombination / PixelMath",
         why="Brings Ha structures into the colour image without distorting the star colours."),
]

_NONLINEAR = [
    dict(key="stretch", phase="nonlinear", title="Stretch", tool="GHS oder Statistical Stretch",
         why="Makes the linear image visible. From here on the image is no longer linear."),
    dict(key="sxt", phase="nonlinear", title="Separate stars", tool="StarXTerminator",
         why="Process nebula and stars separately – contrast in the nebula without bloating the stars."),
    dict(key="starless", phase="nonlinear", title="Shape the nebula", tool="Curves, LHE/MLT, saturation",
         why="Contrast, colour and structure in the starless image."),
    dict(key="stars", phase="nonlinear", title="Stars back", tool="PixelMath (Screen)",
         why="Blend the stars back in subtly: ~((~starless)*(~stars))."),
    dict(key="export", phase="nonlinear", title="Export", tool="Save as TIFF/JPG",
         why="For the web sRGB JPG, for print 16-bit TIFF. Keep the XISF processing."),
]


def items(outputs: list[str]) -> list[dict]:
    """Checkliste passend zu den vorhandenen Ergebnissen (z. B. ["RGB"], ["Ha","OIII"], ["RGB","Ha","OIII"])."""
    outs = {o.upper() for o in outputs}
    has_rgb = bool(outs & {"RGB", "L", "R", "G", "B"}) or not outs
    has_nb = bool(outs & {"HA", "OIII", "SII"})
    lst = list(_COMMON_LINEAR)
    if has_rgb:
        lst += _RGB_LINEAR
    lst += _SHARP_NOISE
    if has_nb and not has_rgb:
        lst += _DUAL
    if has_nb and has_rgb:
        lst += _DUAL + _MIX
    lst += _NONLINEAR
    from .i18n import tr
    return [dict(x, title=tr(x["title"]), tool=tr(x["tool"]), why=tr(x["why"])) for x in lst]


def outputs_for(label: str) -> list[str]:
    """Lauf-Name → Ergebnisse für die Checkliste: „HaO3“ (Dualband) → Ha + OIII, „RGB“ → RGB, „L“ → L …"""
    u = (label or "").upper().replace(" ", "")
    if u in ("SHO", "HSO", "HOO", "OHS"):
        return ["Ha", "OIII"] + (["SII"] if "S" in u else [])
    out = []
    if "HA" in u:
        out.append("Ha")
    if "O3" in u or "OIII" in u:
        out.append("OIII")
    if "S2" in u or "SII" in u:
        out.append("SII")
    rest = u
    for k in ("HAO3", "HA", "OIII", "O3", "SII", "S2"):
        rest = rest.replace(k, "")
    if not out or rest in ("RGB", "L", "R", "G", "B", "LRGB"):
        out.append(rest or "RGB")
    return out
