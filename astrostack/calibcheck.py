"""Kalibrierdaten prüfen und den Lights zuordnen.

Lehren aus vdB 131 (siehe docs/ERKENNTNISSE.md):
  * Flats zu hell (hellster Kanal > ~48k ADU) → Grün wird nichtlinear gestaucht → runder Farbring.
  * Auslesemodus/Gain/Offset müssen bei Lights, Flats, Bias, Darks identisch sein.
  * Gemischte Serien in einem Ordner (andere Belichtung/Helligkeit) nicht zusammenwerfen.
  * Jeder Filter braucht eigene Flats.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import imageio
from .i18n import tr

LEVEL = "level"  # good | info | warning | critical


@dataclass
class Thresholds:
    flat_bright_warn: float = 0.66     # Anteil am Vollausschlag (~43k ADU)
    flat_bright_crit: float = 0.73     # ~48k ADU: Knick bei IMX571/ToupTek
    flat_dark_warn: float = 0.06       # dunkelster Kanal am Rand < ~4k ADU → verrauscht
    color_falloff_warn: float = 2.0    # % Farbabfall Mitte→Rand
    color_falloff_crit: float = 4.0
    series_spread_warn: float = 3.0    # % Helligkeitsstreuung innerhalb eines Satzes
    rot_tol: float = 2.0               # Grad
    focus_tol: float = 60.0            # Schritte
    flat_max_age_days: int = 60
    flat_min_frames: int = 5           # darunter unbrauchbar (Rauschen des Master-Flats)
    flat_good_frames: int = 15
    dark_temp_tol: float = 2.0
    sample_frames: int = 12            # pro Satz höchstens so viele Frames vermessen


@dataclass
class Finding:
    level: str
    title: str
    text: str
    ref: str = ""

    def to_dict(self):
        return dict(level=self.level, title=self.title, text=self.text, ref=self.ref)


# ----------------------------------------------------------------------------- Flats

def flat_frame_stats(path: str, bayer: str | None, data: bytes | None = None) -> dict:
    a = imageio.load(path, data)
    if a.ndim == 3:                                 # bereits debayerter Master (3 Kanäle)
        ch = {"R": a[0], "G": a[1], "B": a[2]} if a.shape[0] == 3 else {"L": a[0]}
        a = a.mean(axis=0)
    else:
        ch = imageio.split_cfa(a, bayer)
    any_ch = next(iter(ch.values()))
    r = imageio.radius_map(any_ch.shape, 4)
    c, e = r < 0.15, r > 0.85
    out = {}
    for k, v in ch.items():
        s = v[::4, ::4]
        out[k] = dict(center=float(np.median(s[c])), edge=float(np.median(s[e])), p999=float(np.percentile(s, 99.9)))
    res = dict(path=path, channels=out,
               brightest=max(v["center"] for v in out.values()),
               peak=max(v["p999"] for v in out.values()),
               darkest_edge=min(v["edge"] for v in out.values()),
               mean=float(a.mean()))
    if "G" in out:
        g = out["G"]
        for k in ("R", "B"):
            res["falloff_" + k] = ((out[k]["edge"] / g["edge"]) / (out[k]["center"] / g["center"]) - 1) * 100
        res["vignetting"] = g["edge"] / g["center"]
    else:
        res["vignetting"] = out["L"]["edge"] / out["L"]["center"]
    return res


def check_flat_set(cs, th: Thresholds, stats_cache: dict | None = None) -> dict:
    """Vermisst (Stichprobe der) Frames eines Flat-Satzes und bewertet ihn."""
    frames = [f for f in cs.frames if not f.excluded]
    if not frames:
        return dict(verdict="critical", findings=[Finding("critical", tr("Empty set"), tr("All frames excluded")).to_dict()])
    step = max(1, len(frames) // th.sample_frames)
    sample = frames[::step][: th.sample_frames]
    stats = []
    for f in sample:
        key = f.path
        if stats_cache is not None and key in stats_cache:
            stats.append(stats_cache[key])
            continue
        try:
            s = flat_frame_stats(f.path, f.bayer)
        except Exception as ex:  # defekte Datei
            s = dict(path=f.path, error=str(ex))
        stats.append(s)
        if stats_cache is not None:
            stats_cache[key] = s
    ok = [s for s in stats if "error" not in s]
    fs: list[Finding] = []
    if not ok:
        return dict(verdict="critical", frames=stats, findings=[Finding("critical", tr("Flats not readable"), "").to_dict()])
    fsc = imageio.FULL_SCALE
    peak = max(s["peak"] for s in ok)
    bright = float(np.median([s["brightest"] for s in ok]))
    dark_edge = min(s["darkest_edge"] for s in ok)
    if peak > th.flat_bright_crit * fsc:
        fs.append(Finding("critical", "Flats zu hell",
                          tr("The brightest channel reaches %.0fk ADU (knee at ~%.0fk). The channel is compressed → round colour ring in the stack. Capture new flats with a target of about 35 %%.") % (peak / 1000, th.flat_bright_crit * fsc / 1000)))
    elif peak > th.flat_bright_warn * fsc:
        fs.append(Finding("warning", tr("Flats just below the knee"),
                          tr("Brightest channel %.0fk ADU – usable, but better stay below %.0fk.") % (peak / 1000, th.flat_bright_warn * fsc / 1000)))
    if dark_edge < th.flat_dark_warn * fsc:
        fs.append(Finding("warning", tr("Flats very dark at the edge"),
                          tr("Darkest channel at the edge only %.1fk ADU – capture more frames or expose a little brighter.") % (dark_edge / 1000)))
    fall = []
    for k in ("falloff_R", "falloff_B"):
        vals = [s[k] for s in ok if k in s]
        if vals:
            fall.append((k[-1], float(np.median(vals))))
    worst = max((abs(v) for _, v in fall), default=0)
    if fall and worst > th.color_falloff_crit:
        fs.append(Finding("critical", tr("Strong colour falloff in the flat"),
                          tr("Centre→edge: ") + ", ".join("%s %+.1f %%" % (k, v) for k, v in fall) + tr(". Typical for flats that are too bright or for stray light.")))
    elif fall and worst > th.color_falloff_warn:
        fs.append(Finding("warning", tr("Colour falloff in the flat"),
                          tr("Centre→edge: ") + ", ".join("%s %+.1f %%" % (k, v) for k, v in fall) + "."))
    spread = float(np.std([s["brightest"] for s in ok]) / max(bright, 1) * 100)
    if spread > th.series_spread_warn:
        fs.append(Finding("warning", tr("Brightness varies within the set"),
                          tr("Spread %.1f %% – probably mixed series or the panel was not warmed up.") % spread))
    if not fs:
        fs.append(Finding("good", tr("Flats OK"),
                          tr("Brightest channel %.1fk ADU, colour falloff %s, spread %.1f %%.") % (
                              bright / 1000, ", ".join("%s %+.1f %%" % (k, v) for k, v in fall) or "–", spread)))
    verdict = "critical" if any(f.level == "critical" for f in fs) else "warning" if any(f.level == "warning" for f in fs) else "good"
    return dict(verdict=verdict, brightest=bright, peak=peak, darkest_edge=dark_edge, falloff=dict(fall), spread=spread,
                frames=stats, findings=[f.to_dict() for f in fs])


# ----------------------------------------------------------------------------- Zuordnung


def public(obj):
    """Entfernt interne Schlüssel (``_frames``) für die JSON-Ausgabe."""
    if isinstance(obj, dict):
        return {k: public(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, list):
        return [public(v) for v in obj]
    return obj
