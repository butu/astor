<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo-white.svg">
  <img src="docs/logo.svg" alt="Astor – Astrophotography Organizer" width="360">
</picture>

# Astor – Astrophotography Organizer

[![tests](https://github.com/butu/b2stacker/actions/workflows/tests-windows.yml/badge.svg)](https://github.com/butu/b2stacker/actions/workflows/tests-windows.yml)
[![release](https://img.shields.io/github/v/release/butu/b2stacker?label=release)](https://github.com/butu/b2stacker/releases/latest)
![Windows](https://img.shields.io/badge/platform-Windows-blue.svg)
![License: GPL v3](https://img.shields.io/badge/license-GPLv3-blue.svg)

Astor keeps your astrophotography captures in order. You point it at the folders your capture software writes (NINA,
ASIAIR, Ekos, SharpCap …), and it reads, measures and rates every frame, matches flats, darks and bias, and stacks
with **PixInsight** (WBPP) at a click – with a plain reason for every decision. Your original files are never changed.

It runs on your own Windows PC, in English or German.

![Start page with all projects](docs/images/start.png)

## Features

- One project per object. Astor finds new nights by itself, reads the FITS/XISF headers and sorts the frames into
  filters and nights.
- Every light is measured (sharpness, star shape, stars, background) and rated against its night. Weak frames are left
  out with a reason; you have the last word, and your choice survives every new analysis.
- Each night shows its quality, the moon with its phase, the matching flats and a sky chart with the object's altitude
  and the astronomical night.
- Stacking runs PixInsight's WBPP in the background, one folder per stack. Masters are reused across projects in the
  calibration library.
- Stacks and your processed images live in the project gallery, with quality values, notes and a side-by-side
  comparison.
- A history in plain language, a detailed report per project, and a self-test with the real PixInsight.
- Claude and other AI assistants can operate Astor over MCP; a phone on the home network can review frames and stack.

![A night with its key figures, flats and sky chart](docs/images/night.png)

## How a project comes together

1. **Create a project** and choose the folders with your captures.
2. **Astor works in the background:** it reads the headers, measures and rates the frames and builds a stacking plan.
3. **Check the nights:** confirm or drop conspicuous frames (keys V and N), pick flats if needed.
4. **Stack** with one click – PixInsight does the work, Astor shows the progress.
5. **Compare and keep** the results in the gallery.

![Frames of a project, grouped by night](docs/images/frames.png)

## Getting started

Download **`Astor.exe`** from the [latest release](https://github.com/butu/b2stacker/releases/latest) and double-click
it. Windows SmartScreen may warn the first time: "More info" → "Run anyway". The start page offers to install Astor to
`%LOCALAPPDATA%\Astor\`, with a Start menu shortcut and reliable updates.

On first start Astor asks for a **working directory** (a large, fast disk – not OneDrive) and for PixInsight. Updates
appear in the top right ("Update x.y.z") and install with one click.

Astor was called **b2stacker** before version 1.0; an installed b2stacker updates itself to Astor and keeps projects,
settings and the Claude connection.

## Documentation

| Topic                                              | Document                                        |
| -------------------------------------------------- | ----------------------------------------------- |
| Using Astor: projects, frames, stacking, settings  | [User guide](docs/USER_GUIDE.md)                |
| Control by Claude and other AI tools (MCP)          | [User guide, section 12](docs/USER_GUIDE.md#12-control-by-claude-and-other-ai-tools) |
| How it is built: database, jobs, WBPP handover      | [Architecture](docs/ARCHITECTURE.md)            |
| Lessons from real data and WBPP quirks              | [Findings](docs/FINDINGS.md)                    |
| What changed in which version                      | [Changelog](CHANGELOG.md) · [Deutsch](CHANGELOG.de.md) |

Command line, development setup, building the exe and translations: [Development](docs/DEVELOPMENT.md). AI coding
agents start with [AGENTS.md](AGENTS.md).

## Built with

Python, NumPy, SciPy, Astropy, SQLite, pywebview and a single-page interface in plain HTML and JavaScript; stacking by
PixInsight's WBPP.

## License

Astor is free software under the [GNU General Public License v3](LICENSE) (or later). Chart.js (MIT) is bundled for
the offline report. PixInsight is commercial software by Pleiades Astrophoto and is not part of this project.
