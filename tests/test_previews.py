import csv
import hashlib
import os

import numpy as np
from astropy.io import fits
from PIL import Image

from astrostack import analyze, catalog, previews  # noqa: F401  (analyze kept for thumb_name)
from astrostack.catalog import file_sig


def _light(path, value=20000, shape=(64, 96)):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = np.full(shape, value, dtype=np.uint16)
    hdr = fits.Header({"IMAGETYP": "LIGHT", "EXPTIME": 60.0, "BAYERPAT": "RGGB"})
    fits.PrimaryHDU(data, header=hdr).writeto(path, overwrite=True)
    return path


def _sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _write_analysis(adir, path, npy_value=20000):
    """Simulates a valid analysis result: metrics.csv row + thumbs/*.npy."""
    os.makedirs(os.path.join(adir, "thumbs"), exist_ok=True)
    cols = ["path", "file_sig", "metrics_ver"]
    with open(os.path.join(adir, "metrics.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerow({"path": path, "file_sig": file_sig(path), "metrics_ver": str(catalog.LIGHT_VERSION)})
    np.save(os.path.join(adir, "thumbs", analyze.thumb_name(path)),
            np.full((8, 12), npy_value, dtype=np.float32))


def _thumb_file(adir, path):
    return os.path.join(adir, "thumbs", analyze.thumb_name(path))


def _jpeg_size(p):
    with Image.open(p) as im:
        assert im.format == "JPEG"
        return im.size, im.mode


def test_frame_preview_downsamples_before_stretch(tmp_path, monkeypatch):
    path = _light(str(tmp_path / "lights" / "big.fit"), shape=(2400, 3200))
    seen = []
    real = previews.stretch

    def spy(a, *args, **kwargs):
        seen.append(a.shape)
        return real(a, *args, **kwargs)
    monkeypatch.setattr(previews, "stretch", spy)
    out = previews.frame_preview(path, str(tmp_path / "c"), width=320)
    assert seen and max(seen[0][-2:]) <= 2 * 320
    size, _ = _jpeg_size(out)
    assert max(size) <= 320


def test_cfa_planes_keep_phase_when_strided():
    raw = np.zeros((40, 60), dtype=np.float32)
    raw[0::2, 0::2] = 1000   # R sites for RGGB
    raw[1::2, 1::2] = 3000   # B sites
    raw[0::2, 1::2] = 2000   # G sites
    raw[1::2, 0::2] = 2000
    r, g, b = previews._cfa_planes(raw, "RGGB", k=3)
    assert np.all(r == 1000) and np.all(g == 2000) and np.all(b == 3000)
