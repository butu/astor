# Architecture

Astor (until 1.0: b2stacker) – Astrophotography Organizer. The Python package is still called `astrostack`, internal
file names keep the old name (`b2stacker.db`, `b2stacker.log`, `b2launch.js`, `B2_*` environment variables).

How Astor is built. User-facing behaviour is described in [USER_GUIDE.md](USER_GUIDE.md); dated lessons from
real data and WBPP quirks are in [FINDINGS.md](FINDINGS.md).

## Principles

- **Quality over convenience.** The stacking engine is PixInsight with WBPP.
- **No AI in normal operation.** All rules are deterministic and live in code.
- **AI-operable.** Every function is reachable from the UI, the CLI (`--json`) and MCP – all three on the same service
  layer.
- **Any capture program.** NINA, ASIAIR, Ekos, SharpCap, APT … are unified by a header translator.
- **Any filter.** Broadband, dual-band on a colour camera (Ha/OIII, SII/OIII), mono filters (L, R, G, B, Ha, SII, OIII).
- **Traceable.** Every suggestion has a reason; every run has a log.
- **Originals are read-only.** The only exception is deleting frames the user marked, after confirmation.

## Layers

```
UI (program window / browser) · CLI · MCP          ← all three on the same service layer
Services: core.py – projects, pipeline (steps 1–5), stacks, history, gallery, library
Jobs: tasks.py – lanes, progress, remaining time, live push (server-sent events)
Database: astrostack/db (SQLite, the single source of truth)
Computation: fitsmeta, filters, analyze, calibcheck, rotation, starmap, hotpix, wbpplog, stackqa, xisf, imageio, report/
Engine: PixInsight + WBPP (JSON job, launch script, event script)
```

## Database (`astrostack/db`)

- File `<workdir>/system/b2stacker.db`, WAL mode, foreign keys on, one connection per thread.
- Schema in `db/schema.py`, version in `PRAGMA user_version`. Changes only as a **new** migration at the end of
  `MIGRATIONS`; shipped migrations are never changed. Every migration is atomic.
- A database from a newer version is not opened (`DatabaseTooNew`).
- Backup when opening into `backup_dir` (last 10): always before a migration, otherwise only when the content changed.
  An additional backup location (setting `backup_dir`) receives a copy of every backup.
- Files are global (`files`, canonical path); projects refer to them through `project_files`, so a shared flat folder
  is read and measured only once.

## Working directory

```
<workdir>/
  projects/<project name>/   results: one folder per stack, masters/ for master calibration files
  temp/                      one shared temp folder, emptied before and after every stack
  system/                    b2stacker.db, backup/, previews/
  logs/                      events-YYYY-MM.jsonl, b2stacker.log, pixinsight-scripts/
  selbsttest/                self-test project and reports
```

Settings: `%APPDATA%\AstroStack\settings.json` (or `~/.config/astrostack/`); `ASTROSTACK_SETTINGS` overrides the path.

## Jobs (`tasks.py`)

- Lanes `stack`, `analysis`, `misc` run in parallel, one job per lane; never two PixInsight instances.
- The same `key` is not queued twice (automatic triggers); the open project has priority.
- Progress with step, counter and smoothed remaining time; at most ~5 messages per second.
- `EventHub` keeps the latest events for reconnects (SSE `Last-Event-ID`); `snapshot()` returns the full state.

## Automatic pipeline (`flow/`)

1. **Discover** (`flow/discover.py`) – which image files are in the source folders (name, size, mtime only).
2. **Headers** (`flow/headers.py`, `fitsmeta.py`) – type, filter, camera, gain, exposure, night. The frame type comes
   from the header, never from the folder name.
3. **Measure** (`flow/measure.py`, `analyze.py`) – stars, FWHM, eccentricity, background, noise, thumbnail; every file
   is read once, unchanged files never again. Checksum for moved/duplicate files.
4. **Assess and calibration matching** (`flow/assess.py`, `flow/calib.py`, `calibcheck.py`) – rating with
   plain-language reasons; flats, bias and darks matched by header (filter, gain, offset, readout mode, rotation).
5. **Plan** (`flow/plan.py`) – one run per filter (split by gain/binning) with every WBPP setting and a reason. User
   edits are stored separately and survive recomputation.

The **watcher** (`watcher.py`) checks folder fingerprints (folder mtimes and entry counts, no file is opened) every
`watch_interval_s`; changes are debounced over two passes, offline sources are skipped for a while.

## Stacking (`handover.py`, `stacking.py`, `pjsr/`)

"Route B": Astor writes a JSON job and a launch script and starts

```
PixInsight.exe -n --automation-mode -r="<b2launch.js>,job=<job.json>" --force-exit
```

- `pjsr/b2launch.js` includes WBPP (`#include "…/BPP-main.js"`), sets engine properties from the job, adds the files
  with their real paths (commas and spaces are no problem), sets the grouping keyword `B2SESSION` per night so that
  flats match their night, optionally enables drizzle per group, and runs the pipeline. It writes a result file.
- Before computing, `b2launch.js` checks every setting against the type of the WBPP default; `wbppschema.py` already
  checks types and ranges on the Python side (see FINDINGS, 2026-11-05).
- An event script writes `b2-status.json` (operations with start/end) for live progress; `GET /api/tasks/<id>/log`
  returns the tail of the running WBPP log.
