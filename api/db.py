"""Postgres (Neon) access for the server: entitlements + per-user runs/reviews.

Active only when DATABASE_URL is set (the Fly server). Locally it is unset, so
HAS_DB is False, the API falls back to the local SQLite store (api/history.py),
and entitlement checks default to the free tier. psycopg2 is imported lazily so
local/dev never needs it.

The `subscriptions` table is the single server-trusted source of truth for a
user's plan. It is written ONLY by the Stripe webhook (never by the client, never
from a JWT claim the client could influence) and read by require_plan().
"""
from __future__ import annotations

import json
import logging
import os
from contextlib import contextmanager
from typing import Optional

log = logging.getLogger("cnstruct.db")

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
HAS_DB = bool(DATABASE_URL)

_pool = None

# ── Shared staff jobs (one job, one record) ───────────────────────────────────
# Owner decision 2026-12-09: staff never see two copies of the same job. Saved
# structures, correction reviews and job rosters of the staff listed in
# CNSTRUCT_SHARED_JOB_STAFF_IDS are filed under ONE owner, STAFF_OWNER, so every
# listed staff member reads and writes the same job. The real person is kept
# where it matters (runs.saved_by; approvals already record their actor).
# Off by default: with the variable unset nothing changes for anyone. Paying
# customers are never listed, so their jobs stay private. Existing per-person
# rows are moved only by tools/shared_jobs_move.py (dry run first).
STAFF_OWNER = "staff:vista"


def shared_staff_ids() -> frozenset[str]:
    raw = os.environ.get("CNSTRUCT_SHARED_JOB_STAFF_IDS", "")
    return frozenset(i.strip() for i in raw.split(",") if i.strip())


def scope_owner(user_id: Optional[str]) -> Optional[str]:
    """The owner id a caller's jobs are filed under: STAFF_OWNER for listed
    staff, the caller's own id for everyone else."""
    if user_id and user_id in shared_staff_ids():
        return STAFF_OWNER
    return user_id


def _get_pool():
    global _pool
    if _pool is None:
        from psycopg2.pool import SimpleConnectionPool
        _pool = SimpleConnectionPool(1, 8, dsn=DATABASE_URL)
    return _pool


def _healthy_conn(pool):
    """Borrow a live connection, discarding any that Neon has dropped.

    Neon (serverless) closes idle connections, so a pooled handle can be dead.
    Validate on borrow with a cheap SELECT 1 and recycle stale ones, rather than
    handing a caller a connection that raises 'connection already closed'.
    """
    for _ in range(3):
        c = pool.getconn()
        if getattr(c, "closed", 0):
            pool.putconn(c, close=True)  # discard; opens a fresh one next time
            continue
        try:
            cur = c.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
            cur.close()
            return c
        except Exception:
            pool.putconn(c, close=True)  # dead server-side; replace it
    return pool.getconn()  # last resort after recycling stale handles


@contextmanager
def _conn():
    pool = _get_pool()
    c = _healthy_conn(pool)
    broken = False
    try:
        yield c
        c.commit()
    except Exception:
        broken = bool(getattr(c, "closed", 0))
        if not broken:
            try:
                c.rollback()
            except Exception:
                broken = True  # rollback failed => connection is unusable
        raise
    finally:
        # Never return a broken connection to the pool (the root of the flapping).
        pool.putconn(c, close=broken)


# ── Schema ────────────────────────────────────────────────────────────────────
# Single source of truth for the server tables: an ordered column → definition
# manifest per table. init_db() CREATEs missing tables AND ALTERs any missing
# column into existing ones, so adding a column here is the entire migration —
# no manual ALTER on Neon. New columns must therefore be nullable or carry a
# DEFAULT (a bare NOT NULL would fail on a populated table).
#
# api/history.py mirrors runs/reviews for the local SQLite fallback (JSON
# payloads become *_json TEXT there, and there is no clerk_user_id); the parity
# test in test_reviews_store.py keeps the two stores from drifting.

