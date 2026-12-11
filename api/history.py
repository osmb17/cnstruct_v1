"""
api/history.py — local SQLite fallback for job history and correction reviews.

Used when the API runs without DATABASE_URL (local dev): api/main.py dispatches
per request on db.HAS_DB, so the server (Fly + Neon) uses api/db.py and this
module never runs there. Single-user by design — no clerk_user_id column.

The DB lives in a user-writable data directory:

  macOS:  ~/Library/Application Support/CNSTRUCT/history.db
  win:    %APPDATA%/CNSTRUCT/history.db
  other:  ~/.cnstruct/history.db

Stores the inputs (so reopening restores the form and regenerates) plus a small
summary for the list view. Table columns mirror api/db.py's TABLES manifest;
the parity test in test_reviews_store.py keeps the two stores from drifting.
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


# Column manifests — the SQLite twins of api/db.py's TABLES (minus
# clerk_user_id; JSON payloads stored as *_json TEXT). _connect() CREATEs
# missing tables and ALTERs missing columns in, so a column added here reaches
# every existing local history.db on next use. New columns must be plain typed
# columns: SQLite's ALTER can't add PRIMARY KEY / UNIQUE ones.
_TABLES: dict[str, dict[str, str]] = {
    "classic_evidence": {
        "id": "TEXT PRIMARY KEY",
        "owner": "TEXT NOT NULL",
        "kind": "TEXT NOT NULL",
        "payload": "TEXT NOT NULL",
    },
    "runs": {
        "id":              "INTEGER PRIMARY KEY AUTOINCREMENT",
        "created_at":      "TEXT",
        "template":        "TEXT",
        "project":         "TEXT",
        "job_number":      "TEXT",
        "detailer":        "TEXT",
        "inputs_json":     "TEXT",
        "mark_count":      "INTEGER",
        "total_bars":      "INTEGER",
        "total_weight_lb": "REAL",
        # The engine run currently behind this saved structure (set on every
        # Generate) and its latest detailer approval (classic_evidence
        # "approved" id, set on Review & Correct -> Done). Both nullable.
        "source_run_id":   "TEXT",
        "approved_id":     "TEXT",
        # Structure instance: a stable id per saved structure (rows from before
        # it get "si-legacy-<id>", nothing is merged or moved), the origin of an
        # explicitly added extra instance, and optional job-package labels.
        "structure_instance_id": "TEXT",
        "duplicated_from":       "TEXT",
        "structure_label":       "TEXT",
        "bid_item":              "TEXT",
        "sub_code":              "TEXT",
        # Unit as typed with the job (see api/db.py); NULL on older rows.
        "unit":                  "TEXT",
        # Who last saved it. Mirrors Postgres (api/db.py); single-user locally,
        # so nothing writes it here and it reads as "".
        "saved_by":              "TEXT",
    },
    "reviews": {
        "id":               "INTEGER PRIMARY KEY AUTOINCREMENT",
        "created_at":       "TEXT",
        "updated_at":       "TEXT",
        "source":           "TEXT",
        "template":         "TEXT",
        "project":          "TEXT",
        "job_number":       "TEXT",
        "detailer":         "TEXT",
        "pro_job_id":       "TEXT",
        "inputs_json":      "TEXT",
        "overall_note":     "TEXT",
        "rows_json":        "TEXT",
        "row_count":        "INTEGER",
        "correction_count": "INTEGER",
        "session_key":      "TEXT",
        "source_run_id":    "TEXT",
    },
    "orders": {
        "id":              "INTEGER PRIMARY KEY AUTOINCREMENT",
        "created_at":      "TEXT",
        "status":          "TEXT",
        "template":        "TEXT",
        "inputs_json":     "TEXT",
        "contact_name":    "TEXT",
        "company":         "TEXT",
        "email":           "TEXT",
        "phone":           "TEXT",
        "project":         "TEXT",
        "notes":           "TEXT",
        "needed_by":       "TEXT",
        "caltrans_year":   "TEXT",
        "link_label":      "TEXT",
        "total_weight_lb": "REAL",
        "total_bars":      "INTEGER",
        "mark_count":      "INTEGER",
    },
    # Named order links (id is assigned manually — SQLite's ALTER can't add a
    # PRIMARY KEY column, and this table predates it).
    "order_links": {
        "id":         "INTEGER",
        "token":      "TEXT",
        "label":      "TEXT",
        "created_at": "TEXT",
    },
    # A job's unit roster (api/job_units.py), one row per (Project, Job #).
    "job_rosters": {
        "id":          "INTEGER PRIMARY KEY AUTOINCREMENT",
        "project":     "TEXT",
        "job_number":  "TEXT",
        "roster_json": "TEXT",
        "revision":    "INTEGER",
    },
    "order_files": {
        "id":           "INTEGER PRIMARY KEY AUTOINCREMENT",
        "order_id":     "INTEGER",
        "created_at":   "TEXT",
        "filename":     "TEXT",
        "content_type": "TEXT",
        "size_bytes":   "INTEGER",
        "data":         "BLOB",
    },
}


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_DB_PATH)
    for table, cols in _TABLES.items():
        body = ", ".join(f'"{name}" {ddl}' for name, ddl in cols.items())
        conn.execute(f"CREATE TABLE IF NOT EXISTS {table} ({body})")
        have = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, ddl in cols.items():
            if name not in have:
                conn.execute(f'ALTER TABLE {table} ADD COLUMN "{name}" {ddl}')
    # Stable instance ids for rows that predate them (idempotent; see api/db.py).
    conn.execute("UPDATE runs SET structure_instance_id = 'si-legacy-' || id "
                 "WHERE structure_instance_id IS NULL OR structure_instance_id = ''")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS runs_instance_idx ON runs "
                 "(structure_instance_id) WHERE structure_instance_id IS NOT NULL")
    # One review row per Classic correction session (see save_review).
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS reviews_session_idx ON reviews "
                 "(session_key) WHERE session_key IS NOT NULL AND session_key <> ''")
    return conn


def save_run(
    template: str,
    inputs: dict[str, Any],
    job_info: dict[str, str],
    mark_count: int,
    total_bars: int,
    total_weight_lb: float,
    match_templates: list[str] | None = None,
    source_run_id: str | None = None,
    run_id: int | None = None,
    new_instance_from: int | None = None,
    by_unit: bool = False,
) -> int:
    """Upsert a run keyed on (template, project, job #).

    Autosave fires on every Generate, so iterating on the same job must UPDATE
    its entry (latest inputs win, timestamp bumps it to the top of recents)
    rather than stack near-duplicates. A different template or job key starts
    a new entry. `match_templates` may add retired display names so a
    legacy-named row is updated in place (and renamed to `template`) instead
    of duplicated. `run_id` only matters once the job holds an explicitly
    added extra instance of the template (api.db.pick_saved_row).

    `new_instance_from` (a saved row of this same job) adds a NEW instance
    holding exactly these inputs in one INSERT: it either lands whole or not at
    all, and no existing row (nor its approval) is touched.

    `by_unit`: see api.db.save_run (a unit's save only updates that unit's row).
    """
    from api.db import AmbiguousStructure, job_unit, new_instance_id, pick_saved_row
    ji = job_info or {}
    project, job_no, detailer = ji.get("Project", ""), ji.get("Job #", ""), ji.get("Detailer", "")
    unit = job_unit(ji)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    names = list(dict.fromkeys([template] + (match_templates or [])))
    with _connect() as conn:
        candidates = conn.execute(
            f"""SELECT id, duplicated_from FROM runs
                WHERE template IN ({', '.join('?' * len(names))})
                  AND project = ? AND job_number = ?
                ORDER BY id DESC""",
            (*names, project, job_no),
        ).fetchall()
        if new_instance_from is not None:
            origin = conn.execute(
                f"""SELECT structure_instance_id FROM runs WHERE id = ?
                    AND template IN ({', '.join('?' * len(names))})
                    AND project = ? AND job_number = ?""",
                (int(new_instance_from), *names, project, job_no)).fetchone()
            if origin is None:
                raise AmbiguousStructure("The structure to add an instance of is not in this job")
            cur = conn.execute(
                """INSERT INTO runs
                   (created_at, template, project, job_number, detailer,
                    inputs_json, mark_count, total_bars, total_weight_lb, source_run_id,
                    structure_instance_id, duplicated_from, unit)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (now, template, project, job_no, detailer, json.dumps(inputs or {}),
                 int(mark_count), int(total_bars), float(total_weight_lb), source_run_id,
                 new_instance_id(), origin[0], unit or ""),
            )
            return int(cur.lastrowid)
        if by_unit and unit is not None:
            from api.job_units import pick_unit_row
            unit_rows = conn.execute(
                f"""SELECT id, structure_instance_id, COALESCE(unit, '') FROM runs
                    WHERE template IN ({', '.join('?' * len(names))})
                      AND project = ? AND job_number = ?
                    ORDER BY id DESC""",
                (*names, project, job_no),
            ).fetchall()
            action, ref = pick_unit_row(unit_rows, run_id, unit)
            if action == "insert":
                cur = conn.execute(
                    """INSERT INTO runs
                       (created_at, template, project, job_number, detailer,
                        inputs_json, mark_count, total_bars, total_weight_lb, source_run_id,
                        structure_instance_id, duplicated_from, unit)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (now, template, project, job_no, detailer, json.dumps(inputs or {}),
                     int(mark_count), int(total_bars), float(total_weight_lb), source_run_id,
                     new_instance_id(), ref, unit),
                )
                return int(cur.lastrowid)
            target = ref
        else:
            target = pick_saved_row(candidates, run_id)
        if target is not None:
            conn.execute(
                """UPDATE runs SET created_at = ?, template = ?, detailer = ?, inputs_json = ?,
                       mark_count = ?, total_bars = ?, total_weight_lb = ?,
                       source_run_id = COALESCE(?, source_run_id),
                       unit = COALESCE(?, unit)
                   WHERE id = ?""",
                (now, template, detailer, json.dumps(inputs or {}), int(mark_count),
                 int(total_bars), float(total_weight_lb), source_run_id, unit, target),
            )
            return target
        cur = conn.execute(
            """INSERT INTO runs
               (created_at, template, project, job_number, detailer,
                inputs_json, mark_count, total_bars, total_weight_lb, source_run_id,
                structure_instance_id, unit)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (now, template, project, job_no, detailer, json.dumps(inputs or {}),
             int(mark_count), int(total_bars), float(total_weight_lb), source_run_id,
             new_instance_id(), unit or ""),
        )
        return int(cur.lastrowid)


