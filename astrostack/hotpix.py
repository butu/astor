"""Hot pixel removal before stacking (when no matching darks are available).

Why (NGC 1999, 2026-11-01): without darks and without dithering, ~4,500 hot pixels per 600 s frame always sit at the
same sensor positions. StarAlignment took these hot pixels for stars and registered the frames on the *sensor*
instead of the sky (shift 0.00 px, rotation 0.00° – even for the frames after the meridian flip, which are really
rotated by 180°). Result: a ghost copy of the bright stars, rotated by 180°, in the stack.

Method (like CosmeticCorrection "Auto detect", but Bayer-aware):
  * per colour plane of the Bayer pattern: deviation of each pixel from the median of its 8 same-colour neighbours
  * hot pixel = deviation > K·σ AND all 8 direct neighbours (any colour) nearly inconspicuous
    (a star is always several pixels wide, a hot pixel is not)
  * replaced by the median of the same-colour neighbours. The header is kept (+ HISTORY).
"""
from __future__ import annotations


import numpy as np
from scipy import ndimage as ndi

K_SIGMA = 6.0          # threshold above the noise
ISOLATION = 0.25       # neighbours may have at most 25 % of the hot pixel deviation
COLD_SIGMA = 8.0       # cold (dead) pixels


def _planes(is_cfa: bool):
    return [(0, 0), (0, 1), (1, 0), (1, 1)] if is_cfa else [(0, 0)]


def detect(data: np.ndarray, is_cfa: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """→ (mask of hot/cold pixels, replacement values)."""
    d = data.astype(np.float32)
    step = 2 if is_cfa else 1
    resid = np.zeros_like(d)
    med = np.zeros_like(d)
    sig = np.zeros_like(d)
    for oy, ox in _planes(is_cfa):
        p = d[oy::step, ox::step]
        m = ndi.median_filter(p, size=3, mode="reflect")
        r = p - m
        s = 1.4826 * float(np.median(np.abs(r[::4, ::4] - np.median(r[::4, ::4])))) or 1.0
        resid[oy::step, ox::step] = r
        med[oy::step, ox::step] = m
        sig[oy::step, ox::step] = s
    # direct neighbours (all colours) without the pixel itself
    fp = np.ones((3, 3), bool)
    fp[1, 1] = False
    nmax = ndi.maximum_filter(resid, footprint=fp, mode="reflect")
    hot = (resid > K_SIGMA * sig) & (nmax < ISOLATION * resid)
    nmin = ndi.minimum_filter(resid, footprint=fp, mode="reflect")
    cold = (resid < -COLD_SIGMA * sig) & (nmin > ISOLATION * resid)
    return hot | cold, med