TABLES: dict[str, dict[str, str]] = {
    "classic_evidence": {
        "id": "TEXT PRIMARY KEY",
        "owner": "TEXT NOT NULL",
        "kind": "TEXT NOT NULL",
        "payload": "TEXT NOT NULL",
    },
    "subscriptions": {
        "clerk_user_id":          "TEXT PRIMARY KEY",
        "stripe_customer_id":     "TEXT",
        "stripe_subscription_id": "TEXT",
        "plan":                   "TEXT NOT NULL DEFAULT 'free'",
        "status":                 "TEXT NOT NULL DEFAULT 'active'",
        "current_period_end":     "TIMESTAMPTZ",
        "updated_at":             "TIMESTAMPTZ NOT NULL DEFAULT now()",
    },
    "runs": {
        "id":              "BIGSERIAL PRIMARY KEY",
        "clerk_user_id":   "TEXT NOT NULL",
        "created_at":      "TIMESTAMPTZ NOT NULL DEFAULT now()",
        "template":        "TEXT NOT NULL",
        "project":         "TEXT",
        "job_number":      "TEXT",
        "detailer":        "TEXT",
        "inputs":          "JSONB NOT NULL DEFAULT '{}'",
        "mark_count":      "INTEGER NOT NULL DEFAULT 0",
        "total_bars":      "INTEGER NOT NULL DEFAULT 0",
        "total_weight_lb": "DOUBLE PRECISION NOT NULL DEFAULT 0",
        # Current engine run + latest detailer approval (see api/history.py).
        "source_run_id":   "TEXT",
        "approved_id":     "TEXT",
        # Structure instance (see api/history.py): a stable id per saved
        # structure, the origin of an explicitly added extra instance, and the
        # optional job-package labels. Labels are display data, never keys.
        "structure_instance_id": "TEXT",
        "duplicated_from":       "TEXT",
        "structure_label":       "TEXT",
        "bid_item":              "TEXT",
        "sub_code":              "TEXT",
        # Unit as typed with the job ("Unit 3", "G2-1"); stored raw, cleaned
        # by web.job_meta.clean_unit only when printed. NULL on rows saved
        # before the column existed reads as "".
        "unit":                  "TEXT",
        # Who last saved this structure. With shared staff jobs the owner is
        # STAFF_OWNER, so this is the only place the person is kept. Shown,
        # never a key. NULL on rows saved before the column existed.
        "saved_by":              "TEXT",
    },
    "reviews": {
        "id":               "BIGSERIAL PRIMARY KEY",
        "clerk_user_id":    "TEXT NOT NULL",
        "created_at":       "TIMESTAMPTZ NOT NULL DEFAULT now()",
        "updated_at":       "TIMESTAMPTZ NOT NULL DEFAULT now()",
        "source":           "TEXT NOT NULL DEFAULT 'classic'",
        "template":         "TEXT NOT NULL DEFAULT ''",
        "project":          "TEXT DEFAULT ''",
        "job_number":       "TEXT DEFAULT ''",
        "detailer":         "TEXT DEFAULT ''",
        "pro_job_id":       "TEXT DEFAULT ''",
        "inputs":           "JSONB NOT NULL DEFAULT '{}'",
        "overall_note":     "TEXT NOT NULL DEFAULT ''",
        "rows":             "JSONB NOT NULL DEFAULT '[]'",
        "row_count":        "INTEGER NOT NULL DEFAULT 0",
        "correction_count": "INTEGER NOT NULL DEFAULT 0",
        # One review row per Classic correction session (engine run); Save,
        # Export and Done upsert by it. '' = legacy / PRO reviews.
        "session_key":      "TEXT NOT NULL DEFAULT ''",
        "source_run_id":    "TEXT NOT NULL DEFAULT ''",
    },
    # Contractor orders submitted through the public order link (api/orders.py).
    # The engine summary (weight/bars/marks) is computed at submit time — the
    # inputs were engine-validated anyway — so the inbox can quote from the row.
    "orders": {
        "id":              "BIGSERIAL PRIMARY KEY",
        "clerk_user_id":   "TEXT NOT NULL",   # the inbox owner (link creator)
        "created_at":      "TIMESTAMPTZ NOT NULL DEFAULT now()",
        "status":          "TEXT NOT NULL DEFAULT 'new'",
        "template":        "TEXT NOT NULL",
        "inputs":          "JSONB NOT NULL DEFAULT '{}'",
        "contact_name":    "TEXT DEFAULT ''",
        "company":         "TEXT DEFAULT ''",
        "email":           "TEXT DEFAULT ''",
        "phone":           "TEXT DEFAULT ''",
        "project":         "TEXT DEFAULT ''",
        "notes":           "TEXT DEFAULT ''",
        "needed_by":       "TEXT DEFAULT ''",           # YYYY-MM-DD or ''
        "caltrans_year":   "TEXT DEFAULT ''",           # plan-set year, '' = not sure
        "link_label":      "TEXT DEFAULT ''",           # which named link it came through
        "total_weight_lb": "DOUBLE PRECISION NOT NULL DEFAULT 0",
        "total_bars":      "INTEGER NOT NULL DEFAULT 0",
        "mark_count":      "INTEGER NOT NULL DEFAULT 0",
    },
    # Named order links, several per user (one per GC/project); deleting a row
    # kills that link. Rows created before labels existed migrate in place —
    # _MIGRATIONS drops the old one-row-per-user primary key.
    "order_links": {
        "id":            "BIGSERIAL PRIMARY KEY",
        "clerk_user_id": "TEXT NOT NULL",
        "token":         "TEXT NOT NULL",
        "label":         "TEXT NOT NULL DEFAULT ''",
        "created_at":    "TIMESTAMPTZ NOT NULL DEFAULT now()",
    },
    # AR share links (/ar/<token>): the RECIPE, not the bytes. The GLB is
    # rebuilt on demand and cached on the machine's disk; storing only
    # (template, inputs) here is what lets a link survive deploys (which
    # wipe the container's /tmp) and any number of Fly machines. Field
    # failure 2026-08-04: every deploy killed all outstanding QR codes.
    "model_shares": {
        "token":      "TEXT PRIMARY KEY",
        "template":   "TEXT NOT NULL",
        "inputs":     "JSONB",
        "created_at": "TIMESTAMPTZ NOT NULL DEFAULT now()",
    },
    # A job's unit roster (api/job_units.py): the units by the contractor's own
    # labels, manual-bar sections and the pointer to the Front Desk order. One
    # row per (owner, Project, Job #); `revision` refuses stale saves.
    "job_rosters": {
        "id":            "BIGSERIAL PRIMARY KEY",
        "clerk_user_id": "TEXT NOT NULL DEFAULT ''",
        "project":       "TEXT NOT NULL DEFAULT ''",
        "job_number":    "TEXT NOT NULL DEFAULT ''",
        "roster":        "TEXT NOT NULL DEFAULT '{}'",
        "revision":      "INTEGER NOT NULL DEFAULT 0",
        "updated_at":    "TIMESTAMPTZ NOT NULL DEFAULT now()",
    },
    # PDF attachments on contractor orders (plan sheets). Stored inline in
    # Postgres — low volume, hard-capped per order (api/orders.py), and it
    # keeps the stack S3-free. Revisit if attachment volume ever grows.
    "order_files": {
        "id":            "BIGSERIAL PRIMARY KEY",
        "clerk_user_id": "TEXT NOT NULL",   # the inbox owner (auth scope)
        "order_id":      "BIGINT NOT NULL",
        "created_at":    "TIMESTAMPTZ NOT NULL DEFAULT now()",
        "filename":      "TEXT NOT NULL DEFAULT ''",
        "content_type":  "TEXT NOT NULL DEFAULT 'application/pdf'",
        "size_bytes":    "INTEGER NOT NULL DEFAULT 0",
        "data":          "BYTEA",
    },
    # Bid Leads (leads/ package). Written ONLY by the scheduled scraper job;
    # shared across all users (public bid data, scraped once). Identity is
    # (agency, bid_number). Relevance columns are filled by Phase 2 scoring.
    "bid_leads": {
        "id":               "BIGSERIAL PRIMARY KEY",
        "agency":           "TEXT NOT NULL",       # leads.config.Source.key
        "bid_number":       "TEXT NOT NULL",
        "title":            "TEXT NOT NULL DEFAULT ''",
        "description":      "TEXT NOT NULL DEFAULT ''",
        "posted_at":        "TIMESTAMPTZ",         # NULL = not parseable; see *_text
        "posted_text":      "TEXT NOT NULL DEFAULT ''",   # as the portal printed it
        "due_at":           "TIMESTAMPTZ",
        "due_text":         "TEXT NOT NULL DEFAULT ''",
        "source_url":       "TEXT NOT NULL DEFAULT ''",   # URL the data was read from
        "prebid_info":      "TEXT NOT NULL DEFAULT ''",
        "est_value":        "TEXT NOT NULL DEFAULT ''",
        "status":           "TEXT NOT NULL DEFAULT ''",
        "detail_url":       "TEXT NOT NULL DEFAULT ''",
        "documents":        "JSONB NOT NULL DEFAULT '[]'",
        "raw":              "JSONB NOT NULL DEFAULT '{}'",
        "fingerprint":      "TEXT NOT NULL DEFAULT ''",
        "first_seen_at":    "TIMESTAMPTZ NOT NULL DEFAULT now()",
        "last_seen_at":     "TIMESTAMPTZ NOT NULL DEFAULT now()",
        "last_changed_at":  "TIMESTAMPTZ NOT NULL DEFAULT now()",
        "prefilter_score":  "INTEGER NOT NULL DEFAULT 0",
        "prefilter_hits":   "JSONB NOT NULL DEFAULT '[]'",
        "relevance_score":  "INTEGER",             # NULL = not scored
        "relevance_reason": "TEXT NOT NULL DEFAULT ''",
        "scope_size":       "TEXT NOT NULL DEFAULT ''",
        "scored_fingerprint": "TEXT NOT NULL DEFAULT ''",  # rescore when it differs
        # Platform whose listing currently owns the shared fields (title, status,
        # dates). A lower-priority source never overwrites them (leads/store.py).
        "primary_platform": "TEXT NOT NULL DEFAULT ''",
    },
    # What each source said about a lead, kept per source so two listings of
    # the same project (e.g. Caltrans look-ahead + advertisement) never
    # overwrite each other's evidence.
    "bid_lead_sources": {
        "id":               "BIGSERIAL PRIMARY KEY",
        "lead_id":          "BIGINT NOT NULL",
        "source_key":       "TEXT NOT NULL",
        "platform":         "TEXT NOT NULL DEFAULT ''",
        "source_url":       "TEXT NOT NULL DEFAULT ''",
        "facts":            "JSONB NOT NULL DEFAULT '{}'",  # source fields as published
        "first_seen_at":    "TIMESTAMPTZ NOT NULL DEFAULT now()",
        "last_verified_at": "TIMESTAMPTZ NOT NULL DEFAULT now()",
    },
    # Contractor intelligence. Only publicly available business information;
    # a lead link always carries the URL of the public evidence.
    "bid_contractors": {
        "id":          "BIGSERIAL PRIMARY KEY",
        "name":        "TEXT NOT NULL",
        "name_key":    "TEXT NOT NULL",          # normalized for matching
        "is_customer": "BOOLEAN NOT NULL DEFAULT FALSE",  # existing Vista customer
        "watchlist":   "BOOLEAN NOT NULL DEFAULT FALSE",
        "notes":       "TEXT NOT NULL DEFAULT ''",
        "created_at":  "TIMESTAMPTZ NOT NULL DEFAULT now()",
    },
    "bid_lead_contractors": {
        "id":            "BIGSERIAL PRIMARY KEY",
        "lead_id":       "BIGINT NOT NULL",
        "contractor_id": "BIGINT NOT NULL",
        "role":          "TEXT NOT NULL",        # plan_holder | bidder | low_bidder | awarded
        "source_key":    "TEXT NOT NULL DEFAULT ''",
        "evidence_url":  "TEXT NOT NULL",
        "evidence_text": "TEXT NOT NULL DEFAULT ''",
        "observed_at":   "TIMESTAMPTZ",
        "created_at":    "TIMESTAMPTZ NOT NULL DEFAULT now()",
    },
    # Audit trail of what changed on a lead between scrapes (addenda, due-date
    # moves, status flips). diff = {field: {old, new}}.
    "bid_lead_events": {
        "id":         "BIGSERIAL PRIMARY KEY",
        "lead_id":    "BIGINT NOT NULL",
        "created_at": "TIMESTAMPTZ NOT NULL DEFAULT now()",
        "kind":       "TEXT NOT NULL",   # new | changed | status | addendum | due_date
        "diff":       "JSONB NOT NULL DEFAULT '{}'",
    },
    # One row per source per scheduled run: feeds the zero-result/count-drop
    # alerts (leads/alerts.py) and shows when each portal last worked.
    "bid_lead_runs": {
        "id":            "BIGSERIAL PRIMARY KEY",
        "source_key":    "TEXT NOT NULL",
        "created_at":    "TIMESTAMPTZ NOT NULL DEFAULT now()",
        "listing_count": "INTEGER NOT NULL DEFAULT 0",
        "error":         "TEXT NOT NULL DEFAULT ''",    # '' = success
        "actions":       "JSONB NOT NULL DEFAULT '{}'", # {insert, update, touch}
    },
    # Mailbox sources: one row per email message seen, so repeated polling
    # never re-alerts or re-processes. Metadata only; bodies are not stored.
    "bid_lead_messages": {
        "id":           "BIGSERIAL PRIMARY KEY",
        "source_key":   "TEXT NOT NULL",
        "message_id":   "TEXT NOT NULL",                 # RFC 5322 Message-ID
        "provider_id":  "TEXT NOT NULL DEFAULT ''",      # e.g. Gmail message id
        "received_at":  "TIMESTAMPTZ",
        "sender":       "TEXT NOT NULL DEFAULT ''",
        "subject":      "TEXT NOT NULL DEFAULT ''",
        "raw_sha256":   "TEXT NOT NULL DEFAULT ''",
        "status":       "TEXT NOT NULL DEFAULT ''",      # parsed | unrecognized | ignored
        "kind":         "TEXT NOT NULL DEFAULT ''",      # recognizer's message kind
        "evidence":     "JSONB NOT NULL DEFAULT '{}'",   # links found, recognizer notes
        "processed_at": "TIMESTAMPTZ NOT NULL DEFAULT now()",
    },
    # Each user's own triage of a shared lead (Bid Leads tab).
    "bid_lead_status": {
        "clerk_user_id": "TEXT NOT NULL",
        "lead_id":       "BIGINT NOT NULL",
        "status":        "TEXT NOT NULL DEFAULT 'new'",  # new | reviewed | interested | not_interested
        "note":          "TEXT NOT NULL DEFAULT ''",
        "updated_at":    "TIMESTAMPTZ NOT NULL DEFAULT now()",
    },
}

