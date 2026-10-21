"""PlanetBids parse/normalize against sanitized real responses
(fixtures/planetbids/, County of Santa Barbara portal 43874, 2026-10-20)."""
import copy
import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from leads import config as cfg
from leads.adapters.base import RawResponse
from leads.adapters.planetbids import PlanetBidsAdapter, endpoint, html_text, parse_local
from leads.config import Source
from leads.schema import Bid
from leads.store import plan_write

FIX = Path(__file__).parent / "fixtures" / "planetbids"
PT = ZoneInfo("America/Los_Angeles")
SB = Source(key="sb-county", agency="County of Santa Barbara", platform="planetbids",
            portal_id="43874")
DETAIL_PAGE = "https://vendors.planetbids.com/portal/43874/bo/bo-detail/146575"


def _resp(name, mutate=None):
    d = json.loads((FIX / name).read_text())
    body = copy.deepcopy(d["body"])
    if mutate:
        mutate(body)
    return RawResponse(d["url"], d["status"], datetime.now(timezone.utc), "application/json", body)


LISTING = "sbcounty_bids_page1.json"
DETAIL = "sbcounty_bid_details_146575.json"
FILES = "sbcounty_bid_files_146575.json"
ADDENDA = "sbcounty_bid_addenda_146575.json"


@pytest.fixture
def adapter():
    return PlanetBidsAdapter(cfg.load())


def _bids(adapter, responses, source=SB):
    records = [r for resp in responses for r in adapter.parse(source, resp)]
    return {b.bid_number: b for b in
            (adapter.normalize(source, m) for m in adapter.assemble(records))}


def _full(adapter, **mut):
    return _bids(adapter, [_resp(LISTING, mut.get("listing")), _resp(DETAIL, mut.get("detail")),
                           _resp(FILES, mut.get("files")), _resp(ADDENDA, mut.get("addenda"))])


def _stored(bid):
    return {"id": 1, "fingerprint": bid.fingerprint(), **bid.tracked()}


# -- parse ---------------------------------------------------------------------

def test_endpoint_recognition():
    assert endpoint("https://api-external.prod.planetbids.com/papi/bid-details/146575") == \
        ("bid-details", {"bid_id": "146575"})
    assert endpoint("https://api-external.prod.planetbids.com/papi/bids?cid=43874&page=2")[0] == "bids"
    assert endpoint("https://evil.example/papi/bids?cid=43874") == ("", {})


def test_listing_parse_reads_real_fields(adapter):
    recs = adapter.parse(SB, _resp(LISTING))
    assert [r["bid_id"] for r in recs] == [146575, 147316, 145103, 144541]
    assert {(r["page"], r["total_pages"]) for r in recs} == {(1, 8)}


def test_listing_for_another_portal_is_ignored(adapter):
    other = Source(key="sb-city", agency="City", platform="planetbids", portal_id="29959")
    assert adapter.parse(other, _resp(LISTING)) == []


@pytest.mark.parametrize("status,body", [(500, {"data": []}), (200, "<html>"), (200, {"errors": [1]})])
def test_error_or_unexpected_bodies_yield_nothing(adapter, status, body):
    r = _resp(LISTING)
    assert adapter.parse(SB, RawResponse(r.url, status, r.fetched_at, "", body)) == []


def test_malformed_listing_items_are_skipped(adapter):
    def mutate(b):
        b["data"] += [None, {"id": "x"}, {"type": "bids", "attributes": {"bidId": "nope", "title": "t"}},
                      {"type": "bids", "id": "9", "attributes": {"bidId": 9, "title": ""}}]
    assert len(adapter.parse(SB, _resp(LISTING, mutate))) == 4


# -- normalize -----------------------------------------------------------------

def test_full_record_maps_every_supported_field(adapter):
    b = _full(adapter)["25STM3 4N03"]
    assert b.agency == "sb-county"
    assert b.title.startswith("Cat Canyon Creek Bridge No. 51P-500")
    assert b.status == "Bidding"
    assert b.detail_url == DETAIL_PAGE
    assert b.source_url.endswith("/papi/bid-details/146575")
    assert b.description == "Storm damage repairs near the Cat Canyon Creek Bridge's embankment"
    assert b.posted_text == "2026-09-24 18:24:31.763"
    assert b.posted_at == datetime(2026, 9, 24, 18, 24, 31, tzinfo=PT)
    assert b.due_text == "2026-10-20 14:00:00.000"
    assert b.due_at == datetime(2026, 10, 20, 21, 0, tzinfo=timezone.utc)
    assert b.prebid_info == "Pre-bid meeting 2026-10-08T10:00:00; attendance not required"
    assert b.est_value == ""                     # listed blank by the agency
    assert b.not_observed == ()
    assert b.raw["department"] == "Santa Barbara County Public Works"
    assert b.raw["categories"] == [{"code": "237310", "name": "Highway, Street, and Bridge Construction"}]
    assert set(b.raw["evidence"]) == {"listing_url", "detail_url", "files_url", "addenda_url"}


