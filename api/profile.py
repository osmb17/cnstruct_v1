"""
api/profile.py — per-user business profile (name, business identity, logo).

Drives the export title block and the auto-filled "detailer" (the signed-in
user's name), so the Detailer form field is gone.

Storage mirrors history/db:
  - Server (IS_SERVER + Neon): a `profiles` table keyed by clerk_user_id.
  - Desktop / local: a single JSON file in the app data dir.

The logo is stored inline as a data URI (base64) so there's no separate file
store or CDN — it round-trips through the API and renders straight into the PDF.
"""

from __future__ import annotations

import json
from typing import Any

from api.auth import IS_SERVER
from api.history import _data_dir

_LOCAL_PATH = _data_dir() / "profile.json"

# The full field set. All optional; every one may be "".
FIELDS = [
    "detailer_name",      # replaces the old Detailer input (the person)
    "detailer_title",     # e.g. "Estimator / Detailer"
    "business_name",
    "logo",               # data URI: "data:image/png;base64,...."
    "address",
    "city_state_zip",
    "phone",
    "email",
    "website",
    "license_no",         # contractor / cert number, if any
]


def _empty() -> dict[str, str]:
    return {k: "" for k in FIELDS}


def _clean(data: dict | None) -> dict[str, str]:
    """Keep only known string fields; ignore anything else a client sends."""
    out = _empty()
    for k in FIELDS:
        v = (data or {}).get(k)
        if isinstance(v, str):
            out[k] = v
    return out


def get_profile(user_id: str | None) -> dict[str, str]:
    if IS_SERVER:
        from api import db
        if db.HAS_DB and user_id:
            row = _db_get(user_id)
            return _clean(row) if row else _empty()
        return _empty()
    try:
        return _clean(json.loads(_LOCAL_PATH.read_text()))
    except Exception:
        return _empty()


def set_profile(user_id: str | None, data: dict) -> dict[str, str]:
    cleaned = _clean(data)
    if IS_SERVER:
        from api import db
        if db.HAS_DB and user_id:
            _db_set(user_id, cleaned)
        return cleaned
    _LOCAL_PATH.write_text(json.dumps(cleaned, indent=2))
    return cleaned


# ── Neon storage (own table; reuses db's connection, does not edit db.py) ──────

def _ensure_table(cur) -> None:
    cur.execute(
        """CREATE TABLE IF NOT EXISTS profiles (
               clerk_user_id TEXT PRIMARY KEY,
               data          JSONB NOT NULL,
               updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
           )"""
    )


def _db_get(user_id: str) -> dict[str, Any] | None:
    from api.db import _conn
    with _conn() as c, c.cursor() as cur:
        _ensure_table(cur)
        cur.execute("SELECT data FROM profiles WHERE clerk_user_id = %s", (user_id,))
        row = cur.fetchone()
    if not row:
        return None
    d = row[0]
    return d if isinstance(d, dict) else json.loads(d)


def _db_set(user_id: str, data: dict) -> None:
    from psycopg2.extras import Json
    from api.db import _conn
    with _conn() as c, c.cursor() as cur:
        _ensure_table(cur)
        cur.execute(
            """INSERT INTO profiles (clerk_user_id, data, updated_at)
               VALUES (%s, %s, now())
               ON CONFLICT (clerk_user_id)
               DO UPDATE SET data = EXCLUDED.data, updated_at = now()""",
            (user_id, Json(data)),
        )
