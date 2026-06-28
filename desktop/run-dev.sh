#!/usr/bin/env bash
#
# run-dev.sh — Start the CNSTRUCT desktop app in development mode.
#
# It launches two things:
#   1. The Python API sidecar (FastAPI, port 8000) — wraps the rebar engine.
#   2. The Tauri shell (native window) — which itself starts Vite on port 5180.
#
# Usage:   cd desktop && ./run-dev.sh
# Stop:    press Ctrl-C in this terminal (both processes shut down together).

set -e

# --- locate things relative to this script ----------------------------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# Make sure cargo (Rust) is on PATH — rustup installs it under ~/.cargo/bin.
export PATH="$HOME/.cargo/bin:$PATH"

# --- pick a python -----------------------------------------------------------
PY="python3"
if [ -x "$REPO_ROOT/.venv/bin/python" ]; then
  PY="$REPO_ROOT/.venv/bin/python"
fi

# --- clean up any leftovers from a previous run ------------------------------
echo "Freeing ports 8000 (API) and 5180 (Vite) if in use..."
lsof -ti tcp:8000 2>/dev/null | xargs kill 2>/dev/null || true
lsof -ti tcp:5180 2>/dev/null | xargs kill 2>/dev/null || true

# --- start the API sidecar in the background ---------------------------------
# --reload: auto-restart the engine on any edit under api/, vistadetail/, web/
# so dev ALWAYS serves the code you're working on (never a stale process).
echo "Starting API sidecar on http://127.0.0.1:8000 (auto-reload on) ..."
( cd "$REPO_ROOT" && "$PY" -m uvicorn api.main:app --host 127.0.0.1 --port 8000 \
    --reload --reload-dir api --reload-dir vistadetail --reload-dir web ) &
SIDECAR_PID=$!

# When this script exits (Ctrl-C), also kill the sidecar.
cleanup() {
  echo ""
  echo "Shutting down API sidecar (pid $SIDECAR_PID)..."
  kill "$SIDECAR_PID" 2>/dev/null || true
}
trap cleanup EXIT

# --- wait for the API to answer before opening the window --------------------
echo -n "Waiting for API to be ready"
until curl -s http://127.0.0.1:8000/api/health >/dev/null 2>&1; do
  echo -n "."
  sleep 1
done
echo " ready."

# --- launch the native window (this also starts Vite) ------------------------
echo "Launching CNSTRUCT desktop window..."
cd "$SCRIPT_DIR"
npx tauri dev
