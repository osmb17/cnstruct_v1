# CNSTRUCT Desktop — To-Do

## Distribution (when ready to ship beyond this Mac)
- [ ] **Code-signing + notarization (macOS)** — needs Apple Developer credentials
      (APPLE_SIGNING_IDENTITY / APPLE_ID / APPLE_PASSWORD / APPLE_TEAM_ID). Lets
      the app install cleanly on other Macs without the Gatekeeper warning.
      See desktop/BUILD.md for the exact env vars.
- [ ] **Windows build (.msi)** — build on Windows or CI; rebuild the sidecar with
      PyInstaller there (cnstruct-server.exe) and add the Windows orphan-cleanup
      (Job Object) for the sidecar watchdog. See desktop/BUILD.md.
- [ ] **Auto-update from the Vista Steel domain** — Tauri updater + signed release
      feed, so installed apps update themselves.

## Templates / UI parity with Streamlit
- [ ] Match Streamlit input boxes per template (in progress — starting with G2 Inlet:
      X Interior, Y Exterior, Y Interior derived fields).

## Ideas / later
- [ ] Show the CNSTRUCT logo in dev mode too (currently only the installed app).
- [ ] Job history / save & reopen (Streamlit has SQLite history).
