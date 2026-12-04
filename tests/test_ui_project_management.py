"""Project management in the UI: endpoints, wording and locks must be wired in the HTML."""
import os
import json
import re
import shutil
import subprocess

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..", "astrostack")


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


REPORT = _read("report/template.html")


def test_status_wording_consistent():
    html = REPORT
    assert "Excluded automatically" in html
    assert "Excluded by hand/by folder" in html
    assert "Use anyway" in html     # the legend explains how to include frames again


def test_embedded_report_defers_frames_to_app():
    assert "html.embedded #framesCard" in REPORT


REPORT_CASES = r"""
const cols=[['night','Nacht'],['status','Status'],['fwhm_as','FWHM "'],['nstars','Sterne']];
const rows=[{night:'2026-01-01',filter:'Ha',frame:3,status:'error',fwhm_as:null,nstars:null,noise:null,moon_illum:null,moon_alt:null,flags:['Messung fehlgeschlagen']},
            {night:'<i>n</i>',filter:'Ha',frame:4,status:'weird<b>',fwhm_as:2.5,nstars:9,noise:1,moon_illum:3,moon_alt:-5,flags:[{level:'warn',text:'<b>x</b>'}]}];
console.log(JSON.stringify({rows:rows.map(f=>frameRowHtml(f,cols)),tips:rows.map(frameTip),opts:SOPTS}));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node nicht installiert")
def test_report_renders_error_and_unknown_status(tmp_path):
    pick = lambda pat: re.search(pat, REPORT, re.S).group(0)
    js = "\n".join(["const I18N={strings:%s},LOCALE='de-AT';" % json.dumps(json.loads(_read("locale/de.json"))),
                    pick(r"function _t\(.*?\n"), pick(r"const STATUS = [^\n]*"), pick(r"const st = [^\n]*"), pick(r"const flagTxt = [^\n]*"), pick(r"const fmt = [^\n]*"),
                    pick(r"const esc = [^\n]*"), pick(r"const ALL=[^\n]*"), pick(r"const SOPTS=[^\n]*"),
                    pick(r"function frameRowHtml\(.*?\n\}"), pick(r"function frameTip\(.*?\n\}")]) + REPORT_CASES
    f = tmp_path / "rep.js"
    f.write_text(js, encoding="utf-8")
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-800:]
    got = json.loads(r.stdout)
    assert "Messung fehlgeschlagen" in got["rows"][0] and "b-critical" in got["rows"][0]
    assert "Messung fehlgeschlagen" in got["opts"]
    assert "Messung fehlgeschlagen" in " ".join(got["tips"][0])
    assert "<b>" not in got["rows"][1] and "<i>" not in got["rows"][1]   # unknown status escaped, no crash
    assert any("x" in t for t in got["tips"][1])                          # flag objects as text
    assert "['error'," in REPORT.split("stLegend")[-1]           # the legend also explains measurement errors


