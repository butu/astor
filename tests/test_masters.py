"""Detect finished master calibration files (bias/dark/flat), prefer them and mark them as masters for WBPP."""
import numpy as np
from astropy.io import fits

from astrostack import xisf
from astrostack.engines import pixinsight as pi
from astrostack.fitsmeta import BIAS, FLAT

from .conftest import NINA_LIGHT, make_fits


def test_master_marked_for_wbpp(tmp_path):
    hb = dict(NINA_LIGHT, IMAGETYP="BIAS", EXPOSURE=0.0)
    p = make_fits(str(tmp_path / "Masters" / "masterBias.fits"), hb, shape=(20, 30), value=500)
    out = pi.fix_calibration([p], BIAS, str(tmp_path / "cache"))
    assert out[0] != p and fits.getheader(out[0])["IMAGETYP"] == "Master Bias"
    # already marked correctly → the original stays
    q = make_fits(str(tmp_path / "M2" / "masterFlat.fits"), dict(NINA_LIGHT, IMAGETYP="Master Flat"), shape=(20, 30))
    assert pi.fix_calibration([q], FLAT, str(tmp_path / "cache")) == [q]
    # XISF master without "Master" in the type → corrected XISF copy
    x = str(tmp_path / "M3" / "masterDark_600s.xisf")
    import os
    os.makedirs(os.path.dirname(x))
    xisf.write_image(x, np.full((1, 20, 30), 0.01, np.float32), {"IMAGETYP": "Dark", "EXPTIME": 600})
    from astrostack.fitsmeta import DARK
    o = pi.fix_calibration([x], DARK, str(tmp_path / "cache"))[0]
    assert xisf.read_header(o)["IMAGETYP"] == "Master Dark" and xisf.read_image(o).shape == (1, 20, 30)
