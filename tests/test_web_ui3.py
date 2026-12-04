"""User interface, part 3 in the browser: deleting frames, stars and zoom in the large view, calibration library,
self-test and "Open in PixInsight", zoom in the comparison, phone view."""
import os
import re
import sys
import time

import pytest

from .test_web_ui import App, _wait, browser, menu, pick, pid_of, with_stacks  # noqa: F401

try:
    from playwright.sync_api import expect
except Exception:  # noqa: BLE001
    expect = None

pytestmark = pytest.mark.skipif(expect is None, reason="Playwright not installed")
SHOTS = os.environ.get("B2_SHOTS")                     # folder for screenshots (to look at)


def shot(page, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        page.screenshot(path=os.path.join(SHOTS, name + ".png"))


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    a = App(str(tmp_path), monkeypatch)
    a.core.create_project("vdB 131", [a.data], "Iris-Nebel im Kepheus")
    assert a.core.tasks.wait_idle(60)
    yield a
    a.stop()


def _page(browser, app, **ctx):  # noqa: F811
    c = browser.new_context(**({"viewport": {"width": 1400, "height": 900}, "device_scale_factor": 1} | ctx))
    pg = c.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(app.url)
    return c, pg, errors


@pytest.fixture
def page(browser, app):  # noqa: F811
    c, pg, errors = _page(browser, app)
    yield pg
    c.close()
    assert errors == [], errors


def _stack(app, pid):
    plan = app.core.plan(pid)
    ha = next(x["id"] for x in plan["runs"] if x["filter"] == "HaO3")
    t = app.core.stack(pid, [ha])
    assert app.core.tasks.wait_idle(60)
    assert app.core.tasks.get(t["id"]).state == "done"


def test_mark_and_delete_frames(page, app, tmp_path):
    pid = pid_of(app, "vdB 131")
    page.goto(app.url + "#/p/%d/frames" % pid)
    expect(page.locator("#vgrid .vt")).to_have_count(7)
    page.locator("#vgrid .vt[data-i='0'] .cb").click()
    page.locator("#vgrid .vt[data-i='1']").click(modifiers=["Shift"])
    page.locator("#selBar [data-bulk='delete']").click()
    expect(page.locator("#vgrid .vt.del")).to_have_count(2)
    expect(page.locator("#delBan")).to_contain_text("2 Frames zum Löschen vorgemerkt")
    pick(page, "#fStat", "delete")
    expect(page.locator("#vgrid .vt")).to_have_count(2)
    paths = [f["path"] for f in app.core.frames(pid, status="delete")["frames"]]
    assert len(paths) == 2 and all(os.path.isfile(p) for p in paths)
    page.click("#delShow")
    dlg = page.locator("#delDlg")
    expect(dlg).to_be_visible()
    expect(dlg.locator(".dl")).to_have_count(2)
    expect(page.locator("#delOk")).to_contain_text("2 Frames")
    shot(page, "loeschen-dialog")
    # keep one
    dlg.locator("[data-keep]").first.click()
    expect(dlg.locator(".dl")).to_have_count(1)
    page.click("#delOk")
    expect(dlg).to_be_hidden()
    expect(page.locator("#delBan")).to_be_empty()
    _wait(lambda: sum(os.path.isfile(p) for p in paths) == 1)
    if sys.platform != "win32":
        assert len(os.listdir(tmp_path / "xdg" / "Trash" / "files")) == 1
    page.goto(app.url + "#/p/%d/history" % pid)
    expect(page.locator("#view")).to_contain_text("1 Frame gelöscht")


def test_lightbox_stars_zoom_and_delete_key(page, app):
    pid = pid_of(app, "vdB 131")
    page.goto(app.url + "#/p/%d/frames" % pid)
    page.locator("#vgrid .vt[data-i='0']").dblclick()
    expect(page.locator("#lb")).to_be_visible()
    expect(page.locator("#lbLoad")).to_be_hidden(timeout=15000)
    page.keyboard.press("s")
    expect(page.locator("#lbSvg ellipse").first).to_be_attached(timeout=15000)
    assert page.locator("#lbSvg ellipse").count() > 5
    expect(page.locator("#lbStarInfo")).to_contain_text("Sterne erkannt")
    expect(page.locator("#lbStars")).to_have_class(re.compile(r"\bon\b"))
    box = page.locator("#lbImgBox").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.wheel(0, -600)
    expect(page.locator("#lbZoomI")).to_be_visible()
    assert "scale(" in page.locator("#lbZoom").evaluate("e => e.style.transform")
    shot(page, "grossansicht-sterne-zoom")
    page.keyboard.press("0")
    expect(page.locator("#lbZoomI")).to_be_hidden()
    page.keyboard.press("Delete")                                               # mark → next
    expect(page.locator("#lbN")).to_contain_text("2 von 7")
    _wait(lambda: app.core.deletion_list(pid)["count"] == 1)


def test_library_page_and_delete_master(page, app):
    pid = pid_of(app, "vdB 131")
    _stack(app, pid)
    page.click("#libBtn")
    expect(page.locator("h1")).to_have_text("Kalibrier-Bibliothek")
    rows = page.locator(".mrow")
    n = len(app.core.calibration_library())
    expect(rows).to_have_count(n)
    expect(page.locator("#libBox")).to_contain_text("Master-Bias")
    expect(page.locator("#libBox")).to_contain_text("in 1 Stack verwendet")
    shot(page, "kalibrier-bibliothek")
    rows.first.locator("[data-mdel]").click()
    page.click("#askOk")
    expect(rows).to_have_count(n - 1)
    # raw frames: all calibration frames grouped (flats per filter and night, bias per gain/temperature …)
    page.locator("#libSeg button", has_text="Rohframes").click()
    groups = app.core.calibration_frames()
    assert {g["type"] for g in groups} >= {"flat", "bias"}
    assert sum(g["count"] for g in groups if g["type"] == "flat") == 8
    expect(page.locator("#libBox .mrow")).to_have_count(len(groups))
    expect(page.locator("#libBox")).to_contain_text("in vdB 131")
    shot(page, "kalibrier-rohframes")


def test_stack_open_in_pixinsight_and_selftest_settings(page, app, monkeypatch):
    pid = pid_of(app, "vdB 131")
    _stack(app, pid)
    calls = []
    import subprocess
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, *a, **k: calls.append(cmd))
    page.goto(app.url + "#/p/%d/gallery" % pid)
    menu(page, page.locator(".gx2[data-sid]").first, "In PixInsight öffnen")
    expect(page.locator(".toast", has_text="PixInsight öffnet")).to_be_visible()
    assert calls and calls[0][0] == app.core.pixinsight
    page.click("#setBtn")
    expect(page.locator("#setDlg")).to_contain_text("Selbsttest mit PixInsight")
    expect(page.locator("#stBtn")).to_be_visible()


