"""Frame-Vermessung in einem Durchgang: Qualität (FWHM, Exzentrizität, Sterne, Hintergrund, Rauschen,
Gradient, Farbverhältnisse) + Rig-Daten (Sternform im 3×3-Feld, Richtungskohärenz, radial/tangential)
+ Mond (Phase, Höhe) + Vorschau-Thumbnail.

FWHM wird in **nativen Pixeln** gespeichert (bei Farbkameras aus Superpixeln ×2 umgerechnet).
Sternformen werden mit lokalem Hintergrund pro Stern gemessen (Nebel verfälscht sonst die Größe).
"""
from __future__ import annotations

import json
import warnings

import numpy as np
from scipy import ndimage as ndi

from . import catalog, imageio
from . import fitsmeta as fm
from .i18n import tr

warnings.filterwarnings("ignore")

COLS = ["path", "night", "excluded", "filter", "filter_kind", "date_obs", "exp", "gain", "offset", "readout", "temp",
        "settemp", "alt", "airmass", "hum", "ambtemp", "dewpoint", "wind", "focpos", "foctemp", "rot", "pier",
        "pixscale", "hfr_name", "moon_illum", "moon_alt",
        "bg", "noise", "snr_proxy", "nstars", "fwhm", "ecc", "grad", "r_g", "b_g", "p001", "sat_frac",
        "fwhm_c", "fwhm_corner", "tiles_fwhm", "tiles_ecc", "tiles_ang", "tiles_n", "coherence", "coh_angle", "radial",
        "star_algo", "file_sig", "sha256", "metrics_ver"]
# Only these pixel-derived columns are cached; context columns are always rebuilt from the current meta.
METRIC_COLS = ["bg", "noise", "snr_proxy", "nstars", "fwhm", "ecc", "grad", "r_g", "b_g", "p001", "sat_frac",
               "fwhm_c", "fwhm_corner", "tiles_fwhm", "tiles_ecc", "tiles_ang", "tiles_n", "coherence", "coh_angle",
               "radial", "moon_illum", "moon_alt", "star_algo"]
# 2 = Satelliten-/Flugzeugspuren werden aus der Sternmessung herausgerechnet (0.9.3)
STAR_ALGO = 2
ERRORS_FILE = "measure_errors.json"


def moon_info(meta) -> tuple:
    try:
        from astropy.coordinates import AltAz, EarthLocation, get_body
        from astropy.time import Time
        from astropy.utils import iers
        import astropy.units as u
        iers.conf.auto_download = False
        if not (meta.date_obs and meta.site_lat is not None and meta.site_lon is not None):
            return None, None
        t = Time(meta.date_obs[:23])
        loc = EarthLocation(lat=meta.site_lat * u.deg, lon=meta.site_lon * u.deg, height=(meta.site_elev or 0) * u.m)
        moon, sun = get_body("moon", t, loc), get_body("sun", t, loc)
        illum = (1 - np.cos(sun.separation(moon).rad)) / 2
        alt = moon.transform_to(AltAz(obstime=t, location=loc)).alt.deg
        return round(float(illum) * 100, 1), round(float(alt), 1)
    except Exception:
        return None, None


def _stars(L, bg, noise, maxn=1500):
    sm = ndi.gaussian_filter(L - bg, 1.0)
    mx = ndi.maximum_filter(sm, size=9)
    ys, xs = np.nonzero((sm == mx) & (sm > 8 * noise))
    hh, ww = L.shape
    m = (ys > 10) & (xs > 10) & (ys < hh - 10) & (xs < ww - 10)
    ys, xs = ys[m], xs[m]
    nstars = len(ys)
    order = np.argsort(sm[ys, xs])[::-1][:maxn]
    yy, xx = np.mgrid[-7:8, -7:8]
    out = []
    for k in order:
        y, x = ys[k], xs[k]
        raw = L[y - 7:y + 8, x - 7:x + 8]
        if raw.max() > 60000:
            continue
        border = np.concatenate([raw[0], raw[-1], raw[1:-1, 0], raw[1:-1, -1]])
        lbg = np.median(border)
        lsd = 1.4826 * np.median(np.abs(border - lbg))
        thr = max(lsd, noise * 0.5)
        cut = raw - lbg
        if cut.max() < 15 * thr:
            continue
        c = np.where(cut > 2 * thr, cut, 0)
        s = c.sum()
        if s <= 0:
            continue
        cx, cy = (c * xx).sum() / s, (c * yy).sum() / s
        sxx = (c * (xx - cx) ** 2).sum() / s
        syy = (c * (yy - cy) ** 2).sum() / s
        sxy = (c * (xx - cx) * (yy - cy)).sum() / s
        trace = sxx + syy
        det = np.sqrt(max(((sxx - syy) / 2) ** 2 + sxy ** 2, 0))
        l1, l2 = trace / 2 + det, trace / 2 - det
        if l2 <= 0.1:
            continue
        out.append((y, x, 2.3548 * np.sqrt((l1 + l2) / 2), np.sqrt(1 - l2 / l1), 0.5 * np.arctan2(2 * sxy, sxx - syy)))
    S = np.array(out) if out else np.zeros((0, 5))
    trail = _trail_mask(S)
    if trail.any():                     # Satelliten-/Flugzeugspur: keine Sterne, verfälscht sonst FWHM und Anzahl
        S = S[~trail]
        nstars = max(nstars - int(trail.sum()), len(S))
    return nstars, S


