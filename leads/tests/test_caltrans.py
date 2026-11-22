"""Caltrans discovery adapters, reconciliation and ranking against verbatim
public captures (fixtures/caltrans/, 2026-10-21)."""
import urllib.error
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from leads import config as cfg
from leads.adapters import ADAPTERS
from leads.adapters.base import RawResponse
from leads.adapters.caltrans import (CCOP_URL, LOOKAHEAD_CSV, LOOKAHEAD_VIEW, CaltransCcopAdapter,
                                     CaltransLookaheadAdapter, http_get)
from leads.adapters.planetbids import CollectionError
from leads.contractors import classify as contractor_class, name_key, ROLES
from leads.discovery import reconcile
from leads.rebar_score import rank
from leads.schema import Bid, classify, diff
from leads.store import outranked, plan_write
from leads.territory import match

FIX = Path(__file__).parent / "fixtures" / "caltrans"
CSV = (FIX / "lookahead_projectlist_sample.csv").read_text()
HTML = (FIX / "ccop_allprojects_sample.html").read_text()
NOW = datetime(2026, 10, 21, 13, 0, tzinfo=timezone.utc)
TODAY = date(2026, 10, 21)


@pytest.fixture
def conf():
    return cfg.load()


def _src(conf, key):
    return next(s for s in conf.sources if s.key == key)


def _lookahead(conf, body=CSV, status=200):
    a, s = CaltransLookaheadAdapter(conf), _src(conf, "caltrans-lookahead")
    r = RawResponse(LOOKAHEAD_CSV, status, NOW, "text/csv", body)
    return {b.bid_number: b for b in (a.normalize(s, rec, r) for rec in a.parse(s, r))}


def _ccop(conf, body=HTML):
    a, s = CaltransCcopAdapter(conf), _src(conf, "caltrans-ccop")
    r = RawResponse(CCOP_URL, 200, NOW, "text/html", body)
    return {b.bid_number: b for b in (a.normalize(s, rec, r) for rec in a.parse(s, r))}


def _stored(bid, **kw):
    return {"id": 1, "fingerprint": bid.fingerprint(), "primary_platform": bid.raw.get("platform", ""),
            "due_text": bid.due_text, **bid.tracked(), **kw}


# -- registry / config ---------------------------------------------------------

def test_registered_and_enabled_for_the_daily_collector(conf):
    assert ADAPTERS["caltrans-lookahead"] is CaltransLookaheadAdapter
    assert ADAPTERS["caltrans-ccop"] is CaltransCcopAdapter
    assert _src(conf, "caltrans-lookahead").verified and _src(conf, "caltrans-ccop").verified
    assert conf.territory_counties == ("Santa Barbara", "San Luis Obispo", "Ventura")


# -- look-ahead ----------------------------------------------------------------

def test_lookahead_keeps_territory_rows_only(conf):
    bids = _lookahead(conf)
    assert sorted(bids) == sorted(
        ["07-2913A", "05-1M420", "05-1K451", "05-1C361", "05-1P090", "05-1Q920", "07-37630"])
    assert "01-0P520" not in bids                                      # Humboldt row filtered


def test_lookahead_row_maps_published_values_only(conf):
    b = _lookahead(conf)["07-2913A"]
    assert (b.agency, b.title) == ("caltrans", "Scour mitigation and bridge rail upgrade")
    assert (b.detail_url, b.source_url) == (LOOKAHEAD_VIEW, LOOKAHEAD_CSV)
    f = b.raw["facts"]
    assert f["project_id"] == "0725000202" and f["county_published"] == "VEN" and f["route"] == "033"
    assert f["quantities"]["bar_reinforcing_steel"] == {"value": 207640, "unit": "lb",
                                                        "column": "Bar Reinforcing Steel"}
    assert f["quantities"]["structural_concrete"]["value"] == 276
    assert f["estimates"] == {"roadway_capital_estimate_usd": 6781000, "bridge_capital_estimate_usd": 4409000}
    assert f["expected_advertise_date"] == "2027-04-27" and f["expected_advertise_text"] == "4/27/2027 5:00:00 PM"
    assert b.est_value.endswith("(capital estimates, not rebar value)")
    assert b.due_at is None and set(b.not_observed) == {"posted_at", "due_at", "prebid_info", "documents"}


def test_blank_description_stays_blank(conf):
    b = _lookahead(conf)["05-1Q920"]
    assert b.title == "" and b.description == ""


