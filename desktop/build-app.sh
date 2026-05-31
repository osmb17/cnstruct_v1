#!/usr/bin/env bash
#
# build-app.sh — Build the distributable CNSTRUCT desktop app.
#
# Two stages:
#   1. PyInstaller bundles the FastAPI sidecar into a standalone binary.
#   2. Tauri bundles the binary + the web UI into a native app + installer.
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

# --- Detect the Rust target triple (Tauri externalBin naming) ----------------
TRIPLE="$(rustc -vV | sed -n 's/host: //p')"
if [ -z "$TRIPLE" ]; then
  echo "error: could not determine Rust target triple (is rustc installed?)" >&2
  exit 1
fi

echo "==> [1/2] Building sidecar with PyInstaller ($TRIPLE)"
( cd "$REPO_ROOT" && "$PY" -m PyInstaller packaging/cnstruct-server.spec \
    --clean --noconfirm --distpath dist --workpath build/pyi )

mkdir -p "$SCRIPT_DIR/src-tauri/binaries"
cp "$REPO_ROOT/dist/cnstruct-server" \
   "$SCRIPT_DIR/src-tauri/binaries/cnstruct-server-$TRIPLE"
chmod +x "$SCRIPT_DIR/src-tauri/binaries/cnstruct-server-$TRIPLE"
echo "    sidecar -> src-tauri/binaries/cnstruct-server-$TRIPLE"

echo "==> [2/2] Building desktop app with Tauri"
cd "$SCRIPT_DIR"
npx tauri build

echo "==> Done. Bundles are under src-tauri/target/release/bundle/"
