import numpy as np

from tests.conftest import NINA_LIGHT


def synth_flat(h=200, w=300, g_center=33000, rb=(0.45, 0.55), vign=0.75, rb_extra_falloff=0.0):
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot(yy - h / 2, xx - w / 2) / np.hypot(h / 2, w / 2)
    prof = 1 - (1 - vign) * r ** 2
    img = np.zeros((h, w), np.float32)
    G = g_center * prof
    R = G * rb[0] * (1 - rb_extra_falloff * r ** 2)
    B = G * rb[1] * (1 - rb_extra_falloff * r ** 2)
    img[0::2, 0::2] = R[0::2, 0::2]
    img[0::2, 1::2] = G[0::2, 1::2]
    img[1::2, 0::2] = G[1::2, 0::2]
    img[1::2, 1::2] = B[1::2, 1::2]
    return np.clip(img, 0, 65535).astype(np.uint16)


def _flat_header(**kw):
    h = dict(NINA_LIGHT, IMAGETYP="FLAT", EXPOSURE=1.0, EXPTIME=1.0)
    h.pop("OBJECT")
    h.update(kw)
    return h


