"""Filters have ONE colour everywhere: the app and the report use the same palette and the same filter detection."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "astrostack"


def _block(text: str, start: str) -> str:
    i = text.index(start)
    return text[i:text.index("\n}", i) if start.startswith("function") else text.index("\n", i)]


def test_app_and_report_share_the_filter_palette():
    app = (ROOT / "web" / "static" / "index.html").read_text(encoding="utf-8")
    rep = (ROOT / "report" / "template.html").read_text(encoding="utf-8")
    assert _block(app, "const FCOL=") == _block(rep, "const FCOL=")
    assert _block(app, "function fkind(") == _block(rep, "function fkind(")


def test_filter_colours_are_unique():
    app = (ROOT / "web" / "static" / "index.html").read_text(encoding="utf-8")
    cols = re.findall(r"'(#[0-9a-f]{6})'", _block(app, "const FCOL="))
    assert len(cols) == 10 and len(set(cols)) == len(cols)