_INDEXES = (
    "CREATE UNIQUE INDEX IF NOT EXISTS job_rosters_job_idx ON job_rosters "
    "(clerk_user_id, project, job_number)",
    "CREATE INDEX IF NOT EXISTS runs_user_idx ON runs (clerk_user_id, id DESC)",
    "CREATE INDEX IF NOT EXISTS reviews_user_idx ON reviews (clerk_user_id, id DESC)",
    "CREATE UNIQUE INDEX IF NOT EXISTS reviews_session_idx ON reviews (clerk_user_id, session_key) "
    "WHERE session_key <> ''",
    "CREATE INDEX IF NOT EXISTS orders_user_idx ON orders (clerk_user_id, id DESC)",
    "CREATE UNIQUE INDEX IF NOT EXISTS order_links_token_idx ON order_links (token)",
    "CREATE INDEX IF NOT EXISTS order_links_user_idx ON order_links (clerk_user_id)",
    # Migrated order_links tables get id as a plain BIGSERIAL (the PK cannot be
    # ALTER-ed in); this pins id uniqueness for them. No-op on fresh installs.
    "CREATE UNIQUE INDEX IF NOT EXISTS order_links_id_idx ON order_links (id)",
    "CREATE INDEX IF NOT EXISTS order_files_order_idx ON order_files (order_id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS bid_leads_identity_idx ON bid_leads (agency, bid_number)",
    "CREATE INDEX IF NOT EXISTS bid_leads_due_idx ON bid_leads (due_at)",
    "CREATE INDEX IF NOT EXISTS bid_lead_events_lead_idx ON bid_lead_events (lead_id, id DESC)",
    "CREATE INDEX IF NOT EXISTS bid_lead_runs_source_idx ON bid_lead_runs (source_key, id DESC)",
    "CREATE UNIQUE INDEX IF NOT EXISTS bid_lead_status_idx ON bid_lead_status (clerk_user_id, lead_id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS bid_lead_messages_idx ON bid_lead_messages (source_key, message_id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS bid_lead_sources_idx ON bid_lead_sources (lead_id, source_key)",
    "CREATE UNIQUE INDEX IF NOT EXISTS bid_contractors_key_idx ON bid_contractors (name_key)",
    "CREATE UNIQUE INDEX IF NOT EXISTS bid_lead_contractors_idx ON bid_lead_contractors (lead_id, contractor_id, role)",
)

