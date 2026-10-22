"""Bid Leads: schema/dedupe, change tracking, timestamps, pre-filter, config,
adapter wiring and health alerts. PlanetBids response shapes are tested in
test_planetbids.py against real captured fixtures under fixtures/planetbids/."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from leads import alerts
from leads import config as cfg
from leads.adapters import ADAPTERS
from leads.adapters.base import Adapter, RawResponse
from leads.adapters.planetbids import PlanetBidsAdapter
from leads.prefilter import prefilter
from leads.schema import Bid, classify, diff, normalize_bid_number
from leads.store import plan_write

PT = ZoneInfo("America/Los_Angeles")
DUE = datetime(2026, 11, 4, 14, 0, tzinfo=PT)


def _bid(**kw):
    base = dict(agency="goleta", bid_number="PW 25-90", title="Storm Drain Repair",
                detail_url="https://example.invalid/bo-detail/1",
                due_at=DUE, due_text="11/04/2026 02:00 PM", status="Bidding",
                documents=[{"name": "Specs", "url": "u1"}])
    base.update(kw)
    return Bid(**base)


def _stored(bid, **override):
    row = {"id": 7, "fingerprint": bid.fingerprint(), **bid.tracked()}
    row.update(override)
    return row


# -- identity / dedupe -------------------------------------------------------

def test_bid_number_normalization_is_conservative():
    assert normalize_bid_number("  pw  25-90 ") == "PW 25-90"
    assert normalize_bid_number("PW25-90") != normalize_bid_number("PW 25-90")
    with pytest.raises(ValueError):
        normalize_bid_number("  ")


def test_new_bid_inserts():
    plan = plan_write(None, _bid())
    assert (plan.action, plan.event_kind) == ("insert", "new")


def test_unchanged_bid_only_touches():
    assert plan_write(_stored(_bid()), _bid()).action == "touch"


def test_document_order_does_not_count_as_change():
    a = _bid(documents=[{"name": "A", "url": "u1"}, {"name": "B", "url": "u2"}])
    b = _bid(documents=[{"name": "B", "url": "u2"}, {"name": "A", "url": "u1"}])
    assert plan_write(_stored(a), b).action == "touch"


# -- change tracking ---------------------------------------------------------

def test_new_document_is_an_addendum():
    b = _bid(documents=[{"name": "Specs", "url": "u1"}, {"name": "Addendum 1", "url": "u2"}])
    plan = plan_write(_stored(_bid()), b)
    assert (plan.action, plan.event_kind) == ("update", "addendum")
    assert set(plan.changes) == {"documents"}


def test_status_change_outranks_other_changes():
    b = _bid(status="Closed", due_at=DUE + timedelta(days=6))
    assert classify(diff(_stored(_bid()), b)) == "status"


def test_due_date_move():
    plan = plan_write(_stored(_bid()), _bid(due_at=DUE + timedelta(days=6)))
    assert plan.event_kind == "due_date"


# -- timestamps --------------------------------------------------------------

def test_naive_deadline_is_rejected():
    with pytest.raises(ValueError):
        _bid(due_at=datetime(2026, 11, 4, 14, 0))


def test_same_instant_from_db_in_utc_is_not_a_change():
    """Postgres returns TIMESTAMPTZ in UTC; the scrape is Pacific."""
    stored = _stored(_bid(), due_at=DUE.astimezone(timezone.utc), fingerprint="stale")
    assert plan_write(stored, _bid()).action == "touch"


def test_reformatted_deadline_text_is_not_a_change():
    plan = plan_write(_stored(_bid()), _bid(due_text="Nov 4, 2026 2:00 PM PST"))
    assert plan.action == "touch"


def test_unparsed_deadline_keeps_text():
    b = _bid(due_at=None, due_text="TBD per Addendum 2")
    assert b.due_at is None and b.due_text == "TBD per Addendum 2"


# -- pre-filter --------------------------------------------------------------

@pytest.mark.parametrize("title,desc,expected", [
    ("Box Culvert Replacement at Maria Ygnacio Creek", "", True),
    ("Retaining Wall Repair - Gibraltar Road", "", True),
    ("Police Department Storage Building Re-roof", "", False),
    ("Janitorial Services for City Hall", "", False),
    ("Homelessness Strategic Plan Update", "", False),
    ("Pole lighting upgrade", "Includes cast-in-place concrete foundations", True),
])
def test_prefilter(title, desc, expected):
    assert prefilter(title, desc).passed is expected


# -- config ------------------------------------------------------------------

def test_config_loads_and_sources_resolve_to_adapters():
    conf = cfg.load()
    assert conf.radius_miles == 60
    assert str(conf.timezone) == "America/Los_Angeles"
    assert {s.key for s in conf.sources} == {"sb-county", "sb-city", "goleta", "oxnard",
                                             "planetbids-email", "caltrans-lookahead", "caltrans-ccop"}
    assert all(s.platform in ADAPTERS for s in conf.sources)


def test_unverified_sources_skipped_by_default():
    conf = cfg.load()
    assert all(s.verified for s in conf.enabled_sources())
    assert len(conf.enabled_sources(include_unverified=True)) == len(conf.sources)


# -- adapter contract --------------------------------------------------------

class _StubAdapter(Adapter):
    """Test double for the base wiring only; not a model of any real platform."""
    platform = "stub"

    def fetch(self, source):
        return [RawResponse("https://example.invalid/api?page=1", 200,
                            datetime.now(timezone.utc), "application/json", {"n": 2})]

    def parse(self, source, response):
        return [{"no": f"X-{i}"} for i in range(response.body["n"])]

    def normalize(self, source, record, response):
        return Bid(agency=source.key, bid_number=record["no"], title="t",
                   detail_url="https://example.invalid/d", raw=record)


def test_collect_attaches_source_url_as_evidence():
    conf = cfg.load()
    bids = _StubAdapter(conf).collect(conf.sources[0])
    assert [b.bid_number for b in bids] == ["X-0", "X-1"]
    assert all(b.source_url == "https://example.invalid/api?page=1" for b in bids)


def test_planetbids_parse_ignores_non_planetbids_responses():
    """Real PlanetBids mapping tests live in test_planetbids.py."""
    conf = cfg.load()
    resp = RawResponse("u", 200, datetime.now(timezone.utc), "application/json", {})
    assert PlanetBidsAdapter(conf).parse(conf.sources[0], resp) == []


# -- alerts ------------------------------------------------------------------

@pytest.mark.parametrize("run,previous,kind", [
    (alerts.SourceRun("s", error="TimeoutError: x"), 10, "error"),
    (alerts.SourceRun("s", count=0), 12, "zero_results"),
    (alerts.SourceRun("s", count=4), 12, "count_drop"),
    (alerts.SourceRun("s", count=9), 12, None),
    (alerts.SourceRun("s", count=0), None, None),   # first ever run
    (alerts.SourceRun("s", count=0), 0, None),      # portal genuinely empty before
])
def test_alerts(run, previous, kind):
    fired = alerts.check(run, previous, max_drop_fraction=0.5)
    assert [a.kind for a in fired] == ([kind] if kind else [])
