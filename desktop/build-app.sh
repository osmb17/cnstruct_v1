#!/usr/bin/env bash
#
# build-app.sh — Build the distributable CNSTRUCT desktop app.
#
# Two stages:
#   1. PyInstaller bundles the FastAPI sidecar into a one-dir folder.
#   2. Tauri bundles that folder (as a resource) + the web UI into a native app.
#
# Output (macOS):
#   desktop/src-tauri/target/release/bundle/macos/CNSTRUCT.app
#   desktop/src-tauri/target/release/bundle/dmg/CNSTRUCT_<ver>_<arch>.dmg
#
# Usage:  cd desktop && ./build-app.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

export PATH="$HOME/.cargo/bin:$PATH"

PY="python3"
[ -x "$REPO_ROOT/.venv/bin/python" ] && PY="$REPO_ROOT/.venv/bin/python"

echo "==> [1/2] Building sidecar with PyInstaller (one-dir)"
( cd "$REPO_ROOT" && "$PY" -m PyInstaller packaging/cnstruct-server.spec \
    --clean --noconfirm --distpath dist --workpath build/pyi )

# Stage the one-dir folder where tauri.conf bundle.resources expects it.
SIDE_DST="$SCRIPT_DIR/src-tauri/sidecar/cnstruct-server"
rm -rf "$SCRIPT_DIR/src-tauri/sidecar"
mkdir -p "$SCRIPT_DIR/src-tauri/sidecar"
cp -R "$REPO_ROOT/dist/cnstruct-server" "$SIDE_DST"
chmod +x "$SIDE_DST/cnstruct-server"
echo "    sidecar -> src-tauri/sidecar/cnstruct-server/ (one-dir)"

echo "==> [2/2] Building desktop app with Tauri"
cd "$SCRIPT_DIR"
npx tauri build

echo "==> Done. Bundles are under src-tauri/target/release/bundle/"
