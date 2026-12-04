"""Step 3: measure – read every file exactly once: checksum, measurements and thumbnail.

- Lights: stars, FWHM, eccentricity, background, noise … (``analyze``), thumbnail for the tile view.
- Flats: channel brightness, colour falloff, vignetting (``calibcheck``).
- Bias/darks: only the checksum (for the master keys).

The checksum finds moved files again: if a file with the same checksum is missing, the new one takes over its
decisions and stack membership (robust against disorder).
"""
from __future__ import annotations

import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .. import db as dbm
from .headers import meta_from_json
from ..i18n import tr

MEASURE_VERSION = 1           # raise when analyze/calibcheck change so that old measurements are wrong
THUMBS = "thumbs"
FAST = "frames-fast"          # large preview (JPEG) and stars (JSON) per light, created while measuring
FAST_W = 1800
FAST_VERSION = 1


def fast_paths(previews_dir: str, checksum: str) -> tuple[str, str]:
    """Large preview and stars of a light (key: checksum). → (jpg, json)"""
    base = os.path.join(previews_dir, FAST, "%s-v%d" % (checksum[:20], FAST_VERSION))
    return base + ".jpg", base + ".json"


def _fast_media(raw, meta) -> tuple[bytes | None, dict | None]:
    """From the pixels already loaded: large preview and star list (for instant browsing)."""
    jpg = stars = None
    try:
        from .. import previews
        jpg = previews._render_jpeg(raw, meta.bayer, FAST_W)[0]
    except Exception:  # noqa: BLE001 – the measurement counts, the preview is an extra
        pass
    try:
        from .. import starmap
        stars = starmap.compute("", meta.bayer, raw=raw)
    except Exception:  # noqa: BLE001
        pass
    return jpg, stars


