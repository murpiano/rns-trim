# RNS-Trim

RNS-Trim (Radionavigation System Trimmer) is a desktop application for comparing GNSS and radio navigation system (RNS) measurements during calibration. It combines a Python measurement backend with an Electron interface and offline maps.

[Features](#what-you-can-do) · [Run locally](#run-locally) · [Project structure](#where-things-live) · [Limitations](#rough-edges)

## What you can do

Configure serial inputs for one GNSS receiver and up to two RNS receivers, and compare their reported positions and lines of position. Create routes and record tracks, then inspect measurements and calculated differences in the analysis view. Configure RNS stations yourself, calculate the geometric factor and solve direct and inverse geodesic problems. Export track and analysis data to Excel-compatible files. An emulator can supply GNSS and RNS data for testing.

## How it works

### Measurement and analysis

The Python backend reads instrument data and keeps recordings and scenario data locally. The analysis view calculates reference lines of position, differences and position offsets from recorded measurements. Coordinate system settings control conversions and display.

### Maps and desktop window

The interface displays routes, tracks, station geometry and current receiver positions on offline maps. The Windows desktop shell uses Electron and starts the local backend. The geometric factor and geodesic pages also have self-contained builds in `dist/`.

## Run locally

For the browser-based development mode, use Python 3.10 or newer and Node.js for the JavaScript checks:

```bash
git clone https://github.com/murpiano/rns-trim.git
cd rns-trim
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m calibration.server --open
```

The server binds to `127.0.0.1:8765` by default. Use `--port 8780` to choose another port, or omit `--open` to open the address yourself. On Windows, a separately built desktop application can be started with `start.cmd`; the source checkout does not include a ready-made Windows installer.

To run the Python and map tests:

```bash
python -m pip install pytest
python -m pytest -q
node --test tests/chart-viewport.test.cjs tests/track-hover.test.cjs
```

The Kysaro workflow in `.github/workflows/kysaro.yml` checks commit and pull request messages; it does not run the application test suite.

## Where things live

```text
calibration/   Measurement, serial transport, recording and analysis backend
web/           Main application interface and map
geofactor/     Geometric factor and geodesic pages
dist/          Self-contained HTML pages
desktop/       Electron shell and Windows installer sources
vendor/        Bundled map dependencies
tests/         Automated checks
tools/         Build and diagnostic scripts
```

Local recordings and application data are kept outside the tracked source files. `data/`, `raw/`, generated installers and local environments are excluded by `.gitignore`.

## Rough edges

- The interface is currently in Russian.
- Windows desktop packaging requires separately obtained Electron and Python build dependencies; source checkout alone is not an installer.
- The project does not yet declare a license.

---

<a href="https://github.com/murpiano"><img src="resources/murpiano-signature.png" alt="Authored by murpiano" height="75"></a>
