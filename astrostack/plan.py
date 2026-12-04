"""Stacking-Plan: Läufe, Kalibrierdaten, Einstellungen mit Begründung, Speicher-/RAM-Bedarf.

Der Plan ist eine JSON-Datei, die der Nutzer anpassen kann, bevor gestartet wird.
"""
from __future__ import annotations

import os
import statistics as st

from .i18n import tr


def _med(vals):
    vals = [v for v in vals if v is not None]
    return st.median(vals) if vals else None


MIN_LIGHTS = 3          # darunter keine Rejection (Satelliten, Hotpixel) – Hinweis im Plan


CHOICE_MAX = 15


def _label(cand: dict, kind: str) -> str:
    st = cand["set"]
    parts = [st["folder"].replace("\\", "/").split("/")[-2] + "/" + st["folder"].replace("\\", "/").split("/")[-1]]
    if st.get("is_master"):
        parts.append("Master: " + os.path.basename(cand["_frames"][0].path) if cand.get("_frames") else "Master")
    if kind == "flats":
        t = (st.get("session") or "")[11:16]
        er = st.get("exposure_range")
        exp = ("%g–%g s" % tuple(er)) if (er and er[1] > er[0] * 1.15) else ("%g s" % st["exposure"] if st.get("exposure") else "")
        parts.append(" ".join(x for x in (((st.get("date") or [""])[0] or "")[:10], t, exp) if x))
        if st.get("sky"):
            parts.append("Himmelsflats")
    elif kind in ("darks", "darkflats") and st.get("exposure"):
        parts.append("%g s" % st["exposure"])
    return " · ".join(p for p in parts if p)


# ---------------------------------------------------------------- Sternerkennung für StarAlignment (Bericht 2 §14)

def _pctl(vals, q):
    v = sorted(x for x in vals if x is not None)
    if not v:
        return None
    k = (len(v) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def light_stats(frames: list[dict]) -> dict | None:
    """Kennzahlen der gewählten Lights aus der Analyse (FWHM in Originalpixeln, Exzentrizität, Sterne)."""
    fw = [f.get("fwhm") for f in frames if f.get("fwhm")]
    if len(fw) < 3:
        return None
    ec = [f.get("ecc") for f in frames if f.get("ecc") is not None]
    ns = [f.get("nstars") for f in frames if f.get("nstars")]
    r = lambda x, d=2: None if x is None else round(float(x), d)          # noqa: E731
    return dict(n=len(fw), fwhm_p10=r(_pctl(fw, .1)), fwhm_med=r(_pctl(fw, .5)), fwhm_p90=r(_pctl(fw, .9)),
                ecc_med=r(_pctl(ec, .5), 3), ecc_p90=r(_pctl(ec, .9), 3), nstars_med=r(_pctl(ns, .5), 0))


SA_DEFAULT_DISTORTION = 0.6         # WBPP-Voreinstellung für maxStarDistortion


def star_detection(stats: dict | None) -> dict | None:
    """StarAlignment-Parameter aus den gemessenen Sternen ableiten – nur wenn die Voreinstellungen nicht passen.

    * maxStarDistortion: StarAlignment verwirft Sterne mit Fläche/umschreibendes Quadrat < Grenze. Ein runder Stern
      hat π/4 ≈ 0,785, ein ovaler 0,785·√(1−e²). Bei e ≈ 0,7 fällt ein Großteil der echten Sterne unter 0,6 – übrig
      bleiben runde Hotpixel. Grenze daher knapp unter dem Wert der ovalsten 10 % (nie über 0,6, nie unter 0,3).
    * minStructureSize, hotPixelFilterRadius, noiseReductionFilterRadius: bei großen Sternen (FWHM > 4 px) winzige
      Strukturen (Hotpixel, Rauschen) nicht als Sterne zählen.
    * structureLayers: groß genug für die Sterne (2^L ≥ 2·FWHM).
    Ergebnis: dict(params=…, why=…, stats=…) oder None (Voreinstellungen passen bzw. keine Messwerte)."""
    import math
    if not stats or not stats.get("fwhm_med"):
        return None
    p, why = {}, []
    e90 = stats.get("ecc_p90")
    if e90 is not None:
        d = 0.785 * math.sqrt(max(0.0, 1 - e90 * e90)) - 0.1
        if d < SA_DEFAULT_DISTORTION - 0.02:
            p["maxStarDistortion"] = round(max(0.3, d), 2)
            why.append(tr("slightly oval stars (eccentricity up to %s)") % ("%.2f" % e90).replace(".", ","))
    fmed, f10, f90 = stats["fwhm_med"], stats.get("fwhm_p10") or stats["fwhm_med"], stats.get("fwhm_p90") or stats["fwhm_med"]
    if fmed > 4:
        p["hotPixelFilterRadius"] = 2
        p["noiseReductionFilterRadius"] = 2 if fmed > 6 else 1
        mss = int((f10 / 2.5) ** 2)
        if mss >= 2:
            p["minStructureSize"] = min(mss, 64)
        why.append(tr("large stars (FWHM %s px)") % ("%.1f" % fmed).replace(".", ","))
    layers = max(5, math.ceil(math.log2(max(2.0, 2 * f90))))
    if layers > 5:
        p["structureLayers"] = min(layers, 8)
    if not p:
        return None
    return dict(params=p, why=tr(" and ").join(why) or tr("adjusted to the measured stars"), stats=stats)
