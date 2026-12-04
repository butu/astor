"""Ende-zu-Ende: synthetische Sternfelder → Scan → Vermessung → Bericht + Plan."""

import numpy as np




def star_field(seed, shape=(256, 384), fwhm=3.0, n=60, bg=1200):
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:shape[0], 0:shape[1]]
    img = np.full(shape, float(bg))
    s = fwhm / 2.355
    srng = np.random.default_rng(1)  # gleiche Sterne in allen Frames
    for _ in range(n):
        cy, cx = srng.uniform(10, shape[0] - 10), srng.uniform(10, shape[1] - 10)
        img += srng.uniform(2000, 20000) * np.exp(-((y - cy) ** 2 + (x - cx) ** 2) / (2 * s * s))
    img += rng.normal(0, 15, shape)
    return np.clip(img, 0, 65535).astype(np.uint16)


