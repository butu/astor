"""Release text from CHANGELOG.md: section of the current version + a fixed note about starting.
The text appears on GitHub and in the app's update dialog ("See changes")."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOOTER = """
---
**Download b2stacker.exe and double-click it** – b2stacker opens in its own program window.
No installation, no Python needed. Requirement: PixInsight.

Windows SmartScreen may warn on first start ("Unknown publisher"):
"More info" → "Run anyway".
"""


def section(version: str, text: str) -> str | None:
    """Content below ``## <version>`` up to the next ``## `` heading."""
    m = re.search(r"^## \[?%s\]?[^\n]*\n(.*?)(?=^## |\Z)" % re.escape(version), text, re.S | re.M)
    return m.group(1).strip() if m else None


def main(version: str, out: str, sha: str = "") -> None:
    text = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()
    body = section(version, text)
    if not body:
        sys.exit("CHANGELOG.md has no section for version %s" % version)
    extra = ("\nBuilt from %s – checked: tests, self-test, analysis with test data, user interface.\n" % sha) if sha else ""
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(body + "\n" + FOOTER + extra)


if __name__ == "__main__":
    main(*sys.argv[1:])
