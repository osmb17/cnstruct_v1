"""store.save() against a real Postgres. Skipped unless LEADS_TEST_DATABASE_URL
points at a THROWAWAY database (tables are dropped and recreated)."""
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from leads.schema import Bid

DSN = os.environ.get("LEADS_TEST_DATABASE_URL", "").strip()
pytestmark = pytest.mark.skipif(not DSN, reason="LEADS_TEST_DATABASE_URL not set")

PT = ZoneInfo("America/Los_Angeles")
DUE = datetime(2026, 11, 4, 14, 0, tzinfo=PT)


@pytest.fixture
def conn(monkeypatch):
    from api import db
    from leads import store
    monkeypatch.setattr(db, "DATABASE_URL", DSN)
    monkeypatch.setattr(db, "HAS_DB", True)
    monkeypatch.setattr(db, "_pool", None)
    c = store.connect(DSN)
    with c.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS bid_leads, bid_lead_events, bid_lead_runs, bid_lead_status")
    c.commit()
    store.ensure_schema()
    yield c
    c.close()
    if db._pool is not None:
        db._pool.closeall()


def _bid(**kw):
    base = dict(agency="goleta", bid_number="PW 25-90", title="Storm Drain Repair",
                detail_url="https://example.invalid/d/1", source_url="https://example.invalid/api",
                due_at=DUE, due_text="11/04/2026 02:00 PM", status="Bidding",
                documents=[{"name": "Specs", "url": "u1"}], raw={"k": "v"})
    base.update(kw)
    return Bid(**base)


