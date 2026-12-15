<h1><img src="resources/logo/rns-trim-logo.png" width="48" valign="middle" alt=""> RNS-Trim</h1>

<img src="resources/screenshots/map-demo.png" width="100%" alt="RNS-Trim map with three synthetic receiver streams, active track recording, a vessel, route points and the Kattegat station triangle">

---

RNS-Trim is a Windows desktop application for calibrating radionavigation systems. Analyze system radionavigation parameters against a GNSS reference, calculate the required station code delays and regional signal propagation corrections, and assess positioning performance.

[![CI](https://github.com/murpiano/rns-trim/actions/workflows/ci.yml/badge.svg)](https://github.com/murpiano/rns-trim/actions/workflows/ci.yml)
[![Release](https://img.shields.io/badge/release-v0.1.0-blue)](https://github.com/murpiano/rns-trim/releases/tag/v0.1.0)
[![License: MIT](https://img.shields.io/badge/license-MIT-informational)](LICENSE)

[Download](https://github.com/murpiano/rns-trim/releases/tag/v0.1.0)&emsp;[Demo](https://murpiano.github.io/rns-trim/)

[What you can do](#what-you-can-do)&emsp;[Install](#install)&emsp;[Requirements](#requirements)&emsp;[Rough edges](#rough-edges)

## What you can do

The workspace follows the calibration workflow:

- **Map** – display GNSS and RNS receiver positions, stations and baselines on offline maps; create waypoints and routes, record and replay tracks.
- **Instruments** – compare one GNSS receiver and up to two RNS receivers: radionavigation parameters (lines of position), position scatter, offset distance and direction, and outliers relative to a configurable threshold.
- **Geometric factor** – calculate station geometry and estimated positioning uncertainty at a selected point or dynamically at the vessel's current position.
- **Geodesic problem** – calculate distance, bearing and north/east offsets between two positions; enter coordinates or select points on the map.
- **Correction grid** – calculate regional radionavigation signal propagation corrections from reference-minus-receiver differences; inspect, edit, import, export and apply corrections by grid cell.
- **Processing and analysis** – examine recorded measurements, line-of-position differences, coordinate offsets and summary statistics; highlight suspect values and export results to Excel-compatible files.

Configure receiver inputs, station parameters, coordinate systems and emulation in **Settings**. The included Kattegat scenario provides synthetic receivers, a route, tracks and a correction grid for exploring the workflow without hardware.

### Try it in your browser

Open the [Demo](https://murpiano.github.io/rns-trim/). It starts on the map with a vessel following the Kattegat route, three synthetic receiver streams and a recording in progress.

1. Zoom or pan the map. Use **Layers** to show receiver tracks, route points and station baselines.
2. Open **Instruments** to compare GNSS with either RNS receiver. Pause, resume or stop the sample run using the controls on the map.
3. Open **Processing and analysis**, select **Kattegat Demo Track** or the current browser recording, and inspect position errors and line-of-position differences.
4. Open **Correction grid** to inspect synthetic regional corrections along the route. Ctrl-click a populated cell to inspect its two line-of-position corrections. These are averages from the demo track, not survey results.
5. Try **Geometric factor** and **Geodesic problem**, including picking coordinates on the map. **Settings** offers English/Russian and light/dark themes.

The browser demo replays a fixed synthetic dataset; it does not connect to physical receivers or run an arbitrary edited route. Map edits and browser recordings are temporary: **Reset demo** reloads the example. For serial acquisition, custom scenarios, station changes and correction-table editing, use the desktop application.

## How it works

### Measurement and analysis

`calibration/server.py` connects acquisition, recording and analysis. The Python backend reads instrument data and keeps recordings and scenario data locally. The analysis view calculates reference lines of position, differences and position offsets from recorded measurements. Coordinate system settings control conversions and display.

### Maps and desktop window

`web/map.js` owns the navigation map; `desktop/gateway.cjs` connects the window to local assets and services. The interface displays routes, tracks, station geometry and current receiver positions on offline maps. The Windows desktop shell uses Electron and starts the local backend. The geometric factor and geodesic pages also have self-contained builds in `dist/`.

### Browser demo

GitHub Pages serves the same interface and offline chart assets. The demo build creates its dataset from `calibration/demo.py` in a temporary directory. Recorded sample analysis is calculated by the Python backend during the build; the browser selects the requested rows and calculates recording summaries. The standalone geometric factor and geodesic calculators run in the browser. The correction grid groups the synthetic track by cell and averages its reference-minus-receiver differences. No voyage archives or local measurement folders are included.

## Install

[Download](https://github.com/murpiano/rns-trim/releases/tag/v0.1.0)

### For users

Use [RNS-Trim-Setup.exe](https://github.com/murpiano/rns-trim/releases/download/v0.1.0/RNS-Trim-Setup.exe) on Windows 10 or 11 (x64). The same installer works online and offline; it includes the required runtimes and maps. Checksums are provided in [SHASUMS256.txt](https://github.com/murpiano/rns-trim/releases/download/v0.1.0/SHASUMS256.txt).

The installer is unsigned; Windows may show an unknown-publisher warning.

Close the application before installation or updates. Installation creates desktop and Start menu shortcuts for the current user. On first launch, explore the synthetic Kattegat Demo scenario, including two emulated RNS receivers and a recorded track for analysis. The initial interface uses English, a light theme and WGS-84; language and theme can be changed in Settings. The prefilled correction grid is available in the browser demo and current source; it is not included in the v0.1.0 installer.

To remove the application, close it and delete `%LOCALAPPDATA%\Programs\RnsCalibration` and its shortcuts. Recordings and preferences remain in `%APPDATA%\Калибровка РНС`; remove that folder only if you also want to delete your data.

### For developers

For the browser-based development mode, use Python 3.11 or newer and Node.js for the JavaScript checks:

```bash
git clone https://github.com/murpiano/rns-trim.git
cd rns-trim
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m calibration.server --open
```

The server binds to `127.0.0.1:8765` by default. Use `--port 8780` to choose another port, or omit `--open` to open the address yourself. Windows packaging uses the scripts in `tools/build_desktop.py` and `tools/build_installer.py` from WSL with Windows .NET Framework available. The runtime builder expects downloaded Electron and embedded Python archives and dependency wheels in `/tmp/calibration-desktop-downloads`; the installer is written to `dist/RNS-Trim-Setup.exe`.

## System access

| What it touches | Why |
|---|---|
| Configured serial ports | Read GNSS and RNS receiver measurements while acquisition is enabled. |
| Local application data | Store scenarios, tracks, preferences and runtime logs. |
| Files selected by the user | Import and export routes, station configurations and analysis results. |
| Browser storage (demo) | Keep interface preferences on this device; scenario edits stay in the current page. |
| Loopback network | Connect the desktop interface to its local measurement service. |
| Desktop and Start menu | Create application shortcuts during installation. |

## Requirements

Windows 10 or 11, x64, for the packaged application. Real receivers may require the appropriate USB or serial drivers. The included synthetic demo requires no receiver hardware.

## Testing

To run the Python and interface tests:

```bash
python -m pip install pytest
python -m unittest discover -s tests -p 'test_*.py'
node --test tests/*.test.cjs
```

To build and test the browser demo locally:

```sh
python tools/build_geofactor.py
python tools/build_browser_demo.py
node --test tests/browser-demo.test.cjs
python -m http.server 8080 --directory dist
```

Open `http://localhost:8080/browser-demo/`. The `Browser demo` workflow builds and checks pull requests, then publishes `main` to GitHub Pages.

The Kysaro workflow in `.github/workflows/kysaro.yml` checks commit and pull request messages; it does not run the application test suite.

## Where things live

```text
calibration/   Measurement, serial transport, recording and analysis backend
web/           Main application interface and map
geofactor/     Geometric factor and geodesic pages
dist/          Self-contained calculators and generated browser-demo build
desktop/       Electron shell and Windows installer sources
vendor/        Bundled map dependencies
tests/         Automated checks
tools/         Build and diagnostic scripts
```

Local recordings and application data are kept outside the tracked source files. `data/`, `raw/`, generated installers and local environments are excluded by `.gitignore`.

## Rough edges

- This is an early release; the demo contains fictional measurements and is not for navigation.
- The Windows installer is unsigned and may trigger an unknown-publisher warning.

---

<a href="https://github.com/murpiano"><img src="resources/murpiano-signature.gif" alt="Authored by murpiano" height="95"></a>
