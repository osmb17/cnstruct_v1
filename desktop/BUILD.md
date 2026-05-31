# Building & Distributing the CNSTRUCT Desktop App

This covers producing the installable app. For day-to-day development, see
`README.md` (`./run-dev.sh`).

## Architecture

The app ships two binaries that run together:

1. **Tauri shell** (`app`) — the native window + webview rendering the React UI.
2. **Sidecar** (`cnstruct-server`) — the FastAPI rebar engine, bundled into a
   standalone executable by PyInstaller (no Python needed on the target machine).

In a release build the shell spawns the sidecar on **port 8765** at startup and
the UI talks to it over `http://127.0.0.1:8765` (set via `.env.production`). In
dev, the sidecar is run separately by `run-dev.sh` on port 8000 and reached
through the Vite proxy.

The sidecar runs a **parent-death watchdog** (`api/sidecar.py`): if the shell
quits or crashes, the sidecar self-terminates so it can't be orphaned and hold
the port. (POSIX only — see the Windows note below.)

## Prerequisites

- **Node.js** + the project's `npm install` already run in `desktop/`
- **Rust / cargo** via rustup (`~/.cargo/bin`)
- **Python venv** at the repo root (`.venv`) with the sidecar deps:
  `.venv/bin/pip install -r api/requirements.txt` plus `pyinstaller`

## Build

```bash
cd desktop
./build-app.sh
```

This (1) runs PyInstaller to build the sidecar, names it with the Rust target
triple, drops it in `src-tauri/binaries/`, then (2) runs `npx tauri build`.

Output (macOS):
- `src-tauri/target/release/bundle/macos/CNSTRUCT.app`
- `src-tauri/target/release/bundle/dmg/CNSTRUCT_<version>_<arch>.dmg`

> The bundled sidecar is ~73 MB (matplotlib + reportlab + numpy), so the DMG is
> ~77 MB. The first launch is slow (Gatekeeper scan + onefile extraction);
> later launches are quick.

## Code signing & notarization

The build above is **unsigned**. It runs locally, but on another Mac Gatekeeper
will block it until the user right-clicks → Open. For real distribution:

### macOS (requires an Apple Developer account)

Set these before `tauri build` (Tauri reads them):

```bash
export APPLE_SIGNING_IDENTITY="Developer ID Application: Your Co (TEAMID)"
export APPLE_ID="you@example.com"
export APPLE_PASSWORD="app-specific-password"   # appleid.apple.com
export APPLE_TEAM_ID="TEAMID"
```

Tauri then signs the `.app` and the bundled sidecar and notarizes the DMG.
Note: the sidecar binary must also be signed — it is, because Tauri signs every
binary in `externalBin`. (PyInstaller ad-hoc signs it; Tauri re-signs with your
identity.)

### Windows (requires a code-signing certificate)

Build on Windows (or CI) — `tauri build` produces an `.msi`/NSIS installer.
Configure signing in `tauri.conf.json` under `bundle.windows.certificateThumbprint`
(or use `signCommand`). The sidecar must be rebuilt on Windows with PyInstaller
(it produces `cnstruct-server.exe`); name it
`cnstruct-server-x86_64-pc-windows-msvc.exe` in `src-tauri/binaries/`.

**Windows watchdog:** the POSIX PPID watchdog does not apply on Windows. Before
shipping a Windows build, add orphan cleanup — e.g. assign the sidecar to a
Windows Job Object with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, or pass the parent
PID and poll it. Tracked as a follow-up.

## Auto-update (future)

Tauri's updater can pull signed releases from the Vista Steel domain. Not yet
configured — needs an update endpoint + signing keys.
