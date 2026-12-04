"""Kamera zwischen Nächten gedreht → je Nachtgruppe eigene Flats (WBPP Grouping Keyword über Verknüpfungen)."""

from astrostack.engines import pixinsight as pi

from .conftest import NINA_LIGHT, make_fits
from .test_calibcheck import _flat_header, synth_flat
from .test_e2e import star_field


def _data(r):
    for night, rot in (("2026-04-07", 273.5), ("2026-04-08", 273.6), ("2026-04-20", 93.4)):
        for i in range(3):
            make_fits(f"{r}/vdB 15/{night}/RGB/L_{night}_{i}.fits",
                      dict(NINA_LIGHT, OBJECT="vdB 15", FILTER="RGB", ROTATOR=rot, **{"DATE-OBS": "%sT21:%02d:00" % (night, i),
                                                                     "DATE-LOC": "%sT23:%02d:00" % (night, i)}),
                      data=star_field(i))
    for day, rot in (("2026-04-09", 273.5), ("2026-04-21", 93.4)):
        for i in range(12):
            make_fits(f"{r}/FLAT/FLAT_{day}/RGB/f_{i}.fits",
                      _flat_header(FILTER="RGB", ROTATOR=rot, **{"DATE-OBS": "%sT10:00:%02d" % (day, i),
                                                                 "DATE-LOC": "%sT12:00:%02d" % (day, i)}),
                      data=synth_flat(h=256, w=384))


def test_unc_and_network_targets_are_remote():
    assert pi.is_remote_path(r"\\JUPITER\disk2\vdB 152\LIGHT")
    assert pi.is_remote_path("//JUPITER/disk2/LIGHT")


