# b2stacker – Hinweise für Claude

@AGENTS.md

## Entwickeln auf diesem PC (Windows, echtes PixInsight)

Entwickelt wird nur auf einem Windows-PC mit installiertem PixInsight (`C:\Program Files\PixInsight`) und einem
installierten **Release** von b2stacker (`%LOCALAPPDATA%\b2stacker\b2stacker.exe`, Daten in `G:\b2stackerwork`).
Das Release ist das Werkzeug des Nutzers für echte Aufnahmen – **nie damit experimentieren**, seine Einstellungen,
Datenbank und sein Arbeitsverzeichnis nicht anfassen.

| | Release (Nutzer) | Dev-Instanz (Quellcode) |
|---|---|---|
| Programm | `%LOCALAPPDATA%\b2stacker\b2stacker.exe` | dieses Repo, `.venv` |
| MCP-Server | `b2stacker` (Claude-Desktop-Konfiguration) | `b2stacker-dev` (`.mcp.json`) |
| Port | 8775 (sucht 8765–8784) | 18775 (`B2_PORT`) |
| Einstellungen | `%APPDATA%\AstroStack\settings.json` | `%LOCALAPPDATA%\b2stacker-dev\settings.json` |
| Arbeitsverzeichnis | `G:\b2stackerwork` | `G:\b2stackerdev` |

- **Python:** `.venv\Scripts\python` (fehlt sie: `dev\start-dev.ps1` legt sie an, oder
  `py -m venv .venv` + `.venv\Scripts\python -m pip install -e .[dev] playwright pytest-playwright` +
  `.venv\Scripts\python -m playwright install chromium`).
- **Dev-Instanz:** `powershell -File dev\start-dev.ps1` (Fenster mit „DEV“ im Titel), `-Headless`, `-Restart`
  nach Codeänderungen (der Server lädt Python-Code nicht neu), `-Stop`. Der MCP-Server `b2stacker-dev` startet sie
  bei Bedarf selbst; nach Codeänderungen trotzdem `-Restart`.
- Für Tests mit Claude über MCP **`b2stacker-dev`** verwenden, nicht `b2stacker`.

## Testen – vom schnellen zum echten

1. `.venv\Scripts\python -m pytest -q` – ganze Suite (~10 min; nachgebautes PixInsight). Gezielt zuerst die
   betroffenen Dateien.
2. `.venv\Scripts\python -m pytest -q --realpi tests\test_realpi.py` – Selbsttest aus dem Quellcode mit echtem
   PixInsight/WBPP, auch mit Start aus `C:\Windows\System32` (~1,5 min).
3. `.venv\Scripts\python dev\mcp_selftest.py` – ganzer Weg wie in Claude: MCP → App → PixInsight, Start aus
   System32, eigener Port/Arbeitsverzeichnis, App wird danach beendet (~1 min).
4. `powershell -File dev\build-exe.ps1` – exe bauen wie die CI (eigene `.venv-build`), `_selftest` und Schritt 3
   mit der exe (~5–15 min). Vor jedem Release, und wenn sich Packaging, Start oder Unterprozesse ändern.

Die Tests sehen das installierte PixInsight nie (conftest `_no_installed_pixinsight`), außer mit Marker `realpi`.
Lokale Ergebnisse ersetzen nicht die Windows-CI: Feature-Branch pushen, dann `gh run list --branch <branch>`.

## Regeln

- **Push auf `main` (oder ein `v*`-Tag) baut und veröffentlicht ein Release**, das der Nutzer als Update angeboten
  bekommt. Nur nach ausdrücklicher Zustimmung; sonst Feature-Branch pushen.
- Jede neue Version: `astrostack/__init__.py` + `pyproject.toml` + Abschnitt in `CHANGELOG.md` (deutsch, für
  Nutzer).
- Jeder Start eines fremden Programms bekommt einen festen Arbeitsordner (`system.pixinsight_cwd`,
  `appclient.start_cwd`): unter der Claude-Desktop-App ist er sonst `C:\Windows\System32`, und PixInsight 1.9.6
  stürzt dort sofort ab (0.14.1).
- PowerShell 5.1 schreibt UTF-8 mit BOM (`Out-File -Encoding utf8`); Dateien für b2stacker ohne BOM schreiben.
