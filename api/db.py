"""Postgres (Neon) access for the server: entitlements (and, later, per-user data).

Active only when DATABASE_URL is set (the Fly server). Locally it is unset, so
HAS_DB is False, the desktop sidecar keeps using SQLite, and entitlement checks
default to the free tier. psycopg2 is imported lazily so local/dev never needs it.

The `subscriptions` table is the single server-trusted source of truth for a
user's plan. It is written ONLY by the Stripe webhook (never by the client, never
from a JWT claim the client could influence) and read by require_plan().
"""
from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from typing import Optional

log = logging.getLogger("cnstruct.db")

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
HAS_DB = bool(DATABASE_URL)

_pool = None


def _get_pool():
    global _pool
    if _pool is None:
        from psycopg2.pool import SimpleConnectionPool
        _pool = SimpleConnectionPool(1, 8, dsn=DATABASE_URL)
    return _pool


@contextmanager
def _conn():
    pool = _get_pool()
    c = pool.getconn()
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        pool.putconn(c)


_SCHEMA = """
CREATE TABLE IF NOT EXISTS subscriptions (
  clerk_user_id          TEXT PRIMARY KEY,
  stripe_customer_id     TEXT,
  stripe_subscription_id TEXT,
  plan                   TEXT NOT NULL DEFAULT 'free',
  status                 TEXT NOT NULL DEFAULT 'active',
  current_period_end     TIMESTAMPTZ,
  updated_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def init_db() -> None:
    """Create tables if missing. No-op when no database is configured."""
    if not HAS_DB:
        return
    with _conn() as c, c.cursor() as cur:
        cur.execute(_SCHEMA)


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