- Without darks, hot pixels are handled by WBPP's own CosmeticCorrection via `pjsr/cc_builder.js` (pipeline builder
  script).
- Narrow-/dual-band on a colour camera: WBPP debayers to separate channels and stacks each one
  (`stack_mode="separated"`); `stacking.extract_lines()` then makes the lines like the Ha-OIII extraction in Astro
  Pixel Processor – Ha/SII from red, OIII from green and blue weighted by signal and noise. The channel masters R/G/B
  go to the stack subfolder `Kanäle`; older stacks with only R/G/B are split the next time they are measured.
- `stacking.py` moves the master into a well-named stack folder (`2026-11-04 Ha 12h30`), records the stack with
  frames, settings, versions and reference image, keeps new master calibration files in `masters/` and empties
  `temp/`. Further runs of "Stack all" are registered to the master of the first run. A failed run keeps its WBPP logs
  in `<stack> – failed/logs/` and does not stop the others.
- **Calibration library** (`library.py`): a master is reused whenever a stack – in any project – needs exactly the
  same raw calibration frames (key = checksums + relevant settings).
- `wbpplog.py` reads the WBPP log: registration per frame (hot pixel lock, wrong scale), causes of failures in plain
  language.
- `engines/pixinsight.py` holds the small shared helpers for starting PixInsight (command line, network paths);
  `piscript.py` runs custom PJSR scripts for diagnosis. Original files are never linked, copied or modified – WBPP
  gets their real paths from the JSON job.

## Server and UI (`web/`)

- Standard library only: `ThreadingHTTPServer` on 127.0.0.1, one `Core` per server, `core.refresh_all()` at start.
- Security: only `Host` 127.0.0.1/localhost/[::1], every POST needs `X-Astrostack: 1`, no GET returns the MCP key.
  Errors: `{"error": "…"}` – 400 input, 404 unknown route/object, 500 internal (logged).
- `web/static/index.html` is the whole UI: one file, no libraries, no build. Hash routes `#/` start page,
  `#/p/<id>/<tab>` project (`overview`, `frames`, `gallery`, `history`), `#/verlauf` history, `#/kalibrierung`
  calibration library.
- Data flow: `/api/bootstrap` shows the state from the database immediately, `/api/events` (server-sent events) keeps
  it current; after a gap the client gets `event: reset` and reloads.
- `web/window.py` opens the program window (pywebview/WebView2); `web/desktop.py` holds the native dialogs and window
  state.
- `web/lan.py`: optional phone access in the home network on a second port, private addresses only, pairing via QR
  code (cookie); settings, backup, update, deleting and MCP are blocked there.
- `report/` renders the detailed raw data report (`template.html`, Chart.js bundled so it works offline).

## Internationalization (`i18n.py`, `locale/`)

- All source text is English. `locale/de.json` maps English text → German.
- Python: `tr("English %s") % x` or `tr("{n} frames", n=3)`. Constants stay English and are translated where they are
  shown.
- Browser: `/i18n.js` sets `window.B2_I18N`; the UI calls `_t("English", {vars})` and translates static HTML once at
  start. The report embeds only the entries it needs.
- Language: setting `language` (`""` = system language, `en`, `de`); environment variable `B2_LANG` overrides it.
  Tests run in German (`conftest.py`) and `tests/test_i18n.py` checks that every text has a translation.
- Some persisted names stay German for compatibility (e.g. `selbsttest/`, `#/verlauf`, the firewall rule name).

## AI control (MCP)

- `mcp_http.py`: MCP over HTTP (`/mcp`) inside the running app, bearer key from the settings, foreign `Origin`
  rejected. Tools in `web/mcp_tools.py` on `Core`; no tool can delete or modify image files. Jobs started via MCP carry
  "· via Claude".
- `mcp.py`: stdio server for the Claude desktop app (`Astor.exe mcp`); it forwards everything to `/mcp` of the
  running app (started if needed via `appclient.py`), so the tool list always comes from the running version.
- `claude_link.py` maintains the `mcpServers.Astor` entry in `claude_desktop_config.json`.

## Packaging and updates

- `packaging/astrostack.spec` (PyInstaller) builds `Astor.exe`; `.github/workflows/build-exe.yml` builds, tests
  and publishes a release on every push to `main`.
- `install.py` installs to `%LOCALAPPDATA%\Astor\` (and moves an old `%LOCALAPPDATA%\b2stacker\b2stacker.exe` there); `updater.py` downloads a new release, swaps the exe via a small
  script and falls back to the old version on failure.

## Tests

- `pytest` creates its own FITS data. `FAKE` in `tests/test_handover.py` is a fake PixInsight that runs as a
  **separate process** with the real command line, reads the JSON job like `b2launch.js` (`#engine v8` check, sessions,
  drizzle, masters) and checks WBPP parameter types against `tests/wbpp_engine_types.json`.
- `tests/test_handover.py` covers the handover to WBPP including cases from real bug reports; `tests/test_hardening.py`
  covers odd data and input.
- Browser tests use Playwright; JavaScript syntax checks need Node.js.
- `.github/workflows/tests-windows.yml` runs the suite on Windows for every branch.
- Only the **self-test** in the app checks the real WBPP; its report is in `<workdir>/selbsttest/`. Tests marked
  `realpi` use the installed PixInsight and only run with `--realpi`.