def test_documents_and_addenda(adapter):
    docs = {d["name"]: d["url"] for d in _full(adapter)["25STM3 4N03"].documents}
    assert docs == {
        "25STM3-4N03 PLAN SET -HALF SIZE": f"{DETAIL_PAGE}#bidDocs/645965",
        "25STM3-4N03 Staging Exihibit (requires login)": f"{DETAIL_PAGE}#bidDocs/649587",
        "Addendum 1: ADDENDUM NO. 1 - 25STM3-4N03 Addendum No. 1.pdf":
            f"{DETAIL_PAGE}#bidAddendaAndEmails/1627090",
        "Addendum 3: Cat Canyon Creek Bridge No. 51P-500 ADDENDUM NO. 3 - "
        "25STM3-4N03 Addendum No. 3.pdf": f"{DETAIL_PAGE}#bidAddendaAndEmails/1634813",
    }                                            # recalled SPECS (646311) excluded


def test_listing_only_bids_mark_detail_fields_not_observed(adapter):
    bids = _bids(adapter, [_resp(LISTING)])
    b = bids["25STM3-2N04"]
    assert b.status == "Awarded" and b.description == "" and b.documents == []
    assert set(b.not_observed) == {"description", "prebid_info", "est_value", "documents"}
    assert b.source_url.endswith("page=1&per_page=30&sort_by=&sort_order=-1&stage_id=0")


def test_missing_invitation_number_falls_back_to_bid_id(adapter):
    b = _bids(adapter, [_resp(LISTING)])["PB-145103"]
    assert b.title.startswith("Ultra Filtration (UF) Cover Structure")
    assert b.raw["bid_number_source"].startswith("planetbids bidId")


def test_unparseable_deadline_keeps_text(adapter):
    def mutate(b):
        b["data"][0]["attributes"]["bidDueDate"] = "TBD"
    b = _bids(adapter, [_resp(LISTING, mutate)])["25STM3 4N03"]
    assert b.due_at is None and b.due_text == "TBD"


def test_pages_merge_and_duplicates_collapse(adapter):
    p1 = _resp(LISTING)
    p2 = _resp(LISTING, lambda b: b["data"].__setitem__(slice(None), b["data"][2:]))
    p2 = RawResponse(p2.url.replace("page=1", "page=2"), 200, p2.fetched_at, "", p2.body)
    recs = [r for resp in (p1, p2) for r in adapter.parse(SB, resp)]
    assert sorted(r["page"] for r in recs) == [1, 1, 1, 1, 2, 2]
    assert [m["bid_id"] for m in adapter.assemble(recs)] == [146575, 147316, 145103, 144541]


def test_html_text():
    assert html_text("<p>A&amp;B</p><p>&nbsp;line&nbsp;2<br>x</p>") == "A&B\nline 2\nx"
    assert html_text("<p></p>") == "" and html_text(None) == ""


# -- timezone ------------------------------------------------------------------

@pytest.mark.parametrize("text,utc", [
    ("2026-10-20 14:00:00.000", datetime(2026, 10, 20, 21, 0)),   # PDT, UTC-7
    ("2026-12-04 14:00:00.000", datetime(2026, 12, 4, 22, 0)),    # PST, UTC-8
    ("2026-03-09 14:00:00.000", datetime(2026, 3, 9, 21, 0)),     # day after spring forward
    ("2026-11-01 00:30:00.000", datetime(2026, 11, 1, 7, 30)),    # before fall back, PDT
    ("2026-10-08T10:00:00", datetime(2026, 10, 8, 17, 0)),
])
def test_naive_times_are_pacific(text, utc):
    assert parse_local(text, PT).astimezone(timezone.utc) == utc.replace(tzinfo=timezone.utc)


@pytest.mark.parametrize("text", [
    "2026-03-08 02:30:00.000",   # does not exist (spring forward)
    "2026-11-01 01:30:00.000",   # happens twice (fall back)
    "2026-02-30 14:00:00.000", "10/20/2026 2:00 PM", "", "2026-10-20",
])
def test_ambiguous_or_unparseable_times_are_none(text):
    assert parse_local(text, PT) is None


# -- change tracking on real-shaped bids -----------------------------------------

def test_same_scrape_twice_is_a_touch(adapter):
    a, b = _full(adapter)["25STM3 4N03"], _full(adapter)["25STM3 4N03"]
    assert plan_write(None, a).action == "insert"
    assert plan_write(_stored(a), b).action == "touch"


def test_moved_deadline_is_due_date_event(adapter):
    old = _full(adapter)["25STM3 4N03"]
    new = _full(adapter, detail=lambda b: b["data"]["attributes"].update(
        bidDueDate="2026-10-27 14:00:00.000"))["25STM3 4N03"]
    plan = plan_write(_stored(old), new)
    assert (plan.action, plan.event_kind, set(plan.changes)) == ("update", "due_date", {"due_at"})


def test_new_addendum_is_addendum_event(adapter):
    def drop_third(b):
        b["data"] = b["data"][:1]
    old = _full(adapter, addenda=drop_third)["25STM3 4N03"]
    plan = plan_write(_stored(old), _full(adapter)["25STM3 4N03"])
    assert (plan.action, plan.event_kind) == ("update", "addendum")