# One-off idempotent migrations, run after the ADD COLUMN pass. Keep each
# statement safe to re-run on every boot.
_MIGRATIONS = (
    # order_links began life keyed one-row-per-user; named links need several
    # rows per user, so the old primary key has to go (id carries identity now).
    "ALTER TABLE order_links DROP CONSTRAINT IF EXISTS order_links_pkey",
    # Every saved structure gets a stable instance id. Rows that predate it get
    # a deterministic one derived from their own row id: no row is merged,
    # moved or duplicated, and re-running is a no-op.
    "UPDATE runs SET structure_instance_id = 'si-legacy-' || id::text "
    "WHERE structure_instance_id IS NULL OR structure_instance_id = ''",
    "CREATE UNIQUE INDEX IF NOT EXISTS runs_instance_idx ON runs (structure_instance_id) "
    "WHERE structure_instance_id IS NOT NULL",
)


def added_column_ddl(ddl: str) -> str:
    """The DDL for ALTER-ing a manifest column into an existing table.

    PRIMARY KEY must be stripped: the table may already have one (Postgres
    forbids a second), and one failing ALTER rolls back the whole init
    transaction — which is how the order_links PK move (clerk_user_id → id)
    briefly took every new column down with it in production. Fresh installs
    still get the real PK from CREATE TABLE.
    """
    return ddl.replace(" PRIMARY KEY", "")


def init_db() -> None:
    """Create missing tables, then add any missing columns to existing ones.

    Idempotent and boot-safe: a column added to TABLES reaches production on
    the next deploy's startup (ADD COLUMN IF NOT EXISTS no-ops when present).
    No-op when no database is configured.
    """
    if not HAS_DB:
        return
    with _conn() as c, c.cursor() as cur:
        for table, cols in TABLES.items():
            body = ", ".join(f'"{name}" {ddl}' for name, ddl in cols.items())
            cur.execute(f"CREATE TABLE IF NOT EXISTS {table} ({body})")
            for name, ddl in cols.items():
                cur.execute(
                    f'ALTER TABLE {table} ADD COLUMN IF NOT EXISTS "{name}" '
                    + added_column_ddl(ddl)
                )
        for stmt in _INDEXES:
            cur.execute(stmt)
        for stmt in _MIGRATIONS:
            cur.execute(stmt)


def ping() -> bool:
    """Lightweight DB reachability probe for the readiness check.

    Returns True if a trivial query succeeds (or no DB is configured), False on
    any connection/query error, so a dead Neon does not read as healthy.
    """
    if not HAS_DB:
        return True
    try:
        with _conn() as c, c.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        return True
    except Exception as exc:
        log.warning("DB ping failed: %s", exc)
        return False


# Plans considered to grant access for their tier. Anything else => free.
_ACTIVE_STATUSES = ("active", "trialing")


def get_plan(user_id: str) -> str:
    """Return the user's current plan ('free' by default). Server-trusted."""
    if not HAS_DB or not user_id:
        return "free"
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            "SELECT plan, status FROM subscriptions WHERE clerk_user_id = %s",
            (user_id,),
        )
        row = cur.fetchone()
    if not row:
        return "free"
    plan, status = row
    if status not in _ACTIVE_STATUSES:
        return "free"
    return plan or "free"


def set_plan(
    user_id: str,
    plan: str,
    status: str = "active",
    stripe_customer_id: Optional[str] = None,
    stripe_subscription_id: Optional[str] = None,
    current_period_end=None,
) -> None:
    """Upsert a user's subscription. Called by the Stripe webhook (and admin/test)."""
    if not HAS_DB:
        raise RuntimeError("No database configured")
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """
            INSERT INTO subscriptions (clerk_user_id, stripe_customer_id,
                stripe_subscription_id, plan, status, current_period_end, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, now())
            ON CONFLICT (clerk_user_id) DO UPDATE SET
                stripe_customer_id     = COALESCE(EXCLUDED.stripe_customer_id, subscriptions.stripe_customer_id),
                stripe_subscription_id = COALESCE(EXCLUDED.stripe_subscription_id, subscriptions.stripe_subscription_id),
                plan                   = EXCLUDED.plan,
                status                 = EXCLUDED.status,
                current_period_end     = EXCLUDED.current_period_end,
                updated_at             = now()
            """,
            (user_id, stripe_customer_id, stripe_subscription_id, plan, status, current_period_end),
        )


# ── Per-user job history (replaces the single-user SQLite store on the server) ─

class AmbiguousStructure(ValueError):
    """A save names a job that holds several instances of one template, and
    does not say which one it means. Refused rather than guessed."""


def new_instance_id() -> str:
    import uuid
    return "si_" + uuid.uuid4().hex


