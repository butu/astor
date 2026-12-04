"""Selbsttest auf dem echten Rechner: kleiner synthetischer Datensatz → Analyse → Stacking mit dem echten PixInsight.

Prüft genau die Dinge, die Linux-Tests nicht sehen: Netzlaufwerk, Komma im Ordnernamen, Flat-Gruppen, Symlink-Recht
(Entwicklermodus), lange Pfade, WBPP-Version und die Hotpixel-Korrektur in PixInsight. Der Testordner wird nur neu
angelegt (``b2stacker-selbsttest, mit Komma``) – vorhandene Daten werden nicht angefasst. Das Testprojekt liegt in einem
eigenen Arbeitsordner (``<arbeitsverzeichnis>/selbsttest``) und erscheint nicht in der Projektliste.
"""
from __future__ import annotations

import os

import numpy as np
from .i18n import tr

TEST_DIR = "b2stacker-selbsttest, mit Komma"
NIGHTS = (("2026-01-10", 273.5), ("2026-01-17", 93.4))


def _fits(path, header, data):
    from astropy.io import fits
    os.makedirs(os.path.dirname(path), exist_ok=True)
    hdu = fits.PrimaryHDU(data)
    for k, v in header.items():
        hdu.header[k] = v
    hdu.writeto(path, overwrite=True)


def _stars(seed, shape=(800, 1200), n=260, fwhm=3.2, bg=1100):
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:shape[0], 0:shape[1]]
    img = np.full(shape, float(bg))
    s = fwhm / 2.355
    srng = np.random.default_rng(7)
    dx, dy = rng.uniform(-6, 6, 2)                       # leichtes Dithering
    for _ in range(n):
        cy, cx = srng.uniform(12, shape[0] - 12) + dy, srng.uniform(12, shape[1] - 12) + dx
        amp = srng.uniform(1500, 22000)
        r0, r1 = int(max(cy - 10, 0)), int(min(cy + 11, shape[0]))
        c0, c1 = int(max(cx - 10, 0)), int(min(cx + 11, shape[1]))
        img[r0:r1, c0:c1] += amp * np.exp(-((y[r0:r1, c0:c1] - cy) ** 2 + (x[r0:r1, c0:c1] - cx) ** 2) / (2 * s * s))
    img += rng.normal(0, 18, shape)
    return np.clip(img, 0, 65535).astype(np.uint16)


BASE = {"EXPOSURE": 120.0, "EXPTIME": 120.0, "GAIN": 120, "OFFSET": 30, "BAYERPAT": "RGGB", "XBINNING": 1,
        "INSTRUME": "b2stacker self-test", "CCD-TEMP": -10.0, "SET-TEMP": -10.0, "FOCALLEN": 800.0, "XPIXSZ": 3.76,
        "SITELAT": 48.86, "SITELONG": 15.01, "SWCREATE": "N.I.N.A. 3.2.0.9001 (x64)"}


def make_dataset(folder: str, log=print) -> str:
    """Lights (2 Nächte, Kamera gedreht), Flats je Stellung, Bias, Darks – alles unter einem Ordner mit Komma."""
    root = os.path.join(folder, TEST_DIR)
    if os.path.isdir(root) and os.listdir(root):
        log("Test data present: %s" % root)
        return root
    log("Creating test data: %s" % root)
    k = 0
    for night, rot in NIGHTS:
        for i in range(4):
            h = dict(BASE, IMAGETYP="LIGHT", OBJECT=tr("Self-test"), FILTER="RGB", ROTATOR=rot, RA=150.0, DEC=30.0,
                     **{"DATE-OBS": "%sT20:%02d:00" % (night, 5 * i), "DATE-LOC": "%sT21:%02d:00" % (night, 5 * i)})
            _fits(os.path.join(root, "Lights", night, "Light_Selbsttest_120s_%04d.fits" % k), h, _stars(k))
            k += 1
    yy, xx = np.mgrid[0:800, 0:1200]
    vign = 1 - 0.25 * (((yy - 400) / 400.0) ** 2 + ((xx - 600) / 600.0) ** 2)
    for night, rot in NIGHTS:
        for i in range(5):
            h = dict(BASE, IMAGETYP="FLAT", EXPOSURE=1.5, EXPTIME=1.5, FILTER="RGB", ROTATOR=rot,
                     **{"DATE-OBS": "%sT06:00:%02d" % (night, i), "DATE-LOC": "%sT07:00:%02d" % (night, i)})
            data = np.clip(28000 * vign + np.random.default_rng(100 + i).normal(0, 60, vign.shape), 0, 65535).astype(np.uint16)
            _fits(os.path.join(root, "Bias, Darks, Flats", "Flats", night, "Flat_%04d.fits" % i), h, data)
    for i in range(5):
        h = dict(BASE, IMAGETYP="BIAS", EXPOSURE=0.0001, EXPTIME=0.0001)
        data = np.clip(500 + np.random.default_rng(200 + i).normal(0, 8, (800, 1200)), 0, 65535).astype(np.uint16)
        _fits(os.path.join(root, "Bias, Darks, Flats", "Bias", "Gain 120", "Bias_%04d.fits" % i), h, data)
    for i in range(5):                                   # Darks wie die Lights (120 s, Gain 120, -10 °C)
        h = dict(BASE, IMAGETYP="DARK", **{"DATE-OBS": "2026-01-18T08:00:%02d" % i})
        rng = np.random.default_rng(300 + i)
        data = np.clip(510 + rng.normal(0, 9, (800, 1200)), 0, 65535)
        data[np.random.default_rng(7).integers(0, 800, 40), np.random.default_rng(8).integers(0, 1200, 40)] = 9000
        _fits(os.path.join(root, "Bias, Darks, Flats", "Darks", "120s", "Dark_%04d.fits" % i), h,
              data.astype(np.uint16))
    return root


