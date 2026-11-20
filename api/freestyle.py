"""Barlist Inputter API: saved jobs and their immutable revisions.

Internal to Vista: every route requires Vista staff (same rule as Vista Bids);
jobs are shared among staff and `owner` only records who created one.

Persistence only. The document is owned by the frontend: the server checks its
outer shape and size, and never interprets a bar or checks fabrication
readiness. Approval gating lives in the frontend model; here "approved" just
snapshots the stored document as a revision that is never edited afterwards.

Storage is Postgres on the server (db.HAS_DB) and a local SQLite file otherwise,
through one helper so both run the same SQL. JSON and timestamps (ISO-8601 UTC)
are TEXT in both, so behaviour is identical.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api import db
from api.bids import vista_staff

router = APIRouter(prefix="/api/freestyle", tags=["freestyle"])

MAX_DOC_BYTES = 1_000_000
MAX_BARS = 2000
STALE = "This job was changed elsewhere. Reload it before saving."

_ID_RE = re.compile(r"^fs_[0-9a-f]{16}$")
_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS freestyle_jobs (id TEXT PRIMARY KEY, owner TEXT, title TEXT, "
    "customer TEXT, job_number TEXT, status TEXT, version INTEGER, doc TEXT, created_at TEXT, "
    "updated_at TEXT, updated_by TEXT)",
    "CREATE TABLE IF NOT EXISTS freestyle_revisions (job_id TEXT, rev INTEGER, kind TEXT, "
    "status TEXT, doc TEXT, created_at TEXT, created_by TEXT, note TEXT, PRIMARY KEY (job_id, rev))",
)
_JOB_COLS = ("id", "title", "customer", "job_number", "status", "version", "doc",
             "created_at", "updated_at", "updated_by")
_REV_COLS = ("rev", "kind", "status", "created_at", "created_by", "note")
_ready = set()          # stores whose tables this process has already ensured


# -- storage ---------------------------------------------------------------------------

def _sqlite_path() -> str:
    override = os.environ.get("CNSTRUCT_FREESTYLE_DB", "").strip()
    if override:
        return override
    from api import history                 # same per-user data dir as history.db
    return str(history._data_dir() / "freestyle.db")


class _Tx:
    """One transaction; SQL is written with %s and rewritten for SQLite."""

    def __init__(self, cur, qmark: bool):
        self._cur, self._qmark = cur, qmark

    def run(self, sql: str, params: tuple = ()):
        self._cur.execute(sql.replace("%s", "?") if self._qmark else sql, params)
        return self._cur


def _ensure(tx: _Tx, key: str) -> None:
    if key not in _ready:
        for stmt in _SCHEMA:
            tx.run(stmt)
        # A table made before `note` existed gains the column; a new table already has it.
        if tx._qmark:
            cols = [r[1] for r in tx.run("PRAGMA table_info(freestyle_revisions)").fetchall()]
            if "note" not in cols:
                tx.run("ALTER TABLE freestyle_revisions ADD COLUMN note TEXT")
        else:
            tx.run("ALTER TABLE freestyle_revisions ADD COLUMN IF NOT EXISTS note TEXT")
        _ready.add(key)


@contextmanager
def _tx():
    if db.HAS_DB:
        with db._conn() as c, c.cursor() as cur:
            tx = _Tx(cur, qmark=False)
            _ensure(tx, "postgres")
            yield tx
        return
    path = _sqlite_path()
    conn = sqlite3.connect(path, timeout=10)
    try:
        tx = _Tx(conn.cursor(), qmark=True)
        _ensure(tx, path)
        yield tx
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# -- document --------------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _check_id(job_id: str) -> None:
    if not _ID_RE.match(job_id):
        raise HTTPException(status_code=404, detail="job not found")


def _encode(doc: Any) -> str:
    """Validate the outer shape only and return the JSON text to store."""
    if not isinstance(doc, dict):
        raise HTTPException(status_code=422, detail="doc must be a JSON object")
    if not isinstance(doc.get("job"), dict):
        raise HTTPException(status_code=422, detail="doc.job must be an object")
    bars = doc.get("bars")
    if not isinstance(bars, list):
        raise HTTPException(status_code=422, detail="doc.bars must be a list")
    if len(bars) > MAX_BARS:
        raise HTTPException(status_code=422, detail=f"doc.bars has {len(bars)} entries; the limit is {MAX_BARS}")
    try:
        # allow_nan=False: NaN/Infinity would store fine but could never be sent back as JSON
        text = json.dumps(doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        size = len(text.encode("utf-8"))
    except (ValueError, TypeError, RecursionError):
        raise HTTPException(status_code=422, detail="doc is not valid JSON")
    if size > MAX_DOC_BYTES:
        raise HTTPException(status_code=422, detail=f"doc is {size} bytes; the limit is {MAX_DOC_BYTES}")
    return text


def _label(job: dict, key: str) -> str:
    v = job.get(key)
    if isinstance(v, bool) or not isinstance(v, (str, int, float)):
        return ""
    return str(v).strip()[:200]


def _labels(doc: dict) -> tuple:
    job = doc["job"]
    return _label(job, "job_name"), _label(job, "customer"), _label(job, "job_number")


def _load(tx: _Tx, job_id: str) -> dict:
    row = tx.run(f"SELECT {', '.join(_JOB_COLS)} FROM freestyle_jobs WHERE id = %s", (job_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="job not found")
    return dict(zip(_JOB_COLS, row))


def _full(tx: _Tx, job_id: str) -> dict:
    job = _load(tx, job_id)
    job["doc"] = json.loads(job["doc"])
    revs = tx.run(f"SELECT {', '.join(_REV_COLS)} FROM freestyle_revisions WHERE job_id = %s "
                  "ORDER BY rev DESC", (job_id,)).fetchall()
    job["revisions"] = [dict(zip(_REV_COLS, r)) for r in revs]
    return job


# -- routes ----------------------------------------------------------------------------

class CreateRequest(BaseModel):
    doc: Any = None


class SaveRequest(BaseModel):
    doc: Any = None
    expected_version: int
    status: Optional[str] = None


class RevisionRequest(BaseModel):
    kind: str
    expected_version: int
    note: Optional[str] = None      # the unit label, for a unit_approved snapshot


@router.get("/jobs")
def list_jobs(user: str = Depends(vista_staff)):
    cols = ("id", "title", "customer", "job_number", "status", "version", "updated_at", "updated_by", "doc")
    with _tx() as tx:
        rows = tx.run(f"SELECT {', '.join(cols)} FROM freestyle_jobs ORDER BY updated_at DESC, id").fetchall()
    jobs = []
    for row in rows:
        job = dict(zip(cols, row))
        job["bars"] = len(json.loads(job.pop("doc"))["bars"])
        jobs.append(job)
    return {"jobs": jobs}


@router.post("/jobs", status_code=201)
def create_job(req: CreateRequest, user: str = Depends(vista_staff)):
    text = _encode(req.doc)
    title, customer, number = _labels(req.doc)
    job_id, now = "fs_" + secrets.token_hex(8), _now()
    with _tx() as tx:
        tx.run("INSERT INTO freestyle_jobs (id, owner, title, customer, job_number, status, version, doc, "
               "created_at, updated_at, updated_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
               (job_id, user, title, customer, number, "draft", 1, text, now, now, user))
        return _full(tx, job_id)


@router.get("/jobs/{job_id}")
def get_job(job_id: str, user: str = Depends(vista_staff)):
    _check_id(job_id)
    with _tx() as tx:
        return _full(tx, job_id)


@router.put("/jobs/{job_id}")
def save_job(job_id: str, req: SaveRequest, user: str = Depends(vista_staff)):
    _check_id(job_id)
    if req.status not in (None, "draft", "review"):
        raise HTTPException(status_code=422, detail='status may only be "draft" or "review"')
    text = _encode(req.doc)
    title, customer, number = _labels(req.doc)
    with _tx() as tx:
        job = _load(tx, job_id)
        status = req.status or job["status"]
        if job["status"] == "approved" and json.loads(job["doc"]) != req.doc:
            status = "draft"                 # the approved revision keeps its own snapshot
        # The version test is in the UPDATE itself, so two racing saves cannot both win.
        done = tx.run("UPDATE freestyle_jobs SET title = %s, customer = %s, job_number = %s, status = %s, "
                      "version = version + 1, doc = %s, updated_at = %s, updated_by = %s "
                      "WHERE id = %s AND version = %s",
                      (title, customer, number, status, text, _now(), user, job_id, req.expected_version)).rowcount
        if done != 1:
            raise HTTPException(status_code=409, detail=STALE)
        return _full(tx, job_id)


@router.post("/jobs/{job_id}/revisions")
def add_revision(job_id: str, req: RevisionRequest, user: str = Depends(vista_staff)):
    _check_id(job_id)
    # "unit_approved" snapshots the job when ONE fabrication unit is approved (note = the
    # unit label). Like "exported" it leaves the job's own status alone.
    if req.kind not in ("approved", "exported", "unit_approved"):
        raise HTTPException(status_code=422, detail='kind must be "approved", "exported" or "unit_approved"')
    note = (req.note or "").strip()[:200]
    if req.kind == "unit_approved" and not note:
        raise HTTPException(status_code=422, detail="a unit_approved revision needs the unit label in note")
    approve = req.kind == "approved"
    with _tx() as tx:
        job = _load(tx, job_id)
        status, now = ("approved" if approve else job["status"]), _now()
        # Always write the job row (a no-op for "exported"): it checks the version and
        # holds the row, so concurrent snapshots cannot take the same rev.
        if approve:
            done = tx.run("UPDATE freestyle_jobs SET status = %s, version = version + 1, updated_at = %s, "
                          "updated_by = %s WHERE id = %s AND version = %s",
                          (status, now, user, job_id, req.expected_version)).rowcount
        else:
            done = tx.run("UPDATE freestyle_jobs SET version = version WHERE id = %s AND version = %s",
                          (job_id, req.expected_version)).rowcount
        if done != 1:
            raise HTTPException(status_code=409, detail=STALE)
        rev = tx.run("SELECT COALESCE(MAX(rev), 0) + 1 FROM freestyle_revisions WHERE job_id = %s",
                     (job_id,)).fetchone()[0]
        tx.run("INSERT INTO freestyle_revisions (job_id, rev, kind, status, doc, created_at, created_by, note) "
               "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
               (job_id, rev, req.kind, status, job["doc"], now, user, note))
        return _full(tx, job_id)


@router.get("/jobs/{job_id}/revisions/{rev}")
def get_revision(job_id: str, rev: int, user: str = Depends(vista_staff)):
    _check_id(job_id)
    with _tx() as tx:
        row = tx.run("SELECT rev, kind, status, created_at, created_by, note, doc FROM freestyle_revisions "
                     "WHERE job_id = %s AND rev = %s", (job_id, rev)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="revision not found")
    out = dict(zip(_REV_COLS, row), job_id=job_id)
    out["doc"] = json.loads(row[6])
    return out


@router.delete("/jobs/{job_id}")
def delete_job(job_id: str, user: str = Depends(vista_staff)):
    _check_id(job_id)
    with _tx() as tx:
        if tx.run("DELETE FROM freestyle_jobs WHERE id = %s", (job_id,)).rowcount != 1:
            raise HTTPException(status_code=404, detail="job not found")
        tx.run("DELETE FROM freestyle_revisions WHERE job_id = %s", (job_id,))
    return {"deleted": True}
