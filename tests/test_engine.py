"""PixInsight helpers (command line, network paths) and hot pixel detection."""
import pytest

from astrostack.engines import pixinsight as pi


def test_comma_in_path_rejected():
    with pytest.raises(pi.StackError):
        pi.build_command("pi", "WBPP.js", ["dir=C:/a,b"])


def test_unc_and_network_targets_are_remote():
    assert pi.is_remote_path(r"\\JUPITER\disk2\vdB 152\LIGHT")
    assert pi.is_remote_path("//JUPITER/disk2/LIGHT")


def test_hotpixels_removed_stars_kept():
    import numpy as np
    from astrostack import hotpix
    rng = np.random.default_rng(1)
    img = rng.normal(1000, 20, (400, 600)).astype(np.float32)
    yy, xx = np.mgrid[0:400, 0:600]
    stars = [(50 + 37 * i % 350, 40 + 53 * i % 560, 3000 + 800 * (i % 7)) for i in range(40)]
    for y, x, a in stars:
        img += a * np.exp(-((yy - y) ** 2 + (xx - x) ** 2) / (2 * 1.8 ** 2))
    hot = [(rng.integers(5, 395), rng.integers(5, 595)) for _ in range(300)]
    for y, x in hot:
        img[y, x] += 5000
    mask, rep = hotpix.detect(img, is_cfa=True)
    found = sum(mask[y, x] for y, x in hot)
    assert found >= 0.9 * len(hot)
    star_px = np.zeros_like(mask)
    for y, x, a in stars:
        star_px |= (yy - y) ** 2 + (xx - x) ** 2 <= 9
    hot_px = np.zeros_like(mask)
    for y, x in hot:
        hot_px[y, x] = True
    assert (mask & star_px & ~hot_px).sum() <= 3          # stars stay untouched


