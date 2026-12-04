"""Fixed install location, update to this location, Claude entry pointing to the installed file."""
import json
import os
import sys

import pytest

from astrostack import claude_link, install, updater


@pytest.fixture
def fake_win(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    cfg = tmp_path / "Roaming" / "Claude" / "claude_desktop_config.json"
    cfg.parent.mkdir(parents=True)
    monkeypatch.setenv("B2_CLAUDE_CONFIG", str(cfg))
    dl = tmp_path / "Downloads" / "b2stacker (13).exe"
    dl.parent.mkdir()
    dl.write_bytes(b"MZ neue exe")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(dl))
    monkeypatch.setattr(install, "_shortcut", lambda target: True)
    monkeypatch.setenv("ASTROSTACK_SETTINGS", str(tmp_path / "s.json"))
    return tmp_path, dl, cfg


def test_status_offers_install_when_running_from_downloads(fake_win, monkeypatch):
    tmp, dl, _ = fake_win
    monkeypatch.setattr(sys, "platform", "win32")
    st = install.status()
    assert st["offer"] and not st["installed"] and st["target"].endswith(os.path.join("Astor", "Astor.exe"))
    assert st["target"].startswith(str(tmp / "Local"))


def test_install_copies_starts_and_repoints_claude(fake_win):
    tmp, dl, cfg = fake_win
    cfg.write_text(json.dumps({"mcpServers": {"andere": {"command": "x"},
                                              "b2stacker": {"command": str(dl.parent / "b2stacker (12).exe"),
                                                            "args": ["mcp"]}}}))
    started, quit_ = [], []
    res = install.install(start=started.append, quit_fn=lambda: quit_.append(1))
    dst = install.install_exe()
    assert res["changed"] and open(dst, "rb").read() == b"MZ neue exe"
    assert started == [dst] and quit_ == [1]
    d = json.loads(cfg.read_text())
    assert "b2stacker" not in d["mcpServers"]               # the old entry moves to the new name
    e = d["mcpServers"]["astor"]
    assert e["command"] == dst and e["args"] == ["mcp"] and d["mcpServers"]["andere"]
    assert "gelöscht werden" in res["text"]


def test_install_without_claude_entry_leaves_config(fake_win):
    tmp, dl, cfg = fake_win
    cfg.write_text(json.dumps({"mcpServers": {"andere": {"command": "x"}}}))
    install.install(start=lambda p: None)
    assert "astor" not in json.loads(cfg.read_text())["mcpServers"]


def test_installed_instance_is_not_reinstalled(fake_win, monkeypatch):
    tmp, dl, cfg = fake_win
    os.makedirs(install.install_dir())
    open(install.install_exe(), "wb").write(b"MZ")
    monkeypatch.setattr(sys, "executable", install.install_exe())
    assert install.is_installed()
    res = install.install(start=lambda p: pytest.fail("darf nicht starten"))
    assert res["changed"] is False


def test_update_script_targets_fixed_location(fake_win, monkeypatch):
    tmp, dl, cfg = fake_win
    text = updater.SWAP_CMD.format(exe=install.install_exe(), new=install.install_exe()[:-4] + ".new.exe",
                                   old=install.install_exe()[:-4] + ".old.exe", pid=1, ppid=1, cur="0.10.2",
                                   new_version="0.11.0", cur_exe=str(dl), old_alt="X.old-123.exe",
                                   failfile="F.txt", **updater._cmd_texts("0.11.0", "Astor.exe"))
    assert "wird auf Version 0.11.0 aktualisiert" in text and "{" not in text.split("setlocal")[1]
    # old exe still held by a process (e.g. MCP server of the previous version) → move aside instead of failing
    assert 'if exist "%OLD%" set "OLD=X.old-123.exe"' in text
    assert '>"F.txt" echo %WHY%' in text
    assert 'if not exist "%EXE%" goto place' in text                 # first installation via the update
    assert 'start "" "%CUR%"' in text and str(dl) in text            # error: the old version starts again
    assert text.count("(") == text.count(")")
    assert updater.SWAP_CMD.isascii()                                # cmd.exe reads the OEM code page: ASCII only