def test_compare_zoom(page, app):
    pid = pid_of(app, "vdB 131")
    with_stacks(app.core, pid)
    page.goto(app.url + "#/p/%d/gallery" % pid)
    expect(page.locator(".gx2[data-sid]")).to_have_count(3)
    menu(page, "#gMenu", "Neuesten Stack vergleichen")
    page.wait_for_function("() => document.querySelector('#cmpIa').naturalWidth > 0")
    box = page.locator("#cmpBox").bounding_box()
    page.mouse.move(box["x"] + box["width"] * 0.2, box["y"] + box["height"] / 2)
    page.mouse.wheel(0, -500)
    expect(page.locator("#cmpZoomI")).to_be_visible()
    x0 = page.locator("#cmpBox").evaluate("e => e.style.getPropertyValue('--x')")
    b2 = page.locator("#cmpImg").bounding_box()                                  # dragging far from the slider: pan
    page.mouse.move(b2["x"] + 30, b2["y"] + b2["height"] - 40)
    page.mouse.down()
    page.mouse.move(b2["x"] + 130, b2["y"] + b2["height"] - 60, steps=4)
    page.mouse.up()
    assert page.locator("#cmpBox").evaluate("e => e.style.getPropertyValue('--x')") == x0
    shot(page, "vergleich-zoom")
    page.keyboard.press("Escape")


