"""User interface (astrostack/web/static/index.html) in a real browser: Playwright + Chromium.

The server runs in the test process with a small synthetic data set and the fake PixInsight.
Without Playwright (e.g. in the Windows CI) the tests are skipped.

"""
import json
import os
import re
import subprocess
import sys
import threading

import pytest

try:
    from playwright.sync_api import expect, sync_playwright
except Exception:  # noqa: BLE001 – Playwright missing: skip all tests
    sync_playwright = None

from astrostack import core, handover, library
from astrostack import db as dbm
from astrostack.settings import Settings
from astrostack.web import server as web

from .conftest import NINA_LIGHT, make_fits
from .test_flow import _calib_tree, _stars
from .test_handover import FAKE

pytestmark = pytest.mark.skipif(sync_playwright is None, reason="Playwright not installed")


# ---------------------------------------------------------------- Testdaten

def make_dataset(root: str) -> str:
    """Like the fixture ``env`` + ``_calib_tree``: 6 lights (HaO3, RGB), flats, bias – real FITS files."""
    data = os.path.join(root, "Rohdaten, NAS")
    for i in range(3):
        make_fits(os.path.join(data, "vdB 131", "2026-10-12", "HaO3", "L_%04d.fits" % i),
                  dict(NINA_LIGHT, **{"DATE-OBS": "2026-10-12T20:%02d:00" % (10 * i)}), data=_stars(i))
    make_fits(os.path.join(data, "vdB 131", "_rejected", "L_9999.fits"), NINA_LIGHT, data=_stars(9))
    hf = dict(NINA_LIGHT, IMAGETYP="FLAT", EXPOSURE=1.0, EXPTIME=1.0,
              **{"DATE-OBS": "2026-10-31T17:00:00", "DATE-LOC": "2026-10-31T18:00:00"})
    hf.pop("OBJECT")
    for i in range(2):
        make_fits(os.path.join(data, "FLAT", "2026-10-31", "F_%04d.fits" % i), hf, shape=(128, 192), value=30000)
    make_fits(os.path.join(data, "Bias", "B_0000.fits"), dict(NINA_LIGHT, IMAGETYP="BIAS", EXPOSURE=0.0001,
                                                              EXPTIME=0.0001), shape=(128, 192), value=500)
    _calib_tree(data)
    return data


def fake_pixinsight(root: str):
    """Fake PixInsight as a real subprocess (as in test_core) → (exe, runner)."""
    exe = os.path.join(root, "pi", "bin", "PixInsight.exe")
    os.makedirs(os.path.dirname(exe), exist_ok=True)
    open(exe, "w").close()
    fake = os.path.join(root, "fakepi.py")
    with open(fake, "w", encoding="utf-8") as fh:
        fh.write(FAKE)

    def run(*a, **kw):
        return handover.run(*a, popen=lambda cmd, **k: subprocess.Popen(
            [sys.executable, fake] + cmd[1:], **{x: y for x, y in k.items() if x != "creationflags"}),
            poll_s=0.05, **kw)
    return exe, run


