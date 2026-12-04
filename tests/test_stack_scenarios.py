"""Stacking-Szenarien aus echten Windows-Berichten, mit nachgebautem PixInsight als eigenem Prozess.

Bericht 0.8: Kalibrierordner „Bias, Darks, Flats“ (Komma), Lights auf dem NAS, Kamera zwischen den Nächten gedreht
(Flat-Gruppen), nur ein Teil der Lights gewählt. Auf Windows laufen dieselben Szenarien zusätzlich über eine echte
Netzwerkfreigabe (\\\\localhost\\C$\\…), auf der Junctions scheitern wie auf einem NAS.
"""
import os
import sys

import pytest

from astrostack import staging
from astrostack.engines import pixinsight as pi

from .conftest import NINA_LIGHT, make_fits
from .test_calibcheck import _flat_header, synth_flat
from .test_e2e import star_field

NIGHTS = (("2026-02-14", 273.5), ("2026-02-20", 93.4), ("2026-03-01", 183.2))
CAL = "Bias, Darks, Flats"


def build(root, flat_sets="one", bias=5):
    for night, rot in NIGHTS:
        for i in range(3):
            make_fits(f"{root}/C11/NGC3486/Lights/RGB/{night}/Light_NGC3486_180s_{night}_{i:04d}.fits",
                      dict(NINA_LIGHT, OBJECT="NGC3486", FILTER="RGB", ROTATOR=rot,
                           **{"DATE-OBS": "%sT21:%02d:00" % (night, i), "DATE-LOC": "%sT22:%02d:00" % (night, i)}),
                      data=star_field(i))
    sets = [(NIGHTS[0][0], NIGHTS[0][1])] if flat_sets == "one" else list(NIGHTS)
    for night, rot in sets:
        for i in range(6):
            make_fits(f"{root}/C11/{CAL}/Flats/RGB/{night}/Flat_{i:04d}.fits",
                      _flat_header(FILTER="RGB", ROTATOR=rot, **{"DATE-OBS": "%sT06:00:%02d" % (night, i),
                                                                 "DATE-LOC": "%sT07:00:%02d" % (night, i)}),
                      data=synth_flat(h=256, w=384))
    hb = dict(NINA_LIGHT, IMAGETYP="Bias Frame", EXPOSURE=0.0001, EXPTIME=0.0001)
    hb.pop("OBJECT")
    for i in range(bias):
        make_fits(f"{root}/C11/{CAL}/Bias/Gain 120/Bias_{i:04d}.fits", hb, shape=(256, 384), value=500)


def unc(path: str) -> str | None:
    """C:\\x\\y → \\\\localhost\\C$\\x\\y (echte SMB-Freigabe auf Windows-Testrechnern)."""
    if sys.platform != "win32":
        return None
    drive, rest = os.path.splitdrive(os.path.abspath(path))
    u = "\\\\localhost\\%s$%s" % (drive.rstrip(":"), rest)
    return u if os.path.isdir(u) else None


def originals(root):
    return sorted(os.path.join(d, f) for d, _x, fs in os.walk(root) for f in fs)


@pytest.fixture(params=["local", "unc"])
def where(request, tmp_path):
    local = str(tmp_path / "nas")
    os.makedirs(local)
    if request.param == "unc":
        u = unc(local)
        if not u:
            pytest.skip("Netzwerkfreigabe \\\\localhost nur auf Windows-Testrechnern")
        return u
    return local


def test_staging_invariants_unit(tmp_path):
    """Gruppen auf Auswahl beschränken, gleiche Flats zusammenlegen, Sonderzeichen ersetzen – ohne PixInsight."""
    src = tmp_path / "a, b"
    files = {}
    for g in ("1", "2", "3"):
        for i in range(2):
            p = src / ("n%s" % g) / ("L%s_%d.fits" % (g, i))
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x")
            files.setdefault(g, []).append(str(p))
    flats = [str(src / "flat" / ("F%d.fits" % i)) for i in range(2)]
    for f in flats:
        os.makedirs(os.path.dirname(f), exist_ok=True)
        open(f, "wb").close()
    run = dict(lights=files["1"][:1] + files["2"], flat_groups=[dict(key=g, lights=files[g], flats=flats, nights=[g])
                                                                 for g in ("1", "2", "3")])
    lay = staging.prepare(run, dict(flats=flats, bias=[]), None, str(tmp_path / "job"), str(tmp_path / "cache"), 30000)
    assert len(lay.lights) == 3 and not lay.grouping           # gleiche Flats → zusammengelegt, kein Grouping
    assert not any("," in p for p in lay.lights + lay.calib["flats"])
    assert lay.calib["flats"] and all(os.path.exists(p) for p in lay.lights + lay.calib["flats"])
    pi.remove_link_tree(str(tmp_path / "job" / "_grp"))
    assert all(os.path.exists(p) for g in files.values() for p in g)   # Originale bleiben


