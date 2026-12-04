"""Never start PixInsight with b2stacker's working folder.

PixInsight 1.9.6 crashes immediately (QtWebEngine, code 0x80000003) if the working folder is C:\\Windows\\System32 –
which b2stacker inherits when it is started via the MCP bridge from the Claude desktop app (0.14.1, self-test:
"PixInsight did not run the launch script"). Every start therefore gets PixInsight's program folder."""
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
    assert system.pixinsight_cwd("PixInsight.exe") is None            # without a folder: as before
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
    monkeypatch.chdir(other)                                         # the app's own working folder (e.g. System32)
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