def test_phone_layout_swipe_and_no_delete(browser, app):  # noqa: F811
    from playwright.sync_api import sync_playwright  # noqa: F401
    pid = pid_of(app, "vdB 131")
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                              has_touch=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    try:
        for url in ("#/", "#/p/%d" % pid, "#/p/%d/frames" % pid, "#/p/%d/plan" % pid, "#/p/%d/stacks" % pid,
                    "#/kalibrierung", "#/verlauf"):
            pg.goto(app.url + url)
            pg.wait_for_timeout(300)
            over = pg.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
            assert over <= 1, (url, over)                                      # no horizontal scrolling
        pg.goto(app.url + "#/p/%d/frames" % pid)
        pg.locator("#vgrid .vt[data-i='0']").tap()
        expect(pg.locator("#lb")).to_be_visible()
        expect(pg.locator("#lbN")).to_contain_text("1 von 7")
        box = pg.locator("#lbImgBox").bounding_box()
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

        def swipe(dx, dy):
            pg.locator("#lbImgBox").dispatch_event("pointerdown", {"pointerType": "touch", "pointerId": 7,
                                                                    "clientX": cx, "clientY": cy, "isPrimary": True})
            pg.locator("#lbImgBox").dispatch_event("pointerup", {"pointerType": "touch", "pointerId": 7,
                                                                  "clientX": cx + dx, "clientY": cy + dy, "isPrimary": True})
        swipe(-120, 5)
        expect(pg.locator("#lbN")).to_contain_text("2 von 7")
        swipe(4, 110)                                                          # down: don't use → next
        expect(pg.locator("#lbN")).to_contain_text("3 von 7")
        fid = app.core.frames(pid, limit=10)["frames"][1]["id"]
        _wait(lambda: next(f for f in app.core.frames(pid, limit=10)["frames"] if f["id"] == fid)["status"] == "skip")
        pg.keyboard.press("Escape")
        app.core.decide(pid, [fid], "delete")
        assert app.core.tasks.wait_idle(60)
        pg.goto(app.url + "#/p/%d/frames" % pid)
        assert app.core.tasks.wait_idle(60)          # opening re-checks the project; the page is redrawn meanwhile
        pg.click("#delShow")
        expect(pg.locator("#delBody")).to_contain_text("nur am Computer")
        expect(pg.locator("#delOk")).to_be_disabled()
        shot(pg, "handy-loeschen")
    finally:
        ctx.close()
    assert errors == [], errors


def test_phone_pairs_over_lan_and_sees_projects(browser, app, monkeypatch):  # noqa: F811
    from astrostack.settings import Settings
    from astrostack.web import server as web
    s = Settings.load()
    s.lan_port = 0
    s.save()
    web.set_lan(app.srv, True)
    port = app.srv.lan_server.server_address[1]
    key = Settings.load().lan_key
    # the settings on the computer show the QR code
    c, pg, errors = _page(browser, app)
    try:
        pg.click("#setBtn")
        expect(pg.locator("#lanOn")).to_be_checked()
        expect(pg.locator("#lanBox")).to_contain_text("Alle Handys abmelden")
        pg.locator("#lanBox").scroll_into_view_if_needed()
        shot(pg, "einstellungen-handy")
    finally:
        c.close()
    assert errors == [], errors
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    ph = ctx.new_page()
    errs = []
    ph.on("pageerror", lambda e: errs.append(str(e)))
    try:
        ph.goto("http://127.0.0.1:%d/" % port)
        expect(ph.locator("body")).to_contain_text("nicht gekoppelt")
        # QR code with the camera app: Chrome is opened from outside, the navigation is cross-site.
        # with SameSite=Strict + 302 the result was "not paired" afterwards (Benjamin, 2026-12-04).
        pair = "http://127.0.0.1:%d/pair?k=%s" % (port, key)
        ctx.route("http://kamera.example/**", lambda r: r.fulfill(
            status=200, content_type="text/html", body="<a id=qr href='%s'>QR</a>" % pair))
        ph.goto("http://kamera.example/")
        ph.click("#qr")
        expect(ph.locator(".tile[data-pid]")).to_have_count(1)
        expect(ph.locator("#setBtn")).to_be_hidden()
        pid = pid_of(app, "vdB 131")
        ph.goto("http://127.0.0.1:%d/#/p/%d/frames" % (port, pid))
        ph.wait_for_function("() => document.querySelectorAll('#vgrid .vt').length >= 4")   # virtualized: visible ones
        ph.wait_for_function("() => [...document.querySelectorAll('#vgrid img')].some(i => i.naturalWidth > 0)")
        shot(ph, "handy-gekoppelt-frames")
    finally:
        ctx.close()
    assert errs == [], errs


