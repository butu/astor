"""View and compare finished stacks: quality values, preview, two stacks on top of each other.

After every successful stack (and once in the background for older stacks) the light master is read:

- Quality values with ``stackqa.kpis`` (FWHM, noise, stars, eccentricity, gradient) → ``stacks.quality_json``.
- A small linear copy (at most ``SMALL_W`` pixels wide, float16, ``.npy``) and a stretched JPEG preview
  under ``system/previews/stacks/``. Both belong to Astor and disappear with the stack.

Comparing two stacks: both light masters are rendered in full resolution (up to ``COMPARE_MAX_W`` pixels wide)
with the same stretch. B is registered to A (rotation from star pairs, shift by phase correlation – both measured
on the small copies, applied to the full images) and linearly matched to A: the brightness scale comes from a fit
of the smoothed images (signal, not noise), so that differences in noise and sharpness become visible and not just
different brightness – also when one stack shows much more nebula (Ha against RGB). If a master cannot be read,
the small copies are used. The images go to ``system/previews/compare/``.
"""
from __future__ import annotations

import hashlib
import json
import math
import os

import numpy as np
from scipy import ndimage as ndi

from . import db as dbm
from . import stackqa
from .i18n import tr

QUALITY_VERSION = 1          # increase when the measurement changes → older stacks are measured again
SMALL_W = 1200               # width of the linear copy (comparison, preview)
PREVIEW_W = 1200
COMPARE_VERSION = 4
COMPARE_MAX_W = 8000         # comparison in full resolution up to this width (drizzle 2× is halved)
STACKS_DIR = "stacks"
COMPARE_DIR = "compare"

# metric → (label, unit, better: "low" | "high" | None)
METRICS = [
    ("fwhm", "Sharpness (FWHM)", "", "low"),
    ("noise", "Noise", "ADU", "low"),
    ("stars", "Stars", "", "high"),
    ("ecc", "Star shape (eccentricity)", "", "low"),
    ("gradient_pct", "Gradient", "%", "low"),
    ("snr_bg", "Background / noise", "", "high"),
]


class StackViewError(Exception):
    """Preview or comparison not possible (plain text for the user interface)."""


# ------------------------------------------------------------------ paths

def stacks_dir(ws) -> str:
    return os.path.join(ws.previews, STACKS_DIR)


def light_master(db: dbm.Database, sid: int) -> str | None:
    """Path of a stack's light master (without the autocrop variant if both exist)."""
    from .stacking import _light_master
    paths = [r[0] for r in db.query("SELECT path FROM assets WHERE stack_id = ? AND owned = 1 ORDER BY id", (sid,))]
    lm = _light_master(paths)
    if lm:
        return lm[0]
    # imported stack (0.10/PixInsight): the file does not belong to Astor, but it is the result
    if not paths and json.loads(db.value("SELECT settings_json FROM stacks WHERE id = ?", (sid,)) or "{}").get("imported"):
        other = [r[0] for r in db.query("SELECT path FROM assets WHERE stack_id = ? ORDER BY id", (sid,))]
        return other[0] if other else None
    return None


def _pixscale(db: dbm.Database, sid: int) -> float | None:
    row = db.one("SELECT s.focal_length, s.pixel_size, f.binning FROM stack_files sf JOIN files f ON f.id = sf.file_id "
                 "JOIN setups s ON s.id = f.setup_id WHERE sf.stack_id = ? AND s.focal_length > 0 "
                 "AND s.pixel_size > 0 LIMIT 1", (sid,))
    if not row:
        return None
    scale = 206.265 * row["pixel_size"] * (row["binning"] or 1) / row["focal_length"]
    st = json.loads(db.value("SELECT settings_json FROM stacks WHERE id = ?", (sid,)) or "{}")
    if any(s.get("key") == "drizzle" and s.get("value") for s in (st.get("settings") or []) if isinstance(s, dict)):
        scale /= 2
    return scale


# ------------------------------------------------------------------ downscaling, stretch, JPEG