def _calib_thumb(raw) -> np.ndarray:
    """Thumbnail as for lights: mean over 16×16 pixels (float16)."""
    a = np.asarray(raw, dtype=np.float32)
    if a.ndim == 3:
        a = a.mean(axis=0) if a.shape[0] <= 4 else a[..., 0]
    h, w = (a.shape[0] // 16) * 16, (a.shape[1] // 16) * 16
    if h == 0 or w == 0:
        return a.astype(np.float16)
    return a[:h, :w].reshape(h // 16, 16, w // 16, 16).mean(axis=(1, 3)).astype(np.float16)


def _fast_media_plain(raw, meta) -> bytes | None:
    try:
        from .. import previews
        return previews._render_jpeg(raw, meta.bayer, FAST_W)[0]
    except Exception:  # noqa: BLE001
        return None


def _work(item):
    """In a process of its own: read the file once, checksum + measurement. → (id, result, error)"""
    fid, path, kind, meta_json = item
    try:
        with open(path, "rb") as fh:
            data = fh.read()
        sha = hashlib.sha256(data).hexdigest()
        out = dict(checksum=sha, size=len(data))
        meta = meta_from_json(meta_json)
        if kind == "light" and meta is not None:
            from .. import analyze, imageio
            raw = imageio.load(path, data)
            row, thumb = analyze._measure_raw(meta, raw)
            out.update(row=row, thumb=thumb.astype(np.float16))
            out["fast_jpg"], out["fast_stars"] = _fast_media(raw, meta)
        elif meta is not None:
            if kind == "flat" and not meta.is_master:
                from .. import calibcheck
                out["flat"] = calibcheck.flat_frame_stats(path, meta.bayer, data)
            # thumbnails also for flats, bias, darks and dark flats (tile + large view, without stars)
            try:
                from .. import imageio
                raw = imageio.load(path, data)
                out["thumb"] = _calib_thumb(raw)
                out["fast_jpg"] = _fast_media_plain(raw, meta)
            except Exception:  # noqa: BLE001 – the preview is an extra; “Analyze again” adds it
                pass
        return fid, out, None
    except Exception as e:  # noqa: BLE001
        from .. import fitsmeta as fm
        return fid, None, fm.friendly_error(e) if hasattr(fm, "friendly_error") else str(e)


def _num(v):
    try:
        f = float(v)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def _relink_moved(db: dbm.Database, fid: int, sha: str) -> int:
    """If a missing file has the same checksum, ``fid`` takes over its decisions. → count"""
    olds = db.query("SELECT id FROM files WHERE checksum = ? AND id != ? AND missing_since IS NOT NULL", (sha, fid))
    for o in olds:
        oid = int(o["id"])
        db.execute("INSERT OR IGNORE INTO file_status (project_id, file_id, status, origin, reason, decided_at) "
                   "SELECT project_id, ?, status, origin, reason, decided_at FROM file_status WHERE file_id = ?",
                   (fid, oid))
        db.execute("INSERT OR IGNORE INTO stack_files (stack_id, file_id, weight) "
                   "SELECT stack_id, ?, weight FROM stack_files WHERE file_id = ?", (fid, oid))
        db.execute("UPDATE stacks SET reference_file_id = ? WHERE reference_file_id = ?", (fid, oid))
        db.execute("DELETE FROM files WHERE id = ?", (oid,))
    return len(olds)


def _store(db: dbm.Database, thumbs_dir: str, fid: int, out: dict, now: str) -> int:
    sha = out["checksum"]
    db.execute("UPDATE files SET checksum = ? WHERE id = ?", (sha, fid))
    moved = _relink_moved(db, fid, sha)
    row, thumb_name = out.get("row"), None
    if out.get("thumb") is not None:
        thumb_name = sha[:20] + ".npy"
        p = os.path.join(thumbs_dir, thumb_name)
        if not os.path.exists(p):
            tmp = p + ".tmp"
            with open(tmp, "wb") as fh:
                np.save(fh, out["thumb"])
            os.replace(tmp, p)
    _write_fast(os.path.dirname(thumbs_dir), sha, out.get("fast_jpg"), out.get("fast_stars"))
    data = row if row is not None else out.get("flat")
    hot = None
    if row:
        hot = row.get("hotpixels")
    db.execute(
        "INSERT INTO frame_metrics (file_id, version, measured_at, nstars, fwhm, ecc, bg, noise, snr, hotpixels, thumb, "
        "data_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (file_id) DO UPDATE SET "
        "version = excluded.version, measured_at = excluded.measured_at, nstars = excluded.nstars, "
        "fwhm = excluded.fwhm, ecc = excluded.ecc, bg = excluded.bg, noise = excluded.noise, snr = excluded.snr, "
        "hotpixels = excluded.hotpixels, thumb = excluded.thumb, data_json = excluded.data_json",
        (fid, MEASURE_VERSION, now,
         _num((row or {}).get("nstars")), _num((row or {}).get("fwhm")), _num((row or {}).get("ecc")),
         _num((row or {}).get("bg")), _num((row or {}).get("noise")), _num((row or {}).get("snr_proxy")),
         _num(hot), thumb_name, json.dumps(data, default=str) if data is not None else None))
    return moved


def _write_fast(previews_dir: str, sha: str, jpg: bytes | None, stars: dict | None) -> None:
    pj, ps = fast_paths(previews_dir, sha)
    os.makedirs(os.path.dirname(pj), exist_ok=True)
    for p, payload in ((pj, jpg), (ps, json.dumps(stars).encode("utf-8") if stars is not None else None)):
        if payload is not None and not os.path.exists(p):
            tmp = p + ".tmp"
            with open(tmp, "wb") as fh:
                fh.write(payload)
            os.replace(tmp, p)


def _fast_work(item):
    """In a process of its own: add the large preview + stars for a light that is already measured."""
    fid, path, meta_json, sha = item
    try:
        from .. import imageio
        meta = meta_from_json(meta_json)
        jpg, stars = _fast_media(imageio.load(path), meta)
        return fid, sha, jpg, stars, None
    except Exception as e:  # noqa: BLE001
        return fid, sha, None, None, str(e)


def prepare_fast(db: dbm.Database, ws, pid: int, progress=None, cancel=None, workers: int = 2) -> dict:
    """For lights without a large preview/stars (e.g. from older versions) add both – in the background, so that
    the large view shows the full image at once. → count"""
    rows = db.query("SELECT f.id, f.path, f.meta_json, f.checksum FROM files f JOIN project_files pf ON pf.file_id = f.id "
                    "WHERE pf.project_id = ? AND f.type = 'light' AND f.missing_since IS NULL AND f.checksum IS NOT NULL "
                    "AND f.header_error IS NULL ORDER BY f.date_obs, f.path", (pid,))
    todo = [(int(r["id"]), r["path"], r["meta_json"], r["checksum"]) for r in rows
            if not all(os.path.exists(p) for p in fast_paths(ws.previews, r["checksum"]))]
    res = dict(done=0, errors=0)
    if not todo:
        return res
    if progress:
        progress(step=tr("Prepare large view"), done=0, total=len(todo))
    workers = max(1, int(workers))
    ex = ProcessPoolExecutor(max_workers=workers) if workers > 1 else None
    try:
        for i, (fid, sha, jpg, stars, err) in enumerate(ex.map(_fast_work, todo) if ex else map(_fast_work, todo), 1):
            if err:
                res["errors"] += 1
            else:
                _write_fast(ws.previews, sha, jpg, stars)
                res["done"] += 1
            if progress:
                progress(done=i)
            if cancel is not None and cancel():
                break
    finally:
        if ex:
            ex.shutdown(wait=True, cancel_futures=True)
    return res


def measure_files(db: dbm.Database, ws, pid: int, progress=None, cancel=None, workers: int = 2) -> dict:
    rows = db.query(
        "SELECT f.id, f.path, f.type, f.meta_json FROM files f JOIN project_files pf ON pf.file_id = f.id "
        "LEFT JOIN frame_metrics m ON m.file_id = f.id "
        "WHERE pf.project_id = ? AND f.missing_since IS NULL AND f.header_version IS NOT NULL "
        "AND f.header_error IS NULL AND (m.file_id IS NULL OR m.version < ? OR f.checksum IS NULL "
        "OR (m.thumb IS NULL AND f.is_master = 0) "
        "OR (f.type = 'light' AND json_extract(m.data_json, '$.tiles_fwhm') IS NULL)) "
        "ORDER BY CASE f.type WHEN 'light' THEN 0 WHEN 'flat' THEN 1 ELSE 2 END, f.date_obs, f.path",
        (pid, MEASURE_VERSION))
    res = dict(measured=0, errors=0, moved=0)
    if not rows:
        return res
    thumbs_dir = os.path.join(ws.previews, THUMBS)
    os.makedirs(thumbs_dir, exist_ok=True)
    if progress:
        progress(step=tr("Measure frames"), done=0, total=len(rows))
    items = [(int(r["id"]), r["path"], r["type"], r["meta_json"]) for r in rows]
    workers = max(1, int(workers))
    ex = ProcessPoolExecutor(max_workers=workers) if workers > 1 else None
    try:
        results = ex.map(_work, items) if ex else map(_work, items)
        for i, (fid, out, err) in enumerate(results, 1):
            now = dbm.now()
            with db.transaction():
                if out is None:
                    db.execute("UPDATE files SET header_error = ? WHERE id = ?", (tr("Measuring: ") + (err or tr("Error")), fid))
                    res["errors"] += 1
                else:
                    res["moved"] += _store(db, thumbs_dir, fid, out, now)
                    res["measured"] += 1
            if progress:
                progress(done=i, message=os.path.basename(items[i - 1][1]))
            if cancel is not None and cancel():
                break
    finally:
        if ex:
            ex.shutdown(wait=True, cancel_futures=True)
    return res
