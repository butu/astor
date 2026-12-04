"""Self-test with the installed PixInsight – from source, without app and without release.

Runs only with ``pytest --realpi`` (or ``-m realpi``), never in CI. Checks real WBPP: discovery to plan,
two stacking passes, reusing masters. The second variant starts from ``C:\\Windows\\System32`` – like
b2stacker when the Claude desktop app starts it via MCP (0.14.1: PixInsight crashed there immediately)."""
import os
import sys

import pytest

from astrostack import selftest_neu
from astrostack.settings import Settings

pytestmark = pytest.mark.realpi


def _pixinsight() -> str:
    pi = os.environ.get("B2_REAL_PIXINSIGHT") or Settings().pixinsight
    if not os.path.isfile(pi):
        pytest.skip("PixInsight nicht gefunden: %s (B2_REAL_PIXINSIGHT setzen)" % pi)
    return pi


def _check(res: dict):
    bad = ["%s: %s" % (s["name"], s["detail"]) for s in res["steps"] if not s["ok"] and not s.get("optional")]
    assert res["ok"] and not bad, "Selbsttest fehlgeschlagen:\n" + "\n".join(bad)
    assert any("zweiter Durchlauf" in s["name"] for s in res["steps"])


def test_selftest_real_pixinsight(tmp_path):
    _check(selftest_neu.run(_pixinsight(), str(tmp_path), str(tmp_path)))


@pytest.mark.skipif(sys.platform != "win32", reason="nur Windows")
def test_selftest_real_pixinsight_from_system32(tmp_path, monkeypatch):
    pi = _pixinsight()
    monkeypatch.chdir(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32"))
    _check(selftest_neu.run(pi, str(tmp_path), str(tmp_path)))