def test_frames_sort_filter_group_size_and_click_zoom(page, app):
    pid = pid_of(app, "vdB 131")
    page.goto(app.url + "#/p/%d/frames" % pid)
    expect(page.locator("#vgrid .vt")).to_have_count(7)
    expect(page.locator("#vgrid .fgc")).to_have_count(2)                          # grouped by night, all open

    def view(what, key):
        page.click("#fView")
        page.locator("#selPop [data-%s='%s']" % (what, key)).click()
        page.keyboard.press("Escape")
        expect(page.locator("#selPop")).to_be_hidden()
    view("vg", "")
    expect(page.locator("#vgrid .fgc")).to_have_count(0)
    view("vs", "fwhm")                                                            # worst (largest) first
    fw = [f["fwhm"] for f in app.core.frames(pid)["frames"]]
    worst = ("FWHM %.2f" % max(x for x in fw if x is not None)).replace(".", ",")
    expect(page.locator("#vgrid .vt[data-i='0']")).to_have_attribute("title", re.compile(re.escape(worst)))
    page.click("#fView")
    page.click("#fDir")
    expect(page.locator("#fDir")).to_contain_text("Aufsteigend")
    page.keyboard.press("Escape")
    pick(page, "#fFilt", "RGB")
    expect(page.locator("#vgrid .vt")).to_have_count(3)
    expect(page.locator("#fFilt")).to_have_text("RGB")
    page.click("#fReset")
    expect(page.locator("#vgrid .vt")).to_have_count(7)
    view("vg", "night")
    heads = page.locator("#vgrid .vgh")
    expect(heads).to_have_count(2)
    heads.first.click()
    expect(page.locator("#vgrid .fgc.closed")).to_have_count(1)                   # the other one stays open
    heads.nth(1).click()
    expect(page.locator("#vgrid .fgc.closed")).to_have_count(2)
    expect(page.locator("#vgrid .vt")).to_have_count(0)
    # all closed: the help line below does not slide into the cards (feedback 0.13.1)
    page.wait_for_function("""() => {const g=document.querySelector('#vgrid'),h=[...g.querySelectorAll('.fgc')].pop(),
        k=document.querySelector('#fKeys');if(!g||!h||!k)return false;const G=g.getBoundingClientRect(),
        H=h.getBoundingClientRect(),K=k.getBoundingClientRect();return G.bottom>=H.bottom-1&&K.top>=H.bottom;}""")
    heads.first.click()
    heads.nth(1).click()
    expect(page.locator("#vgrid .vt")).to_have_count(7)
    # select a whole group and clear it again
    sel = page.locator("#vgrid [data-gsel]").first
    sel.click()
    expect(page.locator("#selBar")).to_be_visible()
    expect(sel).to_have_text("Auswahl aufheben")
    sel.click()
    expect(page.locator("#selBar")).to_be_hidden()
    view("vg", "status")
    expect(heads.first).to_contain_text("Verwendet")
    view("vg", "night")
    shot(page, "frames-gruppiert")
    w0 = page.wait_for_function("() => { const t = document.querySelector('#vgrid .vt'); "
                                "return t && t.getBoundingClientRect().width; }").json_value()
    page.click("#fView")
    page.locator("#fSize").fill("400")
    page.wait_for_function("w => { const t = document.querySelector('#vgrid .vt'); "
                           "return t && t.getBoundingClientRect().width > w * 1.5; }", arg=w0)
    page.keyboard.press("Escape")
    view("vg", "")
    # large view: click zooms, click fits again; metadata from the header
    page.locator("#vgrid .vt[data-i='0']").click()
    expect(page.locator("#lbMore")).to_contain_text("Gain")
    box = page.locator("#lbImgBox").bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(page.locator("#lbZoomI")).to_be_visible()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(page.locator("#lbZoomI")).to_be_hidden()