_RUN_COLS = ("id", "created_at", "template", "project", "job_number", "detailer",
             "mark_count", "total_bars", "total_weight_lb", "structure_instance_id",
             "structure_label", "bid_item", "sub_code", "duplicated_from", "unit", "saved_by")


def job_unit(job_info) -> str | None:
    """The Unit a save carries (shared by the Postgres and SQLite stores).

    None when the request has no "Unit" key at all, so an update keeps the
    stored value (COALESCE) instead of blanking it; "" when the user cleared
    it. Stored as typed: clean_unit runs on output, not here.
    """
    unit = (job_info or {}).get("Unit")
    return None if unit is None else str(unit)


def pick_saved_row(candidates, run_id):
    """Which saved row a save updates (shared by the Postgres and SQLite stores).

    `candidates` are (id, duplicated_from) rows matching (template, project,
    job #), newest first. While a job holds one instance per template the
    legacy rule stands exactly: the newest match is updated, `run_id` is not
    consulted. Once an extra instance has been added explicitly, only the row
    the workspace was opened from (`run_id`) may be updated; anything else is
    ambiguous and refused. Returns a row id or None (insert).
    """
    if not candidates:
        return None
    if not any(dup for _id, dup in candidates):
        return int(candidates[0][0])
    ids = [int(i) for i, _dup in candidates]
    if run_id is not None and int(run_id) in ids:
        return int(run_id)
    raise AmbiguousStructure(
        f"This job has {len(ids)} saved structures of this type; open the one you are editing "
        "from Saved Jobs so the save cannot land on the wrong one")


