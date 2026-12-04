"""Translations: catalog completeness, placeholders, language choice."""
import json
import os
import re

import pytest

from astrostack import i18n

ROOT = os.path.join(os.path.dirname(__file__), "..", "astrostack")


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


CAT = json.loads(_read("locale/de.json"))
JS_KEYS = re.compile(r'_t\(("(?:[^"\\]|\\.)*")')


def _keys(html: str) -> set[str]:
    return {json.loads(m.group(1)) for m in JS_KEYS.finditer(html)}


@pytest.mark.parametrize("rel", ["web/static/index.html"])
def test_every_ui_text_has_a_german_translation(rel):
    missing = sorted(k for k in _keys(_read(rel)) if k not in CAT)
    assert not missing, missing[:20]


def test_placeholders_match_in_both_languages():
    for en, de in CAT.items():
        assert set(re.findall(r"\{\w+\}", en)) == set(re.findall(r"\{\w+\}", de)), en
        assert en.count("%") == de.count("%"), en


def test_catalog_values_are_german_and_not_empty():
    assert all(isinstance(v, str) and v for v in CAT.values())


def test_tr_falls_back_to_english_and_fills_values(monkeypatch):
    monkeypatch.setenv("B2_LANG", "de")
    assert i18n.tr("Cancel") == "Abbrechen"
    assert i18n.tr("{n} nights ago", n=3) == "vor 3 Nächten"
    assert i18n.tr("Text that is not in the catalog") == "Text that is not in the catalog"
    monkeypatch.setenv("B2_LANG", "en")
    assert i18n.tr("Cancel") == "Cancel"
    assert i18n.tr("{n} nights ago", n=3) == "3 nights ago"


def test_language_setting_and_system_default(monkeypatch):
    monkeypatch.delenv("B2_LANG", raising=False)
    assert i18n.resolve("en") == "en" and i18n.resolve("de") == "de"
    monkeypatch.setattr(i18n, "system_language", lambda: "de")
    assert i18n.resolve("") == "de" and i18n.resolve("fr") == "de"


def test_script_for_the_page(monkeypatch):
    monkeypatch.setenv("B2_LANG", "de")
    js = i18n.script()
    assert js.startswith("window.B2_I18N=")
    data = json.loads(js[len("window.B2_I18N="):-1])
    assert data["lang"] == "de" and data["strings"]["Cancel"] == "Abbrechen" and "en" in data["languages"]


GERMAN_WORDS = re.compile(r"[äöüÄÖÜß]|\b(und|nicht|Projekte|Einstellungen|Nächte|Belichtung|Ordner|noch|wird)\b")


def test_pages_in_english_show_no_german(tmp_path, monkeypatch):
    """English UI: start page, project overview, frames, gallery, history, settings."""
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    from .test_web_ui import App, pid_of
    monkeypatch.setenv("B2_LANG", "en")
    from astrostack import settings as settings_mod
    monkeypatch.setattr(settings_mod, "LOAD_PROBLEMS", [])
    a = App(str(tmp_path), monkeypatch)
    try:
        a.core.create_project("vdB 131", [a.data], "Iris nebula")
        assert a.core.tasks.wait_idle(60)
        pid = pid_of(a, "vdB 131")
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={"width": 1400, "height": 900})
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            seen = {}
            for route in ("#/", "#/p/%d/overview" % pid, "#/p/%d/frames" % pid, "#/p/%d/gallery" % pid,
                          "#/verlauf", "#/kalibrierung"):
                pg.goto(a.url + route)
                pg.wait_for_timeout(1500)
                seen[route] = pg.inner_text("body")
            pg.click("#setBtn")
            pg.wait_for_timeout(800)
            seen["settings"] = pg.inner_text("#setDlg")
            b.close()
        assert not errors, errors
        bad = {r: sorted(set(ln.strip()[:120] for ln in t.splitlines() if GERMAN_WORDS.search(ln))) for r, t in seen.items()}
        assert not any(bad.values()), bad
    finally:
        a.stop()


def _py_keys() -> set[str]:
    import ast
    keys = set()
    for dp, _, fs in os.walk(ROOT):
        for f in fs:
            if f.endswith(".py"):
                tree = ast.parse(open(os.path.join(dp, f), encoding="utf-8").read())
                for n in ast.walk(tree):
                    if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "tr" and n.args \
                            and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                        keys.add(n.args[0].value)
    return keys


def test_every_server_text_has_a_german_translation():
    missing = sorted(k for k in _py_keys() if k not in CAT)
    assert not missing, missing[:20]


def test_report_template_is_translated():
    """Every text of the raw data report has a German translation and reaches the page."""
    from astrostack.report import build
    tpl = _read("report/template.html")
    assert not re.search(r"[äöüÄÖÜß]", tpl)
    strings = build.report_strings(tpl, "de")
    keys = {re.sub(r"\\(.)", r"\1", m) for m in build._T_CALL.findall(tpl)}
    assert not sorted(keys - set(strings)), sorted(keys - set(strings))[:20]
    for k in ("Raw data report", "Star shape across the field", "Sky & moon", "Click: 100 % / fit", "Sky map: position of object and moon"):
        assert k in strings, k
    assert build.report_strings(tpl, "en") == {}
