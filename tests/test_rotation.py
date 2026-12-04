import math

import numpy as np



def field(angle_deg=0.0, shift=(0, 0), n=70, shape=(260, 390), seed=3, noise=2.0):
    rng = np.random.default_rng(seed)
    pts = rng.uniform([20, 20], [shape[0] - 20, shape[1] - 20], size=(n, 2))
    flux = rng.uniform(200, 3000, n)
    c = np.array(shape) / 2
    a = math.radians(angle_deg)
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    p2 = (pts - c) @ R.T + c + shift
    y, x = np.mgrid[0:shape[0], 0:shape[1]]
    img = np.full(shape, 100.0)
    for (py, px), f in zip(p2, flux):
        if 3 < py < shape[0] - 3 and 3 < px < shape[1] - 3:
            img += f * np.exp(-((y - py) ** 2 + (x - px) ** 2) / (2 * 1.1 ** 2))
    return img + np.random.default_rng(seed + 1).normal(0, noise, shape)


