"""store.save() against a real Postgres. Skipped unless LEADS_TEST_DATABASE_URL
points at a THROWAWAY database (tables are dropped and recreated)."""
import os
from datetime import date, datetime, timedelta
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
        cur.execute("DROP TABLE IF EXISTS bid_leads, bid_lead_events, bid_lead_runs, bid_lead_status, "
                    "bid_lead_sources, bid_contractors, bid_lead_contractors")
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


def _caltrans():
    from pathlib import Path
    from datetime import timezone
    from leads import config as cfg
    from leads.adapters.base import RawResponse
    from leads.adapters.caltrans import CCOP_URL, LOOKAHEAD_CSV, CaltransCcopAdapter, CaltransLookaheadAdapter
    fix = Path(__file__).parent / "fixtures" / "caltrans"
    conf, now = cfg.load(), datetime(2026, 10, 21, 13, tzinfo=timezone.utc)
    out = {}
    for cls, key, url, name in ((CaltransLookaheadAdapter, "caltrans-lookahead", LOOKAHEAD_CSV, "lookahead_projectlist_sample.csv"),
                                (CaltransCcopAdapter, "caltrans-ccop", CCOP_URL, "ccop_allprojects_sample.html")):
        a, s = cls(conf), next(x for x in conf.sources if x.key == key)
        r = RawResponse(url, 200, now, "", (fix / name).read_text())
        out[key] = {b.bid_number: b for b in (a.normalize(s, rec, r) for rec in a.parse(s, r))}
    return out


def test_caltrans_sources_reconcile_in_db(conn):
    from leads import store
    src = _caltrans()
    for _ in range(2):                                       # repeated runs
        for key in ("caltrans-lookahead", "caltrans-ccop"):
            for b in src[key].values():
                store.save(conn, b, key)
    conn.commit()
    with conn.cursor() as cur:
        cur.execute("SELECT count(*), count(DISTINCT (agency, bid_number)) FROM bid_leads")
        n, distinct = cur.fetchone()
        cur.execute("SELECT title, status, primary_platform, due_text FROM bid_leads WHERE bid_number = '05-1K451'")
        title, status, primary, due_text = cur.fetchone()
        cur.execute("SELECT source_key, facts->>'expected_advertise_date', facts->>'bid_open_date' "
                    "FROM bid_lead_sources s JOIN bid_leads l ON l.id = s.lead_id "
                    "WHERE l.bid_number = '05-1K451' ORDER BY source_key")
        srcs = cur.fetchall()
        cur.execute("SELECT e.kind FROM bid_lead_events e JOIN bid_leads l ON l.id = e.lead_id "
                    "WHERE l.bid_number = '05-1K451' ORDER BY e.id")
        kinds = [r[0] for r in cur.fetchall()]
    assert n == distinct == 10                               # 7 look-ahead + 4 CCOP, 1 shared
    assert (title, status, primary, due_text) == ("Landscape Planting.", "Advertised", "caltrans-ccop", "2026-11-18")
    assert srcs == [("caltrans-ccop", None, "2026-11-18"), ("caltrans-lookahead", "2026-10-05", None)]
    assert kinds == ["new", "status"]                        # planned -> advertised, then quiet on reruns


def test_date_only_bid_opening_move_in_db(conn):
    from leads import store
    b = _caltrans()["caltrans-ccop"]["05-1K680"]
    store.save(conn, b, "caltrans-ccop")
    moved = Bid(**{**{k: getattr(b, k) for k in b.__dataclass_fields__}, "due_text": "2026-12-02"})
    plan = store.save(conn, moved, "caltrans-ccop")
    conn.commit()
    assert plan.event_kind == "due_date"
    with conn.cursor() as cur:
        cur.execute("SELECT due_text FROM bid_leads WHERE bid_number = '05-1K680'")
        assert cur.fetchone()[0] == "2026-12-02"


