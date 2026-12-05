"""Release text from CHANGELOG.md (English) and CHANGELOG.de.md (German): the section of the current version in both
languages + a fixed note about starting. The text appears on GitHub and in the app's update dialog ("See changes"),
which renders the Markdown and shows only the part in the user's language (marked with ``<!-- lang:xx -->``)."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = {"en": "CHANGELOG.md", "de": "CHANGELOG.de.md"}
TITLE = {"en": "What's new in Astor %s", "de": "Neu in Astor %s"}
FOOTER = {"en": """
---
**Download Astor.exe and double-click it** – Astor opens in its own program window.
No installation, no Python needed. Requirement: PixInsight.

Windows SmartScreen may warn on first start ("Unknown publisher"):
"More info" → "Run anyway".
""", "de": """
---
**Astor.exe herunterladen und doppelklicken** – Astor öffnet sich in einem eigenen Programmfenster.
Keine Installation, kein Python nötig. Voraussetzung: PixInsight.

Windows SmartScreen warnt beim ersten Start eventuell („Unbekannter Herausgeber“):
„Weitere Informationen“ → „Trotzdem ausführen“.
"""}
BUILT = {"en": "\nBuilt from %s – checked: tests, self-test, analysis with test data, user interface.\n",
         "de": "\nGebaut aus %s – geprüft: Tests, Selbsttest, Analyse mit Testdaten, Benutzeroberfläche.\n"}


def section(version: str, text: str) -> str | None:
    """Content below ``## <version>`` up to the next ``## `` heading."""
    m = re.search(r"^## \[?%s\]?[^\n]*\n(.*?)(?=^## |\Z)" % re.escape(version), text, re.S | re.M)
    return m.group(1).strip() if m else None


def build(version: str, sha: str = "") -> str:
    parts = []
    for lang, name in FILES.items():
        text = open(os.path.join(ROOT, name), encoding="utf-8").read()
        body = section(version, text)
        if not body:
            sys.exit("%s has no section for version %s" % (name, version))
        parts.append("<!-- lang:%s -->\n### %s\n\n%s\n%s%s" % (lang, TITLE[lang] % version, body, FOOTER[lang],
                                                             (BUILT[lang] % sha) if sha else ""))
    return "\n".join(parts)


def main(version: str, out: str, sha: str = "") -> None:
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(build(version, sha))


if __name__ == "__main__":
    main(*sys.argv[1:])