def fake_project(co, name: str, n: int, filters=("Ha", "OIII", "SII"), nights=("2026-08-14", "2026-09-02"),
                 thumb: str | None = None, skip_every: int = 7, offline: bool = True, obj: str = "") -> int:
    """Project with ``n`` made-up lights directly in the database (for many frames, months, filters).
        The source folder does not exist → "source offline", the check leaves the records alone."""
    db, ws = co.db, co.ws
    folders = [os.path.join(ws.root, "gibt-es-nicht", name)] if offline else []
    pid = library.create_project(db, ws, name, folders=folders)
    field = db.value("SELECT id FROM fields WHERE project_id = ?", (pid,))
    now = dbm.now()
    with db.transaction():
        if obj:
            db.execute("UPDATE projects SET object = ? WHERE id = ?", (obj, pid))
        db.execute("UPDATE source_folders SET online = 0 WHERE project_id = ?", (pid,))
        for i in range(n):
            night = nights[i % len(nights)]
            filt = filters[i % len(filters)]
            date = "%sT%02d:%02d:%02d" % (night, 20 + (i // 3600) % 4, (i // 60) % 60, i % 60)
            cur = db.execute(
                "INSERT INTO files (path, size, mtime_ns, checksum, discovered_at, header_version, type, filter, "
                "exposure, date_obs, night, object, width, height) VALUES (?, 1, 1, ?, ?, 1, 'light', ?, 300, ?, ?, ?, "
                "6000, 4000)",
                (os.path.join(ws.root, "fake", name, filt, "L_%05d.fits" % i), "%064d" % i, now, filt, date, night,
                 obj or name))
            fid = int(cur.lastrowid)
            db.execute("INSERT INTO project_files (project_id, file_id, field_id) VALUES (?, ?, ?)", (pid, fid, field))
            m = dict(nstars=300 + i % 50, fwhm=2.1 + (i % 13) / 10, ecc=0.4 + (i % 5) / 20, bg=1100 + i % 40, noise=14.2)
            db.execute("INSERT INTO frame_metrics (file_id, version, measured_at, nstars, fwhm, ecc, bg, noise, thumb, "
                       "data_json) VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (fid, now, m["nstars"], m["fwhm"], m["ecc"], m["bg"], m["noise"], thumb,
                        json.dumps(dict(m, date_obs=date, night=night, filter=filt, exptime=300))))
            if skip_every and i % skip_every == 3:
                db.execute("INSERT INTO file_status (project_id, file_id, status, origin, reason, decided_at) "
                           "VALUES (?, ?, 'skip', 'auto', 'Sterne unscharf (FWHM deutlich über dem Median)', ?)",
                           (pid, fid, now))
    return pid


def settings_file(root: str, workdir: str, pixinsight: str) -> str:
    sf = os.path.join(root, "settings.json")
    with open(sf, "w", encoding="utf-8") as fh:
        json.dump({"workdir": workdir, "pixinsight": pixinsight, "mcp_token": "t" * 40}, fh)
    return sf


class App:
    """Server + Core in the test process; ``url`` for the browser."""

    def __init__(self, root: str, monkeypatch=None, with_settings: bool = True):
        self.root = root
        self.data = make_dataset(root)
        exe, run = fake_pixinsight(root)
        work = os.path.join(root, "work")
        sf = settings_file(root, work, exe) if with_settings else os.path.join(root, "settings.json")
        if monkeypatch is not None:
            monkeypatch.setenv("ASTROSTACK_SETTINGS", sf)
        else:
            os.environ["ASTROSTACK_SETTINGS"] = sf
        self.core = core.Core(work, pixinsight=exe if with_settings else "", workers=1, stack_runner=run)
        self.srv = web.create(0, settings=Settings.load(), core=self.core, refresh=False)
        self.srv.poll_s = 0.05
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = self.srv.url

    def stop(self):
        if not self.srv.stopping.is_set():
            self.srv.stop()
        self.core.close()
        if self.srv.core is not self.core:                # the new working directory was taken over
            self.srv.core.close()


# ---------------------------------------------------------------- Fixtures

@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def app(tmp_path, monkeypatch):
    a = App(str(tmp_path), monkeypatch)
    co = a.core
    co.create_project("vdB 131", [a.data], "Iris-Nebel im Kepheus")
    assert co.tasks.wait_idle(60)
    thumb = co.db.value("SELECT thumb FROM frame_metrics WHERE thumb IS NOT NULL LIMIT 1")
    fake_project(co, "Herz-Nebel", 40, thumb=thumb, obj="IC 1805")
    fake_project(co, "Cirrus", 12, filters=("L", "R", "G", "B"), nights=("2025-12-01",), offline=False)
    yield a
    a.stop()


@pytest.fixture
def page(browser, app):
    ctx = browser.new_context(viewport={"width": 1400, "height": 900}, device_scale_factor=1)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(app.url)
    yield pg
    ctx.close()
    assert errors == [], errors


def pid_of(app, name):
    return library.find_project(app.core.db, name)


def pick(page, button, value):
    """Selection on a filter button (frames)."""
    page.click(button)
    page.locator("#selPop [data-v='%s']" % value).click()


def menu(page, opener, text):
    """Open a menu (button, or gallery tile by right click) and choose an item."""
    if isinstance(opener, str):
        page.locator(opener).click()
    else:
        opener.click(button="right")
    page.locator("#selPop .mi", has_text=text).click()


# ---------------------------------------------------------------- start page and new project

def test_start_page_tiles_search_sort_months_and_new_project(page, app, tmp_path):
    tiles = page.locator(".tile[data-pid]")
    expect(tiles).to_have_count(3)
    vdb = page.locator(".tile[data-pid]", has_text="vdB 131")
    expect(vdb.locator(".th")).to_have_text("1,0 h")                            # 6 Lights à 10 min
    expect(vdb.locator(".fbar1 i")).to_have_count(2)                                  # HaO3 + RGB
    expect(page.locator(".tile", has_text="Herz-Nebel").locator(".pill.err")).to_contain_text("Quelle offline")
    # sort by total exposure: Heart Nebula (40 × 5 min, minus rejected) first
    page.select_option("#sort", "hours")
    expect(tiles.first).to_contain_text("Herz-Nebel")
    page.select_option("#sort", "first")
    expect(tiles.first).to_contain_text("Cirrus")                                 # December 2025
    # search by name and object
    page.fill("#q", "ic 1805")
    expect(tiles).to_have_count(1)
    expect(tiles.first).to_contain_text("Herz-Nebel")
    page.fill("#q", "")
    expect(tiles).to_have_count(3)
    # by month: vdB 131 appears in July and in October
    # months as accordions, the newest open at the start; several can be open at once (feedback 5 Dec 2026) –
    # only the setting "solo mode" keeps one month open
    page.locator("label.tog", has_text="Nach Monat").click()
    heads = page.locator(".hmon .acch")
    expect(heads).to_have_count(5)
    expect(heads.first).to_contain_text("Oktober 2026")
    expect(page.locator(".hmon .acch[aria-expanded='true']")).to_have_count(1)
    expect(page.locator(".tile[data-pid]", has_text="vdB 131")).to_have_count(1)
    page.locator(".hmon .acch", has_text="Juli 2026").click()
    expect(page.locator(".hmon .acch[aria-expanded='true']")).to_have_count(2)
    expect(page.locator(".tile[data-pid]", has_text="vdB 131")).to_have_count(2)
    # solo mode: opening a month closes the others
    page.evaluate("S.boot.settings.solo_accordions=true")
    page.locator(".hmon .acch", has_text="Juli 2026").click()              # close July
    page.locator(".hmon .acch", has_text="Juli 2026").click()              # open it again – October closes
    expect(page.locator(".hmon .acch[aria-expanded='true']")).to_have_text(re.compile("Juli 2026"))
    expect(page.locator(".tile[data-pid]", has_text="vdB 131")).to_have_count(1)
    page.evaluate("S.boot.settings.solo_accordions=false")
    page.locator("label.tog", has_text="Nach Monat").click()
    expect(page.locator(".hmon")).to_have_count(0)

    # new project via the dialog (typing the path)
    page.click("#newBtn")
    page.fill("#npName", "Neu")
    page.fill("#npFolders input", os.path.join(app.data, "vdB 131"))
    page.click("#npOk")
    expect(page).to_have_url(re.compile(r"#/p/\d+$"))
    expect(page.locator("#pName")).to_have_text("Neu")
    assert app.core.tasks.wait_idle(60)
    expect(page.locator(".pmeta")).to_contain_text("6 von 7 Lights verwendet", timeout=10000)
    expect(page.locator("#tind")).to_contain_text("Alles erledigt")
    folders = app.core.project(pid_of(app, "Neu"))["folders"]
    assert folders[0]["path"].endswith("vdB 131")


def test_project_page_rename_describe_and_live_progress(page, app):
    pid = pid_of(app, "vdB 131")
    page.goto(app.url + "#/p/%d" % pid)
    expect(page.locator("#pName")).to_have_text("vdB 131")
    expect(page.locator(".pmeta")).to_contain_text("2 Nächte")
    expect(page.locator("#pTabs a")).to_have_text([re.compile(x) for x in ("Übersicht", "Frames", "Galerie", "Verlauf")])
    # source folders collapsed (quiet when everything is fine)
    expect(page.locator(".srcrow")).to_have_count(0)
    page.locator("#srcCard [data-ovs]").click()
    expect(page.locator(".srcrow")).to_have_count(1)
    # rename (Enter) and description
    page.click("#pRen")
    page.fill("#renIn", "Iris")
    page.press("#renIn", "Enter")
    expect(page.locator("#pName")).to_have_text("Iris")
    assert app.core.project(pid)["name"] == "Iris"
    page.click("#pDesc")
    page.fill("#descIn", "Neue Notiz")
    page.click("#descOk")
    expect(page.locator("#pDesc")).to_have_text("Neue Notiz")
    # without a description the item is in the menu
    app.core.describe(pid, "")
    page.reload()
    expect(page.locator("#pDesc")).to_have_count(0)
    menu(page, "#pMenu", "Beschreibung hinzufügen")
    page.fill("#descIn", "Wieder da")
    page.click("#descOk")
    expect(page.locator("#pDesc")).to_have_text("Wieder da")
    # analyze again: the job appears live in the header and ends with "All done"
    menu(page, "#pMenu", "Neu analysieren")
    expect(page.locator("#tind")).to_contain_text("Alles erledigt", timeout=30000)


def test_hide_project_and_bring_it_back(page, app):
    pid = pid_of(app, "Cirrus")
    page.goto(app.url + "#/p/%d" % pid)
    menu(page, "#pMenu", "Aus der Liste entfernen")
    page.click("#askOk")
    expect(page.locator(".tile[data-pid]")).to_have_count(2)
    assert app.core.project(pid)["name"] == "Cirrus"                              # only hidden
    page.click("#setBtn")
    expect(page.locator("#hidList")).to_contain_text("Cirrus")
    page.locator("[data-unhide]").click()
    expect(page.locator("#hidF")).to_be_hidden()
    assert any(p["id"] == pid for p in app.core.projects())


# ---------------------------------------------------------------- Frames

def test_frames_virtualized_grid_lightbox_and_keyboard(page, app):
    pid = fake_project(app.core, "Viele", 3000, thumb=None, skip_every=0)
    page.goto(app.url + "#/p/%d/frames" % pid)
    page.locator("#vgrid .vt").first.wait_for()
    page.click("#fStat")
    expect(page.locator("#selPop [data-v='all']")).to_contain_text(re.compile(r"3\s000"))      # number per status
    page.keyboard.press("Escape")
    n = page.locator("#vgrid .vt").count()
    assert 0 < n < 200, n                                                         # only visible tiles in the DOM
    page.locator("#view").evaluate("v => v.scrollTop = v.scrollHeight")
    expect(page.locator("#vgrid .vt[data-i='2999']")).to_be_attached()             # last tile rendered
    assert page.locator("#vgrid .vt").count() < 200
    # status filter and multiple selection
    pick(page, "#fStat", "skip")
    expect(page.locator("#vgrid")).to_contain_text("Keine Frames in dieser Auswahl")
    page.click("#fReset")
    page.locator("#view").evaluate("v => v.scrollTop = 0")
    first = page.locator("#vgrid .vt[data-i='0']")
    first.locator(".cb").click()
    page.locator("#vgrid .vt[data-i='4']").click(modifiers=["Shift"])
    expect(page.locator("#selBar")).to_contain_text("5 Frames ausgewählt")
    page.locator("#selBar [data-bulk='skip']").click()
    expect(page.locator("#vgrid .vt.skip")).to_have_count(5)
    expect(page.locator("#selBar")).to_be_hidden()                                # afterwards the selection is cleared
    page.click("#fStat")
    expect(page.locator("#selPop [data-v='skip']")).to_contain_text("5")
    page.keyboard.press("Escape")
    # keyboard on the selection
    first.locator(".cb").click()
    page.keyboard.press("v")
    expect(page.locator("#vgrid .vt.skip")).to_have_count(4)

    # large view in the small project with real images
    vdb = pid_of(app, "vdB 131")
    page.goto(app.url + "#/p/%d/frames" % vdb)
    expect(page.locator("#vgrid .vt")).to_have_count(7)
    page.locator("#vgrid .vt[data-i='0']").dblclick()
    lb = page.locator("#lb")
    expect(lb).to_be_visible()
    expect(page.locator("#lbN")).to_contain_text("1 von 7")
    expect(page.locator("#lbSide .meta").first).to_contain_text("FWHM")
    expect(page.locator("#lbMore")).to_contain_text("Gain")
    expect(page.locator("#lbLoad")).to_be_hidden(timeout=15000)                   # large preview loaded
    ids = [f["id"] for f in app.core.frames(vdb, limit=10)["frames"]]
    st = lambda i: app.core.frames(vdb, limit=10)["frames"][i]                    # noqa: E731
    page.keyboard.press("n")                                                      # don't use → next
    expect(page.locator("#lbN")).to_contain_text("2 von 7")
    _wait(lambda: st(0)["status"] == "skip" and st(0)["origin"] == "manual")
    page.keyboard.press("ArrowLeft")
    expect(page.locator("#lbSide .lbst")).to_contain_text("Nicht verwendet")
    expect(page.locator("#lbSide .lbst")).to_contain_text("Von dir entschieden")
    page.keyboard.press("a")                                                      # back to automatic
    _wait(lambda: st(0)["origin"] is None or st(0)["origin"] == "auto")
    page.keyboard.press("v")
    _wait(lambda: st(0)["status"] == "use" and st(0)["origin"] == "manual")
    for _ in range(8):
        page.keyboard.press("ArrowRight")
    expect(page.locator("#lbN")).to_contain_text("7 von 7")                       # stays at the end
    expect(page.locator("#lbMsg")).to_have_text("letztes Bild")
    page.keyboard.press("Escape")
    expect(lb).to_be_hidden()
    assert ids[0] == st(0)["id"]


def _wait(cond, timeout=10.0):
    import time
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return
        time.sleep(0.05)
    assert cond()


# ---------------------------------------------------------------- plan and stacking

def test_options_persist_and_single_run_stack_shows_progress(page, app):
    pid = pid_of(app, "vdB 131")
    page.goto(app.url + "#/p/%d/overview" % pid)
    expect(page.locator(".rstack")).to_have_count(2)
    ha = page.locator(".rstack", has_text="HaO3")
    run = lambda: next(r for r in app.core.plan(pid)["runs"] if r["filter"] == "HaO3")  # noqa: E731
    st = lambda k: next(x for x in run()["settings"] if x["key"] == k)  # noqa: E731
    ha.locator("[data-topt]").click()
    m = page.locator("#optModal")
    expect(m).to_contain_text("Optionen · HaO3")
    sel = m.locator("select[data-set$='|local_normalization']")
    s0 = st("local_normalization")
    expect(sel).to_have_value("auto")                                    # automatic (on/off)
    assert ("an" if s0["auto"] else "aus") in m.locator("button.uisel[data-for='opt_local_normalization']").inner_text()
    # choosing the same value as the automatic one explicitly: stays fixed
    sel.select_option("true" if s0["auto"] else "false")
    expect(m.locator(".optrow.fixed")).to_have_count(1)
    assert st("local_normalization")["fixed"]
    m.locator("select[data-set$='|rejection']").select_option("winsorized")
    expect(m.locator(".optrow.fixed")).to_have_count(2)
    # info button in the dialog: reason of the automatic choice
    m.locator(".optrow", has_text="Pixel-Rejection").locator(".ib").click()
    expect(page.locator("#tipPop")).to_contain_text("Pixel-Rejection")
    page.keyboard.press("Escape")                                        # Esc first closes the hint …
    expect(page.locator("#tipPop")).to_be_hidden()
    expect(m).to_be_visible()
    page.keyboard.press("Escape")                                        # … then the dialog
    expect(m).to_be_hidden()
    expect(ha.locator(".rfo")).to_contain_text("2 geändert")
    page.reload()
    ha.locator("[data-topt]").click()
    m.locator(".optsd summary").click()
    m.locator("[data-sd$='|structureLayers']").fill("6")
    m.locator("[data-sd$='|structureLayers']").blur()
    expect(m.locator(".sdrow .adj")).to_have_count(1)
    assert st("star_detection")["value"]["structureLayers"] == 6
    m.locator("[data-sd$='|structureLayers']").fill("")                  # empty = back to the suggestion
    m.locator("[data-sd$='|structureLayers']").blur()
    expect(m.locator(".sdrow .adj")).to_have_count(0)
    assert "structureLayers" not in st("star_detection")["edited_keys"]
    page.click("#planReset")
    expect(m.locator(".optrow.fixed")).to_have_count(0)
    m.locator(".mft [data-mx]").click()
    expect(ha.locator(".rfo")).to_contain_text("automatisch")
    # rename the run
    ha.hover()
    ha.locator("[data-rren]").click()
    page.fill("#txtIn", "Ha+OIII")
    page.click("#txtOk")
    ha = page.locator(".rstack", has_text="Ha+OIII")
    expect(ha).to_have_count(1)
    # stack only this filter: the gallery shows the running stack, at the end exactly one finished one
    app.core.decide(pid, [f["id"] for f in app.core.frames(pid)["frames"] if f["reason"] and f["status"] == "use"], "use")
    go = ha.locator("[data-go]")
    expect(go).to_be_enabled()
    os.environ["FAKE_STEP_S"] = "0.4"
    try:
        go.click()
        expect(page).to_have_url(re.compile(r"#/p/%d/gallery$" % pid))
        expect(page.locator("#runTile")).to_contain_text("Neuer Stack", timeout=10000)
        page.click("#runTile")
        expect(page.locator("#stackBox")).to_contain_text("gestackt", timeout=10000)
        assert app.core.tasks.wait_idle(60)
    finally:
        os.environ.pop("FAKE_STEP_S", None)
    expect(page.locator("#flowDlg")).to_be_hidden(timeout=10000)
    expect(page.locator(".gx2[data-sid]")).to_have_count(1, timeout=10000)
    expect(page.locator("#runTile")).to_have_count(0)
    stacks = app.core.stacks(pid)
    assert [s["run_label"] for s in stacks] == ["Ha+OIII"] and stacks[0]["status"] == "done"
    page.locator("#tind").click()
    expect(page.locator("#taskPop")).to_contain_text("fertig")


def test_missing_flats_block_until_decided(page, app):
    """Design v2: missing flats lock the filter until flats are chosen or "Without flats" is confirmed."""
    pid = pid_of(app, "vdB 131")
    co = app.core
    flats = [f["id"] for f in co.frames(pid, type_="flat")["frames"]]
    co.decide(pid, flats, "skip")
    page.goto(app.url + "#/p/%d/overview" % pid)
    ha = page.locator(".rstack", has_text="HaO3")
    expect(ha.locator(".nrow")).to_contain_text("Flats fehlen")
    expect(ha.locator("[data-go]")).to_be_disabled()
    expect(page.locator("#stackGo")).to_have_count(0)                           # no "Stack all" below the stacks
    ha.locator(".nrow").click()
    ha.locator("[data-noflats]").click()
    expect(ha).to_contain_text("Staub und Vignettierung")
    ha.locator("[data-noflatsno]").click()
    ha.locator("[data-noflats]").click()
    ha.locator("[data-noflatsok]").click()
    expect(ha.locator(".nrow")).not_to_contain_text("Flats fehlen")
    expect(ha).to_contain_text("Ohne Flats, von dir bestätigt")
    expect(ha.locator("[data-go]")).to_be_enabled()
    ha.locator("[data-unack]").click()
    expect(ha.locator(".nrow")).to_contain_text("Flats fehlen")
    expect(ha.locator("[data-go]")).to_be_disabled()


def test_flat_warning_ack_persists_and_expires_with_other_flats(page, app):
    """"Looks good": stored and only valid for exactly these flats."""
    pid = pid_of(app, "vdB 131")
    co = app.core
    run = next(r for r in co.plan(pid)["runs"] if r["filter"] == "HaO3")
    f = run["flats"][0]
    assert f["sig"] and not f["ok"]
    get = lambda: next(r for r in co.plan(pid)["runs"] if r["id"] == run["id"])["flats"][0]  # noqa: E731
    co.edit_plan(pid, runs={run["id"]: {"flat_ok": {f["night"]: f["sig"]}}})
    assert get()["ok"]
    co.decide(pid, f["file_ids"][:1], "skip")                                     # other flats → ask again
    assert get()["sig"] != f["sig"] and not get()["ok"]
    with pytest.raises(ValueError):
        co.edit_plan(pid, runs={run["id"]: {"flat_ok": True}})
    co.decide(pid, f["file_ids"][:1], "auto")
    # UI: fake a warning in the plan → "Looks good" stores the key, "Undo" deletes it
    co.edit_plan(pid, runs={run["id"]: {"flat_ok": None}})
    page.goto(app.url + "#/p/%d/overview" % pid)
    assert co.tasks.wait_idle(60)                 # opening re-checks the project; a redraw would undo the fake below
    page.wait_for_timeout(500)
    page.locator(".rstack", has_text="HaO3").locator(".nrow").click()
    res = page.evaluate("""() => { const r = S.P.plan.runs.find(x => x.filter === 'HaO3'), f = r.flats[0];
        f.verdict = 'critical'; f.hints = [{level: 'critical', title: 'Flats zu hell', text: 'x'}]; renderRuns();
        return nightState(f, []).t; }""")
    assert res == "Flats prüfen"
    page.locator("[data-ack]").click()
    _wait(lambda: get()["ok"])


def test_frames_to_check_counted_per_night_and_confirmed(page, app):
    """Yellow frames ("check"): used automatically but conspicuous; V confirms, the counter goes down."""
    pid = pid_of(app, "vdB 131")
    co = app.core
    # the test stars are elongated: all 3 HaO3 lights are conspicuous but used
    auto = [f for f in co.frames(pid)["frames"] if f["filter"] == "HaO3" and f["status"] == "use"]
    assert len(auto) == 3 and all(f["reason"] == "elongated stars" for f in auto)
    page.goto(app.url + "#/p/%d/overview" % pid)
    row = page.locator(".rstack", has_text="HaO3").locator(".nrow").first
    expect(row).to_contain_text("3 Frames prüfen", timeout=15000)
    row.click()
    page.locator(".rstack", has_text="HaO3").locator("[data-frtog]").click()
    expect(page.locator(".ngr .vt.warnf")).to_have_count(3)
    expect(page.locator(".ngr .vt.warnf .why").first).to_contain_text("Sterne leicht oval")
    page.locator(".ngr .vt.warnf").first.click()                                  # large view from the overview
    expect(page.locator("#lb")).to_be_visible()
    expect(page.locator("#lbSide .lbst")).to_contain_text("Mit V bestätigen")
    page.keyboard.press("v")
    page.keyboard.press("Escape")
    expect(row).to_contain_text("2 Frames prüfen")
    _wait(lambda: sum(f["origin"] == "manual" for f in co.frames(pid)["frames"]) == 1)
    page.locator(".ngr .vt.warnf .cb").first.click()
    page.locator(".ngr .vt.warnf .cb").last.click()
    expect(page.locator("#selBar")).to_contain_text("2 Frames ausgewählt")
    page.locator("#selBar [data-bulk='use']").click()
    expect(row).to_contain_text("Geklärt")
    page.goto(app.url + "#/p/%d/frames" % pid)
    pick(page, "#fStat", "warn")
    # opening re-checks the project (frames are re-rated) – wait until the list and the core agree
    rest = lambda: sum(f["status"] == "use" and f["origin"] != "manual" and bool(f["reason"])  # noqa: E731
                       for f in co.frames(pid)["frames"])
    assert co.tasks.wait_idle(60)
    _wait(lambda: page.locator("#vgrid .vt").count() == rest())


# ---------------------------------------------------------------- first setup and settings

def test_first_start_setup_and_settings(browser, tmp_path, monkeypatch):
    a = App(str(tmp_path), monkeypatch, with_settings=False)
    try:
        ctx = browser.new_context(viewport={"width": 1400, "height": 900})
        pg = ctx.new_page()
        pg.goto(a.url)
        expect(pg.locator("h1")).to_have_text("Willkommen bei Astor")
        expect(pg.locator("#suPiChk")).to_contain_text("✗")
        pg.fill("#suPi", os.path.join(str(tmp_path), "pi", "bin", "PixInsight.exe"))
        work2 = os.path.join(str(tmp_path), "Arbeitsverzeichnis")
        pg.fill("#suWd", work2)
        pg.click("#suGo")
        expect(pg.locator("#newDlg")).to_be_visible()                 # empty → applies immediately, without restart
        assert Settings.load().workdir == work2 and os.path.exists(Settings.path())
        assert a.srv.core.ws.root == os.path.abspath(work2)
        pg.click("#newDlg [data-close]")
        expect(pg.locator("h1")).to_have_text("Projekte")
        pg.click("#setBtn")
        expect(pg.locator("#mcpUrl")).to_have_value(a.url + "mcp")
        pg.fill("#set_analysis_workers", "3")
        pg.click("#setSave")
        expect(pg.locator("#setDlg")).to_be_hidden()
        assert Settings.load().analysis_workers == 3 and a.srv.core.workers == 3
        ctx.close()
    finally:
        a.stop()


# ---------------------------------------------------------------- part 2: stacks, comparison, gallery, history

def fake_stack(co, pid: int, run: str, img, hours: float, frames: int, created_at: str, note: str = "",
               status: str = "done", error: str | None = None) -> int:
    """Create a finished stack with a real XISF master directly and measure it (quality + preview)."""
    from astrostack import stackview, xisf
    from astrostack.stacking import stack_name
    import datetime
    db, ws = co.db, co.ws
    pdir = ws.project_dir(db.value("SELECT folder FROM projects WHERE id = ?", (pid,)))
    name = stack_name(dict(name=run, hours=hours), datetime.date.fromisoformat(created_at[:10]))
    files = []
    if status == "done":
        os.makedirs(os.path.join(pdir, name), exist_ok=True)
        files = [os.path.join(pdir, name, "masterLight_%s.xisf" % run)]
        xisf.write_image(files[0], img)
    with db.transaction():
        cur = db.execute("INSERT INTO stacks (project_id, name, folder, status, created_at, finished_at, run_label, frames, "
                         "exposure_s, nights, settings_json, note, error, size_bytes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, "
                         "?, ?, '{}', ?, ?, ?)", (pid, name, name if files else "", status, created_at, created_at, run,
                                                  frames, hours * 3600, 3, note, error,
                                                  sum(os.path.getsize(f) for f in files)))
        sid = int(cur.lastrowid)
        for f in files:
            db.execute("INSERT INTO assets (project_id, stack_id, path, size, added_at, owned) VALUES (?, ?, ?, ?, ?, 1)",
                       (pid, sid, f, os.path.getsize(f), created_at))
        db.event("stack_" + status, pid, json.dumps(dict(stack=sid, run=run, lights=frames, hours=hours, error=error)))
        db.execute("UPDATE events SET at = ? WHERE id = (SELECT MAX(id) FROM events)", (created_at,))
        if status == "done":
            db.execute("UPDATE projects SET stacked_at = MAX(COALESCE(stacked_at, ''), ?) WHERE id = ?", (created_at, pid))
    if status == "done":
        stackview.measure(db, ws, sid)
    return sid


def with_stacks(co, pid):
    from .test_web_part2 import star_image
    a = fake_stack(co, pid, "HaO3", star_image(1, noise=0.005, fwhm=3.0), 6.5, 78, "2026-09-02T22:10:00Z",
                   note="Erster Versuch, Mond hell")
    b = fake_stack(co, pid, "HaO3", star_image(2, shift=(5, -7), noise=0.0025, fwhm=2.3), 12.5, 150,
                   "2026-10-14T21:30:00Z", note="Mit den Oktobernächten")
    c = fake_stack(co, pid, "RGB", None, 1.2, 20, "2026-10-20T20:00:00Z", status="failed",
                   error="WBPP hat kein Master erzeugt.")
    return a, b, c


def test_gallery_stacks_note_cover_and_delete(page, app):
    pid = pid_of(app, "vdB 131")
    a, b, c = with_stacks(app.core, pid)
    page.goto(app.url + "#/p/%d/stacks" % pid)                                     # old link leads to the gallery
    expect(page.locator("#pTabs a.on")).to_contain_text("Galerie")
    cards = page.locator(".gx2[data-sid]")
    expect(cards).to_have_count(3)
    expect(page.locator("#gCount")).to_have_text("3 Bilder")
    expect(cards.first).to_contain_text("Fehlgeschlagen")                          # newest first
    expect(cards.first).to_contain_text("WBPP hat kein Master erzeugt")
    good = page.locator(".gx2[data-sid='%d']" % b)
    expect(good.locator("img")).to_be_visible()
    expect(good).to_contain_text("14.10.2026 · HaO3")
    # a click opens the view with quality and note directly
    good.click()
    expect(page.locator("#gvSide .qv")).to_contain_text("Schärfe (FWHM)")
    page.fill("#gvNote", "Lieblingsversion")
    page.locator("#gvNote").blur()
    _wait(lambda: [s for s in app.core.stacks(pid) if s["id"] == b][0]["note"] == "Lieblingsversion")
    page.keyboard.press("Escape")
    expect(page.locator("#gv")).to_be_hidden()
    # project image → the start page shows the stack preview
    menu(page, good, "Als Projektbild")
    _wait(lambda: any(s.get("cover") for s in app.core.stacks(pid)))
    page.goto(app.url + "#/")
    ph = page.locator(".tile[data-pid='%d'] .ph" % pid)
    expect(ph).to_have_attribute("style", re.compile(r"/api/stacks/%d/preview" % b))
    # delete with confirmation
    page.goto(app.url + "#/p/%d/gallery" % pid)
    menu(page, page.locator(".gx2[data-sid='%d']" % c), "Löschen")
    expect(page.locator("#askDlg")).to_be_visible()
    page.click("#askOk")
    expect(page.locator(".gx2[data-sid]")).to_have_count(2)
    assert [s["id"] for s in app.core.stacks(pid)] == [b, a]


def test_compare_overlay_slider_and_values(page, app):
    pid = pid_of(app, "vdB 131")
    a, b, _ = with_stacks(app.core, pid)
    page.goto(app.url + "#/p/%d/gallery" % pid)
    expect(page.locator(".gx2[data-sid]")).to_have_count(3)
    menu(page, "#gMenu", "Neuesten Stack vergleichen")
    cmp = page.locator("#cmp")
    expect(cmp).to_be_visible()
    expect(page.locator("#cmpSide .mtab")).to_contain_text("besser")
    expect(page.locator("#cmpSide .mtab")).to_contain_text("schlechter")
    page.wait_for_function("() => document.querySelector('#cmpIa').naturalWidth > 0 && "
                           "document.querySelector('#cmpIb').naturalWidth > 0")
    assert page.locator("#cmpBox").bounding_box()["width"] > 300
    expect(page.locator("#cmpLa")).to_contain_text("A · ")
    expect(page.locator("#cmpSide")).to_contain_text("Mausrad oder Doppelklick zoomt")
    expect(page.locator("[data-cnote='a']")).to_have_value("Erster Versuch, Mond hell")
    # slider by keyboard and mouse
    page.keyboard.press("ArrowLeft")
    assert page.locator("#cmpBox").evaluate("e => e.style.getPropertyValue('--x')") == "45%"
    box = page.locator("#cmpBox").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.8, box["y"] + box["height"] / 2)
    x = float(page.locator("#cmpBox").evaluate("e => e.style.getPropertyValue('--x')").rstrip("%"))
    assert 78 < x < 82
    # swap A/B, change the note in the comparison
    page.click("#cmpSwap")
    expect(page.locator("#cmpLa")).to_contain_text("12h30")
    page.locator("[data-cnote='b']").fill("geändert im Vergleich")
    page.locator("[data-cnote='b']").blur()
    _wait(lambda: [s for s in app.core.stacks(pid) if s["id"] == a][0]["note"] == "geändert im Vergleich")
    page.keyboard.press("Escape")
    expect(cmp).to_be_hidden()
    # compare from the large view of a stack (via the right-click menu)
    menu(page, page.locator(".gx2[data-sid='%d']" % a), "Ansehen")
    expect(page.locator("#gvSide .pill.info", has_text="Stack")).to_be_visible()
    page.click("#gvCmp")
    page.locator("#selPop [data-k]").first.click()
    expect(cmp).to_be_visible()
    expect(page.locator("#cmpSide .mtab")).to_be_visible()
    page.keyboard.press("Escape")
    # and directly from the menu
    menu(page, page.locator(".gx2[data-sid='%d']" % a), "Vergleichen")
    page.locator("#selPop [data-k]").first.click()
    expect(cmp).to_be_visible()
    page.keyboard.press("Escape")


