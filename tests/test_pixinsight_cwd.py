"""PixInsight nie mit dem Arbeitsordner von b2stacker starten.

PixInsight 1.9.6 stürzt sofort ab (QtWebEngine, Code 0x80000003), wenn der Arbeitsordner C:\Windows\System32 ist –
den erbt b2stacker, wenn es über die MCP-Brücke aus der Claude-Desktop-App gestartet wird (0.14.1, Selbsttest:
„PixInsight hat das Startskript nicht ausgeführt“). Jeder Start bekommt deshalb den Programmordner von PixInsight."""
import json
import os
import subprocess
import sys

from astrostack import handover, piscript, system


class _Done:
    returncode = 0

    def poll(self):
        return 0

    def wait(self):
        return 0

    stdout = iter(())


def test_pixinsight_cwd(tmp_path):
    exe = tmp_path / "PI" / "bin" / "PixInsight.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    assert system.pixinsight_cwd(str(exe)) == str(exe.parent)
    assert system.pixinsight_cwd("PixInsight.exe") is None            # ohne Ordner: wie bisher
    assert system.pixinsight_cwd(str(tmp_path / "fehlt" / "PixInsight.exe")) is None
    assert system.pixinsight_cwd("") is None


def test_handover_starts_pixinsight_in_its_folder(tmp_path, monkeypatch):
    exe = tmp_path / "bin" / "PixInsight.exe"
    exe.parent.mkdir()
    exe.write_text("")
    job = tmp_path / "b2job.json"
    job.write_text(json.dumps({"result": str(tmp_path / "r.json")}), encoding="utf-8")
    other = tmp_path / "anderswo"
    other.mkdir()
    monkeypatch.chdir(other)                                         # eigener Arbeitsordner der App (z. B. System32)
    seen = {}

    def popen(cmd, **kw):
        seen.update(kw)
        return _Done()

    handover.run(str(exe), str(tmp_path / "b2launch.js"), str(job), popen=popen, poll_s=0.01)
    assert seen["cwd"] == str(exe.parent)


def test_script_runner_starts_pixinsight_in_its_folder(tmp_path, monkeypatch):
    exe = tmp_path / "bin" / "PixInsight.exe"
    exe.parent.mkdir()
    exe.write_text("")
    work = tmp_path / "work"
    work.mkdir()
    (work / "t.js").write_text("#engine v8\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    seen = {}

    def popen(cmd, **kw):
        seen.update(kw)
        kw.pop("creationflags", None)
        return subprocess.Popen([sys.executable, "-c", "print('ok')"], **kw)

    piscript.run(str(exe), "t.js", [], str(work), log=lambda *_: None, popen=popen)
    assert seen["cwd"] == str(exe.parent) and os.path.isdir(seen["cwd"])