ASIAIR = {"IMAGETYP": "Light", "EXPTIME": 180.0, "GAIN": 120, "OFFSET": 30, "BAYERPAT": "RGGB", "XBINNING": 1,
          "INSTRUME": "ZWO ASI294MC Pro", "CCD-TEMP": -10.0, "FOCALLEN": 2800.0, "XPIXSZ": 4.63, "RA": 85.25, "DEC": -2.46}
IC434_DIRS = ["Dual", "RGB/25.-27.12.2024", "RGB/29.12.2024", "RGB/04.03.2024", "RGB/30.12.2024", "RGB/31.12.2024",
              "RGB/30.01.2024", "RGB/10.01.2024", "RGB/25.02.2024"]


def build_ic434(root, n=2):
    base = os.path.join(root, "Pferdekopfnebel IC 434_17 Std")
    k = 0
    for d in IC434_DIRS:
        flt = "Dual" if d == "Dual" else "IR"
        for i in range(n):
            day = 10 + k % 18
            make_fits(os.path.join(base, "Lights", d, "Light_IC434_180.0s_Bin1_294MC_%s_gain120_202401%02d-21%02d46_%04d.fit"
                                   % (flt, day, i, k)),
                      dict(ASIAIR, FILTER=flt, **{"DATE-OBS": "2024-01-%02dT20:%02d:00" % (day, i)}), data=star_field(k))
            k += 1
    return base


def _lock_once(monkeypatch, then_fail=False):
    """Erster Versuch: „an Hotpixeln ausgerichtet“ (wie NGC 3486, Bericht 2 §13), danach normal."""
    from astrostack import wbpplog
    calls = []

    def fake_check(outdir, info):
        calls.append(outdir)
        if len(calls) == 1:
            if then_fail:
                monkeypatch.setenv("FAKEPI_FAIL_REGISTRATION", "1")
            return dict(frames=3, reference=None, log=None,
                        bad=[dict(file="L_%d.xisf" % i, why=["0,0 px"], lock=True) for i in range(2)])
        return dict(frames=3, reference=None, log=None, bad=[])
    monkeypatch.setattr(wbpplog, "check_registration", fake_check)
    monkeypatch.setattr(pi, "_cosmetic", lambda plan, run, *a, **k: run)      # Hotpixel-Weg hier nicht Thema
    return calls


def test_wbpp_parameters_clamped_before_start():
    p, notes = pi.check_wbpp_params({"hotPixelFilterRadius": "3", "maxStarDistortion": "0.45", "structureLayers": "x"})
    assert p["hotPixelFilterRadius"] == "2" and p["maxStarDistortion"] == "0.45" and "structureLayers" not in p
    assert len(notes) == 2


def test_calibration_substeps_from_wbpp_log():
    from astrostack import wbpplog
    t = wbpplog.CalibTracker(n_lights=28, n_flats=60)
    t.feed("[x] * Begin integration of Bias frames")
    t.feed("[x] * Writing master Bias frame")
    for i in range(60):
        t.feed("Calibration frame %d: G:/w/_grp/flats_652791f451/Flat_%04d.fit ---> G:/w/IR/calibrated/Flat_BIN-1_CFA/Flat_%04d_c.xisf" % (i, i, i))
    t.feed("[x] * Begin integration of Flat frames")
    for i in range(5):
        t.feed("Calibration frame %d: //JUPITER/disk2/L_%04d.fit ---> G:/w/IR/calibrated/Light_BIN-1_CFA/L_%04d_c.xisf" % (i, i, i))
    subs = {s["key"]: s for s in t.as_list()}
    assert subs["master_bias"]["state"] == "done"
    assert subs["cal_flat"]["done"] == 60 and subs["cal_flat"]["state"] == "done"
    assert subs["master_flat"]["state"] == "done"            # vom nächsten Unterschritt abgelöst
    assert subs["cal_light"]["done"] == 5 and t.lights_done == 5 and subs["cal_light"]["state"] == "now"
    assert "unkritisch" in wbpplog.hint_text("** Warning: Diagnostics: Cannot create files with a path longer than 256 characters", 175)


def test_path_estimate_matches_report():
    out = "C:\\Users\\Martin\\AstroStack\\projects\\NGC3486\\runs\\20261103-184152\\IR"
    est = pi.estimate_max_path(out, ["\\\\JUPITER\\disk2\\Flat_35.0ms_Bin1_294MC_IR_gain120_20260215-220434_0009.fit"])
    assert 170 <= est <= 215, est          # Lights bekommen längere Gruppenordner als die Flats im Bericht