def test_overview_nights_sort_rig_info_and_report(page, app):
    pid = pid_of(app, "vdB 131")
    page.goto(app.url + "#/p/%d/overview" % pid)
    row = page.locator(".rstack .nrow").first
    expect(row.locator(".pill")).to_be_visible(timeout=20000)                # quality is computed
    row.click()
    expect(page.locator(".nb .nwhy")).to_contain_text("Frames")
    # sortable columns: second click reverses
    head = page.locator(".rstack").first.locator("[data-rsort='eff']")
    head.click()
    expect(head).to_have_attribute("title", re.compile("aufsteigend"))
    head.click()
    expect(head).to_have_attribute("title", re.compile("absteigend"))
    # "What does that mean?"
    page.locator("[data-info='exp']").first.click()
    expect(page.locator("#tipPop")).to_contain_text("gewichtet nach Rauschen")
    page.keyboard.press("Escape")
    expect(page.locator("#tipPop")).to_be_hidden()
    page.locator("#rigCard [data-ovs]").click()
    expect(page.locator("#rigCard .rgr").first).to_be_visible()
    shot(page, "overview-insights")
    menu(page, "#pMenu", "Bericht")
    expect(page.locator("#repDlg")).to_be_visible()
    expect(page.frame_locator("#repFrame").locator("body")).to_contain_text("vdB 131", timeout=20000)
    page.locator("#repDlg [data-close]").click()


def test_stacking_flow_shows_phases_steps_and_live_log(page, app, tmp_path):
    pid = pid_of(app, "vdB 131")
    logdir = tmp_path / "wbpp-logs"
    logdir.mkdir()
    (logdir / "20261105.log").write_text("[x] * Begin calibration of Light frames\n[x] ImageCalibration: 3 von 51\n")
    # a real job with extra info, so that /api/tasks/<id>/log finds the log
    import threading
    gate = threading.Event()

    def fn(task):
        task.progress(step="Stacken mit PixInsight", done=3, total=10, message="Calibration [Light frames]",
                      detail=dict(run="RGB", run_index=1, runs=1, logdir=str(logdir), started="2026-11-05T10:00:00Z",
                                  ops=[dict(n="Integration [Bias frames]", s="2026-11-05T10:00:00Z",
                                            e="2026-11-05T10:01:00Z", st="done"),
                                       dict(n="Integration [Flat frames]", s="2026-11-05T10:01:00Z",
                                            e="2026-11-05T10:02:00Z", st="done"),
                                       dict(n="Calibration [Light frames]", s="2026-11-05T10:02:00Z")]))
        gate.wait(30)
    t = app.core.tasks.submit("stack", "vdB 131 stacken", fn, lane="stack", project_id=pid)
    try:
        page.goto(app.url + "#/p/%d/gallery" % pid)
        page.click("#runTile")
        box = page.locator("#stackBox")
        expect(box).to_contain_text("Wird gestackt: RGB")
        expect(box.locator(".fstep.done")).to_contain_text("Kalibrier-Master")
        expect(box.locator(".fstep.now")).to_contain_text("Lights kalibrieren")
        expect(box.locator(".fstep.next").first).to_be_visible()
        expect(box.locator("[data-cancel-stack]")).to_have_text("Stacken abbrechen")
        expect(box.locator("#flowMore")).to_have_count(0)              # details stay folded for new users
        box.locator("#flowMoreBtn").click()
        expect(box.locator("#flowMore")).to_contain_text("Integration [Flat frames]")
        box.locator("#flowLog summary").click()
        expect(page.locator("#flowPre")).to_contain_text("ImageCalibration: 3 von 51", timeout=10000)
        shot(page, "stack-flow")
    finally:
        gate.set()
        app.core.tasks.wait_idle(30)
    assert t is not None