def save_run(user_id, template, inputs, job_info, mark_count, total_bars, total_weight_lb,
             match_templates=None, source_run_id=None, run_id=None,
             new_instance_from=None, by_unit=False) -> int:
    """Upsert keyed on (user, template, project, job #) — see api/history.py.

    Autosave fires on every Generate; same job updates its entry (and bumps
    created_at so it floats to the top of recents), new job inserts.
    `match_templates` adds retired display names so legacy rows are updated in
    place (renamed to `template`) instead of duplicated. `run_id` (the saved
    row the workspace came from) only matters once a job holds explicitly added
    extra instances of the template (see pick_saved_row).

    `new_instance_from` (a saved row of this same job) adds a NEW instance
    holding exactly these inputs in one INSERT: it either lands whole or not at
    all, and no existing row (nor its approval) is touched.

    `by_unit` (the job declares units, api/job_units.py) replaces the upsert
    key for a save that carries a Unit: it may only update a row of that same
    unit, and starts a new instance otherwise (job_units.pick_unit_row).
    """
    actor = user_id or ""
    user_id = scope_owner(user_id)
    from psycopg2.extras import Json
    ji = job_info or {}
    project, job_no, detailer = ji.get("Project", ""), ji.get("Job #", ""), ji.get("Detailer", "")
    unit = job_unit(ji)
    names = list(dict.fromkeys([template] + list(match_templates or [])))
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """SELECT id, duplicated_from FROM runs
               WHERE clerk_user_id = %s AND template = ANY(%s) AND project = %s AND job_number = %s
               ORDER BY id DESC""",
            (user_id, names, project, job_no),
        )
        candidates = cur.fetchall()
        if new_instance_from is not None:
            cur.execute(
                """SELECT structure_instance_id FROM runs
                   WHERE id = %s AND clerk_user_id = %s AND template = ANY(%s)
                     AND project = %s AND job_number = %s""",
                (int(new_instance_from), user_id, names, project, job_no),
            )
            origin = cur.fetchone()
            if origin is None:
                raise AmbiguousStructure("The structure to add an instance of is not in this job")
            cur.execute(
                """INSERT INTO runs (clerk_user_id, template, project, job_number, detailer, saved_by,
                       inputs, mark_count, total_bars, total_weight_lb, source_run_id,
                       structure_instance_id, duplicated_from, unit)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (user_id, template, project, job_no, detailer, actor, Json(inputs or {}),
                 int(mark_count), int(total_bars), float(total_weight_lb), source_run_id,
                 new_instance_id(), origin[0], unit or ""),
            )
            return int(cur.fetchone()[0])
        if by_unit and unit is not None:
            from api.job_units import pick_unit_row
            cur.execute(
                """SELECT id, structure_instance_id, COALESCE(unit, '') FROM runs
                   WHERE clerk_user_id = %s AND template = ANY(%s) AND project = %s AND job_number = %s
                   ORDER BY id DESC""",
                (user_id, names, project, job_no),
            )
            action, ref = pick_unit_row(cur.fetchall(), run_id, unit)
            if action == "insert":
                cur.execute(
                    """INSERT INTO runs (clerk_user_id, template, project, job_number, detailer, saved_by,
                           inputs, mark_count, total_bars, total_weight_lb, source_run_id,
                           structure_instance_id, duplicated_from, unit)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                    (user_id, template, project, job_no, detailer, actor, Json(inputs or {}),
                     int(mark_count), int(total_bars), float(total_weight_lb), source_run_id,
                     new_instance_id(), ref, unit),
                )
                return int(cur.fetchone()[0])
            target = ref
        else:
            target = pick_saved_row(candidates, run_id)
        if target is not None:
            cur.execute(
                """UPDATE runs SET created_at = now(), template = %s, detailer = %s, saved_by = %s, inputs = %s,
                       mark_count = %s, total_bars = %s, total_weight_lb = %s,
                       source_run_id = COALESCE(%s, source_run_id),
                       unit = COALESCE(%s, unit)
                   WHERE id = %s AND clerk_user_id = %s""",
                (template, detailer, actor, Json(inputs or {}), int(mark_count), int(total_bars),
                 float(total_weight_lb), source_run_id, unit, target, user_id),
            )
            return target
        cur.execute(
            """INSERT INTO runs (clerk_user_id, template, project, job_number, detailer, saved_by,
                   inputs, mark_count, total_bars, total_weight_lb, source_run_id,
                   structure_instance_id, unit)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (user_id, template, project, job_no, detailer, actor, Json(inputs or {}),
             int(mark_count), int(total_bars), float(total_weight_lb), source_run_id,
             new_instance_id(), unit or ""),
        )
        return int(cur.fetchone()[0])


def set_approved(user_id, run_id, approved_id) -> None:
    """Point a saved structure at its latest detailer approval."""
    user_id = scope_owner(user_id)
    with _conn() as c, c.cursor() as cur:
        cur.execute("UPDATE runs SET approved_id = %s WHERE id = %s AND clerk_user_id = %s",
                    (approved_id, int(run_id), user_id))


def list_runs(user_id, limit: int = 200):
    user_id = scope_owner(user_id)
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            # created_at first so an upserted old row floats to the top.
            """SELECT id, to_char(created_at, 'YYYY-MM-DD HH24:MI'), template, project,
                      job_number, detailer, mark_count, total_bars, total_weight_lb,
                      structure_instance_id, structure_label, bid_item, sub_code, duplicated_from,
                      COALESCE(unit, ''), COALESCE(saved_by, '')
               FROM runs WHERE clerk_user_id = %s
               ORDER BY created_at DESC, id DESC LIMIT %s""",
            (user_id, limit),
        )
        return [dict(zip(_RUN_COLS, r)) for r in cur.fetchall()]


def load_run(user_id, run_id):
    user_id = scope_owner(user_id)
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """SELECT id, to_char(created_at, 'YYYY-MM-DD HH24:MI'), template, project,
                      job_number, detailer, inputs, mark_count, total_bars, total_weight_lb,
                      source_run_id, approved_id, structure_instance_id, structure_label,
                      bid_item, sub_code, duplicated_from, unit,
                      COALESCE(saved_by, '')
               FROM runs WHERE id = %s AND clerk_user_id = %s""",
            (run_id, user_id),
        )
        row = cur.fetchone()
    if row is None:
        return None
    inputs = row[6]
    if isinstance(inputs, str):
        inputs = json.loads(inputs or "{}")
    return {
        "id": row[0], "created_at": row[1], "template": row[2],
        "job_info": {"Project": row[3], "Job #": row[4], "Detailer": row[5],
                     "Unit": row[17] or ""},
        "inputs": inputs or {},
        "mark_count": row[7], "total_bars": row[8], "total_weight_lb": row[9],
        "source_run_id": row[10], "approved_id": row[11],
        "structure_instance_id": row[12], "structure_label": row[13] or "",
        "bid_item": row[14] or "", "sub_code": row[15] or "", "duplicated_from": row[16],
        "saved_by": row[18] or "",
    }


def set_structure_meta(user_id, run_id, label, bid_item, sub_code) -> bool:
    """Edit the job-package labels only; inputs, rows and approval are untouched."""
    user_id = scope_owner(user_id)
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """UPDATE runs SET structure_label = %s, bid_item = %s, sub_code = %s
               WHERE id = %s AND clerk_user_id = %s""",
            (label, bid_item, sub_code, int(run_id), user_id),
        )
        return cur.rowcount > 0


def assign_job(user_id, run_id, project, job_number) -> bool:
    """Give an unnamed saved structure its Project and Job #. Only a run with
    neither set changes, so a structure is never moved from one job to another
    (and never out of a unit list); inputs, rows and approval are untouched."""
    user_id = scope_owner(user_id)
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """UPDATE runs SET project = %s, job_number = %s
               WHERE id = %s AND clerk_user_id = %s
                 AND COALESCE(project, '') = '' AND COALESCE(job_number, '') = ''""",
            (project, job_number, int(run_id), user_id),
        )
        return cur.rowcount > 0


def duplicate_run(user_id, run_id):
    """Add another instance of a saved structure to the same job: same template,
    inputs and job, a new instance id, no approval (it must be reviewed and
    approved as its own structure). Returns the new row id, or None."""
    user_id = scope_owner(user_id)
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """INSERT INTO runs (clerk_user_id, template, project, job_number, detailer, inputs,
                   mark_count, total_bars, total_weight_lb, source_run_id,
                   structure_instance_id, duplicated_from, structure_label, bid_item, sub_code,
                   unit)
               SELECT clerk_user_id, template, project, job_number, detailer, inputs,
                   mark_count, total_bars, total_weight_lb, source_run_id,
                   %s, structure_instance_id, '', '', '', unit
               FROM runs WHERE id = %s AND clerk_user_id = %s RETURNING id""",
            (new_instance_id(), int(run_id), user_id),
        )
        row = cur.fetchone()
        return int(row[0]) if row else None


def delete_run(user_id, run_id) -> bool:
    """Delete the caller's run only if it carries no approval, in one statement.

    The approval condition lives in the DELETE itself so a structure approved
    between the endpoint's check and this call is never removed (TOCTOU).
    Returns True when a row was deleted.
    """
    user_id = scope_owner(user_id)
    with _conn() as c, c.cursor() as cur:
        cur.execute("DELETE FROM runs WHERE id = %s AND clerk_user_id = %s"
                    " AND COALESCE(approved_id, '') = ''", (run_id, user_id))
        return cur.rowcount > 0


# ── Correction reviews (Dane's barlist corrections, classic + PRO) ────────────
# One row per review session: the job reference plus every corrected bar as a
# (original, corrected, note) record. This is the correction flywheel's store —
# read it to fix engine rules (classic) or grade extraction quality (PRO).

def save_review(user_id, review: dict, review_id=None) -> int:
    """Insert a correction review, or update one the caller already owns.

    `review` is the normalized dict from api.main._review_to_store. When
    `review_id` names a row this user owns it is updated in place (a re-save
    from the same review session); otherwise a new row is inserted.
    """
    user_id = scope_owner(user_id)
    from psycopg2.extras import Json
    ji = review.get("job_info") or {}
    rows = review.get("rows") or []
    vals = (
        review.get("source", "classic"), review.get("template", ""),
        ji.get("Project", ""), ji.get("Job #", ""), ji.get("Detailer", ""),
        review.get("pro_job_id", ""), Json(review.get("inputs") or {}),
        review.get("overall_note", ""), Json(rows),
        int(review.get("row_count", 0)), len(rows),
    )
    session_key = (review.get("session_key") or "").strip()
    run_id = review.get("source_run_id") or ""
    with _conn() as c, c.cursor() as cur:
        if session_key:
            # Idempotent session upsert (mirrors api/history.py).
            cur.execute(
                "SELECT id FROM reviews WHERE clerk_user_id = %s AND session_key = %s",
                (user_id, session_key),
            )
            hit = cur.fetchone()
            if hit is not None:
                review_id = int(hit[0])
        if review_id is not None:
            # Re-save replaces rows wholesale; carry triage over from the old
            # rows so 'Update review' can't wipe the week's curation work.
            cur.execute(
                "SELECT rows FROM reviews WHERE id = %s AND clerk_user_id = %s",
                (int(review_id), user_id),
            )
            old = cur.fetchone()
            if old is not None:
                from api.feedback import carry_curation
                old_rows = old[0]
                if isinstance(old_rows, str):
                    old_rows = json.loads(old_rows or "[]")
                rows = carry_curation(old_rows or [], rows)
                vals = vals[:8] + (Json(rows),) + vals[9:]
            cur.execute(
                """UPDATE reviews SET updated_at = now(), source = %s, template = %s,
                       project = %s, job_number = %s, detailer = %s, pro_job_id = %s,
                       inputs = %s, overall_note = %s, rows = %s,
                       row_count = %s, correction_count = %s
                   WHERE id = %s AND clerk_user_id = %s""",
                (*vals, int(review_id), user_id),
            )
            if cur.rowcount:
                if session_key:
                    cur.execute(
                        """UPDATE reviews SET session_key = %s, source_run_id = %s
                           WHERE id = %s AND clerk_user_id = %s AND session_key = ''""",
                        (session_key, run_id, int(review_id), user_id),
                    )
                return int(review_id)
        cur.execute(
            """INSERT INTO reviews (clerk_user_id, source, template, project, job_number,
                   detailer, pro_job_id, inputs, overall_note, rows, row_count, correction_count,
                   session_key, source_run_id)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (user_id, *vals, session_key, run_id),
        )
        return int(cur.fetchone()[0])


