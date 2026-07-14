"""
api/history.py — Local job history for the desktop app.

Saves generated barlists to a small SQLite DB so the team can reopen past jobs.
The DB lives in a user-writable data directory (NOT inside the app bundle,
which is read-only and replaced on every update):

  macOS:  ~/Library/Application Support/CNSTRUCT/history.db
  other:  ~/.cnstruct/history.db

Stores the inputs (so reopening restores the form and regenerates) plus a small
summary for the list view. Streamlit-free; safe to bundle with PyInstaller.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


def _data_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "CNSTRUCT"
    elif sys.platform.startswith("win"):
        import os
        base = Path(os.environ.get("APPDATA", Path.home())) / "CNSTRUCT"
    else:
        base = Path.home() / ".cnstruct"
    base.mkdir(parents=True, exist_ok=True)
    return base


_DB_PATH = _data_dir() / "history.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_DB_PATH)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS runs (
               id              INTEGER PRIMARY KEY AUTOINCREMENT,
               created_at      TEXT,
               template        TEXT,
               project         TEXT,
               job_number      TEXT,
               detailer        TEXT,
               inputs_json     TEXT,
               mark_count      INTEGER,
               total_bars      INTEGER,
               total_weight_lb REAL
           )"""
    )
    return conn


def save_run(
    template: str,
    inputs: dict[str, Any],
    job_info: dict[str, str],
    mark_count: int,
    total_bars: int,
    total_weight_lb: float,
    match_templates: list[str] | None = None,
) -> int:
    """Upsert a run keyed on (template, project, job #).

    Autosave fires on every Generate, so iterating on the same job must UPDATE
    its entry (latest inputs win, timestamp bumps it to the top of recents)
    rather than stack near-duplicates. A different template or job key starts
    a new entry. `match_templates` may add retired display names so a
    legacy-named row is updated in place (and renamed to `template`) instead
    of duplicated.
    """
    ji = job_info or {}
    project, job_no, detailer = ji.get("Project", ""), ji.get("Job #", ""), ji.get("Detailer", "")
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    names = list(dict.fromkeys([template] + (match_templates or [])))
    with _connect() as conn:
        row = conn.execute(
            f"""SELECT id FROM runs
                WHERE template IN ({', '.join('?' * len(names))})
                  AND project = ? AND job_number = ?
                ORDER BY id DESC LIMIT 1""",
            (*names, project, job_no),
        ).fetchone()
        if row is not None:
            conn.execute(
                """UPDATE runs SET created_at = ?, template = ?, detailer = ?, inputs_json = ?,
                       mark_count = ?, total_bars = ?, total_weight_lb = ?
                   WHERE id = ?""",
                (now, template, detailer, json.dumps(inputs or {}), int(mark_count),
                 int(total_bars), float(total_weight_lb), int(row[0])),
            )
            return int(row[0])
        cur = conn.execute(
            """INSERT INTO runs
               (created_at, template, project, job_number, detailer,
                inputs_json, mark_count, total_bars, total_weight_lb)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (now, template, project, job_no, detailer, json.dumps(inputs or {}),
             int(mark_count), int(total_bars), float(total_weight_lb)),
        )
        return int(cur.lastrowid)


def list_runs(limit: int = 200) -> list[dict[str, Any]]:
    cols = ["id", "created_at", "template", "project", "job_number",
            "detailer", "mark_count", "total_bars", "total_weight_lb"]
    with _connect() as conn:
        rows = conn.execute(
            # created_at first: an upserted old row must float to the top of
            # recents ("YYYY-MM-DD HH:MM" sorts lexicographically).
            f"SELECT {', '.join(cols)} FROM runs ORDER BY created_at DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(zip(cols, row)) for row in rows]


def load_run(run_id: int) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute(
            """SELECT id, created_at, template, project, job_number, detailer,
                      inputs_json, mark_count, total_bars, total_weight_lb
               FROM runs WHERE id = ?""",
            (run_id,),
        ).fetchone()
    if row is None:
        return None
    return {
        "id": row[0],
        "created_at": row[1],
        "template": row[2],
        "job_info": {"Project": row[3], "Job #": row[4], "Detailer": row[5]},
        "inputs": json.loads(row[6] or "{}"),
        "mark_count": row[7],
        "total_bars": row[8],
        "total_weight_lb": row[9],
    }


def delete_run(run_id: int) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM runs WHERE id = ?", (run_id,))
