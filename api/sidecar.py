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
import threading
import time


def _start_parent_watchdog() -> None:
    """Exit when the Tauri app that launched us goes away.

    Process tree:  Tauri app  ->  PyInstaller bootloader  ->  this Python child.
    On app quit/crash the bootloader is *not* reliably killed, so watching our
    immediate parent (the bootloader) isn't enough. Instead Tauri passes its own
    PID in CNSTRUCT_PARENT_PID; we poll that PID and self-terminate when it dies.
    When this child exits, the PyInstaller bootloader exits with it — so no
    process is left holding the port.

    Falls back to the reparent-to-init check if no parent PID was provided.
    (POSIX only — Windows orphan cleanup is handled separately; see BUILD.md.)
    """
    if os.name != "posix":
        return

    parent_pid_env = os.environ.get("CNSTRUCT_PARENT_PID")
    parent_pid = None
    if parent_pid_env:
        try:
            parent_pid = int(parent_pid_env)
        except ValueError:
            parent_pid = None

    def _alive(pid: int) -> bool:
        try:
            os.kill(pid, 0)  # signal 0 = liveness probe, doesn't actually signal
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True  # exists but owned by another user — treat as alive

    def _watch() -> None:
        while True:
            if parent_pid is not None:
                if not _alive(parent_pid):
                    os._exit(0)
            elif os.getppid() == 1:
                os._exit(0)
            time.sleep(1.0)

    threading.Thread(target=_watch, name="parent-watchdog", daemon=True).start()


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

    _start_parent_watchdog()

    # Importing api.main runs matplotlib.use("Agg") and builds the app.
    from api.main import app

    uvicorn.run(app, host="127.0.0.1", port=_resolve_port(), log_level="warning")


if __name__ == "__main__":
    main()
