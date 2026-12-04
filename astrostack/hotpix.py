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

import hashlib
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from astropy.io import fits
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


def clean_file(src: str, dst: str, is_cfa: bool | None = None) -> dict:
    """Write a cleaned FITS file to dst. Returns statistics."""
    with fits.open(src, memmap=False) as hd:
        h = hd[0].header.copy()
        data = hd[0].data
    if data is None or data.ndim != 2:
        raise ValueError("not a 2D raw image: " + src)
    if is_cfa is None:
        is_cfa = bool(h.get("BAYERPAT") or h.get("COLORTYP") or h.get("CFA-PAT"))
    mask, rep = detect(data, is_cfa)
    out = data.copy()
    if np.issubdtype(out.dtype, np.integer):
        info = np.iinfo(out.dtype)
        out[mask] = np.clip(np.rint(rep[mask]), info.min, info.max).astype(out.dtype)
    else:
        out[mask] = rep[mask]
    n = int(mask.sum())
    h.add_history("b2stacker: %d hot/cold pixels replaced (no darks available)" % n)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".tmp"
    for k in ("BZERO", "BSCALE", "BITPIX"):           # astropy sets this according to the data type (uint16 → int16+32768)
        h.remove(k, ignore_missing=True, remove_all=True)
    hdu = fits.PrimaryHDU(out, header=h)
    hdu.writeto(tmp, overwrite=True, output_verify="silentfix")
    os.replace(tmp, dst)
    return {"src": src, "dst": dst, "pixels": n}


def cleaned_path(cache: str, src: str) -> str:
    """Unique target path: a subfolder per source folder, the file name stays (important for matching)."""
    d = hashlib.sha1(os.path.dirname(os.path.abspath(src)).lower().encode("utf-8")).hexdigest()[:10]
    base = os.path.splitext(os.path.basename(src))[0]
    return os.path.join(cache, d, base + ".fits")


def clean_lights(paths: list[str], cache: str, is_cfa: bool | None = None, workers: int = 4,
                 log=lambda *a: None, progress=None, cancel=None) -> tuple[dict, list[dict]]:
    """Clean all lights (already cleaned, up-to-date files are reused).

    → ({original: cleaned}, statistics per file)."""
    mapping: dict[str, str] = {}
    todo = []
    for p in paths:
        q = cleaned_path(cache, p)
        mapping[p] = q
        if not (os.path.exists(q) and os.path.getmtime(q) >= os.path.getmtime(p)):
            todo.append((p, q))
    stats: list[dict] = []
    done = len(paths) - len(todo)
    if progress:
        progress(done, len(paths))

    def one(pq):
        if cancel is not None and cancel.is_set():
            return None
        return clean_file(pq[0], pq[1], is_cfa)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        for r in ex.map(one, todo):
            done += 1
            if r:
                stats.append(r)
            if progress:
                progress(done, len(paths))
    return mapping, stats
