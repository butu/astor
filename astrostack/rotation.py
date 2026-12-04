"""Camera rotation per night – decides whether nights need flats of their own.

Flats record dust and vignetting. If the camera is rotated relative to the telescope (manual or motorised
rotator), dust shadows on the sensor/filter rotate with it – flats of another orientation then no longer fit.
Two sources:

1. Rotator angle in the FITS header (ROTATOR/ROTATANG; NINA also writes it for a manual rotator).
2. Measured rotation of the star field between nights (from the analysis thumbnails).
   A meridian flip rotates the image by 180°, but changes nothing between camera and telescope – hence modulo 180°.
"""
from __future__ import annotations


import numpy as np
from scipy import ndimage as ndi

ROT_TOL_DEG = 2.0          # from this rotation on, nights count as a different camera orientation


def stars_from_thumb(t: np.ndarray, n: int = 60) -> np.ndarray:
    """Brightest stars of a preview image → (N, 3): y, x, flux (subpixel)."""
    t = t.astype(np.float32)
    bg = ndi.median_filter(t, size=9) if t.size < 400_000 else np.median(t)
    d = t - bg
    noise = 1.4826 * np.median(np.abs(d - np.median(d))) + 1e-6
    sm = ndi.gaussian_filter(d, 0.8)
    mx = ndi.maximum_filter(sm, size=5)
    ys, xs = np.nonzero((sm == mx) & (sm > 6 * noise))
    H, W = t.shape
    keep = (ys > 3) & (xs > 3) & (ys < H - 4) & (xs < W - 4)
    ys, xs = ys[keep], xs[keep]
    order = np.argsort(sm[ys, xs])[::-1][:n]
    out = []
    for k in order:
        y, x = ys[k], xs[k]
        w = np.clip(d[y - 2:y + 3, x - 2:x + 3], 0, None)
        s = w.sum()
        if s <= 0:
            continue
        yy, xx = np.mgrid[-2:3, -2:3]
        out.append((y + (w * yy).sum() / s, x + (w * xx).sum() / s, s))
    return np.array(out) if out else np.zeros((0, 3))


def estimate_rotation(a: np.ndarray, b: np.ndarray, len_tol: float = 0.01) -> tuple[float | None, float]:
    """Rotation angle of star list b relative to a (degrees, -180…180) from pair vectors.

    For every star pair in a and b: length and direction. Pairs of equal length (±1 %) agree in their
    direction difference → cluster point = rotation. Robust against shifts (dithering).
    → (angle, confidence 0…1)
    """
    if len(a) < 8 or len(b) < 8:
        return None, 0.0

    def pairs(s):
        i, j = np.triu_indices(len(s), 1)
        dy, dx = s[j, 0] - s[i, 0], s[j, 1] - s[i, 1]
        L = np.hypot(dy, dx)
        ang = np.degrees(np.arctan2(dy, dx))
        m = L > 8
        return L[m], ang[m]
    La, Aa = pairs(a[:, :2])
    Lb, Ab = pairs(b[:, :2])
    order = np.argsort(Lb)
    Lb, Ab = Lb[order], Ab[order]
    diffs = []
    for l, an in zip(La, Aa):
        lo, hi = np.searchsorted(Lb, [l * (1 - len_tol), l * (1 + len_tol)])
        if hi > lo:
            d = (Ab[lo:hi] - an + 180) % 360 - 180
            diffs.extend(d.tolist())
            diffs.extend(((d + 360) % 360 - 180).tolist())   # pair direction is ambiguous (±180°)
    if len(diffs) < 20:
        return None, 0.0
    diffs = np.array(diffs)
    hist, edges = np.histogram(diffs, bins=720, range=(-180, 180))
    hist = np.convolve(hist, [1, 2, 1], mode="same")
    k = int(np.argmax(hist))
    centre = (edges[k] + edges[k + 1]) / 2
    near = diffs[np.abs((diffs - centre + 180) % 360 - 180) < 1.0]
    ang = float(np.median(near)) if len(near) else centre
    second = np.sort(hist)[-6] if len(hist) > 6 else 0
    conf = float(1 - second / max(hist[k], 1))
    return ang, round(conf, 2)


