"""Images for the user interface: tile thumbnails and large previews of single frames.

- Thumbnail: from the ``.npy`` stored while measuring (``frame_metrics.thumb`` in ``system/previews/thumbs``)
  – the original is never read for it. It is rendered once as JPEG into ``system/previews/thumbs-jpg``; the name
  contains the thumbnail name and the render version.
- Preview: ``previews.frame_preview`` reads the original (only on an explicit click) and puts the JPEG into
  ``system/previews/frames``; the file name contains path and file stamp, if the original changes a new JPEG
  is created.

Only files that belong to a project (``project_files``) are delivered; arbitrary paths are not reachable,
because the user interface only sends file IDs.
"""
from __future__ import annotations

import os

import numpy as np

from .. import previews
from ..flow.measure import THUMBS
from ..stackqa import stretch
from ..i18n import tr

RENDER_VERSION = 1            # raise when the rendered pixels change
THUMB_WIDTH = 320


class MediaError(Exception):
    """Image not available; ``status`` is the HTTP code, the message plain language."""

    def __init__(self, msg: str, status: int = 404):
        super().__init__(msg)
        self.status = status


def _known_file(db, fid: int):
    row = db.one("SELECT f.id, f.path, f.missing_since, f.checksum, m.thumb FROM files f "
                 "LEFT JOIN frame_metrics m ON m.file_id = f.id "
                 "WHERE f.id = ? AND EXISTS (SELECT 1 FROM project_files pf WHERE pf.file_id = f.id)", (fid,))
    if row is None:
        raise MediaError(tr("File not found."))
    return row


def _render_thumb(npy: str, width: int) -> bytes:
    try:
        a = np.load(npy, allow_pickle=False)
    except (OSError, ValueError) as e:
        raise MediaError(tr("Thumbnail unreadable: %s") % e, 422) from None
    if a.ndim != 2 or a.size == 0 or a.dtype.kind not in "fiu":
        raise MediaError(tr("Thumbnail unreadable (shape %s).") % (a.shape,), 422)
    # float16 thumbnails overflow for saturated stars (65535 → inf)
    a = np.nan_to_num(a.astype(np.float32), nan=0.0, posinf=65535.0, neginf=0.0)
    if float(a.max()) > 1.0:
        a = a / 65535.0
    from PIL import Image
    im = Image.fromarray((stretch(np.clip(a, 0, 1), target=0.2) * 255).astype(np.uint8), mode="L")
    im.thumbnail((width, width), Image.LANCZOS)
    return previews._jpeg_bytes(im)


def thumb_version(name: str) -> str:
    """Version of a rendered thumbnail (part of the file name, the ETag and ``?v=`` of the image address)."""
    return "%s-r%d-w%d" % (os.path.splitext(name)[0], RENDER_VERSION, THUMB_WIDTH)


def thumb(ws, db, fid: int) -> tuple[str, str]:
    """Thumbnail JPEG of a frame (rendered and cached). → (path, version for ETag)"""
    row = _known_file(db, fid)
    name = row["thumb"]
    if not name or os.path.basename(name) != name:
        raise MediaError(tr("There is no thumbnail for this frame yet (measuring is running or pending)."))
    npy = os.path.join(ws.previews, THUMBS, name)
    if not os.path.isfile(npy):
        raise MediaError(tr("Thumbnail missing – it is recreated at the next check."))
    version = thumb_version(name)
    out = os.path.join(ws.previews, "thumbs-jpg", version + ".jpg")
    if not os.path.isfile(out):
        previews._atomic_write(out, _render_thumb(npy, THUMB_WIDTH))
    return out, version


def preview(ws, db, fid: int) -> tuple[str, str]:
    """Large preview of a frame: prepared while measuring (instant), otherwise from the original. → (path, version)"""
    row = _known_file(db, fid)
    if row["checksum"]:
        from ..flow.measure import fast_paths
        pj = fast_paths(ws.previews, row["checksum"])[0]
        if os.path.isfile(pj):
            return pj, os.path.splitext(os.path.basename(pj))[0]
    if row["missing_since"] or not os.path.isfile(row["path"]):
        raise MediaError(tr("Original file not reachable: %s") % row["path"])
    try:
        out = previews.frame_preview(row["path"], os.path.join(ws.previews, "frames"))
    except (OSError, ValueError, RuntimeError) as e:
        raise MediaError(tr("Preview not possible: %s") % e, 422) from None
    return out, os.path.splitext(os.path.basename(out))[0]


def full(ws, db, fid: int) -> tuple[str, str]:
    """Full resolution (for zooming in a lot), rendered once and cached. → (path, version)"""
    row = _known_file(db, fid)
    if row["missing_since"] or not os.path.isfile(row["path"]):
        raise MediaError(tr("Original file not reachable: %s") % row["path"])
    w = db.value("SELECT width FROM files WHERE id = ?", (fid,)) or 8000
    try:
        out = previews.frame_preview(row["path"], os.path.join(ws.previews, "frames-full"), width=int(w))
    except (OSError, ValueError, RuntimeError) as e:
        raise MediaError(tr("Full resolution not possible: %s") % e, 422) from None
    return out, os.path.splitext(os.path.basename(out))[0]


def stars(ws, db, fid: int) -> dict:
    """Detected stars of a frame (original pixels) for marking them in the large view; cached."""
    from .. import starmap
    row = _known_file(db, fid)
    if row["checksum"]:
        import json
        from ..flow.measure import fast_paths
        ps = fast_paths(ws.previews, row["checksum"])[1]
        try:
            with open(ps, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            pass
    if row["missing_since"] or not os.path.isfile(row["path"]):
        raise MediaError(tr("Original file not reachable: %s") % row["path"])
    bayer = db.value("SELECT bayer FROM files WHERE id = ?", (fid,))
    try:
        return starmap.frame_stars(row["path"], os.path.join(ws.previews, "stars"), bayer)
    except (OSError, ValueError, RuntimeError) as e:
        raise MediaError(tr("Stars not detectable: %s") % e, 422) from None
