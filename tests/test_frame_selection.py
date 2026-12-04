"""Frameauswahl pro Projekt: gemeinsame Kalibrierdateien, Plan-Konsistenz, fehlende Messungen."""
import json
import os
from types import SimpleNamespace as NS


from astrostack import discover, project


def _pdir(base, name):
    pdir = os.path.join(base, "projects", name)
    os.makedirs(os.path.join(pdir, "analysis"), exist_ok=True)
    json.dump({"roots": [], "target": name}, open(os.path.join(pdir, "sources.json"), "w"))
    return pdir


def _shared_flat(folder, names=("F1.fits", "F2.fits")):
    os.makedirs(folder, exist_ok=True)
    cs = discover.CalibSet(type="flats", filter="Ha", settings=(), folder=folder, exposure=2.0, session="s1")
    cs.frames = []
    for n in names:
        p = os.path.join(folder, n)
        open(p, "wb").write(b"SIMPLE")
        cs.frames.append(NS(path=p, excluded=False, filter="Ha", night=None))
    return cs


def _plan_base(pdir, flats):
    plan = {"target": "M31", "total_frames": 2, "options": {},
            "runs": [{"name": "Ha", "filter": "Ha", "enabled": True, "lightCount": 2, "flats": list(flats),
                      "flat_set": os.path.dirname(flats[0]) if flats else None}]}
    json.dump(plan, open(os.path.join(pdir, "plan_base.json"), "w"))


def _light_group(paths):
    frames = [NS(path=p, exposure=300.0, alt=60.0, night="2026-10-12", excluded=False, filter="RGB") for p in paths]
    return NS(target="M31", filter="RGB", filter_kind="broadband", is_osc=True,
              settings=("cam", 100, 50, "High", 1, 6000, 4000), frames=frames)


def test_unmeasured_light_is_fail_closed_in_plan(tmp_path):
    from astrostack import plan as plan_mod
    g = _light_group(["/d/L1.fits", "/d/L2.fits"])
    rows = [dict(path="/d/L1.fits", status="ok", pixscale=1.2, fwhm_as=2.5)]
    p = plan_mod.build_plan("M31", [g], rows, [], [], str(tmp_path), unmeasured={"/d/L2.fits"})
    assert p["runs"][0]["lights"] == ["/d/L1.fits"], "fehlgeschlagene Messung darf nicht still gestackt werden"
    assert p["runs"][0]["lightCount"] == 1


def test_plan_without_measurement_info_keeps_legacy_behaviour(tmp_path):
    from astrostack import plan as plan_mod
    g = _light_group(["/d/L1.fits", "/d/L2.fits"])
    p = plan_mod.build_plan("M31", [g], [], [], [], str(tmp_path))
    assert p["runs"][0]["lights"] == ["/d/L1.fits", "/d/L2.fits"]


def test_legacy_project_without_frames_json_lists_lights_from_metrics(tmp_path):
    pdir = _pdir(str(tmp_path / "w"), "Alt")
    open(os.path.join(pdir, "analysis", "metrics.csv"), "w").write(
        "path,night,excluded,filter,nstars\n/d/L1.fits,2026-10-12,0,Ha,500\n/d/L2.fits,2026-10-12,1,Ha,\n")
    fr = {f["path"]: f for f in project.frames(pdir)}
    assert set(fr) == {"/d/L1.fits", "/d/L2.fits"}, "alte Projekte dürfen in der Ansicht nicht leer sein"
    assert fr["/d/L1.fits"]["type"] == "light" and fr["/d/L1.fits"]["selected"] is True
    assert fr["/d/L2.fits"]["selected"] is False


def _two_object_root(tmp_path):
    from tests.conftest import NINA_LIGHT, make_fits
    data = tmp_path / "data"
    for obj in ("M 31", "M 42"):
        for i in range(2):
            make_fits(str(data / obj / ("L_%d.fits" % i)), dict(NINA_LIGHT, OBJECT=obj), shape=(32, 48))
    return str(data)


