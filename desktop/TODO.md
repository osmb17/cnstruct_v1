# CNSTRUCT Desktop — To-Do

## Blocked on tools/accounts you don't have yet
- [ ] **Code-signing + notarization (macOS)** — needs an Apple Developer account
      ($99/yr) → APPLE_SIGNING_IDENTITY / APPLE_ID / APPLE_PASSWORD / APPLE_TEAM_ID.
      Two wins in one:
        1. Removes the Gatekeeper "unidentified developer" warning, so the app
           installs cleanly on other Macs (shareable to the boss/team).
        2. Fixes the remaining startup time — the ~11s of the current ~12s warm
           launch is macOS Gatekeeper assessing the UNSIGNED sidecar on every GUI
           spawn (proven: the same binary boots in 0.8s from a terminal; ad-hoc
           signing does NOT help — only notarization does).
      Signing config goes in tauri.conf + env vars; see desktop/BUILD.md.
- [ ] **Windows build (.msi)** — needs a Windows machine or CI runner. Rebuild the
      sidecar with PyInstaller there (cnstruct-server.exe, one-dir), and add Windows
      orphan-cleanup for the sidecar watchdog (Job Object w/ KILL_ON_JOB_CLOSE — the
      current POSIX getppid/CNSTRUCT_PARENT_PID watchdog is mac/Linux only).
      See desktop/BUILD.md.

## Nice-to-have / later
- [ ] **Auto-update from the Vista Steel domain** — Tauri updater + signed release
      feed (depends on signing above).
- [ ] **Accuracy validation** — batch-compare the app's barlists against known-good
      reference barlists / Dane's numbers, before the team relies on it. (No tools
      needed — can do anytime.)
- [ ] Show the CNSTRUCT logo / custom Ray in dev mode too (currently only the
      installed app shows them; dev runs an unbundled binary).
- [ ] Shave startup further with lazy Python imports (minor; the big lever is
      notarization above).

## Done (shipped on the desktop-app branch)
- [x] Tauri desktop shell + PyInstaller sidecar (one-dir), spawns on launch,
      watchdog kills it on exit.
- [x] Full template/UI parity with Streamlit (all templates, grouped + derived
      input fields, Advanced expander).
- [x] Exports: CSV, XML, Excel, PDF.
- [x] Job history — save & reopen (local SQLite).
- [x] Rebar Detailing Assistant ("Ray") — opt-in corner chat, custom mascot art,
      per-machine Anthropic API key.
- [x] Branding: CNSTRUCT app icon, black-and-white theme, custom bar-shape SVGs.
- [x] One-command build (build-app.sh); install docs (INSTALL.txt, BUILD.md).
- [x] Startup: one-dir packaging (warm launch ~27s → ~12s).