def test_claude_link_command_override(tmp_path, monkeypatch):
    assert claude_link.server_entry("C:/x/b2stacker.exe") == {"command": "C:/x/b2stacker.exe", "args": ["mcp"]}


def test_cleanup_removes_all_old_exes_and_reports_failed_swap(tmp_path, monkeypatch):
    exe = tmp_path / "Astor.exe"
    exe.write_bytes(b"MZ")
    for n in ("Astor.old.exe", "Astor.old-0.11.0.exe", "Astor.old-17.exe"):
        (tmp_path / n).write_bytes(b"MZ")
    monkeypatch.setattr(updater, "exe_path", lambda: str(exe))
    monkeypatch.setattr(updater.tempfile, "gettempdir", lambda: str(tmp_path))
    (tmp_path / "b2stacker_update_failed.txt").write_text("Astor.exe liess sich nicht umbenennen\n")
    monkeypatch.delenv("B2_UPDATED_FROM", raising=False)
    updater.cleanup_after_update()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["Astor.exe"]
    assert updater.status()["update_failed"] == "Astor.exe liess sich nicht umbenennen"
    updater._STATE.pop("failed", None)


def test_cleanup_kills_processes_of_old_version(tmp_path, monkeypatch):
    """0.12.2: after the update two "b2stacker.old" processes kept running (Claude connection of the previous version)."""
    exe = tmp_path / "Astor.exe"
    exe.write_bytes(b"MZ")
    (tmp_path / "Astor.old-17.exe").write_bytes(b"MZ")
    monkeypatch.setattr(updater, "exe_path", lambda: str(exe))
    monkeypatch.setattr(updater.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(updater.sys, "platform", "win32")
    monkeypatch.setattr(updater.time, "sleep", lambda s: None)
    calls = []

    class R:
        returncode = 0
    monkeypatch.setattr(updater.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or R())
    monkeypatch.delenv("B2_UPDATED_FROM", raising=False)
    updater.cleanup_after_update()
    assert calls and calls[0][:4] == ["taskkill", "/F", "/T", "/IM"] and calls[0][4] == "Astor.old-17.exe"
    assert updater._STATE.pop("killed_old") == ["Astor.old-17.exe"]


def test_old_b2stacker_install_moves_to_astor_and_is_cleaned_up(fake_win, monkeypatch):
    """1.0: the update from b2stacker replaces %LOCALAPPDATA%\\b2stacker\\b2stacker.exe with Astor. Astor offers to move
    to %LOCALAPPDATA%\\Astor; the installed Astor then removes the old exe, its update leftovers and the old shortcut
    – other files in the old folder stay."""
    tmp, _, cfg = fake_win
    monkeypatch.setattr(sys, "platform", "win32")
    old = tmp / "Local" / "b2stacker" / "b2stacker.exe"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"MZ astor")
    (old.parent / "b2stacker.old.exe").write_bytes(b"MZ")
    (old.parent / "notiz.txt").write_text("mine")
    lnk = tmp / "Roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "b2stacker.lnk"
    lnk.parent.mkdir(parents=True)
    lnk.write_text("x")
    monkeypatch.setattr(sys, "executable", str(old))
    st = install.status()
    assert st["legacy"] and st["offer"] and not st["installed"]
    assert install.cleanup_legacy() == []                  # only the installed Astor cleans up
    install.install(start=lambda p: None)
    monkeypatch.setattr(sys, "executable", install.install_exe())
    assert install.is_installed() and not install.status()["legacy"]
    removed = install.cleanup_legacy()
    assert str(old) in removed and str(lnk) in removed and not old.exists() and not lnk.exists()
    assert sorted(p.name for p in old.parent.iterdir()) == ["notiz.txt"]
