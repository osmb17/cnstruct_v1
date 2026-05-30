# CNSTRUCT Desktop App

A native desktop version of the CNSTRUCT rebar barlist generator, built with
**Tauri** (native shell) + **React** (UI) on top of the existing Python rebar
engine (served by a small **FastAPI** sidecar).

This is the desktop build. The Streamlit web app is unaffected and still lives
at the repo root (`app.py`).

## How to start it (development)

From the repo root:

```bash
cd desktop
./run-dev.sh
```

That single script:

1. Frees ports 8000 and 5180 if something is already using them.
2. Starts the Python API sidecar on `http://127.0.0.1:8000`.
3. Waits until the API is healthy.
4. Opens the native CNSTRUCT window (Tauri also starts the Vite UI on 5180).

To stop everything: press **Ctrl-C** in that terminal. Both the window and the
API sidecar shut down together.

### First run is slow, later runs are fast

The very first launch compiles the Rust shell, which can take a couple of
minutes. After that the compiled binary is cached, so later launches open in a
few seconds.

## What's running under the hood

| Piece         | Port | Command                                       |
|---------------|------|-----------------------------------------------|
| API sidecar   | 8000 | `python3 -m uvicorn api.main:app --port 8000` |
| Vite (UI dev) | 5180 | started automatically by Tauri                |
| Native window | —    | `npx tauri dev`                               |

You normally never run these by hand — `./run-dev.sh` does it all.

## Requirements

- **Node.js** (for the React/Vite UI and the Tauri CLI)
- **Rust / cargo** (installed via `rustup`; lives in `~/.cargo/bin`)
- **Python 3** with the API deps installed: `pip install -r api/requirements.txt`

## Roadmap

- Bundle the Python sidecar with PyInstaller so end users don't need Python.
- Produce signed installers (`.dmg` for macOS, `.msi` for Windows).
- Auto-update from the Vista Steel domain.