def list_reviews(user_id, limit: int = 200):
    user_id = scope_owner(user_id)
    cols = ["id", "created_at", "source", "template", "project", "job_number",
            "detailer", "row_count", "correction_count", "overall_note"]
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """SELECT id, to_char(updated_at, 'YYYY-MM-DD HH24:MI'), source, template,
                      project, job_number, detailer, row_count, correction_count, overall_note
               FROM reviews WHERE clerk_user_id = %s
               ORDER BY updated_at DESC, id DESC LIMIT %s""",
            (user_id, limit),
        )
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def load_review(user_id, review_id):
    user_id = scope_owner(user_id)
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """SELECT id, to_char(updated_at, 'YYYY-MM-DD HH24:MI'), source, template,
                      project, job_number, detailer, pro_job_id, inputs, overall_note,
                      rows, row_count, correction_count
               FROM reviews WHERE id = %s AND clerk_user_id = %s""",
            (review_id, user_id),
        )
        row = cur.fetchone()
    if row is None:
        return None
    inputs, rows = row[8], row[10]
    if isinstance(inputs, str):
        inputs = json.loads(inputs or "{}")
    if isinstance(rows, str):
        rows = json.loads(rows or "[]")
    return {
        "id": row[0], "created_at": row[1], "source": row[2], "template": row[3],
        "job_info": {"Project": row[4], "Job #": row[5], "Detailer": row[6]},
        "pro_job_id": row[7], "inputs": inputs or {}, "overall_note": row[9],
        "rows": rows or [], "row_count": row[11], "correction_count": row[12],
    }


def delete_review(user_id, review_id) -> None:
    user_id = scope_owner(user_id)
    with _conn() as c, c.cursor() as cur:
        cur.execute("DELETE FROM reviews WHERE id = %s AND clerk_user_id = %s",
                    (review_id, user_id))


# ── Feedback flywheel (api/feedback.py) ──────────────────────────────────────
# Full reviews (with rows) for flattening into corrections, and a rows-only
# writer for triage updates. Triage must NOT bump updated_at — curating the
# backlog shouldn't reorder the correction log.

def list_reviews_full(user_id, limit: int = 200):
    user_id = scope_owner(user_id)
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """SELECT id, to_char(updated_at, 'YYYY-MM-DD HH24:MI'), source, template,
                      project, job_number, detailer, overall_note, rows, source_run_id
               FROM reviews WHERE clerk_user_id = %s
               ORDER BY updated_at DESC, id DESC LIMIT %s""",
            (user_id, limit),
        )
        out = []
        for r in cur.fetchall():
            rows = r[8]
            if isinstance(rows, str):
                rows = json.loads(rows or "[]")
            out.append({
                "id": r[0], "created_at": r[1], "source": r[2], "template": r[3],
                "job_info": {"Project": r[4], "Job #": r[5], "Detailer": r[6]},
                "overall_note": r[7], "rows": rows or [],
                "source_run_id": r[9] or "",
            })
        return out


def update_review_rows(user_id, review_id, rows) -> bool:
    user_id = scope_owner(user_id)
    from psycopg2.extras import Json
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            "UPDATE reviews SET rows = %s WHERE id = %s AND clerk_user_id = %s",
            (Json(rows), int(review_id), user_id),
        )
        return bool(cur.rowcount)


# ── Contractor orders (public order link → in-app inbox, api/orders.py) ──────

def list_order_links(user_id):
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """SELECT id, token, label, to_char(created_at, 'YYYY-MM-DD')
               FROM order_links WHERE clerk_user_id = %s ORDER BY id""",
            (user_id,),
        )
        return [{"id": r[0], "token": r[1], "label": r[2] or "", "created_at": r[3]}
                for r in cur.fetchall()]


def create_order_link(user_id, token: str, label: str) -> None:
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            "INSERT INTO order_links (clerk_user_id, token, label) VALUES (%s, %s, %s)",
            (user_id, token, label),
        )


def delete_order_link(user_id, link_id) -> bool:
    with _conn() as c, c.cursor() as cur:
        cur.execute("DELETE FROM order_links WHERE id = %s AND clerk_user_id = %s",
                    (link_id, user_id))
        return bool(cur.rowcount)


def find_order_link(token: str):
    """(owner_user_id, label) or None."""
    with _conn() as c, c.cursor() as cur:
        cur.execute("SELECT clerk_user_id, COALESCE(label, '') FROM order_links WHERE token = %s",
                    (token,))
        row = cur.fetchone()
    return (row[0], row[1]) if row else None


def save_order(user_id, order: dict) -> int:
    from psycopg2.extras import Json
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """INSERT INTO orders (clerk_user_id, template, inputs, contact_name,
                   company, email, phone, project, notes, needed_by, caltrans_year,
                   link_label, total_weight_lb, total_bars, mark_count)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               RETURNING id""",
            (user_id, order["template"], Json(order.get("inputs") or {}),
             order.get("contact_name", ""), order.get("company", ""),
             order.get("email", ""), order.get("phone", ""),
             order.get("project", ""), order.get("notes", ""),
             order.get("needed_by", ""), order.get("caltrans_year", ""),
             order.get("link_label", ""),
             float(order.get("total_weight_lb", 0)),
             int(order.get("total_bars", 0)), int(order.get("mark_count", 0))),
        )
        return int(cur.fetchone()[0])