def _img(path, color=(180, 60, 60), size=(120, 80)):
    from PIL import Image
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


def test_gallery_add_folder_cover_on_start_tile_and_missing(page, app, tmp_path):
    pid = pid_of(app, "vdB 131")
    d = tmp_path / "Bearbeitet"
    _img(str(d / "Iris final.jpg"))
    _img(str(d / "Iris Ha.png"), (40, 160, 200))
    single = _img(str(tmp_path / "anders.jpg"), (90, 90, 90))
    page.goto(app.url + "#/p/%d/gallery" % pid)
    expect(page.locator("#gBody .empty")).to_contain_text("Noch keine Bilder")
    # the gallery menu offers only "Add folder" (feedback 5 Dec 2026); the folder dialog is native, so the test adds
    # through the same function the menu calls
    page.click("#gMenu")
    expect(page.locator("#selPop .mi")).to_have_count(1)
    expect(page.locator("#selPop .mi")).to_contain_text("Ordner hinzufügen")
    page.keyboard.press("Escape")
    add = lambda path: page.evaluate("p => addImages([p])", path)  # noqa: E731
    add(str(d))
    expect(page.locator(".gt[data-aid]")).to_have_count(2)
    add(single)
    expect(page.locator(".gt[data-aid]")).to_have_count(3)
    first = page.locator(".gt[data-aid]", has_text="Iris final.jpg")
    first.hover()
    first.locator("[data-gcover]").click()
    expect(first.locator("[data-gcover].on")).to_be_visible()                  # the star marks the project picture
    # file missing
    os.remove(single)
    from astrostack import gallery
    gallery.check_missing(app.core.db, pid)
    page.reload()
    expect(page.locator(".gt[data-aid]", has_text="anders.jpg").locator(".pill.err")).to_have_text("Datei fehlt")
    # large view
    first.locator(".ph").click()
    expect(page.locator("#gv")).to_be_visible()
    expect(page.locator("#gvLoad")).to_be_hidden(timeout=10000)
    expect(page.locator("#gvInfo")).to_contain_text("Pixel", timeout=10000)          # dimensions, format, measurements
    page.keyboard.press("Escape")
    # start page: tile with the chosen image
    page.goto(app.url + "#/")
    expect(page.locator(".tile[data-pid='%d'] .ph" % pid)).to_have_attribute("style", re.compile(r"/api/assets/\d+/thumb"))
    page.wait_for_function("() => [...document.querySelectorAll('.tile .ph')].some(e => e.style.background.includes('/api/assets/'))")