def test_contractor_link_round_trip(conn):
    from leads import store
    lead = _caltrans()["caltrans-ccop"]["05-1K680"]
    store.save(conn, lead, "caltrans-ccop")
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM bid_leads WHERE bid_number = '05-1K680'")
        lead_id = cur.fetchone()[0]
    a = store.upsert_contractor(conn, "GRANITE CONSTRUCTION COMPANY", is_customer=True, watchlist=True)
    b = store.upsert_contractor(conn, "Granite Construction, Inc.")       # same company
    assert a == b
    store.link_contractor(conn, lead_id, a, "plan_holder", lead.detail_url,
                          "Listed under Plan Holders on the Caltrans advertisement", source_key="manual")
    store.link_contractor(conn, lead_id, a, "plan_holder", lead.detail_url, "re-checked")   # no duplicate
    conn.commit()
    with conn.cursor() as cur:
        cur.execute("SELECT count(*), max(evidence_text) FROM bid_lead_contractors")
        assert cur.fetchone() == (1, "re-checked")
        cur.execute("SELECT is_customer, watchlist FROM bid_contractors")
        assert cur.fetchone() == (True, True)


def test_review_status_survives_rediscovery_and_transitions(conn):
    """The dashboard lifecycle: decisions are never reset by discovery."""
    from leads import dashboard, store
    from leads.adapters.base import RawResponse
    from leads.adapters.caltrans import CCOP_URL, LOOKAHEAD_CSV, CaltransCcopAdapter, CaltransLookaheadAdapter
    from leads import config as cfg
    from pathlib import Path
    from datetime import timezone
    fix = Path(__file__).parent / "fixtures" / "caltrans"
    conf, now = cfg.load(), datetime(2026, 10, 22, 19, tzinfo=timezone.utc)

    def run(key, cls, url, text):
        a, s = cls(conf), next(x for x in conf.sources if x.key == key)
        r = RawResponse(url, 200, now, "", text)
        for b in (a.normalize(s, rec, r) for rec in a.parse(s, r)):
            store.save(conn, b, key)
        conn.commit()

    csv_text = (fix / "lookahead_projectlist_sample.csv").read_text()
    html = (fix / "ccop_allprojects_sample.html").read_text()
    la = lambda t=csv_text: run("caltrans-lookahead", CaltransLookaheadAdapter, LOOKAHEAD_CSV, t)
    cc = lambda t=html: run("caltrans-ccop", CaltransCcopAdapter, CCOP_URL, t)

    def views(user="dane"):
        return {v["project_id"]: v for v in (dashboard.build(l, conf, today=date(2026, 10, 22))
                                             for l in dashboard.fetch(conn, user))}

    def lead_id(pid):
        return views()[pid]["id"]

    la()                                                     # run 1: planned only
    assert views()["caltrans:05-1K451"]["ad_state"] == "planned"
    assert all(v["review"]["status"] == "new" for v in views().values())
    assert dashboard.set_review(conn, "dane", lead_id("caltrans:05-1K451"), "interested")
    assert dashboard.set_review(conn, "dane", lead_id("caltrans:07-2913A"), "reviewed")
    conn.commit()

    la()                                                     # run 2: identical
    v = views()
    assert len(v) == 7
    assert v["caltrans:05-1K451"]["review"]["status"] == "interested" and not v["caltrans:05-1K451"]["updated_since_review"]

    cc()                                                     # run 3: 05-1K451 advertised
    la(csv_text.replace(",207640,", ",210000,"))             # and 07-2913A's rebar estimate changed
    v = views()
    assert len(v) == 10                                      # 3 new advertised; 05-1K451 reconciled
    adv = v["caltrans:05-1K451"]
    assert (adv["ad_state"], adv["review"]["status"]) == ("advertised", "interested")
    assert adv["updated_since_review"] and "status" in adv["changes_since_review"]
    q = v["caltrans:07-2913A"]
    assert q["review"]["status"] == "reviewed" and q["rebar"]["pounds"] == 210000
    assert q["changes_since_review"] == ["quantity"]

    cc(html.replace('2026-11-18</td> <td data-label="Status"> Advertised </td></tr><tr> <td class="event-id-column" data-label="Project ID"> <a href="https://cdotprod.service-now.com/cc?id=cc_advertisement_details&amp;ad_id=05-1K6804',
                    '2026-12-09</td> <td data-label="Status"> Advertised </td></tr><tr> <td class="event-id-column" data-label="Project ID"> <a href="https://cdotprod.service-now.com/cc?id=cc_advertisement_details&amp;ad_id=05-1K6804'))
    adv = views()["caltrans:05-1K451"]                       # moved bid opening
    assert adv["key_date"]["date"] == "2026-12-09" and adv["review"]["status"] == "interested"
    assert "due_date" in adv["changes_since_review"]

    assert views("someone-else")["caltrans:05-1K451"]["review"]["status"] == "new"   # per user
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM bid_lead_status")
        assert cur.fetchone()[0] == 2                        # discovery never wrote review rows