@pytest.mark.parametrize("body,match_", [
    ("Project Id,District\n1,05\n", "missing columns"),
    (CSV.splitlines()[0] + "\r\n", "no projects"),
])
def test_lookahead_shape_changes_raise(conf, body, match_):
    with pytest.raises(CollectionError, match=match_):
        _lookahead(conf, body)


def test_lookahead_http_error_raises(conf):
    with pytest.raises(CollectionError, match="HTTP 403"):
        _lookahead(conf, status=403)


# -- CCOP advertisements -------------------------------------------------------

def test_ccop_keeps_construction_contracts_in_territory(conf):
    bids = _ccop(conf)
    assert sorted(bids) == ["05-1K451", "05-1K680", "05-1R570", "07-36760"]   # 4 service IFBs + Santa Cruz dropped
    b = bids["05-1K680"]
    assert b.raw["facts"]["contract_number"] == "05-1K6804"
    assert b.detail_url == ("https://cdotprod.service-now.com/cc?id=cc_advertisement_details"
                            "&ad_id=05-1K6804&active=true")
    assert (b.status, b.posted_text, b.due_text, b.due_at) == ("Advertised", "2026-10-12", "2026-11-18", None)
    assert b.raw["facts"]["bid_open_date"] == "2026-11-18"
    assert set(b.not_observed) == {"description", "prebid_info", "est_value", "documents"}


def test_ccop_table_change_raises(conf):
    with pytest.raises(CollectionError, match="headers"):
        _ccop(conf, HTML.replace("Bid Date</th>", "Opening</th>"))
    with pytest.raises(CollectionError):
        _ccop(conf, "<html><body>maintenance</body></html>")


def test_http_errors_name_status_only(monkeypatch):
    def boom(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 503, "busy", {}, None)
    monkeypatch.setattr("urllib.request.urlopen", boom)
    with pytest.raises(CollectionError) as exc:
        http_get(CCOP_URL, "UA")
    assert str(exc.value) == f"{CCOP_URL}: HTTP 503"


# -- territory -----------------------------------------------------------------

def test_territory_matching():
    t = ("Santa Barbara", "San Luis Obispo", "Ventura")
    assert match("VEN", t).in_territory and not match("SBT", t).in_territory   # San Benito is not SB
    m = match("Los Angeles,​Ventura", t)
    assert m.in_territory and m.cross_county and m.outside == ("Los Angeles",)
    assert not match("Los Angeles", t).in_territory and not match("", t).in_territory


# -- reconciliation / change tracking --------------------------------------------

def test_same_project_from_both_sources_is_one_lead(conf):
    leads = reconcile([*_lookahead(conf).values(), *_ccop(conf).values()])
    x = next(l for l in leads if l["project_id"] == "caltrans:05-1K451")
    assert x["sources"] == ["caltrans-ccop", "caltrans-lookahead"]
    assert x["title"] == "Landscape Planting." and x["status"] == "Advertised"   # advertisement wins
    assert x["bid_open_date"] == "2026-11-18" and x["expected_advertise_date"] == "2026-10-05"
    assert len({l["project_id"] for l in leads}) == len(leads)


def test_lookahead_never_overwrites_the_advertisement(conf):
    adv = _ccop(conf)["05-1K451"]
    plan = plan_write(_stored(adv), _lookahead(conf)["05-1K451"])
    assert plan.action == "touch" and outranked("caltrans-ccop", "caltrans-lookahead")


def test_advertisement_upgrades_a_planned_lead_with_a_status_event(conf):
    planned = _lookahead(conf)["05-1K451"]
    plan = plan_write(_stored(planned), _ccop(conf)["05-1K451"])
    assert (plan.action, plan.event_kind) == ("update", "status")
    assert "description" not in plan.changes          # not on the list page: kept


def test_repeated_run_is_a_touch(conf):
    a, b = _ccop(conf)["05-1K680"], _ccop(conf)["05-1K680"]
    assert plan_write(_stored(a), b).action == "touch"


def test_moved_date_only_bid_opening_is_a_due_date_event(conf):
    old = _ccop(conf)["05-1K680"]
    new = _ccop(conf, HTML.replace('2026-11-18</td> <td data-label="Status"> Advertised </td></tr><tr> <td class="event-id-column" data-label="Project ID"> <a href="https://cdotprod.service-now.com/cc?id=cc_advertisement_details&amp;ad_id=05-1R5704',
                                   '2026-12-02</td> <td data-label="Status"> Advertised </td></tr><tr> <td class="event-id-column" data-label="Project ID"> <a href="https://cdotprod.service-now.com/cc?id=cc_advertisement_details&amp;ad_id=05-1R5704'))["05-1K680"]
    assert new.due_text == "2026-12-02"
    plan = plan_write(_stored(old), new)
    assert (plan.event_kind, plan.changes["due_at"]) == ("due_date", {"old": "2026-11-18", "new": "2026-12-02"})


