"""Choose flats/bias/darks in the plan yourself: candidate, none, own folder, back to the suggestion – survives reanalysis."""

from .conftest import NINA_LIGHT, make_fits
from .test_calibcheck import _flat_header, synth_flat
from .test_e2e import star_field


def _data(r):
    for i in range(3):
        make_fits(f"{r}/vdB 15/2026-04-08/RGB/L_{i}.fits",
                  dict(NINA_LIGHT, FILTER="RGB", **{"DATE-OBS": "2026-04-08T21:%02d:00" % i}), data=star_field(i))
    for i in range(20):   # panel series
        make_fits(f"{r}/FLAT/FLAT_2026-04-14/RGB/p_{i}.fits",
                  _flat_header(FILTER="RGB", EXPOSURE=0.062, EXPTIME=0.062, **{"DATE-OBS": "2026-04-14T15:20:%02d" % i}),
                  data=synth_flat(h=256, w=384))
    for i in range(8):    # second, smaller series
        make_fits(f"{r}/FLAT/FLAT_2026-04-13/RGB/q_{i}.fits",
                  _flat_header(FILTER="RGB", **{"DATE-OBS": "2026-04-13T15:20:%02d" % i}), data=synth_flat(h=256, w=384))
    # bias outside the source folders, NINA snapshot (IMAGETYP=LIGHT)
    hb = dict(NINA_LIGHT, EXPOSURE=0.0001, EXPTIME=0.0001)
    hb.pop("OBJECT")
    for i in range(6):
        make_fits(f"{r}/../anderswo/MeineBias/b_{i}.fits", hb, shape=(256, 384), value=500)