def _trail_mask(S: np.ndarray, min_points: int = 4, ecc_min: float = 0.8) -> np.ndarray:
    """Detektionen auf einer gemeinsamen Linie (Spur). Nachführfehler machen Sterne zwar ebenfalls parallel
    länglich, sie liegen aber verstreut im Bild – nicht auf einer Geraden. Spalten: y, x, fwhm, ecc, winkel."""
    mask = np.zeros(len(S), bool)
    cand = np.nonzero(S[:, 3] > ecc_min)[0] if len(S) else np.zeros(0, int)
    if len(cand) < min_points:
        return mask
    y, x, th = S[cand, 0], S[cand, 1], S[cand, 4]
    for i in range(len(cand)):
        d = np.abs(((th - th[i]) + np.pi / 2) % np.pi - np.pi / 2)        # Winkelabstand (Achse, mod 180°)
        rho = -x * np.sin(th[i]) + y * np.cos(th[i])                     # Abstand zur Linie durch Punkt i
        on = (d < 0.12) & (np.abs(rho - rho[i]) < 3.0)
        if on.sum() >= min_points:
            mask[cand[on]] = True
    return mask


def context_row(meta) -> dict:
    """Context columns; always rebuilt, never cached (folder/project dependent)."""
    return dict(
        path=meta.path, night=meta.night, excluded=int(meta.excluded), filter=meta.filter, filter_kind=meta.filter_kind,
        date_obs=meta.date_obs, exp=meta.exposure, gain=meta.gain, offset=meta.offset, readout=meta.readout,
        temp=meta.ccd_temp, settemp=meta.set_temp, alt=meta.alt, airmass=meta.airmass, hum=meta.humidity,
        ambtemp=meta.ambient_temp, dewpoint=meta.dew_point, wind=meta.wind, focpos=meta.focus_pos, foctemp=meta.focus_temp,
        rot=meta.rotator, pier=meta.pier_side, pixscale=meta.pixel_scale, hfr_name=meta.hfr_from_name)


def measure(meta) -> tuple[dict, np.ndarray]:
    """Ein Light vermessen. → (Zeile, Thumbnail 1/8-Auflösung der Luminanz)"""
    return _measure_raw(meta, imageio.load(meta.path))