def test_cheat_sheet_for_finished_stack(page, app):
    pid = pid_of(app, "vdB 131")
    _stack(app, pid)
    page.goto(app.url + "#/p/%d/gallery" % pid)
    menu(page, page.locator(".gx2[data-sid]").first, "Spickzettel")
    dlg = page.locator("#cheatDlg")
    expect(dlg).to_be_visible()
    expect(dlg).to_contain_text("Linear (vor dem Strecken)")
    expect(dlg).to_contain_text("Ha + OIII")                     # HaO3 → dual-band steps
    expect(dlg.locator(".cnum").first).to_have_text("1")


def test_every_styled_select_takes_a_click(page, app):
    """0.12.2: select boxes did not take a selection. Every styled select box is operated by clicking (not via
        the hidden <select>), and the new value must arrive."""
    pid = pid_of(app, "vdB 131")

    def click_all(where):
        boxes = page.locator("button.uisel")
        n = boxes.count()
        assert n, where
        for i in range(n):
            b = boxes.nth(i)
            if not b.is_visible() or b.is_disabled():
                continue
            sel_id = b.get_attribute("data-for")
            if not sel_id:
                continue
            opts = page.locator("#%s option" % sel_id)
            if opts.count() < 2:
                continue
            before = page.eval_on_selector("#" + sel_id, "s => s.selectedIndex")
            target = 1 if before != 1 else 0
            text = opts.nth(target).inner_text().strip()
            b.click()
            expect(page.locator("#selPop")).to_be_visible()
            page.locator("#selPop [data-i='%d']" % target).click()
            page.wait_for_function("([id, t]) => { const s = document.getElementById(id); "
                                   "return s && s.selectedIndex === t; }", arg=[sel_id, target])
            expect(page.locator("button.uisel[data-for='%s']" % sel_id)).to_contain_text(text[:12])
    page.goto(app.url + "#/p/%d/overview" % pid)
    page.locator("[data-topt]").first.click()
    expect(page.locator("#optModal button.uisel").first).to_be_visible()
    click_all("Optionen")


def test_selected_frame_keeps_image_and_checkbox(page, app):
    """0.12.2: a selected frame was covered in grey, the checkbox disappeared (global class .sel)."""
    pid = pid_of(app, "vdB 131")
    page.goto(app.url + "#/p/%d/frames" % pid)
    t = page.locator("#vgrid .vt[data-i='0']")
    expect(t).to_be_visible()
    hgt = "e => e.getBoundingClientRect().height"                    # waits for the (possibly redrawn) tile
    h0 = t.evaluate(hgt)
    t.locator(".cb").click()
    expect(t).to_have_class(re.compile(r"\bsel\b"))
    expect(t.locator(".cb")).to_be_visible()
    page.wait_for_function("h0 => {const e=document.querySelector(\"#vgrid .vt[data-i='0']\");"
                           "return e && Math.abs(e.getBoundingClientRect().height-h0)<2}", arg=h0)
    bg = t.evaluate("e => getComputedStyle(e).backgroundColor")
    assert "rgba(255, 255, 255, 0.08)" not in bg                    # no longer the grey of the select box
    t.locator(".cb").click()
    expect(t).not_to_have_class(re.compile(r"\bsel\b"))


