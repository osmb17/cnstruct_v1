"""
Frozen entry point for the CNSTRUCT API sidecar.

This is the script PyInstaller bundles into a standalone executable that the
Tauri desktop app spawns. It runs the same FastAPI app (api.main:app) that the
dev sidecar runs, but with the app object passed directly (no reload, no import
string) so it works inside a frozen binary.

Port resolution (first match wins):
    1. argv[1]            — Tauri passes the chosen port as the first argument
    2. CNSTRUCT_PORT env  — fallback / manual override
    3. 8000               — default
"""

from __future__ import annotations

import os
import sys


def _resolve_port() -> int:
    if len(sys.argv) > 1:
        try:
            return int(sys.argv[1])
        except ValueError:
            pass
    env = os.environ.get("CNSTRUCT_PORT")
    if env:
        try:
            return int(env)
        except ValueError:
            pass
    return 8000


def main() -> None:
    import uvicorn

    # Importing api.main runs matplotlib.use("Agg") and builds the app.
    from api.main import app

    uvicorn.run(app, host="127.0.0.1", port=_resolve_port(), log_level="warning")


if __name__ == "__main__":
    main()
