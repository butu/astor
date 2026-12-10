"""An older Astor on a database that a newer Astor already migrated: no traceback, but a way out (report 10 Dec 2026:
Astor 1.0.0 crashed at startup with “schema version 3, this version only knows up to 2”)."""
from __future__ import annotations

import threading

import pytest

from astrostack import db as dbm
from astrostack.web import window


class FakeInstall:
    def __init__(self, exe, target, target_exists, tmp_path):
        self.exe = exe
        self.target = str(tmp_path / target) if target_exists else str(tmp_path / "missing" / "Astor.exe")
        if target_exists:
            open(self.target, "wb").close()

    def current_exe(self):
        return self.exe

    def install_exe(self):
        return self.target

    def is_installed(self, exe=None):
        return (exe or self.exe) == self.target


class FakeUpdater:
    REPO = "butu/astor"

    def __init__(self, frozen=True, fail=None):
        self._frozen, self.fail, self.started = frozen, fail, False
        self._status = {}

    def frozen(self):
        return self._frozen

    def check(self, force=False):
        return {"newer": True}

    def start_install(self, quit_fn):
        self.started = True
        if self.fail:
            self._status = {"download": {"state": "error", "error": self.fail}}
        else:
            threading.Timer(0.1, quit_fn).start()
        return {}

    def status(self):
        return self._status


ERR = dbm.DatabaseTooNew("schema 3 > 2")


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.delenv(window.REDIRECTED, raising=False)
    monkeypatch.setenv("ASTROSTACK_SETTINGS", str(tmp_path / "settings.json"))


def test_old_copy_starts_the_installed_astor_instead(tmp_path):
    inst = FakeInstall(r"C:\Users\x\Downloads\Astor.exe", "Astor.exe", True, tmp_path)
    started, asked = [], []
    r = window.database_too_new(ERR, ask=lambda *a: asked.append(a), start=started.append, updater=FakeUpdater(),
                                install=inst)
    assert r == "redirected" and started == [inst.target] and asked == []


def test_no_redirect_loop(tmp_path, monkeypatch):
    monkeypatch.setenv(window.REDIRECTED, "1")
    inst = FakeInstall(r"C:\Users\x\Downloads\Astor.exe", "Astor.exe", True, tmp_path)
    started = []
    r = window.database_too_new(ERR, ask=lambda *a: False, start=started.append, updater=FakeUpdater(), install=inst)
    assert r == "declined" and started == []


def test_installed_astor_offers_the_update(tmp_path):
    inst = FakeInstall(None, "Astor.exe", True, tmp_path)
    inst.exe = inst.target
    asked, up = [], FakeUpdater()
    r = window.database_too_new(ERR, ask=lambda text, title, yes_no=False: asked.append(text) or True,
                                updater=up, install=inst)
    assert r == "update" and up.started
    assert "1." in asked[0] and "schema 3 > 2" in asked[0]


def test_declined_update_quits_cleanly(tmp_path):
    inst = FakeInstall(None, "Astor.exe", False, tmp_path)
    up = FakeUpdater()
    assert window.database_too_new(ERR, ask=lambda *a: False, updater=up, install=inst) == "declined"
    assert not up.started


def test_failed_update_names_the_download_page(tmp_path):
    inst = FakeInstall(None, "Astor.exe", False, tmp_path)
    asked = []
    r = window.database_too_new(ERR, ask=lambda text, title, yes_no=False: asked.append(text) or True,
                                updater=FakeUpdater(fail="offline"), install=inst)
    assert r == "update_failed"
    assert "offline" in asked[-1] and "github.com/butu/astor/releases/latest" in asked[-1]


def test_run_does_not_crash_on_a_too_new_database(monkeypatch):
    seen = []
    monkeypatch.setattr(window.server, "already_running", lambda port: None)
    monkeypatch.setattr(window, "_start", lambda port: (_ for _ in ()).throw(ERR))
    monkeypatch.setattr(window, "database_too_new", seen.append)
    window.run(0)
    assert seen == [ERR]


def test_mcp_bridge_from_a_stray_copy_starts_the_installed_astor(tmp_path, monkeypatch):
    """Claude's entry pointed to an old Astor.exe: the bridge started that copy in the background, and it crashed."""
    from astrostack import appclient, install
    target = tmp_path / "Astor" / "Astor.exe"
    target.parent.mkdir()
    target.write_bytes(b"MZ")
    monkeypatch.setattr(appclient.sys, "frozen", True, raising=False)
    monkeypatch.setattr(appclient.sys, "platform", "win32")
    monkeypatch.setattr(appclient.sys, "executable", str(tmp_path / "Downloads" / "Astor.exe"))
    monkeypatch.setattr(install, "install_exe", lambda app="Astor": str(target))
    assert appclient._start_command(True) == [str(target)]
    assert appclient._start_command(False) == [str(target), "gui", "--no-browser"]
    monkeypatch.setattr(appclient.sys, "executable", str(target))          # the installed one starts itself
    assert appclient._start_command(True) == [str(target)]