def test_night_state_quiet_unless_something_is_wrong(page, app):
    """"Quiet when everything is fine" (feedback 0.13.1): distance and flats chosen by hand are not a finding; missing flats
        lock, conspicuous flats and frames are yellow, "Looks good" makes it quiet again."""
    page.wait_for_function("typeof nightState==='function'")
    st = lambda f, fr=(): page.evaluate("([f,fr])=>nightState(f,fr)", [f, list(fr)])  # noqa: E731
    ok = dict(night="2026-07-28", flat_night="2026-10-31", file_ids=[1, 2], verdict="good", far=True, days=95)
    assert st(ok) == dict(lv="ok", t="Geklärt")
    assert st(dict(ok, verdict="critical"))["t"] == "Flats prüfen"
    assert st(dict(ok, verdict="critical", ok=True))["lv"] == "ok"
    assert st(dict(ok, verdict="critical", manual=True))["lv"] == "ok"
    assert st(dict(ok, file_ids=[])) == dict(lv="err", t="Flats fehlen")
    assert st(dict(ok, file_ids=[], manual=True))["lv"] == "ok"
    assert st(dict(ok, file_ids=[], master_path="m.xisf"))["lv"] == "ok"
    warn = dict(type="light", status="use", origin="auto", reason="elongierte Sterne")
    assert st(ok, [warn])["t"] == "1 Frame prüfen"
    assert st(dict(ok, verdict="warning"), [warn, warn])["t"] == "Flats · 2 Frames prüfen"
    assert st(ok, [dict(warn, origin="manual"), dict(warn, status="skip"), dict(warn, reason="")])["lv"] == "ok"
    assert st(None)["lv"] == "muted"


def test_insights_reload_requested_while_loading_is_not_lost(page, app):
    """0.15.0: if the analysis ended while the key figures were being loaded, the reload was lost – the
        overview showed old values until reloading (HaO3 without effective exposure). Now it is caught up."""
    pid = pid_of(app, "vdB 131")
    page.goto(app.url + "#/p/%d/overview" % pid)
    page.wait_for_function("typeof loadInsights==='function' && INS.pid!==null && !INS.busy")
    assert app.core.tasks.wait_idle(60)                          # otherwise the check on opening reloads by itself
    page.wait_for_timeout(1500)
    page.wait_for_function("!INS.busy")
    late = page.evaluate("""async pid => {
        let release, released = false, late = 0; const orig = window.api;
        const gate = new Promise(r => release = r);
        window.api = async (u, b) => {
            if (!String(u).endsWith('/insights')) return orig(u, b);
            if (released) late++; else await gate;            // erste Abfrage hängt, bis wir sie freigeben
            return orig(u, b); };
        const first = loadInsights(pid);
        loadInsights(pid);                                       // kommt, während die erste noch läuft
        released = true; release(); await first;
        await new Promise(r => setTimeout(r, 1500));
        window.api = orig; return late; }""", pid)
    assert late >= 1                                             # the second request was caught up


def test_overview_sections_collapse_and_remember(page, app):
    pid = pid_of(app, "vdB 131")
    page.goto(app.url + "#/p/%d/overview" % pid)
    expect(page.locator("#tonCard")).to_contain_text("Heute Nacht")            # here without coordinates: plain text
    expect(page.locator("#rigCard .rgr")).to_have_count(0)
    page.locator("#srcCard [data-ovs]").click()
    expect(page.locator(".srcrow")).to_have_count(1)
    run = page.locator(".rstack").first
    run.locator(".rhd").click()
    expect(run.locator(".nrow")).to_have_count(0)
    page.reload()                                                              # state stays
    expect(page.locator(".srcrow")).to_have_count(1)
    expect(page.locator(".rstack").first.locator(".nrow")).to_have_count(0)
    expect(page.locator(".rstack").nth(1).locator(".nrow")).to_have_count(1)


