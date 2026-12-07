# Astor – notes for Claude

@AGENTS.md

## Developing on this PC (Windows, real PixInsight)

Development happens on a Windows PC with PixInsight installed (`C:\Program Files\PixInsight`) and an installed
**release** (`%LOCALAPPDATA%\b2stacker\b2stacker.exe` up to 0.15, `%LOCALAPPDATA%\Astor\Astor.exe` from 1.0; data in
`G:\b2stackerwork`). The release is the
user's tool for real captures – **never experiment with it**, do not touch its settings, database or working
directory.

| | Release (user) | Dev instance (source) |
|---|---|---|
| Program | `%LOCALAPPDATA%\Astor\Astor.exe` (before: `…\b2stacker\b2stacker.exe`) | this repo, `.venv` |
| MCP server | `astor` (before: `b2stacker`, Claude desktop config) | `b2stacker-dev` (`.mcp.json`) |
| Port | 8775 (searches 8765–8784) | 18775 (`B2_PORT`) |
| Settings | `%APPDATA%\AstroStack\settings.json` | `%LOCALAPPDATA%\b2stacker-dev\settings.json` |
| Working directory | `G:\b2stackerwork` | `G:\b2stackerdev` |

- **Python:** `.venv\Scripts\python` (if missing: `dev\start-dev.ps1` creates it, or
  `py -m venv .venv` + `.venv\Scripts\python -m pip install -e .[dev] playwright pytest-playwright` +
  `.venv\Scripts\python -m playwright install chromium`).
- **Dev instance:** `powershell -File dev\start-dev.ps1` (window with "DEV" in the title), `-Headless`, `-Restart`
  after code changes (the server does not reload Python code), `-Stop`. The MCP server `b2stacker-dev` starts it on
  demand; after code changes still use `-Restart`.
- For tests with Claude via MCP use **`b2stacker-dev`**, not `astor`.

## Testing – from fast to real

1. `.venv\Scripts\python -m pytest -q` – whole suite (fake PixInsight). Run the affected files first.
2. `.venv\Scripts\python -m pytest -q --realpi tests\test_realpi.py` – self-test from source with the real
   PixInsight/WBPP, also started from `C:\Windows\System32` (~1.5 min).
3. `.venv\Scripts\python dev\mcp_selftest.py` – the whole path as in Claude: MCP → app → PixInsight, started from
   System32, own port/working directory, the app is shut down afterwards (~1 min).
4. `powershell -File dev\build-exe.ps1` – build the exe like CI (own `.venv-build`), `_selftest` and step 3 with the
   exe (~5–15 min). Before every release, and when packaging, startup or subprocesses change.

Tests never see the installed PixInsight (conftest `_no_installed_pixinsight`), except with the `realpi` marker.
Local results do not replace the Windows CI: push a feature branch, then `gh run list --branch <branch>`.

## Rules

- **A push to `main` (or a `v*` tag) builds and publishes a release** that is offered to the user as an update. Only
  with explicit consent; otherwise push a feature branch. Before pushing, `git fetch origin main --tags` and pick a version
  above the highest existing tag – CI refuses to overwrite an existing release.
- Every new version: `astrostack/__init__.py` + `pyproject.toml` + a section in `CHANGELOG.md` (English, for users).
- Every start of an external program gets a fixed working folder (`system.pixinsight_cwd`, `appclient.start_cwd`):
  under the Claude desktop app it would otherwise be `C:\Windows\System32`, and PixInsight 1.9.6 crashes there
  immediately (0.14.1).
- PowerShell 5.1 writes UTF-8 with BOM (`Out-File -Encoding utf8`); write files for Astor without BOM.