_ORDER_LIST_COLS = ["id", "created_at", "status", "template", "contact_name",
                    "company", "email", "phone", "project", "needed_by",
                    "caltrans_year", "link_label", "total_weight_lb", "total_bars",
                    "mark_count", "files"]


def list_orders(user_id, limit: int = 200):
    # Attachment metadata rides along (never the bytes) so the inbox can show
    # download chips without a per-row fetch.
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """SELECT o.id, to_char(o.created_at, 'YYYY-MM-DD HH24:MI'), o.status,
                      o.template, o.contact_name, o.company, o.email, o.phone, o.project,
                      COALESCE(o.needed_by, ''), COALESCE(o.caltrans_year, ''),
                      COALESCE(o.link_label, ''),
                      o.total_weight_lb, o.total_bars, o.mark_count,
                      COALESCE(json_agg(json_build_object(
                          'id', f.id, 'filename', f.filename, 'size_bytes', f.size_bytes)
                          ORDER BY f.id) FILTER (WHERE f.id IS NOT NULL), '[]')
               FROM orders o
               LEFT JOIN order_files f
                 ON f.order_id = o.id AND f.clerk_user_id = o.clerk_user_id
               WHERE o.clerk_user_id = %s
               GROUP BY o.id
               ORDER BY o.id DESC LIMIT %s""",
            (user_id, limit),
        )
        out = []
        for r in cur.fetchall():
            row = dict(zip(_ORDER_LIST_COLS, r))
            if isinstance(row["files"], str):
                row["files"] = json.loads(row["files"] or "[]")
            out.append(row)
        return out


def load_order(user_id, order_id):
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """SELECT id, to_char(created_at, 'YYYY-MM-DD HH24:MI'), status, template,
                      inputs, contact_name, company, email, phone, project, notes,
                      COALESCE(needed_by, ''), COALESCE(caltrans_year, ''),
                      COALESCE(link_label, ''),
                      total_weight_lb, total_bars, mark_count
               FROM orders WHERE id = %s AND clerk_user_id = %s""",
            (order_id, user_id),
        )
        row = cur.fetchone()
    if row is None:
        return None
    inputs = row[4]
    if isinstance(inputs, str):
        inputs = json.loads(inputs or "{}")
    return {
        "id": row[0], "created_at": row[1], "status": row[2], "template": row[3],
        "inputs": inputs or {}, "contact_name": row[5], "company": row[6],
        "email": row[7], "phone": row[8], "project": row[9], "notes": row[10],
        "needed_by": row[11], "caltrans_year": row[12], "link_label": row[13],
        "total_weight_lb": row[14], "total_bars": row[15], "mark_count": row[16],
    }


def set_order_status(user_id, order_id, status: str) -> bool:
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            "UPDATE orders SET status = %s WHERE id = %s AND clerk_user_id = %s",
            (status, order_id, user_id),
        )
        return bool(cur.rowcount)


def delete_order(user_id, order_id) -> None:
    with _conn() as c, c.cursor() as cur:
        cur.execute("DELETE FROM order_files WHERE order_id = %s AND clerk_user_id = %s",
                    (order_id, user_id))
        cur.execute("DELETE FROM orders WHERE id = %s AND clerk_user_id = %s",
                    (order_id, user_id))


def save_order_files(user_id, order_id, files) -> None:
    """files: [{filename, content_type, data: bytes}] — validated upstream."""
    with _conn() as c, c.cursor() as cur:
        for f in files:
            cur.execute(
                """INSERT INTO order_files (clerk_user_id, order_id, filename,
                       content_type, size_bytes, data)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (user_id, order_id, f["filename"], f["content_type"],
                 len(f["data"]), f["data"]),
            )


def list_order_files(user_id, order_id):
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """SELECT id, filename, size_bytes FROM order_files
               WHERE order_id = %s AND clerk_user_id = %s ORDER BY id""",
            (order_id, user_id),
        )
        return [{"id": r[0], "filename": r[1], "size_bytes": r[2]} for r in cur.fetchall()]


def load_order_file(user_id, file_id):
    """(filename, content_type, bytes) or None."""
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            """SELECT filename, content_type, data FROM order_files
               WHERE id = %s AND clerk_user_id = %s""",
            (file_id, user_id),
        )
        row = cur.fetchone()
    if row is None:
        return None
    return row[0], row[1], bytes(row[2] or b"")


# ── Stripe subscription sync helpers ──────────────────────────────────────────

def get_subscription(user_id):
    """Return {plan, status, stripe_customer_id, stripe_subscription_id} or None."""
    if not HAS_DB or not user_id:
        return None
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            "SELECT plan, status, stripe_customer_id, stripe_subscription_id "
            "FROM subscriptions WHERE clerk_user_id = %s",
            (user_id,),
        )
        row = cur.fetchone()
    if not row:
        return None
    return {"plan": row[0], "status": row[1],
            "stripe_customer_id": row[2], "stripe_subscription_id": row[3]}


def set_subscription_by_customer(customer_id, plan, status, current_period_end=None) -> None:
    """Update a row's plan/status by Stripe customer id (used by subscription events)."""
    if not HAS_DB or not customer_id:
        return
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            "UPDATE subscriptions SET plan = %s, status = %s, current_period_end = %s, "
            "updated_at = now() WHERE stripe_customer_id = %s",
            (plan, status, current_period_end, customer_id),
        )


# ── AR model shares ──────────────────────────────────────────────────────────
# The share token maps to a (template, inputs) recipe; bytes are rebuilt on
# demand (api/main.py). Rows expire by age at read time + an opportunistic
# prune on write, so no background job is needed.

def save_model_share(token: str, template: str, inputs: dict,
                     max_age_s: int) -> None:
    """Persist a share recipe; prunes expired rows while it is here."""
    if not HAS_DB:
        return
    from psycopg2.extras import Json
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            "DELETE FROM model_shares WHERE created_at < now() - (%s * interval '1 second')",
            (int(max_age_s),),
        )
        cur.execute(
            "INSERT INTO model_shares (token, template, inputs) VALUES (%s, %s, %s) "
            "ON CONFLICT (token) DO NOTHING",
            (token, template, Json(inputs or {})),
        )


def get_model_share(token: str, max_age_s: int):
    """(template, inputs) for a live share token, else None."""
    if not HAS_DB:
        return None
    with _conn() as c, c.cursor() as cur:
        cur.execute(
            "SELECT template, inputs FROM model_shares "
            "WHERE token = %s AND created_at >= now() - (%s * interval '1 second')",
            (token, int(max_age_s)),
        )
        row = cur.fetchone()
    return (row[0], row[1] or {}) if row else None
