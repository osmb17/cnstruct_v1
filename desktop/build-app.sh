#!/usr/bin/env bash
#
# build-app.sh — Build the distributable CNSTRUCT desktop app.
#
# Two stages:
#   1. PyInstaller bundles the FastAPI sidecar into a one-dir folder.
#   2. Tauri bundles that folder (as a resource) + the web UI into a native app.
#
# Output (macOS):
#   desktop/src-tauri/target/release/bundle/macos/CNSTRUCT.app   (build artifact)
#   /Applications/CNSTRUCT.app                                   (installed, canonical)
#
# The script installs the fresh build straight into /Applications so there is
# always exactly ONE app to launch and it is always the latest build.
#
# Usage:  cd desktop && ./build-app.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

export PATH="$HOME/.cargo/bin:$PATH"

PY="python3"
[ -x "$REPO_ROOT/.venv/bin/python" ] && PY="$REPO_ROOT/.venv/bin/python"

echo "==> [1/3] Building sidecar with PyInstaller (one-dir)"
( cd "$REPO_ROOT" && "$PY" -m PyInstaller packaging/cnstruct-server.spec \
    --clean --noconfirm --distpath dist --workpath build/pyi )

# Stage the one-dir folder where tauri.conf bundle.resources expects it.
SIDE_DST="$SCRIPT_DIR/src-tauri/sidecar/cnstruct-server"
rm -rf "$SCRIPT_DIR/src-tauri/sidecar"
mkdir -p "$SCRIPT_DIR/src-tauri/sidecar"
cp -R "$REPO_ROOT/dist/cnstruct-server" "$SIDE_DST"
chmod +x "$SIDE_DST/cnstruct-server"
echo "    sidecar -> src-tauri/sidecar/cnstruct-server/ (one-dir)"

echo "==> [2/3] Building desktop app with Tauri (.app only — no .dmg)"
cd "$SCRIPT_DIR"
npx tauri build --bundles app

# ── [3/3] Install over /Applications ─────────────────────────────────────────
# Tauri writes the fresh build into target/release/bundle/macos/. If we stop
# there, an OLD copy already sitting in /Applications is what actually launches,
# so new changes never show up ("two apps" confusion). Installing the fresh
# bundle over /Applications here means there is always exactly ONE app and it is
# always the latest build.
BUILT_APP="$SCRIPT_DIR/src-tauri/target/release/bundle/macos/CNSTRUCT.app"
INSTALLED_APP="/Applications/CNSTRUCT.app"

# Note: the bundle is ad-hoc signed (no signingIdentity configured), which is
# fine for installing on this machine. Distributing to other Macs would need a
# real codesign + notarization step.
if [ -d "$BUILT_APP" ]; then
  echo "==> [3/3] Installing to $INSTALLED_APP"
  # Quit any running copy so its bundle isn't locked while we replace it.
  osascript -e 'tell application "CNSTRUCT" to quit' >/dev/null 2>&1 || true
  rm -rf "$INSTALLED_APP"
  # ditto preserves bundle metadata / code signature better than cp -R.
  ditto "$BUILT_APP" "$INSTALLED_APP"
  echo "    Installed. There is now exactly one CNSTRUCT.app (in /Applications)."
else
  echo "!! Expected build output not found at $BUILT_APP — skipping install." >&2
  exit 1
fi

echo "==> Done. Launch the single app at $INSTALLED_APP"