def test_drop_folder_into_window_and_new_project_suggestions(page, app, tmp_path):
    """Feedback 0.13.1: drag folders into the window (the program window calls window.b2Drop with full paths);
        "Frequently used" suggestions in the "New project" dialog."""
    pid = pid_of(app, "vdB 131")
    extra = tmp_path / "neu_dazu"
    extra.mkdir()
    page.goto(app.url + "#/p/%d/overview" % pid)
    expect(page.locator("#pName")).to_be_visible()
    page.evaluate("p => { window.b2Drop([p]); }", str(extra))
    expect(page.locator("#askT")).to_contain_text("Ordner hinzufügen?")
    page.click("#askOk")
    # the request may still be on its way when the click returns – wait until the folder is there
    added = lambda: any(f["path"] == str(extra) for f in app.core.project(pid)["folders"])
    deadline = time.time() + 30
    while not added() and time.time() < deadline:
        time.sleep(0.2)
    assert added()
    assert app.core.tasks.wait_idle(60)
    # start page: dragging opens "New project" with the folder
    page.goto(app.url + "#/")
    page.evaluate("p => { window.b2Drop([p]); }", str(extra))
    expect(page.locator("#newDlg")).to_be_visible()
    expect(page.locator("#npFolders input").first).to_have_value(str(extra))
    expect(page.locator("#npName")).to_have_value("neu_dazu")
    expect(page.locator("#npSug")).to_contain_text("Häufig verwendet")


def test_exposure_is_real_time_effective_only_on_hover(page, app):
    """Feedback 0.15.1: hours always from the exposure time of the used lights; the effective exposure only
        as a tooltip."""
    pid = pid_of(app, "vdB 131")
    page.goto(app.url + "#/p/%d/overview" % pid)
    row = page.locator(".rstack .nrow").first
    expect(row.locator(".pill")).to_be_visible(timeout=20000)
    expect(page.locator(".rstack .rhead").first).not_to_contain_text("Effektive")
    expect(row.locator(".reb")).to_have_attribute("title", re.compile("^Effektiv "))
    expect(page.locator(".rstack .reff").first).to_have_attribute("title", re.compile("effektiv"))
    same = page.evaluate("""() => { const vs = S.P.plan.runs.map(runView);
        return vs.every(v => v.rows.every(x => !x.n || x.h === (x.n.used_h || 0))) &&
               [...document.querySelectorAll('.rstack .reff')].every((b, i) => b.textContent.length > 0); }""")
    assert same
    run = page.evaluate("S.P.plan.runs.map(runView).find(v=>v.r.id===document.querySelector('.rstack').dataset.run).r.hours")
    expect(page.locator(".rstack .reff").first).to_have_text(page.evaluate("fmtH(%r)" % run))


def test_home_tile_shows_clear_state_and_accordion_heads_click_everywhere(page, app):
    """Feedback 0.15.1: tile with the summarized status "clear"; accordions clickable across the full width."""
    pid = pid_of(app, "vdB 131")
    page.goto(app.url + "#/")
    assert app.core.tasks.wait_idle(60)
    cl = next(p for p in app.core.projects() if p["id"] == pid)["clear"]
    assert cl, [p["clear"] for p in app.core.projects()]
    lv = cl["level"]
    icon = page.locator(".tile[data-pid='%d'] .tcl" % pid)
    expect(icon).to_have_class(re.compile({"ok": "okc", "warn": "warnc", "err": "errc"}[lv]))
    if lv == "ok":
        expect(icon).to_have_attribute("title", "Alles geklärt")
    assert page.evaluate("clearIcon(null)") == ""
    assert "warnc" in page.evaluate("clearIcon({level:'warn',problems:0,todo:2})")
    page.goto(app.url + "#/p/%d/overview" % pid)
    assert app.core.tasks.wait_idle(60)          # opening re-checks the project; the card may be redrawn meanwhile
    card = page.locator("#srcCard")
    expect(card.locator(".ovh")).to_be_visible()
    page.wait_for_timeout(300)
    was = card.locator(".srcrow").count()
    head = card.locator(".ovh")
    w, h = head.evaluate("e=>[e.getBoundingClientRect().width,e.getBoundingClientRect().height]")
    head.click(position={"x": w - 30, "y": h / 2})       # free space on the right of the header
    expect(card.locator(".srcrow")).to_have_count(0 if was else 1)
