"""Persistent, offline-capable preview cache: prepare once, then serve without touching originals."""
import json
import os

import numpy as np
from astropy.io import fits
from PIL import Image

from astrostack import analyze, previews


def _light(path, value=20000, shape=(64, 96)):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = np.full(shape, value, dtype=np.uint16)
    data[::7, ::5] += 5000
    hdr = fits.Header({"IMAGETYP": "LIGHT", "EXPTIME": 60.0, "BAYERPAT": "RGGB"})
    fits.PrimaryHDU(data, header=hdr).writeto(path, overwrite=True)
    return path


def _frame(path, bayer="RGGB"):
    from astrostack.fitsmeta import FrameMeta
    return FrameMeta(path=path, bayer=bayer)


def _manifest(adir):
    with open(os.path.join(adir, "previews.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _record(adir, path):
    return _manifest(adir)["frames"][path]


def _jpeg_size(p):
    with Image.open(p) as im:
        assert im.format == "JPEG"
        return im.size


def _no_original_io(monkeypatch, path):
    real_stat = os.stat

    def guard(p, *a, **k):
        if os.path.abspath(str(p)) == os.path.abspath(path):
            raise AssertionError("cached read touched the original")
        return real_stat(p, *a, **k)
    monkeypatch.setattr(os, "stat", guard)
    monkeypatch.setattr(previews.catalog, "file_sig", lambda p: (_ for _ in ()).throw(AssertionError("file_sig")))
    monkeypatch.setattr(previews.imageio, "load", lambda p: (_ for _ in ()).throw(AssertionError("imageio.load")))


def _interleave_full(monkeypatch, trigger, target, adir, cache):
    """Run full_prepare between prepare's manifest read and its write, with a separate manifest snapshot."""
    real = previews._record_from_raw
    fired = []

    def wrapper(*args, **kwargs):
        record = real(*args, **kwargs)
        if args[0] == trigger and not fired:
            fired.append(True)
            previews._MANIFEST_CACHE.clear()
            previews._MANIFEST_INDEX.clear()
            previews.full_prepare(target, adir, preview_cache_dir=cache)
        return record
    monkeypatch.setattr(previews, "_record_from_raw", wrapper)


def _drop_screen(path, adir, cache):
    media = previews.cached_media(path, adir, "screen", preview_cache_dir=cache)
    os.remove(media["path"])   # force the next prepare to render the frame again


def test_cfa_full_resolution_keeps_native_green_detail():
    raw = np.zeros((16, 16), dtype=np.float32)
    raw[0::2, 0::2] = 5000       # R sites
    raw[1::2, 1::2] = 5000       # B sites
    raw[0::2, 1::2] = 1000       # G1: would be flattened by superpixel averaging
    raw[1::2, 0::2] = 30000      # G2
    im = previews._cfa_full_image(raw, "RGGB")
    arr = np.asarray(im)
    assert arr.shape == (16, 16, 3)
    assert arr[0, 1, 1] != arr[1, 0, 1], "native G sites must not be averaged away"


def test_full_stretch_matches_shared_stretch():
    from astrostack.stackqa import stretch
    rng = np.random.default_rng(7)
    a = np.clip(rng.normal(0.2, 0.08, (3, 32, 48)), 0, 1).astype(np.float32)
    lo, beta = previews._stretch_params(a)
    assert np.allclose(previews._apply_stretch(a, lo, beta), stretch(a, target=0.2), atol=1e-6)


def _inline_pool(monkeypatch):
    """Run analyze workers in-process so monkeypatched decoders actually apply."""
    class Inline:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def map(self, fn, items):
            return map(fn, items)
    monkeypatch.setattr(analyze, "ProcessPoolExecutor", Inline)


