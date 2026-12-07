# Development and command line

Astor is a Python program with a single-page interface (`astrostack/web/static/index.html`). The short reference for
AI agents and contributors is [AGENTS.md](../AGENTS.md); internals are in [ARCHITECTURE.md](ARCHITECTURE.md).

## AI control (MCP)

**Settings → AI control (MCP)** shows the address (`http://127.0.0.1:8775/mcp`) and key, plus ready-made entries for
OpenCode, Claude Code and other tools. For the Claude desktop app, `Astor.exe mcp` forwards to the running
program. Details: [User guide, section 12](USER_GUIDE.md#12-control-by-claude-and-other-ai-tools).

## Command line

All commands give machine-readable output with `--json` (before the command). The exe accepts the same commands
(`Astor.exe --json projects`) – output goes to the calling console or redirection.

| Command | Purpose |
|---|---|
| `Astor.exe` (no arguments) | program window |
| `Astor web [--no-browser]` / `gui` | user interface in the browser, or only the server |
| `Astor projects` · `project <p>` | all projects · overview of one project |
| `Astor refresh <p>` | check for new or changed files now |
| `Astor frames <p> [--type …] [--status …]` | frames with status, reason and measurements |
| `Astor stack <p> [--runs …]` · `stacks <p>` | stack with PixInsight · stacks with quality values |
| `Astor history [<p>]` | history in plain language |
| `Astor mcp [--install]` | MCP server for AI assistants, or register it in the Claude desktop app |
| `Astor logs [--kind error] [--project X] [--trace]` | log events |
| `Astor settings [--set key=value]` | settings |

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
pyinstaller packaging/astrostack.spec --noconfirm   # → dist/Astor.exe
```

Every push to `main` builds the exe on GitHub (Windows), tests it and publishes it as release `v<version>` (version in
`astrostack/__init__.py`). If release `v<version>` already exists, the build stops before building instead of
replacing its exe – bump the version first).

### Translations

All source text is English. Translations live in `astrostack/locale/<lang>.json`, keyed by the English text. Python
uses `tr("…")`, the browser UI `_t("…")`; `tests/test_i18n.py` fails when a text has no German translation.

