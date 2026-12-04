"""Selection state per project: plan membership, project-owned calibration sets, offline switching."""
import json
import os


from astrostack import project

from .conftest import NINA_LIGHT, make_fits
from .test_calibcheck import _flat_header, synth_flat
from .test_e2e import star_field


def _data(tmp_path, extra_flat_set=False, rejected=False, bad_header=False):
    root = tmp_path / "data"
    for i in range(3):
        make_fits(str(root / "vdB 131" / "2026-10-12" / "HaO3" / ("L_%d.fits" % i)),
                  dict(NINA_LIGHT, **{"DATE-OBS": "2026-10-12T20:%02d:00" % (10 * i)}),
                  data=star_field(i, shape=(64, 64), n=20))
    if rejected:
        make_fits(str(root / "vdB 131" / "_rejected" / "2026-10-12" / "HaO3" / "L_bad.fits"),
                  dict(NINA_LIGHT, **{"DATE-OBS": "2026-10-12T20:59:00"}),
                  data=star_field(9, shape=(64, 64), n=20))
    if bad_header:
        (root / "vdB 131" / "2026-10-12" / "HaO3" / "L_broken.fits").write_bytes(b"not a fits file" * 20)
    for i in range(6):
        make_fits(str(root / "FLAT" / "FLAT_2026-10-12" / "HaO3" / ("flat_%d.fits" % i)),
                  _flat_header(FILTER="HaO3", **{"DATE-OBS": "2026-10-12T18:00:%02d" % i}),
                  data=synth_flat(h=64, w=64))
    if extra_flat_set:
        for i in range(4):
            make_fits(str(root / "FLAT" / "FLAT_2026-09-01" / "HaO3" / ("old_%d.fits" % i)),
                      _flat_header(FILTER="HaO3", **{"DATE-OBS": "2026-09-01T18:00:%02d" % i}),
                      data=synth_flat(h=64, w=64))
    for i in range(6):
        make_fits(str(root / "BIAS" / "2026-10-12" / ("b_%d.fits" % i)),
                  dict(NINA_LIGHT, IMAGETYP="BIAS", EXPOSURE=0.0001, EXPTIME=0.0001, FILTER="HaO3"),
                  shape=(64, 64), value=500)
    return str(root)


def _plan(pdir):
    return json.load(open(os.path.join(pdir, "plan.json"), encoding="utf-8"))


def _rows(pdir):
    return {f["path"]: f for f in project.frames(pdir)}


def _checked(pdir):
    return {p for p, f in _rows(pdir).items() if f["type"] == "light" and f["selected"]}


def _plan_lights(plan):
    return {p for r in plan["runs"] for p in r.get("lights", [])}