def test_status_change_is_status_event(adapter):
    old = _full(adapter)["25STM3 4N03"]
    new = _full(adapter, detail=lambda b: b["data"]["attributes"].update(stageStr="Closed", stageId=4))
    assert plan_write(_stored(old), new["25STM3 4N03"]).event_kind == "status"


def test_detail_missing_next_run_does_not_blank_stored_values(adapter):
    """A bid that closes drops out of detail fetching: only the status changes."""
    old = _full(adapter)["25STM3 4N03"]
    later = _bids(adapter, [_resp(LISTING, lambda b: b["data"][0]["attributes"].update(
        stageStr="Closed", stageId=4))])["25STM3 4N03"]
    plan = plan_write(_stored(old), later)
    assert (plan.event_kind, set(plan.changes)) == ("status", {"status"})
    same = _bids(adapter, [_resp(LISTING)])["25STM3 4N03"]
    assert plan_write(_stored(old), same).action == "touch"


@pytest.mark.parametrize("field", ["title", "detail_url"])
def test_not_observed_cannot_hide_identity_fields(field):
    with pytest.raises(ValueError):
        Bid(agency="a", bid_number="1", title="t", detail_url="u", not_observed=(field,))


def test_collect_wires_fetch_parse_normalize(adapter, monkeypatch):
    monkeypatch.setattr(adapter, "fetch", lambda s: [_resp(LISTING), _resp(DETAIL),
                                                    _resp(FILES), _resp(ADDENDA)])
    bids = adapter.collect(SB)
    assert [b.bid_number for b in bids] == ["25STM3 4N03", "25STM3-3N15", "PB-145103", "25STM3-2N04"]
    assert bids[0].not_observed == () and bids[1].not_observed  # 147316 detail not in fixtures


# -- silent-zero regression (first live dry run: "sb-county: 0 listings {}") ----
# fetch() used to wait for `networkidle`, which can return before the portal
# issues its listing request; collect() then returned [] with no error and the
# worker logged a successful empty scrape. A run that never observed a usable
# listing must now fail loudly.

from leads.adapters import planetbids as pb  # noqa: E402


def _status(resp, status, body=None):
    return RawResponse(resp.url, status, resp.fetched_at, "application/json",
                       resp.body if body is None else body)


@pytest.mark.parametrize("responses,match", [
    (lambda: [], "no listing response"),
    (lambda: [_resp(DETAIL), _resp(FILES)], "no listing response"),          # detail only
    (lambda: [_status(_resp(LISTING), 401, {"errors": []})], r"statuses \[401\]"),
    (lambda: [_resp(LISTING, lambda b: b.update(data=[None, {"id": "x"}]))],  # totalBids 237
     "no readable bids"),
])
def test_zero_without_a_usable_listing_raises(adapter, monkeypatch, responses, match):
    monkeypatch.setattr(adapter, "fetch", lambda s: responses())
    with pytest.raises(pb.CollectionError, match=match):
        adapter.collect(SB)


def test_listing_for_another_portal_does_not_count_as_coverage(adapter, monkeypatch):
    r = _resp(LISTING)
    monkeypatch.setattr(adapter, "fetch", lambda s: [
        RawResponse(r.url.replace("cid=43874", "cid=29959"), 200, r.fetched_at, "", r.body)])
    with pytest.raises(pb.CollectionError):
        adapter.collect(SB)


def test_portal_that_reports_zero_bids_is_a_legitimate_empty_result(adapter, monkeypatch):
    # Real page-1 response with its rows removed and totalBids set to 0.
    empty = _resp(LISTING, lambda b: (b.update(data=[]), b["meta"].update(totalBids=0, totalPages=0)))
    monkeypatch.setattr(adapter, "fetch", lambda s: [empty])
    assert adapter.collect(SB) == []


def test_worker_dry_run_alerts_on_silent_zero(monkeypatch, capsys):
    from leads import worker
    monkeypatch.setattr(PlanetBidsAdapter, "fetch", lambda self, s: [])
    assert worker.run(dry_run=True, include_unverified=False, only="sb-county") == 1


class _FakePage:
    """Stands in for a Playwright page: the response lands only after the
    caller has yielded to the event loop a few times."""
    def __init__(self, captured, arrive_after):
        self.captured, self.left, self.waits = captured, arrive_after, 0

    def wait_for_timeout(self, ms):
        self.waits += 1
        self.left -= 1
        if self.left == 0:
            self.captured.append(_resp(LISTING))


def test_wait_for_keeps_waiting_until_the_late_listing_arrives():
    captured = []
    page = _FakePage(captured, arrive_after=6)
    assert pb.wait_for(page, captured, lambda r: pb.endpoint(r.url)[0] == "bids", 5, step_ms=1)
    assert page.waits == 6


def test_wait_for_gives_up_after_timeout():
    captured = []
    assert not pb.wait_for(_FakePage(captured, arrive_after=10**9), captured,
                           lambda r: True, 0.05, step_ms=1)