def test_verified_contractor_shows_on_dashboard(conn):
    from leads import dashboard, store
    lead = _caltrans()["caltrans-ccop"]["05-1K680"]
    store.save(conn, lead, "caltrans-ccop")
    (row,) = dashboard.fetch(conn, "dane")
    cid = store.upsert_contractor(conn, "GRANITE CONSTRUCTION COMPANY", is_customer=True, watchlist=True)
    store.link_contractor(conn, row["id"], cid, "plan_holder", lead.detail_url, "Plan Holders list",
                          date(2026, 10, 12), "manual")
    conn.commit()
    (row,) = dashboard.fetch(conn, "dane")
    v = dashboard.build(row, today=date(2026, 10, 22))
    (c,) = v["contractors"]
    assert (c["name"], c["role_label"], c["relationship"], c["observed_at"]) == \
        ("GRANITE CONSTRUCTION COMPANY", "Plan holder", "Existing customer", "2026-10-12")
    assert v["priority"]["label"] == "High"


def test_posting_link_and_documents_survive_ingestion_and_the_read_model(conn):
    """A->storage->API path for priority A: the agency's own URL and its
    document locators come back out of Postgres intact, and the lead is
    located from the city its title names."""
    from leads import dashboard, store
    detail = "https://vendors.planetbids.com/portal/45299/bo/bo-detail/146575"
    store.save(conn, _bid(
        agency="goleta", bid_number="PW 26-01", title="Storm drain repair in Goleta",
        detail_url=detail, source_url="https://vendors.planetbids.com/portal/45299/bo/bo-search",
        documents=[{"name": "Specifications", "url": "https://example.invalid/specs.pdf"},
                   {"name": "Broken", "url": "/relative/plan.pdf"}],
        raw={"platform": "planetbids", "source_key": "goleta", "facts": {}}), "goleta")
    conn.commit()

    (row,) = dashboard.fetch(conn, "dane")
    view = dashboard.build(row, today=date(2026, 10, 22))
    assert view["links"]["official"]["url"] == detail
    assert view["links"]["official"]["kind"] == "posting"
    assert [d["url"] for d in view["links"]["documents"]] == ["https://example.invalid/specs.pdf"]
    assert view["location"]["label"] == "Goleta, Santa Barbara County"
    assert view["location"]["is_project_site"] is True


def test_a_stored_lead_without_a_link_reports_none_rather_than_a_guess(conn):
    from leads import dashboard, store
    store.save(conn, _bid(agency="goleta", bid_number="PW 26-02", detail_url="https://x.invalid/d",
                          source_url="", documents=[],
                          raw={"platform": "planetbids", "source_key": "goleta", "facts": {}}), "goleta")
    conn.commit()
    with conn.cursor() as cur:               # the portal later publishes a broken link
        cur.execute("UPDATE bid_leads SET detail_url = %s", ("/bo/bo-detail/1",))
    conn.commit()
    (row,) = dashboard.fetch(conn, "dane")
    view = dashboard.build(row, today=date(2026, 10, 22))
    assert view["links"]["official"] is None and view["official_url"] == ""
    assert "not a valid web address" in view["links"]["official_missing_reason"]