def test_history_timeline_project_and_global(page, app):
    pid = pid_of(app, "vdB 131")
    with_stacks(app.core, pid)
    # relative time: the newest "Stacked" is always 10 days ago (fixed dates would otherwise flip to "last month")
    import datetime
    ten_days = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    app.core.db.execute("UPDATE events SET at = ? WHERE id = (SELECT MAX(id) FROM events WHERE kind = 'stack_done' "
                        "AND project_id = ?)", (ten_days, pid))
    page.goto(app.url + "#/p/%d/history" % pid)
    tl = page.locator(".tdays")
    expect(tl).to_contain_text("neue Lights")
    expect(tl).to_contain_text("Gestackt: HaO3 12 h")
    expect(tl).to_contain_text("Stacken fehlgeschlagen: RGB")
    expect(tl).to_contain_text("Projekt angelegt")
    expect(page.locator(".tli[data-kind='stack_done'] .tw").first).to_contain_text(re.compile(r"Vor \d+ (Tagen|Wochen)"))
    # feedback 0.13.1: a click expands the details (solo), "Open" leads to the content
    sd = page.locator(".tli[data-kind='stack_done']").first
    sd.click()
    expect(sd.locator(".hdet")).to_contain_text("HaO3")
    sd.locator("[data-hgo]").click()
    expect(page).to_have_url(re.compile(r"#/p/%d/gallery$" % pid))
    page.go_back()
    fd = page.locator(".tli[data-kind='files_discovered']").first
    fd.click()
    expect(fd.locator(".hdet")).to_contain_text("Nacht")
    expect(page.locator(".tli .hdet")).to_have_count(2)                          # several can be open (no solo mode)
    fd.locator("[data-hgo]").click()
    expect(page).to_have_url(re.compile(r"#/p/%d/frames$" % pid))
    # plan change with old → new
    run = app.core.plan(pid)["runs"][0]
    app.core.edit_plan(pid, runs={run["id"]: {"top_percent": 50}})
    page.goto(app.url + "#/p/%d/history" % pid)
    pe = page.locator(".tli[data-kind='plan_edited']").first
    pe.click()
    expect(pe.locator(".hdet")).to_contain_text("Automatisch → beste 50 %")
    page.locator("#hSeg button", has_text="Stacks").click()
    expect(page.locator(".tli[data-kind='project_created']")).to_have_count(0)
    # global history via the header
    page.click("#histBtn")
    expect(page.locator("h1")).to_have_text("Verlauf")
    page.locator("#hSeg button", has_text="Alles").click()
    expect(page.locator("#gHist .tp").first).to_be_visible()
    expect(page.locator("#gHist .tdays")).to_contain_text("Herz-Nebel")
    page.select_option("#hProj", str(pid))
    expect(page.locator("#gHist .tdays")).not_to_contain_text("Herz-Nebel")
    page.locator("#gHist .tp").first.click()
    expect(page).to_have_url(re.compile(r"#/p/%d/history$" % pid))


