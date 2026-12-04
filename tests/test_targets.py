"""Ziele: Schreibweisen vereinheitlichen, Vorschau vor dem Anlegen, Zusammenlegen, Überspringen, bestehende Projekte."""


from .conftest import NINA_LIGHT, make_fits
from .test_e2e import star_field


def L(r, obj, night, i, ra=None, dec=None, filt="RGB"):
    h = dict(NINA_LIGHT, OBJECT=obj, FILTER=filt, **{"DATE-OBS": "%sT21:%02d:00" % (night, i)})
    if ra is not None:
        h.update(RA=ra, DEC=dec)
    make_fits(f"{r}/{obj}/{night}/{filt}/L_{i}.fits", h, data=star_field(i))