def shrink(img: np.ndarray, width: int = SMALL_W) -> np.ndarray:
    """(C, H, W) → block mean down to at most ``width`` pixels wide (low noise, no aliasing)."""
    c, h, w = img.shape
    k = max(1, -(-w // width))
    if k == 1:
        return img.astype(np.float32)
    h2, w2 = h // k * k, w // k * k
    return img[:, :h2, :w2].reshape(c, h2 // k, k, w2 // k, k).mean(axis=(2, 4)).astype(np.float32)


def stretch_params(a: np.ndarray, target: float = 0.22) -> tuple[float, float]:
    """Parameters of an automatic stretch (like ``stackqa.stretch``): (black point, midtone)."""
    s = a[..., ::2, ::2]
    med = float(np.median(s))
    mad = float(np.median(np.abs(s - med))) * 1.4826
    lo = max(med - 2.8 * mad, float(s.min()))
    m = min(max((med - lo) / max(1 - lo, 1e-6), 1e-6), 1.0)
    b = m * (target - 1) / ((2 * target - 1) * m - target)
    return lo, b


def apply_stretch(a: np.ndarray, lo: float, b: float) -> np.ndarray:
    x = np.clip((a - lo) / max(1 - lo, 1e-6), 0, 1)
    return np.clip(((b - 1) * x) / ((2 * b - 1) * x - b), 0, 1)


def _neutral(a: np.ndarray) -> np.ndarray:
    """Roughly balance colour channels (for display only)."""
    if a.shape[0] != 3:
        return a
    med = np.median(a.reshape(3, -1)[:, ::7], axis=1)
    return a - med[:, None, None] + med.mean()


def to_jpeg(a: np.ndarray, out: str, quality: int = 86) -> str:
    """Write a stretched (C, H, W) in [0,1] as JPEG (atomically)."""
    from PIL import Image

    from .previews import _atomic_write
    import io
    arr = (np.moveaxis(a, 0, -1) * 255).astype(np.uint8) if a.shape[0] == 3 else (a[0] * 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, "JPEG", quality=quality)
    _atomic_write(out, buf.getvalue())
    return out


def _stretched_jpeg(a: np.ndarray, lo: float, b: float, out: str) -> str:
    """Like ``to_jpeg(apply_stretch(_neutral(a), lo, b))``, but channel by channel straight into 8 bit – a full
    colour master (6000 × 4000 px) needs a few hundred MB less memory."""
    from PIL import Image

    from .previews import _atomic_write
    import io
    c = a.shape[0]
    shift = np.zeros(c, np.float32)
    if c == 3:                                       # as ``_neutral``: roughly balance the colour channels
        med = np.median(a.reshape(3, -1)[:, ::7], axis=1)
        shift = (med.mean() - med).astype(np.float32)
    px = np.empty(a.shape[1:] + ((3,) if c == 3 else ()), np.uint8)
    for i in range(c):
        v = apply_stretch(a[i] + shift[i], lo, b)
        v *= 255
        if c == 3:
            px[..., i] = v
        else:
            px[...] = v
        del v
    buf = io.BytesIO()
    Image.fromarray(px).save(buf, "JPEG", quality=90)
    _atomic_write(out, buf.getvalue())
    return out


# ------------------------------------------------------------------ measuring

def measure(db: dbm.Database, ws, sid: int) -> dict:
    """Quality and preview of a stack from its light master. Stores and returns ``quality``.
    Errors (file missing, unreadable) end up as ``error`` in the result – the stack stays as it is."""
    path = light_master(db, sid)
    q: dict = dict(version=QUALITY_VERSION, measured_at=dbm.now())
    try:
        if not path:
            raise StackViewError(tr("No light master stored for this stack."))
        if not os.path.isfile(path):
            raise StackViewError(tr("File missing: ") + path)
        img = stackqa.load_master(path)
        img = np.nan_to_num(img, nan=0.0, posinf=1.0, neginf=0.0)
        k = stackqa.kpis(img, _pixscale(db, sid))
        q.update(k)
        q["fwhm"] = k.get("fwhm_as") if k.get("fwhm_as") else k.get("fwhm_px")
        q["fwhm_unit"] = "″" if k.get("fwhm_as") else "px"
        small = shrink(img)
        st = os.stat(path)
        name = "stack-%d-%s" % (sid, hashlib.sha1(("%s|%d|%d|%d" % (path, st.st_size, st.st_mtime_ns, QUALITY_VERSION))
                                                  .encode()).hexdigest()[:12])
        d = stacks_dir(ws)
        os.makedirs(d, exist_ok=True)
        _drop_previews(ws, sid, keep=name)
        np.save(os.path.join(d, name + ".npy"), small.astype(np.float16))
        disp = _neutral(small)
        to_jpeg(apply_stretch(disp, *stretch_params(disp)), os.path.join(d, name + ".jpg"))
        q["preview"] = name
        q["source"] = path
    except StackViewError as e:
        q["error"] = str(e)
    except Exception as e:  # noqa: BLE001 – an unreadable master (e.g. compressed XISF) blocks nothing
        q["error"] = tr("Master unreadable (%s: %s)") % (type(e).__name__, e)
    with db.transaction():
        db.execute("UPDATE stacks SET quality_json = ? WHERE id = ?", (json.dumps(q), sid))
    return q


def needs_measure(row) -> bool:
    """Stack finished, but without (current) quality values?"""
    if row["status"] != "done":
        return False
    q = json.loads(row["quality_json"] or "null")
    return not q or int(q.get("version") or 0) < QUALITY_VERSION


def _drop_previews(ws, sid: int, keep: str | None = None) -> None:
    d = stacks_dir(ws)
    try:
        names = os.listdir(d)
    except OSError:
        return
    pre = "stack-%d-" % sid
    for n in names:
        if n.startswith(pre) and (keep is None or not n.startswith(keep)):
            try:
                os.remove(os.path.join(d, n))
            except OSError:          # Windows: currently open → next time
                pass


def forget(ws, sid: int) -> None:
    """Remove previews and comparison images of a deleted stack."""
    _drop_previews(ws, sid)
    d = os.path.join(ws.previews, COMPARE_DIR)
    try:
        names = os.listdir(d)
    except OSError:
        return
    for n in names:
        parts = n.split("-")
        if len(parts) > 2 and parts[0] == "cmp" and str(sid) in (parts[1], parts[2]):
            try:
                os.remove(os.path.join(d, n))
            except OSError:
                pass


def preview_path(ws, quality: dict | None) -> str | None:
    if not quality or not quality.get("preview"):
        return None
    p = os.path.join(stacks_dir(ws), quality["preview"] + ".jpg")
    return p if os.path.isfile(p) else None


# ------------------------------------------------------------------ registration

def _features(a: np.ndarray) -> np.ndarray:
    """Luminance → emphasize stars (subtract background and nebula, clip outliers)."""
    L = a.mean(axis=0) if a.ndim == 3 else a
    L = L - ndi.median_filter(L[::4, ::4], size=5).repeat(4, 0).repeat(4, 1)[:L.shape[0], :L.shape[1]] \
        if min(L.shape) >= 40 else L - np.median(L)
    s = float(np.median(np.abs(L))) * 1.4826 + 1e-9
    return np.clip(L / s, 0, 50)


def rotation_between(a: np.ndarray, b: np.ndarray, min_deg: float = 0.25) -> tuple[float | None, float]:
    """Angle (degrees) by which B must be rotated with ``ndi.rotate`` to lie on A – only if the rotation
    is clear and certain, otherwise ``None``. Star pairs give the angle up to ±180° (shifts do not matter);
    the check with phase correlation decides between both and protects against false matches."""
    from .rotation import estimate_rotation, stars_from_thumb
    La = a.mean(axis=0) if a.ndim == 3 else a
    Lb = b.mean(axis=0) if b.ndim == 3 else b
    ang, conf = estimate_rotation(stars_from_thumb(La, 80), stars_from_thumb(Lb, 80))
    if ang is None or conf < 0.3:
        return None, conf
    base = phase_shift(La[None], Lb[None])[2]
    best, score = None, 0.0
    for cand in (ang, ang - 180 if ang > 0 else ang + 180):
        if abs(cand) < min_deg:
            return None, conf                              # practically not rotated
        q = phase_shift(La[None], ndi.rotate(Lb, cand, reshape=False, order=1, mode="nearest")[None])[2]
        if q > score:
            best, score = cand, q
    if score < 8 or score < 1.5 * base:
        return None, conf
    return float(best), conf


def phase_shift(a: np.ndarray, b: np.ndarray) -> tuple[float, float, float]:
    """Shift (dy, dx) by which ``b`` must be moved to lie on ``a``, and the quality of the
    match (peak / noise of the correlation surface; below ~8 the result is uncertain)."""
    fa, fb = _features(a), _features(b)
    h, w = min(fa.shape[0], fb.shape[0]), min(fa.shape[1], fb.shape[1])
    fa, fb = fa[:h, :w], fb[:h, :w]
    win = np.outer(np.hanning(h), np.hanning(w))
    A, B = np.fft.fft2(fa * win), np.fft.fft2(fb * win)
    R = A * np.conj(B)
    R /= np.abs(R) + 1e-12
    r = np.real(np.fft.ifft2(R))
    iy, ix = np.unravel_index(int(np.argmax(r)), r.shape)
    peak = float(r[iy, ix])
    conf = peak / (float(np.std(r)) + 1e-12)

    def sub(m1, c0, p1):                       # parabola through three points → subpixel
        d = m1 - 2 * c0 + p1
        return 0.0 if abs(d) < 1e-12 else 0.5 * (m1 - p1) / d
    dy = iy + sub(r[(iy - 1) % h, ix], peak, r[(iy + 1) % h, ix])
    dx = ix + sub(r[iy, (ix - 1) % w], peak, r[iy, (ix + 1) % w])
    if dy > h / 2:
        dy -= h
    if dx > w / 2:
        dx -= w
    return float(dy), float(dx), conf


def linear_fit(b: np.ndarray, a: np.ndarray) -> list[tuple[float, float]]:
    """Per channel (k, c) so that ``b * k + c`` looks like ``a`` (both registered, the same size, best the small
    copies). The scale comes from a least-squares fit of the smoothed images without stars and the brightest
    pixels: smoothing removes the noise (otherwise the fit would shrink B towards its background), stars and
    clipped cores would pull it. If the fit is not clear (hardly any structure, negative slope), the spread of
    the smoothed signal decides. The offset puts both backgrounds (medians) on top of each other.
    The noise keeps its proportion – exactly what the comparison should show."""
    out = []
    for c in range(b.shape[0]):
        ca, cb = a[min(c, a.shape[0] - 1)], b[c]
        ma, mb = float(np.median(ca[::2, ::2])), float(np.median(cb[::2, ::2]))
        sa, sb = ndi.gaussian_filter(ca, 3.0), ndi.gaussian_filter(cb, 3.0)
        x, y = sb[::2, ::2].ravel(), sa[::2, ::2].ravel()
        m = (x < np.percentile(x, 99)) & (y < np.percentile(y, 99)) & (x > np.percentile(x, 1)) & (y > np.percentile(y, 1))
        k = None
        if m.sum() > 100:
            xs, ys = x[m] - x[m].mean(), y[m] - y[m].mean()
            vx, vy = float((xs * xs).mean()), float((ys * ys).mean())
            if vx > 1e-14 and vy > 1e-14:
                r = float((xs * ys).mean()) / math.sqrt(vx * vy)
                if r > 0.5:
                    k = float((xs * ys).mean()) / vx
        if k is None or not (k > 0) or not math.isfinite(k):
            pa, pb = (float(np.percentile(s[::2, ::2], 99) - np.median(s[::2, ::2])) for s in (sa, sb))
            k = pa / pb if pb > 1e-9 and pa > 1e-9 else 1.0
        out.append((k, ma - k * mb))
    return out


def match_linear(b: np.ndarray, a: np.ndarray, fit: list[tuple[float, float]] | None = None) -> np.ndarray:
    """Match B linearly to A (see ``linear_fit``; ``fit`` from the small copies when B is the full image)."""
    fit = fit or linear_fit(b, a)
    out = np.empty_like(b)
    for c in range(b.shape[0]):
        k, off = fit[c]
        out[c] = b[c] * k + off
    return out


def _load_full(quality: dict) -> np.ndarray | None:
    """The light master in full resolution (at most ``COMPARE_MAX_W`` wide) or None (missing, unreadable)."""
    src = (quality or {}).get("source")
    if not src or not os.path.isfile(src):
        return None
    try:
        img = stackqa.load_master(src)
    except Exception:  # noqa: BLE001 – then the small copy is compared
        return None
    img = np.nan_to_num(img, nan=0.0, posinf=1.0, neginf=0.0)
    return shrink(img, COMPARE_MAX_W) if img.shape[2] > COMPARE_MAX_W else img


def _to_size(b: np.ndarray, shape: tuple) -> np.ndarray:
    """B cropped or padded (black) to the size of A (stacks cropped differently)."""
    if b.shape[1:] == tuple(shape):
        return b
    H, W = shape
    out = np.zeros((b.shape[0], H, W), dtype=b.dtype)
    h, w = min(H, b.shape[1]), min(W, b.shape[2])
    out[:, :h, :w] = b[:, :h, :w]
    return out


def _load_small(ws, quality: dict) -> np.ndarray:
    p = os.path.join(stacks_dir(ws), (quality or {}).get("preview", "") + ".npy")
    if not quality or not quality.get("preview") or not os.path.isfile(p):
        raise StackViewError(tr("There is no preview for this stack yet (being calculated)."))
    return np.load(p, allow_pickle=False).astype(np.float32)


def compare(db: dbm.Database, ws, pid: int, a: int, b: int) -> dict:
    """Compare two stacks: values side by side (better/worse) and two registered previews."""
    rows = {r["id"]: r for r in db.query("SELECT * FROM stacks WHERE project_id = ? AND id IN (?, ?)", (pid, a, b))}
    if a == b or a not in rows or b not in rows:
        raise StackViewError(tr("Please choose two different stacks of this project."))
    qa, qb = (json.loads(rows[x]["quality_json"] or "null") or {} for x in (a, b))
    metrics = []
    for key, label, unit, better in METRICS:
        va, vb = qa.get(key), qb.get(key)
        if key == "fwhm":
            unit = qa.get("fwhm_unit") or qb.get("fwhm_unit") or "px"
            if qa.get("fwhm_unit") != qb.get("fwhm_unit") and va is not None and vb is not None:
                va, vb, unit = qa.get("fwhm_px"), qb.get("fwhm_px"), "px"
        win = None
        if better and va is not None and vb is not None and va != vb:
            rel = abs(va - vb) / max(abs(va), abs(vb), 1e-9)
            if rel >= 0.02:                                   # below 2 % counts as equal
                win = ("a" if va < vb else "b") if better == "low" else ("a" if va > vb else "b")
        metrics.append(dict(key=key, label=tr(label), unit=unit, a=va, b=vb, better=win, rule=better))
    out = dict(a=_stack_brief(rows[a], qa), b=_stack_brief(rows[b], qb), metrics=metrics, images=None, align=None)
    try:
        out.update(_render_pair(ws, a, b, qa, qb))
    except StackViewError as e:
        out["image_error"] = str(e)
    return out


def _stack_brief(r, q) -> dict:
    return dict(id=r["id"], name=r["name"], run=r["run_label"], created_at=r["created_at"], frames=r["frames"],
                hours=round((r["exposure_s"] or 0) / 3600, 2), note=r["note"], status=r["status"],
                quality_error=(q or {}).get("error"))


def compare_paths(ws, a: int, b: int, qa: dict, qb: dict) -> tuple[str, str, str]:
    key = hashlib.sha1(("%s|%s|%d" % (qa.get("preview"), qb.get("preview"), COMPARE_VERSION)).encode()).hexdigest()[:12]
    base = os.path.join(ws.previews, COMPARE_DIR, "cmp-%d-%d-%s" % (a, b, key))
    return base + "-a.jpg", base + "-b.jpg", base + ".json"


def _render_pair(ws, a: int, b: int, qa: dict, qb: dict) -> dict:
    pa, pb, meta = compare_paths(ws, a, b, qa, qb)
    version = os.path.basename(meta)[:-5]
    if os.path.isfile(pa) and os.path.isfile(pb) and os.path.isfile(meta):
        with open(meta, encoding="utf-8") as fh:
            info = json.load(fh)
    else:
        A, B = _load_full(qa), _load_full(qb)
        if A is None or B is None:                           # master gone or unreadable: the small copies
            A, B = _load_small(ws, qa), _load_small(ws, qb)
        if A.shape[0] != B.shape[0]:                         # colour vs. mono: both as luminance
            A, B = A.mean(axis=0, keepdims=True), B.mean(axis=0, keepdims=True)
        if A.shape[2] != B.shape[2]:                         # e.g. drizzle 2× against 1×: the larger one is shrunk
            w = min(A.shape[2], B.shape[2])
            A, B = (shrink(x, w) if x.shape[2] > w else x for x in (A, B))
        B = _to_size(B, A.shape[1:])
        # measuring happens on the small copies, the result is applied to the full images (factor ``f``)
        sA, sB = shrink(A), shrink(B)
        angle, rconf = rotation_between(sA, sB)
        H, W = A.shape[1:]
        if angle is not None:                                # rotated (camera/meridian flip): rotate B back
            for c in range(B.shape[0]):
                B[c] = ndi.rotate(B[c], angle, reshape=False, order=1, mode="nearest")
            phi = math.radians((angle + 90) % 180 - 90)      # rotated by 180° covers the same area
            my = int(math.ceil(W * abs(math.sin(phi)) / 2 + H * (1 - math.cos(phi)) / 2))
            mx = int(math.ceil(H * abs(math.sin(phi)) / 2 + W * (1 - math.cos(phi)) / 2))
            if H - 2 * my > H // 2 and W - 2 * mx > W // 2:  # only the area covered by both images
                A, B = A[:, my:H - my, mx:W - mx], B[:, my:H - my, mx:W - mx]
            sA, sB = shrink(A), shrink(B)
        f = A.shape[2] / sA.shape[2]
        dy, dx, conf = phase_shift(sA, sB)
        dy, dx = dy * f, dx * f
        ok = conf >= 8 and abs(dy) < A.shape[1] / 3 and abs(dx) < A.shape[2] / 3
        if ok and math.hypot(dy, dx) >= 0.05:
            for c in range(B.shape[0]):
                B[c] = ndi.shift(B[c], (dy, dx), order=1, mode="nearest")
            # only show the area covered by both images (no border of padded pixels)
            H, W = A.shape[1:]
            y0, y1 = int(math.ceil(max(dy, 0))), H - int(math.ceil(max(-dy, 0)))
            x0, x1 = int(math.ceil(max(dx, 0))), W - int(math.ceil(max(-dx, 0)))
            if y1 - y0 > H // 2 and x1 - x0 > W // 2:
                A, B = A[:, y0:y1, x0:x1], B[:, y0:y1, x0:x1]
        sA, sB = shrink(A), shrink(B)
        fit = linear_fit(sB, sA)
        B = match_linear(B, A, fit)
        lo, m = stretch_params(_neutral(sA))                 # one stretch for both
        os.makedirs(os.path.dirname(pa), exist_ok=True)
        _stretched_jpeg(A, lo, m, pa)
        _stretched_jpeg(B, lo, m, pb)
        info = dict(dy=round(dy, 2), dx=round(dx, 2), confidence=round(conf, 1), aligned=bool(ok),
                    rotation=round(-angle, 2) if angle is not None else 0.0,      # B relative to A
                    width=int(A.shape[2]), height=int(A.shape[1]))
        from .previews import _atomic_write
        _atomic_write(meta, json.dumps(info).encode("utf-8"))
    return dict(images=dict(a=pa, b=pb, version=version), align=info)