def test_settings_backup_list_and_restore(page, app, tmp_path):
    extra = str(tmp_path / "NAS-Sicherung")
    page.click("#setBtn")
    page.fill("#set_backup_dir", extra)
    page.click("#setSave")
    expect(page.locator("#setDlg")).to_be_hidden()
    page.click("#setBtn")
    page.click("#bkBtn")
    expect(page.locator("#bkList .bkr").first).to_contain_text("am Sicherungsort")
    assert os.listdir(extra)
    app.core.create_project("Später angelegt", [])
    assert app.core.tasks.wait_idle(30)
    page.locator("#bkList [data-restore]").first.click()
    expect(page.locator("#askDlg")).to_be_visible()
    page.click("#askOk")
    expect(page.locator("#setDlg")).to_be_hidden()
    expect(page.locator(".tile[data-pid]")).to_have_count(3)                       # "Created later" is gone
    assert app.srv.core is not app.core


def test_calibration_links_to_exactly_these_frames(page, app):
    """Calibration frames lead with a click to exactly these frames; "No flats" is at the end of the selection, and when
        everything fits nothing needs ticking off (no "Looks good")."""
    pid = pid_of(app, "vdB 131")
    page.goto(app.url + "#/p/%d/plan" % pid)                              # old link leads to the overview
    expect(page.locator("#pTabs a.on")).to_contain_text("Übersicht")
    ha = page.locator(".rstack", has_text="HaO3")
    ha.locator(".nrow").click()
    expect(ha.locator("[data-ack]")).to_have_count(0)
    opts = ha.locator("select[data-flat] option").all_inner_texts()
    assert "Flats vom" in opts[0] and opts[-1] == "Keine Flats"
    n = len(app.core.plan(pid)["runs"][[r["filter"] for r in app.core.plan(pid)["runs"]].index("HaO3")]["flats"][0]["file_ids"])
    ha.locator("[data-nflats]").click(timeout=20000)
    expect(page).to_have_url(re.compile(r"#/p/%d/frames$" % pid))
    expect(page.locator(".banner", has_text="Gezeigt:")).to_contain_text("HaO3")
    expect(page.locator("#fType button.on")).to_contain_text("Flats")
    page.wait_for_function("n=>typeof FV!=='undefined'&&FV.view.length===n", arg=n)
    page.click("#fOnlyX")
    page.goto(app.url + "#/p/%d/overview" % pid)
    page.locator(".rstack", has_text="HaO3").locator("[data-ctype='bias']").click()
    expect(page.locator("#fType button.on")).to_contain_text("Bias")