def test_reformatted_parsed_deadline_still_not_a_change():
    from zoneinfo import ZoneInfo
    due = datetime(2026, 11, 4, 14, tzinfo=ZoneInfo("America/Los_Angeles"))
    a = Bid(agency="a", bid_number="1", title="t", detail_url="u", due_at=due, due_text="11/04/2026 2 PM")
    b = Bid(agency="a", bid_number="1", title="t", detail_url="u", due_at=due, due_text="Nov 4, 2026 2:00 PM")
    assert plan_write(_stored(a), b).action == "touch"


# -- ranking ---------------------------------------------------------------------

def _rank(b):
    return rank(b.title, b.description, {b.raw["platform"]: b.raw["facts"]}, TODAY)


def test_published_rebar_is_confirmed_with_caveat(conf):
    r = _rank(_lookahead(conf)["07-2913A"])
    assert r.tier == "confirmed" and r.rebar_lb == 207640
    assert any("planning estimate, not a takeoff" in x for x in r.reasons)
    assert any("not rebar value" in x for x in r.reasons)


def test_bridge_replacement_without_published_rebar_is_likely_not_confirmed(conf):
    r = _rank(_lookahead(conf)["05-1M420"])
    assert r.tier == "likely" and r.rebar_lb == 0 and r.structural_concrete_cy == 818
    assert any("0 lb rebar" in x for x in r.reasons)


def test_landscaping_is_low_and_unknown_stays_unknown(conf):
    assert _rank(_lookahead(conf)["05-1C361"]).tier == "low"
    r = _rank(_ccop(conf)["05-1K680"])          # maintenance station: no quantities on the list page
    assert r.tier == "unknown" and r.rebar_lb is None and r.structural_concrete_cy is None


@pytest.mark.parametrize("title,tier", [
    ("Install concrete curb, gutter and sidewalk", "unknown"),     # "concrete" alone is not rebar evidence
    ("Construct retaining wall and culvert headwalls", "likely"),
    ("Install lighting, striping, and signage upgrades.", "low"),
])
def test_keyword_rules(title, tier):
    assert rank(title, "", {}, TODAY).tier == tier


def test_deadline_points():
    soon = rank("Replace bridge", "", {"x": {"bid_open_date": "2026-11-18"}}, TODAY)
    later = rank("Replace bridge", "", {"x": {"bid_open_date": "2027-06-01"}}, TODAY)
    past = rank("Replace bridge", "", {"x": {"bid_open_date": "2026-10-01"}}, TODAY)
    assert soon.points > later.points > past.points


# -- contractors ------------------------------------------------------------------

def test_contractor_names_and_watchlist(conf):
    assert name_key("GRANITE CONSTRUCTION COMPANY") == name_key("Granite Construction, Inc.") == "GRANITE CONSTRUCTION"
    assert contractor_class("GRANITE CONSTRUCTION COMPANY", conf.vista_customers, conf.contractor_watchlist) == \
        {"is_customer": True, "watchlist": True}
    assert contractor_class("Griffith Company", conf.vista_customers, conf.contractor_watchlist) == \
        {"is_customer": False, "watchlist": False}
    assert ROLES == ("plan_holder", "bidder", "low_bidder", "awarded")


def test_contractor_role_requires_public_evidence():
    from leads.store import link_contractor
    with pytest.raises(ValueError, match="evidence"):
        link_contractor(None, 1, 1, "plan_holder", evidence_url="")
    with pytest.raises(ValueError, match="role"):
        link_contractor(None, 1, 1, "preferred_partner", evidence_url="https://x")


# -- worker dry run ------------------------------------------------------------------

def test_worker_dry_run_prints_caltrans_leads(monkeypatch, capsys):
    from leads import worker
    monkeypatch.setattr(CaltransCcopAdapter, "fetch",
                        lambda self, s: [RawResponse(CCOP_URL, 200, NOW, "text/html", HTML)])
    assert worker.run(dry_run=True, include_unverified=False, only="caltrans-ccop") == 0
    out = capsys.readouterr().out
    assert "caltrans\t05-1K680" in out and "05-1J962" not in out
