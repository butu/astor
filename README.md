# b2stacker

Review, rate and stack astrophotography raw data with **PixInsight** – automatically, traceably,
with a click or through an AI assistant. Original files are never modified.

The user interface is available in **English and German** (Settings → Language; by default it follows the system
language).

📖 **Documentation**

| | |
|---|---|
| [User guide](docs/USER_GUIDE.md) | Step by step: projects, frames, stacking, settings, self-test, NAS |
| [Architecture](docs/ARCHITECTURE.md) | How the app is built: database, jobs, pipeline, handover to PixInsight, UI |
| [Findings](docs/FINDINGS.md) | Lessons from real data and WBPP quirks (dated) |
| [Changelog](CHANGELOG.md) | What changed in which version |
| [Agent guide](AGENTS.md) | Short reference for AI agents and developers |

## Getting started (Windows)

Download **`b2stacker.exe`** from [Releases](https://github.com/butu/b2stacker/releases/latest) and double-click it
(SmartScreen: "More info" → "Run anyway"). The start page offers to **install** b2stacker to
`%LOCALAPPDATA%\b2stacker\` – this adds a Start menu shortcut and makes updates reliable. b2stacker opens in its own
program window (WebView2); a second double-click brings the open window to the front.

**Updates:** "Update x.y.z" appears in the top right → "Update now and restart". A small window shows the swap; if it
fails, the previous version starts again.

On first start b2stacker asks for the **working directory** (a large, fast disk – not OneDrive) and for PixInsight.

## How it works

1. **Create a project** – choose folders (NINA, ASIAIR, Ekos, SharpCap …). Frame type, filter and night come from the
   FITS/XISF header.
2. **Automatic in the background** – find new files, read headers, measure, rate, match calibration frames, and build
   a plan with a reason for every WBPP setting. A watcher notices new nights by itself.
3. **Review frames** – tile view without paging, large view with stars and zoom, keyboard (V/N/A/Del).
4. **Stack** – one click; PixInsight + WBPP run in the background, one folder per stack in the project folder, masters
   are reused across projects (calibration library).
5. **Compare stacks** – quality values, notes, blend comparison with registration (also rotated).
6. **Gallery and history** – processed images belong to the project, the history is in plain language.

Raw data is only read; the only exception is deleting frames marked for deletion after confirmation. Details:
[User guide](docs/USER_GUIDE.md), internals: [Architecture](docs/ARCHITECTURE.md).

## AI control (MCP)

**Settings → AI control (MCP)** shows the address (`http://127.0.0.1:8775/mcp`) and key, plus ready-made entries for
OpenCode, Claude Code and other tools. For the Claude desktop app, `b2stacker.exe mcp` forwards to the running
program. Details: [User guide, section 12](docs/USER_GUIDE.md#12-control-by-claude-and-other-ai-tools).

## Command line

All commands give machine-readable output with `--json` (before the command). The exe accepts the same commands
(`b2stacker.exe --json projects`) – output goes to the calling console or redirection.

| Command | Purpose |
|---|---|
| `b2stacker.exe` (no arguments) | program window |
| `b2stacker web [--no-browser]` / `gui` | user interface in the browser, or only the server |
| `b2stacker projects` · `project <p>` | all projects · overview of one project |
| `b2stacker refresh <p>` | check for new or changed files now |
| `b2stacker frames <p> [--type …] [--status …]` | frames with status, reason and measurements |
| `b2stacker stack <p> [--runs …]` · `stacks <p>` | stack with PixInsight · stacks with quality values |
| `b2stacker history [<p>]` | history in plain language |
| `b2stacker mcp [--install]` | MCP server for AI assistants, or register it in the Claude desktop app |
| `b2stacker logs [--kind error] [--project X] [--trace]` | log events |
| `b2stacker settings [--set key=value]` | settings |

The commands that change something talk to the running app (one job queue); it is started if needed.

## Development

Linux works for development without PixInsight; tests use a fake PixInsight that runs as a real process.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m astrostack web --no-browser        # http://127.0.0.1:8775/
python -m pytest -q
```

The JavaScript syntax checks need Node.js, the browser tests Playwright. On every branch the tests also run on Windows
(`.github/workflows/tests-windows.yml`). Only the self-test in the app checks the real WBPP.

Building the exe (Windows):

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -e .[dev]
pip install pyinstaller
pyinstaller packaging/astrostack.spec --noconfirm   # → dist/b2stacker.exe
```

Every push to `main` builds the exe on GitHub (Windows), tests it and publishes it as release `v<version>` (version in
`astrostack/__init__.py`; the same version replaces the file).

### Translations

All source text is English. Translations live in `astrostack/locale/<lang>.json`, keyed by the English text. Python
uses `tr("…")`, the browser UI `_t("…")`; `tests/test_i18n.py` fails when a text has no German translation.

## License

b2stacker is free software: you can redistribute it and/or modify it under the terms of the
[GNU General Public License](LICENSE) as published by the Free Software Foundation, either version 3 of the License,
or (at your option) any later version. It is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY.

Chart.js (MIT) is bundled under `astrostack/report/vendor/` so that the report works without internet.
PixInsight is commercial software by Pleiades Astrophoto and is not part of this project.
