"""Colour fringe correction, splitting and key figures on a synthetic master."""

import numpy as np



def synth_master(shape=(600, 900), shift_r=(0.6, 0.3), shift_b=(-0.5, 0.0), fwhm=3.0, noise=0.0008, seed=0):
    rng = np.random.default_rng(seed)
    srng = np.random.default_rng(42)
    H, W = shape
    y, x = np.mgrid[0:H, 0:W]
    s = fwhm / 2.355
    chans = []
    stars = [(srng.uniform(20, H - 20), srng.uniform(20, W - 20), srng.uniform(0.02, 0.3)) for _ in range(150)]
    for (dy, dx) in (shift_r, (0, 0), shift_b):
        img = np.full(shape, 0.05)
        for cy, cx, a in stars:
            img += a * np.exp(-((y - cy - dy) ** 2 + (x - cx - dx) ** 2) / (2 * s * s))
        chans.append(img + rng.normal(0, noise, shape))
    return np.array(chans, dtype=np.float32)


