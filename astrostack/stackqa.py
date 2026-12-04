"""Finished stacks: correct colour fringes, split into channels, measure quality, create a preview.

Colour fringes: the atmosphere refracts blue more than red (atmospheric dispersion) – the lower the object, the
further apart the colour channels lie. WBPP aligns the colour image as a whole, not each channel separately.
So the mean offset of red and blue relative to green is measured on the stars and shifted back with sub-pixel
accuracy (cubic spline interpolation). For dual-band (Ha/OIII) Ha then lies exactly on OIII.
"""
from __future__ import annotations

import math
import re

import numpy as np

from . import xisf
from .analyze import _stars

FULL = 65535.0
FRINGE_MIN_PX = 0.15        # correct from this offset on
MIN_STARS = 25


# ------------------------------------------------------------------ load / save

def load_master(path: str) -> np.ndarray:
    """First image of an XISF master as (C, H, W) float32 in [0,1]."""
    a = xisf.read_image(path, 0).astype(np.float32)
    if a.max() > 1.5:          # should not happen, but e.g. a UInt16 master
        a = a / FULL
    return a


# ------------------------------------------------------------------ stars / offset

def _lum(img: np.ndarray) -> np.ndarray:
    return img.mean(axis=0) if img.shape[0] > 1 else img[0]


def _bg_noise(L: np.ndarray) -> tuple[float, float]:
    s = L[::4, ::4]
    bg = float(np.median(s))
    # noise from neighbouring pixel differences: insensitive to nebulae and gradients
    a = L[::2, ::2]
    d = (a[:, 1:] - a[:, :-1]).ravel()[::3]
    noise = float(1.4826 * np.median(np.abs(d - np.median(d))) / math.sqrt(2))
    return bg, max(noise, 1e-9)


def star_points(L: np.ndarray, maxn: int = 600) -> tuple[int, np.ndarray]:
    bg, noise = _bg_noise(L)
    n, S = _stars(L * FULL, bg * FULL, noise * FULL, maxn=maxn)
    return n, S


# ------------------------------------------------------------------ key figures

def kpis(img: np.ndarray, pixscale: float | None = None, shifts: dict | None = None) -> dict:
    """Quality figures of a finished stack (linear, before any processing)."""
    L = _lum(img)
    bg, noise = _bg_noise(L)
    n, S = star_points(L, maxn=800)
    H, W = L.shape
    fwhm = float(np.median(S[:, 2])) if len(S) else None
    ecc = float(np.median(S[:, 3])) if len(S) else None
    hfr = _hfr(L, S[:200, :2]) if len(S) else None
    # gradient: background in 8×8 tiles (lower quartile, so that nebulae do not count)
    t = np.array([[np.percentile(L[i * H // 8:(i + 1) * H // 8:4, j * W // 8:(j + 1) * W // 8:4], 25)
                   for j in range(8)] for i in range(8)])
    grad = float((t.max() - t.min()) / max(abs(np.median(t)), 1e-9) * 100)
    sh = shifts or {}
    fringe = max([math.hypot(*sh[k]) for k in ("R", "B") if k in sh], default=None)
    out = dict(
        noise=round(noise * FULL, 3),                 # ADU (16 bit)
        bg=round(bg * FULL, 1),
        snr_bg=round(bg / noise, 1),
        stars=int(n),
        fwhm_px=round(fwhm, 2) if fwhm else None,
        fwhm_as=round(fwhm * pixscale, 2) if (fwhm and pixscale) else None,
        hfr_px=round(hfr, 2) if hfr else None,
        ecc=round(ecc, 3) if ecc is not None else None,
        gradient_pct=round(grad, 1),
        fringe_px=round(fringe, 2) if fringe is not None else None,
        width=int(W), height=int(H), channels=int(img.shape[0]),
    )
    return out


def _hfr(L: np.ndarray, pts: np.ndarray, r: int = 10) -> float | None:
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    vals = []
    H, W = L.shape
    for y, x in pts:
        y, x = int(y), int(x)
        if y < r or x < r or y >= H - r or x >= W - r:
            continue
        w = L[y - r:y + r + 1, x - r:x + r + 1]
        b = np.concatenate([w[0], w[-1], w[1:-1, 0], w[1:-1, -1]])
        c = np.clip(w - np.median(b), 0, None)
        s = c.sum()
        if s <= 0:
            continue
        cy, cx = (c * yy).sum() / s, (c * xx).sum() / s
        rr = np.hypot(yy - cy, xx - cx)
        vals.append((c * rr).sum() / s)
    return float(np.median(vals)) if len(vals) >= 10 else None


# ------------------------------------------------------------------ preview

def stretch(a: np.ndarray, target: float = 0.22) -> np.ndarray:
    """Automatic stretch (MTF like PixInsight STF, shared across all channels)."""
    s = a[..., ::4, ::4] if a.ndim == 3 else a[::4, ::4]
    med = float(np.median(s))
    mad = float(np.median(np.abs(s - med))) * 1.4826
    lo = max(med - 2.8 * mad, float(s.min()))
    x = np.clip((a - lo) / max(1 - lo, 1e-6), 0, 1)
    m = np.clip((med - lo) / max(1 - lo, 1e-6), 1e-6, 1)
    b = m * (target - 1) / ((2 * target - 1) * m - target)
    return np.clip(((b - 1) * x) / ((2 * b - 1) * x - b), 0, 1)


# ------------------------------------------------------------------ whole flow per run


def keywords_of(path: str) -> dict:
    """FITS keywords of an XISF file (without structural ones), for writing derived images with the same header."""
    try:
        xml, _ = xisf._xml(path)
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for name, value in re.findall(r'<FITSKeyword name="([^"]+)" value="([^"]*)"', xml):
        if name not in out and name not in ("HISTORY", "COMMENT", "NAXIS", "NAXIS1", "NAXIS2", "NAXIS3", "BITPIX"):
            out[name] = value.strip().strip("'").strip()
    return out
