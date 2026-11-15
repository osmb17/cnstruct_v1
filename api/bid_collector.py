"""Daily Bid Search collector, run from inside the API process.

Bid Search only shows what the leads worker last wrote. Nothing ran the worker
on a schedule, so the list went stale (collected 2026-10-22, next 2026-11-15
by hand). This runs it once a day for the sources marked ``verified`` in
leads/config.toml.

Kept away from request handling on purpose:
  * a daemon thread, started only when the Postgres database is configured;
  * every failure is caught and logged, and the worker records its own error
    in bid_lead_runs, so a broken portal never affects the API;
  * a Postgres advisory lock means only one machine collects at a time;
  * ``CNSTRUCT_BIDS_AUTOCOLLECT=0`` turns it off without a deploy.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

log = logging.getLogger("cnstruct.bids.collector")

FRESH_FOR = timedelta(hours=20)       # collect again once the last good run is older than this
RETRY_AFTER = timedelta(hours=3)      # after a failed attempt, wait this long before the next
CHECK_EVERY_S = 30 * 60
FIRST_CHECK_S = 5 * 60                # let the app finish booting and serve traffic first
LOCK_KEY = 7_242_026_1115             # arbitrary, unique to this job

_started = False


def enabled(env=os.environ) -> bool:
    return env.get("CNSTRUCT_BIDS_AUTOCOLLECT", "1").strip().lower() not in {"0", "false", "no", "off"}


def is_due(last_ok: Optional[datetime], last_try: Optional[datetime], now: datetime) -> bool:
    """Collect when the data is older than FRESH_FOR, but not straight after a
    failed attempt (a portal that is down stays down for a while)."""
    if last_ok is not None and now - last_ok < FRESH_FOR:
        return False
    return last_try is None or now - last_try >= RETRY_AFTER


BROWSER_PLATFORMS = frozenset({"planetbids"})     # need a real browser; not in the API image
EMAIL_PLATFORMS = frozenset({"planetbids-email"})


def runnable_keys(conf=None, env=os.environ) -> set[str]:
    """Verified sources this process can actually collect. A portal that needs
    a browser never runs here, and the email source runs only once the bid
    mailbox credentials are configured, so a missing setup is skipped quietly
    and does not log a failed run every day."""
    from leads import config as cfg
    from leads.mailbox import ENV_KEYS
    conf = conf or cfg.get()
    have_mail = all(env.get(k, "").strip() for k in ENV_KEYS)
    return {s.key for s in conf.enabled_sources()
            if s.platform not in BROWSER_PLATFORMS and (s.platform not in EMAIL_PLATFORMS or have_mail)}


def _last_runs(conn) -> tuple[Optional[datetime], Optional[datetime]]:
    with conn.cursor() as cur:
        cur.execute("SELECT max(created_at) FILTER (WHERE error = ''), max(created_at) FROM bid_lead_runs")
        row = cur.fetchone()
    return (row[0], row[1]) if row else (None, None)


def collect_if_due(now: Optional[datetime] = None) -> str:
    """One check. Returns what happened: fresh | busy | ran | alerts."""
    from api import db
    from leads import store, worker
    now = now or datetime.now(timezone.utc)
    store.ensure_schema()
    with db._conn() as c:
        if not is_due(*_last_runs(c), now):
            return "fresh"
        with c.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_KEY,))
            if not cur.fetchone()[0]:
                return "busy"                      # the other machine is collecting
        try:
            if not is_due(*_last_runs(c), now):    # it finished while we waited for the lock
                return "fresh"
            code = worker.run(dry_run=False, include_unverified=False, keys=runnable_keys())
            return "ran" if code == 0 else "alerts"
        finally:
            with c.cursor() as cur:
                cur.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))


def _loop() -> None:
    time.sleep(FIRST_CHECK_S)
    while True:
        try:
            outcome = collect_if_due()
            if outcome != "fresh":
                log.info("bid collector: %s", outcome)
        except Exception:
            log.exception("bid collector check failed")
        time.sleep(CHECK_EVERY_S)


def start() -> bool:
    """Start the daily collector thread once. False when it is off or there is
    no database (local development and tests)."""
    global _started
    from api import db
    if _started or not db.HAS_DB or not enabled():
        return False
    _started = True
    threading.Thread(target=_loop, name="bid-collector", daemon=True).start()
    log.info("bid collector started (verified sources, about once a day)")
    return True
