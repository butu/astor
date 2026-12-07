# Agent guide

## Development and verification
- Run commands from the repository root in an activated Python virtualenv. Python >=3.10 is required; Windows CI uses 3.12. Install with `python -m pip install -e '.[dev]'`.
- Full suite: `python -m pytest -q`. Focused report pipeline: `python -m pytest -q tests/test_e2e.py`.
- After editing the UI (`astrostack/web/static/index.html`) or the report template, run `python -m pytest -q tests/test_ui_syntax.py tests/test_i18n.py`. Node.js must be on PATH; otherwise the JavaScript syntax checks are skipped.
- Tests synthesize FITS data in temporary directories. `FAKE` in `tests/test_handover.py` is a fake PixInsight that runs as a real subprocess with the real command line, reads the JSON job like `pjsr/b2launch.js` and checks WBPP parameter types against `tests/wbpp_engine_types.json` (measured on the real WBPP 3.2.0). Add regressions from user reports to `tests/test_handover.py` (stacking) or `tests/test_hardening.py` (data and input). Passing tests still do not verify real WBPP; the in-app self-test does (`<workdir>/selbsttest/bericht-*.json`). `tests/conftest.py` disables update checks via `B2_NO_UPDATE_CHECK=1` and runs the tests in German (`B2_LANG=de`).
- `.github/workflows/tests-windows.yml` runs the suite on Windows for every non-main push. Push a feature branch and check it with `gh run list --branch <branch>` before merging.
- No configured lint, formatter, typecheck, or separate npm build/test pipeline exists; pytest also owns the JavaScript syntax checks.
- Headless UI: `python -m astrostack web --no-browser --port 18765`; inspect `http://127.0.0.1:18765/api/bootstrap`. Without arguments, the entrypoint opens a desktop window, not CLI help.
- For isolated manual runs, set `ASTROSTACK_SETTINGS` to a temporary settings JSON with a temporary `workdir`. Set `B2_NO_UPDATE_CHECK=1` to avoid GitHub update checks.
- Debug with `python -m astrostack logs --kind error --trace`; logs live under `<workdir>/logs/`.

## Language and translations
- The product is called **Astor – Astrophotography Organizer** (until 1.0: b2stacker); the PyPI name is `butu-astor`, the import package stays `astrostack` (the PyPI module `astor` exists). Internal names keep the old name: `b2stacker.db`, `b2stacker.log`, `b2launch.js`, `B2_*` variables, the firewall rule.
- The repository language is English: code, comments, docstrings, docs, commit messages and the changelog.
- The UI is bilingual (English/German). Write every user-visible text in English and wrap it: Python `tr("…")` (from `astrostack.i18n`), browser `_t("…")`. Add the German translation to `astrostack/locale/de.json` (keys sorted); `tests/test_i18n.py` fails on missing entries.
- Keep `%s`/`{name}` placeholders identical in both languages. Translate constants where they are displayed, not at import time.
- Some persisted identifiers stay German for compatibility (folder names like `selbsttest/`, hash routes `#/verlauf`, `#/kalibrierung`); do not rename them without a migration.

## Wiring and data safety
- The entry points (`astrostack`, `astor`, `b2stacker`) and module execution enter `astrostack/__main__.py`; commands dispatch through `cli.py`. Global `--json` goes **before** the subcommand.
- `core.py` is the service layer; the HTTP server (`web/server.py`), the CLI and MCP (`web/mcp_tools.py`, `mcp_http.py`) all use it. Keep them on the shared logic.
- AI control: `/mcp` in the running app (`mcp_http.py`); `astrostack mcp` (`mcp.py`) is a dependency-free stdio bridge that forwards to it via `appclient.py`. stdout of `mcp` carries JSON-RPC only. New tools need an entry in `web/mcp_tools.py` and a test in `tests/test_mcp.py` or `tests/test_mcp_http.py`. Tests pin `B2_APP_URL` to a dead port so they never touch a real app.
- `astrostack/web/static/index.html` is the application; `astrostack/report/template.html` is the detailed report. Both contain inline JavaScript. Chart.js is vendored for offline reports; there is no frontend bundler.
- The database (`astrostack/db`) is the single source of truth. Schema changes only as a new migration at the end of `MIGRATIONS`; never edit a shipped migration. User edits (plan edits, frame decisions) are stored separately from computed results and must survive recomputation.
- Runtime projects live in `Settings.workdir` (outside the repo by default). Never rename, move or modify original data; WBPP gets the real paths through the JSON job (`handover.py`). Cleanup only ever touches files Astor created.
- WBPP debayers to a colour image (`debayerOutputMethod=0`), except for narrow-/dual-band runs on a colour camera: there WBPP stacks the channels separately (`stack_mode="separated"`) and `stacking.extract_lines()` turns R/G/B into Ha, OIII, SII (channel masters go to the stack subfolder `Kanäle`).
- User-facing documentation lives in `docs/USER_GUIDE.md` (linked from README); update it when UI behavior changes. Internals are in `docs/ARCHITECTURE.md`.
- Before changing WBPP behavior, read `docs/ARCHITECTURE.md` and the relevant dated findings in `docs/FINDINGS.md`, then confirm against current code; the notes include historical/superseded approaches.

## Windows packaging and releases
- `.github/workflows/build-exe.yml` is the executable build/release reference. Windows packaging is not validated by Linux pytest.
- CI runs tests, **uninstalls `pytest` and `pytest-timeout`** to avoid the astropy PyInstaller hook failure, then runs `pyinstaller packaging/astrostack.spec --noconfirm` to produce `dist/Astor.exe` (the release also carries a copy as `b2stacker.exe` for the updater of versions before 1.0).
- New bundled resources (HTML/JS/JSON, e.g. a new `locale/<lang>.json`) must be covered by both `pyproject.toml` package-data and the explicit `datas` list in `packaging/astrostack.spec`.
- Every version needs a `## <version>` section in `CHANGELOG.md` (English, user-facing); `packaging/release_notes.py` turns it into the GitHub release text shown in the in-app update dialog, and `tests/test_hardening.py` fails without it.
- Keep versions in `astrostack/__init__.py` and `pyproject.toml` synchronized. Release tags are derived from `astrostack.__version__`, including tag-triggered builds.
- A push to `main` or a `v*` tag builds and publishes a GitHub release; if release `v<version>` already exists, the build fails at its first step instead of replacing the exe, so bump the version first. Do not treat pushing `main` as a deploy-free operation.