def set_approved(run_id: int, approved_id: str) -> None:
    """Point a saved structure at its latest detailer approval."""
    with _connect() as conn:
        conn.execute("UPDATE runs SET approved_id = ? WHERE id = ?", (approved_id, int(run_id)))


_RUN_LIST_COLS = ["id", "created_at", "template", "project", "job_number",
                  "detailer", "mark_count", "total_bars", "total_weight_lb",
                  "structure_instance_id", "structure_label", "bid_item", "sub_code",
                  "duplicated_from", "unit"]


def list_runs(limit: int = 200) -> list[dict[str, Any]]:
    cols = _RUN_LIST_COLS
    with _connect() as conn:
        rows = conn.execute(
            # created_at first: an upserted old row must float to the top of
            # recents ("YYYY-MM-DD HH:MM" sorts lexicographically).
            f"SELECT {', '.join(cols)} FROM runs ORDER BY created_at DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    out = [dict(zip(cols, row)) for row in rows]
    for r in out:
        r["unit"] = r["unit"] or ""     # NULL on rows saved before the column
    return out


def load_run(run_id: int) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute(
            """SELECT id, created_at, template, project, job_number, detailer,
                      inputs_json, mark_count, total_bars, total_weight_lb,
                      source_run_id, approved_id, structure_instance_id, structure_label,
                      bid_item, sub_code, duplicated_from, unit
               FROM runs WHERE id = ?""",
            (run_id,),
        ).fetchone()
    if row is None:
        return None
    return {
        "id": row[0],
        "created_at": row[1],
        "template": row[2],
        "job_info": {"Project": row[3], "Job #": row[4], "Detailer": row[5],
                     "Unit": row[17] or ""},
        "inputs": json.loads(row[6] or "{}"),
        "mark_count": row[7],
        "total_bars": row[8],
        "total_weight_lb": row[9],
        "source_run_id": row[10],
        "approved_id": row[11],
        "structure_instance_id": row[12],
        "structure_label": row[13] or "",
        "bid_item": row[14] or "",
        "sub_code": row[15] or "",
        "duplicated_from": row[16],
    }


def set_structure_meta(run_id: int, label: str, bid_item: str, sub_code: str) -> bool:
    """Edit the job-package labels only; inputs, rows and approval are untouched."""
    with _connect() as conn:
        cur = conn.execute(
            "UPDATE runs SET structure_label = ?, bid_item = ?, sub_code = ? WHERE id = ?",
            (label, bid_item, sub_code, int(run_id)))
        return cur.rowcount > 0


def assign_job(run_id: int, project: str, job_number: str) -> bool:
    """Give an unnamed saved structure its Project and Job #. Only a run with
    neither set changes, so a structure is never moved from one job to another
    (and never out of a unit list); inputs, rows and approval are untouched."""
    with _connect() as conn:
        cur = conn.execute(
            """UPDATE runs SET project = ?, job_number = ?
               WHERE id = ? AND COALESCE(project, '') = '' AND COALESCE(job_number, '') = ''""",
            (project, job_number, int(run_id)))
        return cur.rowcount > 0


def duplicate_run(run_id: int) -> int | None:
    """Another instance of a saved structure in the same job (see api/db.py)."""
    from api.db import new_instance_id
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with _connect() as conn:
        cur = conn.execute(
            """INSERT INTO runs (created_at, template, project, job_number, detailer, inputs_json,
                   mark_count, total_bars, total_weight_lb, source_run_id,
                   structure_instance_id, duplicated_from, structure_label, bid_item, sub_code,
                   unit)
               SELECT ?, template, project, job_number, detailer, inputs_json,
                   mark_count, total_bars, total_weight_lb, source_run_id,
                   ?, structure_instance_id, '', '', '', unit
               FROM runs WHERE id = ?""",
            (now, new_instance_id(), int(run_id)))
        return int(cur.lastrowid) if cur.rowcount else None


def delete_run(run_id: int) -> bool:
    """Delete a run only if it carries no approval (atomic; see api/db.py)."""
    with _connect() as conn:
        cur = conn.execute("DELETE FROM runs WHERE id = ? AND COALESCE(approved_id, '') = ''",
                           (int(run_id),))
        return cur.rowcount > 0


# ── Correction reviews (Dane's barlist corrections, classic + PRO) ────────────
# Local twin of api/db.py's reviews table: one row per review session with the
# corrected bars as (original, corrected, note) records in rows_json.

def save_review(review: dict, review_id: int | None = None) -> int:
    """Insert a correction review, or update an existing one by id."""
    ji = review.get("job_info") or {}
    rows = review.get("rows") or []
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    vals = (
        review.get("source", "classic"), review.get("template", ""),
        ji.get("Project", ""), ji.get("Job #", ""), ji.get("Detailer", ""),
        review.get("pro_job_id", ""), json.dumps(review.get("inputs") or {}),
        review.get("overall_note", ""), json.dumps(rows),
        int(review.get("row_count", 0)), len(rows),
    )
    session_key = (review.get("session_key") or "").strip()
    with _connect() as conn:
        if session_key:
            # Idempotent session upsert: Save, Export and Done from the same
            # Classic session (and a re-save after a page refresh) all land on
            # the one review row that already carries this key.
            hit = conn.execute(
                "SELECT id FROM reviews WHERE session_key = ?", (session_key,)
            ).fetchone()
            if hit is not None:
                review_id = int(hit[0])
        if review_id is not None:
            # Re-save replaces rows wholesale; carry triage over from the old
            # rows so 'Update review' can't wipe the week's curation work.
            old = conn.execute(
                "SELECT rows_json FROM reviews WHERE id = ?", (int(review_id),)
            ).fetchone()
            if old is not None:
                from api.feedback import carry_curation
                rows = carry_curation(json.loads(old[0] or "[]"), rows)
                vals = vals[:8] + (json.dumps(rows),) + vals[9:]
            cur = conn.execute(
                """UPDATE reviews SET updated_at = ?, source = ?, template = ?, project = ?,
                       job_number = ?, detailer = ?, pro_job_id = ?, inputs_json = ?,
                       overall_note = ?, rows_json = ?, row_count = ?, correction_count = ?
                   WHERE id = ?""",
                (now, *vals, int(review_id)),
            )
            if cur.rowcount:
                if session_key:
                    conn.execute(
                        """UPDATE reviews SET session_key = ?, source_run_id = ?
                           WHERE id = ? AND (session_key IS NULL OR session_key = '')""",
                        (session_key, review.get("source_run_id") or "", int(review_id)),
                    )
                return int(review_id)
        cur = conn.execute(
            """INSERT INTO reviews
               (created_at, updated_at, source, template, project, job_number, detailer,
                pro_job_id, inputs_json, overall_note, rows_json, row_count, correction_count,
                session_key, source_run_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (now, now, *vals, session_key or None, review.get("source_run_id") or ""),
        )
        return int(cur.lastrowid)


def list_reviews(limit: int = 200) -> list[dict[str, Any]]:
    cols = ["id", "created_at", "source", "template", "project", "job_number",
            "detailer", "row_count", "correction_count", "overall_note"]
    with _connect() as conn:
        rows = conn.execute(
            """SELECT id, updated_at, source, template, project, job_number,
                      detailer, row_count, correction_count, overall_note
               FROM reviews ORDER BY updated_at DESC, id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    return [dict(zip(cols, row)) for row in rows]


def load_review(review_id: int) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute(
            """SELECT id, updated_at, source, template, project, job_number, detailer,
                      pro_job_id, inputs_json, overall_note, rows_json,
                      row_count, correction_count
               FROM reviews WHERE id = ?""",
            (review_id,),
        ).fetchone()
    if row is None:
        return None
    return {
        "id": row[0], "created_at": row[1], "source": row[2], "template": row[3],
        "job_info": {"Project": row[4], "Job #": row[5], "Detailer": row[6]},
        "pro_job_id": row[7], "inputs": json.loads(row[8] or "{}"),
        "overall_note": row[9], "rows": json.loads(row[10] or "[]"),
        "row_count": row[11], "correction_count": row[12],
    }


def delete_review(review_id: int) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM reviews WHERE id = ?", (review_id,))


# ── Contractor orders (public order link → in-app inbox, api/orders.py) ──────
# Local twins of api/db.py's orders/order_links tables (single-user, no owner).

def _backfill_link_ids(conn: sqlite3.Connection) -> None:
    """Rows created before named links existed have NULL id/label — repair."""
    conn.execute("UPDATE order_links SET id = rowid WHERE id IS NULL")
    conn.execute("UPDATE order_links SET label = '' WHERE label IS NULL")


def list_order_links() -> list[dict[str, Any]]:
    with _connect() as conn:
        _backfill_link_ids(conn)
        rows = conn.execute(
            "SELECT id, token, label, created_at FROM order_links ORDER BY id"
        ).fetchall()
    return [{"id": r[0], "token": r[1], "label": r[2] or "", "created_at": r[3]}
            for r in rows]


def create_order_link(token: str, label: str) -> None:
    now = datetime.now().strftime("%Y-%m-%d")
    with _connect() as conn:
        _backfill_link_ids(conn)
        next_id = conn.execute(
            "SELECT COALESCE(MAX(id), 0) + 1 FROM order_links").fetchone()[0]
        conn.execute(
            "INSERT INTO order_links (id, token, label, created_at) VALUES (?, ?, ?, ?)",
            (next_id, token, label, now))


def delete_order_link(link_id: int) -> bool:
    with _connect() as conn:
        _backfill_link_ids(conn)
        cur = conn.execute("DELETE FROM order_links WHERE id = ?", (link_id,))
        return bool(cur.rowcount)


def find_order_link(token: str) -> str | None:
    """The link's label, or None when no such token (single-user: no owner)."""
    with _connect() as conn:
        _backfill_link_ids(conn)
        row = conn.execute(
            "SELECT COALESCE(label, '') FROM order_links WHERE token = ?", (token,)
        ).fetchone()
    return row[0] if row else None


def save_order(order: dict[str, Any]) -> int:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with _connect() as conn:
        cur = conn.execute(
            """INSERT INTO orders (created_at, status, template, inputs_json,
                   contact_name, company, email, phone, project, notes, needed_by,
                   caltrans_year, link_label, total_weight_lb, total_bars, mark_count)
               VALUES (?, 'new', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (now, order["template"], json.dumps(order.get("inputs") or {}),
             order.get("contact_name", ""), order.get("company", ""),
             order.get("email", ""), order.get("phone", ""),
             order.get("project", ""), order.get("notes", ""),
             order.get("needed_by", ""), order.get("caltrans_year", ""),
             order.get("link_label", ""),
             float(order.get("total_weight_lb", 0)),
             int(order.get("total_bars", 0)), int(order.get("mark_count", 0))),
        )
        return int(cur.lastrowid)


def list_orders(limit: int = 200) -> list[dict[str, Any]]:
    cols = ["id", "created_at", "status", "template", "contact_name",
            "company", "email", "phone", "project", "needed_by", "caltrans_year",
            "link_label", "total_weight_lb", "total_bars", "mark_count"]
    with _connect() as conn:
        rows = conn.execute(
            f"SELECT {', '.join(cols)} FROM orders ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        out = [dict(zip(cols, row)) for row in rows]
        # Attachment metadata (never the bytes) for the inbox download chips.
        ids = [o["id"] for o in out]
        files_by_order: dict[int, list[dict[str, Any]]] = {}
        if ids:
            frows = conn.execute(
                f"""SELECT order_id, id, filename, size_bytes FROM order_files
                    WHERE order_id IN ({', '.join('?' * len(ids))}) ORDER BY id""",
                ids,
            ).fetchall()
            for oid, fid, fname, fsize in frows:
                files_by_order.setdefault(oid, []).append(
                    {"id": fid, "filename": fname, "size_bytes": fsize})
    for o in out:
        o["files"] = files_by_order.get(o["id"], [])
        # Legacy rows predate these columns; keep the shapes non-null.
        o["needed_by"] = o["needed_by"] or ""
        o["caltrans_year"] = o["caltrans_year"] or ""
        o["link_label"] = o["link_label"] or ""
        o["total_weight_lb"] = o["total_weight_lb"] or 0.0
        o["total_bars"] = o["total_bars"] or 0
        o["mark_count"] = o["mark_count"] or 0
    return out


def load_order(order_id: int) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute(
            """SELECT id, created_at, status, template, inputs_json, contact_name,
                      company, email, phone, project, notes, needed_by, caltrans_year,
                      link_label, total_weight_lb, total_bars, mark_count
               FROM orders WHERE id = ?""",
            (order_id,),
        ).fetchone()
    if row is None:
        return None
    return {
        "id": row[0], "created_at": row[1], "status": row[2], "template": row[3],
        "inputs": json.loads(row[4] or "{}"), "contact_name": row[5],
        "company": row[6], "email": row[7], "phone": row[8],
        "project": row[9], "notes": row[10],
        "needed_by": row[11] or "", "caltrans_year": row[12] or "",
        "link_label": row[13] or "",
        "total_weight_lb": row[14] or 0.0, "total_bars": row[15] or 0,
        "mark_count": row[16] or 0,
    }


def set_order_status(order_id: int, status: str) -> bool:
    with _connect() as conn:
        cur = conn.execute("UPDATE orders SET status = ? WHERE id = ?",
                           (status, order_id))
        return bool(cur.rowcount)


def delete_order(order_id: int) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM order_files WHERE order_id = ?", (order_id,))
        conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))


def save_order_files(order_id: int, files: list[dict[str, Any]]) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with _connect() as conn:
        for f in files:
            conn.execute(
                """INSERT INTO order_files (order_id, created_at, filename,
                       content_type, size_bytes, data)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (order_id, now, f["filename"], f["content_type"],
                 len(f["data"]), f["data"]),
            )


def list_order_files(order_id: int) -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, filename, size_bytes FROM order_files WHERE order_id = ? ORDER BY id",
            (order_id,),
        ).fetchall()
    return [{"id": r[0], "filename": r[1], "size_bytes": r[2]} for r in rows]


def load_order_file(file_id: int):
    """(filename, content_type, bytes) or None."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT filename, content_type, data FROM order_files WHERE id = ?",
            (file_id,),
        ).fetchone()
    if row is None:
        return None
    return row[0], row[1], bytes(row[2] or b"")


# ── Feedback flywheel (api/feedback.py) ──────────────────────────────────────
# Full reviews (with rows) for flattening into corrections, and a rows-only
# writer for triage updates. Triage must NOT bump updated_at — curating the
# backlog shouldn't reorder the correction log.

def list_reviews_full(limit: int = 200) -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            """SELECT id, updated_at, source, template, project, job_number,
                      detailer, overall_note, rows_json, source_run_id
               FROM reviews ORDER BY updated_at DESC, id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    return [
        {
            "id": r[0], "created_at": r[1], "source": r[2], "template": r[3],
            "job_info": {"Project": r[4], "Job #": r[5], "Detailer": r[6]},
            "overall_note": r[7], "rows": json.loads(r[8] or "[]"),
            "source_run_id": r[9] or "",
        }
        for r in rows
    ]


def update_review_rows(review_id: int, rows: list[dict[str, Any]]) -> bool:
    with _connect() as conn:
        cur = conn.execute(
            "UPDATE reviews SET rows_json = ? WHERE id = ?",
            (json.dumps(rows), int(review_id)),
        )
        return bool(cur.rowcount)