def _measure_raw(meta, raw) -> tuple[dict, np.ndarray]:
    """Measure from already loaded pixels so preview rendering can share the same read."""
    if raw.ndim == 3 and raw.shape[0] == 1:
        raw = raw[0]
    if raw.ndim == 3:   # Farbbild/mehrere Ebenen: kein Rohbild – kann nicht mit Rohbildern kalibriert und gestackt werden
        raise fm.FrameUnusable(tr("File contains %d image planes (already debayered or processed?) – only raw images straight from the camera are stacked") % raw.shape[0])
    if raw.ndim != 2 or min(raw.shape) < 16:
        raise fm.FrameUnusable(tr("Image too small or not a single image (%s pixels) – not a raw image?") % "×".join(map(str, raw.shape)))
    sample = raw[::7, ::7]
    if not np.isfinite(sample).any():
        raise fm.FrameUnusable(tr("Image contains no valid pixel values (only NaN/infinity)"))
    if not np.isfinite(sample).all():
        raw = np.nan_to_num(raw, nan=float(np.nanmedian(sample)), posinf=65535.0, neginf=0.0)
    lo, hi = float(sample.min()), float(sample.max())
    if lo == hi and (lo <= 0 or lo >= 65000):     # schwarzer/weißer Frame (USB-Aussetzer, Kamera-Fehler)
        raise fm.FrameUnusable(tr("Image is empty (all pixels have the value %g) – camera or transfer error?") % lo)
    p001 = float(np.percentile(raw[::7, ::7], 0.01))
    sat = float((raw[::4, ::4] >= 65000).mean())
    ch = imageio.split_cfa(raw, meta.bayer)
    scale_px = 2.0 if "G" in ch else 1.0
    if "G" in ch:
        R, G, B = ch["R"], ch["G"], ch["B"]
        L = (R + 2 * G + B) / 4
        r_g = float(np.median(R) / max(np.median(G), 1e-6))
        b_g = float(np.median(B) / max(np.median(G), 1e-6))
    else:
        L, r_g, b_g = ch["L"], None, None
    bg = float(np.median(L))
    noise = float(1.4826 * np.median(np.abs(L[::4, ::4] - bg)))
    hh, ww = L.shape
    tiles = np.array([[np.median(L[i * hh // 5:(i + 1) * hh // 5:2, j * ww // 5:(j + 1) * ww // 5:2]) for j in range(5)] for i in range(5)])
    nstars, S = _stars(L, bg, noise)
    cy, cx = hh / 2, ww / 2
    tf, te, ta, tn = [], [], [], []
    for i in range(3):
        for j in range(3):
            T = S[(S[:, 0] >= i * hh / 3) & (S[:, 0] < (i + 1) * hh / 3) & (S[:, 1] >= j * ww / 3) & (S[:, 1] < (j + 1) * ww / 3)] if len(S) else S
            tn.append(int(len(T)))
            if len(T) >= 8:
                tf.append(round(float(np.median(T[:, 2])) * scale_px, 3))
                te.append(round(float(np.median(T[:, 3])), 3))
                z = np.sum(T[:, 3] * np.exp(2j * T[:, 4])) / max(np.sum(T[:, 3]), 1e-9)
                ta.append(round(float(np.degrees(np.angle(z) / 2)), 1))
            else:
                tf.append(None); te.append(None); ta.append(None)
    coh = cang = rad = None
    if len(S) >= 30:
        w = S[:, 3]
        z = np.sum(w * np.exp(2j * S[:, 4])) / np.sum(w)
        coh, cang = round(float(abs(z)), 3), round(float(np.degrees(np.angle(z) / 2)), 1)
        r = np.hypot(S[:, 0] - cy, S[:, 1] - cx)
        far = r > 0.5 * np.hypot(cy, cx)
        if far.sum() >= 20:
            phi = np.arctan2(S[far, 0] - cy, S[far, 1] - cx)
            rad = round(float(np.sum(w[far] * np.cos(2 * (S[far, 4] - phi))) / np.sum(w[far])), 3)
    corners = [tf[k] for k in (0, 2, 6, 8) if tf[k]]
    mi, ma = moon_info(meta)
    row = dict(
        context_row(meta),
        moon_illum=mi, moon_alt=ma,
        bg=round(bg, 2), noise=round(noise, 3), snr_proxy=round(bg / max(noise, 1e-3), 2), nstars=nstars,
        fwhm=round(float(np.median(S[:, 2])) * scale_px, 3) if len(S) else None,
        ecc=round(float(np.median(S[:, 3])), 3) if len(S) else None,
        grad=round(float((tiles.max() - tiles.min()) / max(noise, 1e-3)), 2),
        r_g=None if r_g is None else round(r_g, 4), b_g=None if b_g is None else round(b_g, 4),
        p001=round(p001, 1), sat_frac=round(sat, 6),
        fwhm_c=tf[4], fwhm_corner=round(float(np.median(corners)), 3) if corners else None,
        tiles_fwhm=json.dumps(tf), tiles_ecc=json.dumps(te), tiles_ang=json.dumps(ta), tiles_n=json.dumps(tn),
        coherence=coh, coh_angle=cang, radial=rad)
    t = L[: hh // 8 * 8 // 1, : ww // 8 * 8]
    step = 8 if "G" in ch else 16
    t = L[: hh // step * step, : ww // step * step].reshape(hh // step, step, ww // step, step).mean(axis=(1, 3)).astype(np.float32)
    return row, t


def thumb_name(path: str) -> str:
    import hashlib
    return hashlib.sha1(path.encode("utf-8")).hexdigest()[:16] + ".npy"


def _work(item):
    from . import previews
    meta, preview = item
    try:
        raw = imageio.load(meta.path)
        row, thumb = _measure_raw(meta, raw)
        row["star_algo"] = STAR_ALGO
    except Exception as e:
        from .fitsmeta import friendly_error
        return None, (meta.path, friendly_error(e))
    record = None
    if preview:
        sha = preview["sha"]
        try:
            if not sha:
                sha = catalog.sha256_file(meta.path)
            record = previews.store_from_raw(meta.path, meta.bayer, raw, sha, preview["sig"],
                                             preview["root"])
        except Exception as e:  # noqa: BLE001 – preview trouble must never discard the measurement
            record = previews.failure_record(sha, meta.bayer, preview["sig"], e)
    return (row, thumb, record), None


def _num(v):
    try:
        f = float(v)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def _error(path: str, kind: str, reason) -> dict:
    return {"path": path, "kind": kind, "reason": str(reason)}