def _events(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT kind FROM bid_lead_events ORDER BY id")
        return [r[0] for r in cur.fetchall()]


def test_lifecycle_dedupes_and_tracks_changes(conn):
    from leads import store
    assert store.save(conn, _bid()).action == "insert"
    assert store.save(conn, _bid(bid_number=" pw 25-90 ")).action == "touch"   # same identity
    assert store.save(conn, _bid(due_at=DUE + timedelta(days=6))).event_kind == "due_date"
    docs = [{"name": "Specs", "url": "u1"}, {"name": "Addendum 1", "url": "u2"}]
    assert store.save(conn, _bid(due_at=DUE + timedelta(days=6), documents=docs)).event_kind == "addendum"
    assert store.save(conn, _bid(due_at=DUE + timedelta(days=6), documents=docs,
                                 status="Closed")).event_kind == "status"
    conn.commit()

    with conn.cursor() as cur:
        cur.execute("SELECT count(*), max(due_at), max(due_text), max(source_url), max(status) "
                    "FROM bid_leads")
        n, due_at, due_text, source_url, status = cur.fetchone()
    assert n == 1
    assert due_at == DUE + timedelta(days=6)          # timezone-aware round trip
    assert due_text == "11/04/2026 02:00 PM"
    assert source_url == "https://example.invalid/api"
    assert status == "Closed"
    assert _events(conn) == ["new", "due_date", "addendum", "status"]


def test_db_utc_readback_is_not_a_change(conn):
    from leads import store
    store.save(conn, _bid())
    with conn.cursor() as cur:   # force the fingerprint path off so diff() decides
        cur.execute("UPDATE bid_leads SET fingerprint = 'stale'")
    assert store.save(conn, _bid()).action == "touch"


def test_run_log_feeds_last_good_count(conn):
    from leads import store
    assert store.last_good_count(conn, "goleta") is None
    store.record_run(conn, "goleta", 12, "", {"insert": 12})
    store.record_run(conn, "goleta", 0, "TimeoutError: x", {})
    assert store.last_good_count(conn, "goleta") == 12


def test_worker_isolates_a_failing_source_and_alerts(conn, monkeypatch):
    """A source that raises mid-run is rolled back and alerted; the run log
    remembers the last good count so a later empty result alerts too."""
    from leads import worker
    from leads.adapters import base

    class Stub(base.Adapter):
        platform = "planetbids"
        bids: list = []
        fail = False

        def fetch(self, source):
            return []

        def parse(self, source, response):
            return []

        def normalize(self, source, record, response):
            raise AssertionError

        def collect(self, source):
            if Stub.fail:
                raise RuntimeError("layout changed")
            return list(Stub.bids)

    monkeypatch.setattr(worker, "ADAPTERS", {"planetbids": Stub})
    monkeypatch.setenv("DATABASE_URL", DSN)

    Stub.bids = [_bid(agency="goleta"), _bid(agency="goleta", bid_number="PW 26-1")]
    assert worker.run(False, False, "goleta") == 0

    Stub.fail = True
    assert worker.run(False, False, "goleta") == 1          # error alert

    Stub.fail, Stub.bids = False, []
    assert worker.run(False, False, "goleta") == 1          # zero_results vs last good 2

    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM bid_leads")
        assert cur.fetchone()[0] == 2
        cur.execute("SELECT listing_count, error <> '' FROM bid_lead_runs ORDER BY id")
        assert cur.fetchall() == [(2, False), (0, True), (0, False)]


def test_not_observed_fields_keep_stored_values(conn):
    """A run that skipped a bid's detail page changes status but keeps the
    stored description and documents."""
    from leads import store
    full = _bid(description="Scope text", documents=[{"name": "Specs", "url": "u1"}])
    assert store.save(conn, full).action == "insert"
    partial = _bid(status="Closed", description="", documents=[],
                   not_observed=("description", "prebid_info", "est_value", "documents"))
    plan = store.save(conn, partial)
    assert (plan.event_kind, set(plan.changes)) == ("status", {"status"})
    assert store.save(conn, partial).action == "touch"
    conn.commit()
    with conn.cursor() as cur:
        cur.execute("SELECT status, description, documents::text FROM bid_leads")
        status, desc, docs = cur.fetchone()
    assert (status, desc) == ("Closed", "Scope text")
    assert "u1" in docs


def test_missing_deadline_and_status_keep_stored_values(conn):
    """An email lead without stage/deadline touches the row and keeps both,
    including the verbatim deadline text."""
    from leads import store
    assert store.save(conn, _bid()).action == "insert"
    email = _bid(status="", due_at=None, due_text="", source_url="mailbox:p1",
                 not_observed=("status", "due_at"))
    assert store.save(conn, email).action == "touch"
    assert store.save(conn, _bid(status="", due_at=None, due_text="", title="Renamed",
                                 not_observed=("status", "due_at"))).event_kind == "changed"
    conn.commit()
    with conn.cursor() as cur:
        cur.execute("SELECT status, due_at, due_text, title FROM bid_leads")
        status, due_at, due_text, title = cur.fetchone()
    assert (status, due_at, due_text, title) == ("Bidding", DUE, "11/04/2026 02:00 PM", "Renamed")
    assert _events(conn) == ["new", "changed"]


def test_message_ledger_round_trip(conn):
    from leads import store
    with conn.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS bid_lead_messages")
    conn.commit()
    store.ensure_schema()
    led = store.MessageLedger(conn)
    meta = {"message_id": "m1@example.invalid", "provider_id": "p1", "received_at": DUE,
            "sender": "s@example.invalid", "subject": "Synthetic", "raw_sha256": "0" * 64,
            "evidence": {"bid_links": []}}
    assert led.statuses("planetbids-email", ["m1@example.invalid"]) == {}
    led.record("planetbids-email", meta, "unrecognized", "")
    led.record("planetbids-email", meta, "parsed", "test")        # upsert, no duplicate
    conn.commit()
    assert led.statuses("planetbids-email", ["m1@example.invalid", "x"]) == {"m1@example.invalid": "parsed"}
    assert led.last_recognized_at("planetbids-email") == DUE
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM bid_lead_messages")
        assert cur.fetchone()[0] == 1
