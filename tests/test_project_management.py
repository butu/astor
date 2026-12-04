"""Projektverwaltung: Archivieren, Stack-Metadaten, Quellordner-Flag und Stack-Sperre."""
import json
import os

import pytest

from astrostack import project
from astrostack.settings import Settings


def _project(base, name="M31", runs=True, roots=None):
    pdir = os.path.join(base, "projects", name)
    os.makedirs(os.path.join(pdir, "stacks"), exist_ok=True)
    plan = {"target": name, "total_frames": 10 if runs else 0, "options": {},
            "runs": [{"name": "RGB", "lightCount": 10, "enabled": True}] if runs else []}
    json.dump(plan, open(os.path.join(pdir, "plan.json"), "w"))
    json.dump({"roots": roots or [], "target": name}, open(os.path.join(pdir, "sources.json"), "w"))
    return pdir


def test_create_with_roots_requires_analysis_and_rejects_duplicates(tmp_path):
    s = Settings(workdir=str(tmp_path / "w"))
    a = str(tmp_path / "data")
    pdir = project.create_project(s, "M42", [a, a + "/"])
    assert project.sources(pdir)["analysis_required"] is True
    assert project.sources(pdir)["roots"] == [a]
    with pytest.raises(ValueError):
        project.create_project(s, "M42", [])
    # ohne Namen kein Fehler mehr, sondern ein freier Standardname (Name ist optional)
    assert project.meta(project.create_project(s, "   ", []))["name"] == "Neues Projekt"


def test_scan_and_calibration_receive_shared_catalog_dir(tmp_path, monkeypatch):
    from astrostack import discover
    s = Settings(workdir=str(tmp_path / "w"))
    seen = {}
    monkeypatch.setattr(discover, "scan", lambda roots, opt, progress=None: seen.setdefault("scan", opt) and None)
    project.scan([str(tmp_path)], s)
    assert seen["scan"].catalog_dir == os.path.join(s.workdir, "cache", "catalog")
    assert project.catalog_dir(s) == os.path.join(s.workdir, "cache", "catalog")


def test_project_facts_prefers_hours_total_over_used_hours(tmp_path):
    pdir = _project(str(tmp_path / "w"))
    json.dump({"lights": [dict(target="M31", filter="Ha", frames=3, hours=1.0, hours_total=2.5, nights={})]},
              open(os.path.join(pdir, "inventory.json"), "w"))
    assert project.project_facts(pdir, {"runs": []}, [])["hours_total"] == 2.5
    json.dump({"lights": [dict(target="M31", filter="Ha", frames=3, hours=1.0, nights={})]},
              open(os.path.join(pdir, "inventory.json"), "w"))
    assert project.project_facts(pdir, {"runs": []}, [])["hours_total"] == 1.0


# ------------------------------------------------------------ Fail-closed bei Reanalyse


def test_project_name_is_optional(tmp_path):
    from astrostack import project
    from astrostack.settings import Settings
    s = Settings(workdir=str(tmp_path / "work"))
    a = project.create_project(s, "", [])
    b = project.create_project(s, "  ", [])
    assert project.meta(a)["name"] == "Neues Projekt" and project.meta(b)["name"] == "Neues Projekt 2"


def test_image_picker_filter_is_valid_for_the_app_window():
    # pywebview lehnt Filter mit Leerzeichen zwischen den Endungen ab → früher erschien ein Texteingabe-Notbehelf
    import re
    from astrostack.web import desktop as server
    flt = "Bilder (%s)" % server.IMAGE_PATTERNS.replace(" ", ";")
    assert re.search(r'^([\w ]+)\((\*(?:\.(?:\w+|\*))*(?:;\*(?:\.(?:\w+|\*))*)*)\)$', flt)
