"""Vista Bids dashboard read model, priority and API authorization.
No database: leads are built from the real Caltrans fixtures exactly as
dashboard.fetch() returns them (bid_leads row + bid_lead_sources facts)."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from leads import config as cfg, dashboard
from leads.adapters.base import RawResponse
from leads.adapters.caltrans import CCOP_URL, LOOKAHEAD_CSV, CaltransCcopAdapter, CaltransLookaheadAdapter

FIX = Path(__file__).parent / "fixtures" / "caltrans"
NOW = datetime(2026, 10, 22, 19, tzinfo=timezone.utc)
TODAY = date(2026, 10, 22)


def _bids():
    conf = cfg.load()
    out = {}
    for cls, key, url, name in ((CaltransLookaheadAdapter, "caltrans-lookahead", LOOKAHEAD_CSV, "lookahead_projectlist_sample.csv"),
                                (CaltransCcopAdapter, "caltrans-ccop", CCOP_URL, "ccop_allprojects_sample.html")):
        a, s = cls(conf), next(x for x in conf.sources if x.key == key)
        r = RawResponse(url, 200, NOW, "", (FIX / name).read_text())
        out[key] = {b.bid_number: b for b in (a.normalize(s, rec, r) for rec in a.parse(s, r))}
    return out


BIDS = _bids()


def _lead(*bids, review="new", reviewed_at=None, contractors=(), events=(), lead_id=1):
    """Shape of dashboard.fetch() output; the first bid is the primary source."""
    p = bids[0]
    return {"id": lead_id, "agency": p.agency, "bid_number": p.bid_number, "title": p.title,
            "description": p.description, "status": p.status, "detail_url": p.detail_url,
            "source_url": p.source_url, "due_at": p.due_at, "due_text": p.due_text,
            "posted_text": p.posted_text, "est_value": p.est_value,
            "primary_platform": p.raw["platform"], "first_seen_at": NOW, "last_seen_at": NOW,
            "last_changed_at": NOW, "review_status": review, "reviewed_at": reviewed_at,
            "sources": [{"source_key": b.raw["source_key"], "platform": b.raw["platform"],
                         "source_url": b.source_url, "facts": b.raw["facts"], "last_verified_at": NOW} for b in bids],
            "contractors": list(contractors), "events": list(events)}


GRANITE = {"name": "GRANITE CONSTRUCTION COMPANY", "is_customer": True, "watchlist": True,
           "role": "plan_holder", "role_label": "Plan holder", "relationship": "Existing customer",
           "evidence_url": "https://cdotprod.service-now.com/cc?id=cc_advertisement_details&ad_id=05-1K6804&active=true",
           "evidence_text": "Plan Holders list", "observed_at": date(2026, 10, 12), "source_key": "manual"}


def _view(*a, **k):
    return dashboard.build(_lead(*a, **k), today=TODAY)


# -- display rules ---------------------------------------------------------------

def test_planned_project_with_published_rebar():
    v = _view(BIDS["caltrans-lookahead"]["07-2913A"])
    assert v["ad_state"] == "planned" and v["agency"] == "Caltrans District 07" and v["county"] == "Ventura"
    assert v["key_date"] == {"kind": "expected_advertise", "date": "2027-04-27", "text": "4/27/2027 5:00:00 PM"}
    assert v["rebar"]["pounds"] == 207640 and v["rebar"]["short_tons"] == 103.82
    assert v["rebar"]["established"] and "planning estimate" in v["rebar"]["basis"]
    assert v["confidence"]["tier"] == "confirmed" and v["official_url_kind"] == "look-ahead list"


@pytest.mark.parametrize("bid,basis", [("05-1M420", "source lists 0 (not yet estimated)"),
                                       ("05-1K680", "no quantity published")])
def test_missing_rebar_is_never_zero(bid, basis):
    b = BIDS["caltrans-lookahead"].get(bid) or BIDS["caltrans-ccop"][bid]
    r = _view(b)["rebar"]
    assert r == {"pounds": None, "short_tons": None, "established": False,
                 "label": "Rebar quantity not established", "basis": basis}


def test_advertised_project_uses_bid_date_and_advertisement_link():
    v = _view(BIDS["caltrans-ccop"]["05-1K680"])
    assert v["ad_state"] == "advertised" and v["display_id"] == "05-1K6804"
    assert v["key_date"]["kind"] == "bids_open" and v["key_date"]["date"] == "2026-11-18"
    assert v["official_url"].endswith("ad_id=05-1K6804&active=true")
    assert v["contractors"] == [] and v["contractor_note"].startswith("Not collected yet")


def test_two_sources_one_view_advertisement_first():
    v = _view(BIDS["caltrans-ccop"]["05-1K451"], BIDS["caltrans-lookahead"]["05-1K451"])
    assert v["ad_state"] == "advertised" and [s["platform"] for s in v["sources"]] == ["caltrans-ccop", "caltrans-lookahead"]
    assert v["key_date"]["kind"] == "bids_open"


# -- priority ----------------------------------------------------------------------

def test_verified_customer_plan_holder_raises_priority_without_claiming_a_bid():
    plain = _view(BIDS["caltrans-ccop"]["05-1K680"])
    with_granite = _view(BIDS["caltrans-ccop"]["05-1K680"], contractors=[GRANITE])
    assert with_granite["priority"]["points"] == plain["priority"]["points"] + 15
    assert with_granite["priority"]["label"] == "High"
    assert any("not proof they will bid" in r for r in with_granite["priority"]["reasons"])
    assert with_granite["contractors"][0]["relationship"] == "Existing customer"


def test_priority_labels_on_real_projects():
    la = BIDS["caltrans-lookahead"]
    assert _view(la["07-2913A"])["priority"]["label"] == "Medium"        # 104 t, but ~6 months out
    assert _view(la["05-1M420"])["priority"]["label"] == "Medium"        # bridge, quantity not established
    assert _view(la["05-1C361"])["priority"]["label"] == "Low"           # landscaping
    land = _view(BIDS["caltrans-ccop"]["05-1K451"], la["05-1K451"])
    assert land["priority"]["label"] == "Low"                           # advertised but low rebar confidence
    assert any("advertised now" in r for r in land["priority"]["reasons"])


def test_passed_bid_date_loses_advertised_points():
    v = dashboard.build(_lead(BIDS["caltrans-ccop"]["05-1K680"]), today=date(2026, 12, 1))
    assert any("bid date has passed" in r for r in v["priority"]["reasons"])
    assert v["priority"]["points"] < _view(BIDS["caltrans-ccop"]["05-1K680"])["priority"]["points"]


# -- review status / update indicator -------------------------------------------------

def test_update_indicator_only_for_changes_after_review():
    reviewed = NOW - timedelta(days=1)
    v = _view(BIDS["caltrans-ccop"]["05-1K680"], review="interested", reviewed_at=reviewed,
              events=[{"kind": "new", "created_at": NOW - timedelta(days=5)},
                      {"kind": "due_date", "created_at": NOW}])
    assert v["review"]["status"] == "interested"
    assert v["updated_since_review"] and v["changes_since_review"] == ["due_date"]
    quiet = _view(BIDS["caltrans-ccop"]["05-1K680"], review="reviewed", reviewed_at=NOW,
                  events=[{"kind": "due_date", "created_at": NOW - timedelta(hours=1)}])
    assert not quiet["updated_since_review"]
    assert not _view(BIDS["caltrans-ccop"]["05-1K680"])["updated_since_review"]     # never reviewed


# -- filter / sort -------------------------------------------------------------------

def _views():
    la, cc = BIDS["caltrans-lookahead"], BIDS["caltrans-ccop"]
    return [_view(la["07-2913A"], lead_id=1), _view(la["05-1M420"], review="interested", reviewed_at=NOW, lead_id=2),
            _view(cc["05-1K680"], review="reviewed", reviewed_at=NOW, lead_id=3, contractors=[GRANITE]),
            _view(la["05-1C361"], review="not_interested", reviewed_at=NOW, lead_id=4)]


def test_filters_and_counts():
    vs = _views()
    assert [v["id"] for v in dashboard.select(vs, "interested")] == [2]
    assert [v["id"] for v in dashboard.select(vs, "new")] == [1]
    assert {v["id"] for v in dashboard.select(vs, "all", county="ventura")} == {1}
    assert dashboard.counts(vs) == {"new": 1, "reviewed": 1, "interested": 1, "not_interested": 1,
                                    "all": 4, "excluded": 0, "location_unknown": 4}


def test_sorting():
    vs = _views()
    assert [v["id"] for v in dashboard.select(vs, sort="relevance")][0] == 3          # High first
    assert [v["key_date"]["date"] for v in dashboard.select(vs, sort="deadline")] == \
        ["2026-11-18", "2026-12-03", "2027-04-27", "2028-08-02"]


def test_value_sort_puts_the_biggest_rebar_job_first():
    vs = dashboard.select(_views(), sort="value")
    lbs = [v["rebar"]["pounds"] or 0 for v in vs]
    assert lbs == sorted(lbs, reverse=True) and lbs[0] > 0
    unknown = [v["structural_concrete_cy"] or 0 for v in vs if not v["rebar"]["pounds"]]
    assert unknown == sorted(unknown, reverse=True)   # no rebar published: more concrete first


def test_value_sort_never_puts_a_low_job_above_a_medium_one_on_a_tie():
    low = {"id": 1, "rebar": {"pounds": None}, "structural_concrete_cy": None, "review": {"status": "new"},
           "county": None, "priority": {"label": "Low", "points": 35}, "key_date": {"date": "2026-11-18"}}
    med = {**low, "id": 2, "priority": {"label": "Medium", "points": 30}, "key_date": {"date": "2026-12-02"}}
    assert [v["id"] for v in dashboard.select([low, med], sort="value")] == [2, 1]


def test_collector_runs_about_daily_and_backs_off_after_a_failure():
    from api import bid_collector as bc
    now = NOW
    h = lambda n: now - timedelta(hours=n)                               # noqa: E731
    assert bc.is_due(None, None, now)                                    # never collected
    assert not bc.is_due(h(2), h(2), now)                                # fresh
    assert bc.is_due(h(21), h(21), now)                                  # a day old
    assert not bc.is_due(h(30), h(1), now)                               # failed an hour ago: wait
    assert bc.is_due(h(30), h(4), now)
    assert bc.enabled({}) and not bc.enabled({"CNSTRUCT_BIDS_AUTOCOLLECT": "0"})
    assert bc.start() is False                                           # no database here


def test_only_sources_that_can_run_here_are_collected_automatically():
    from api import bid_collector as bc
    conf = cfg.load()
    assert bc.runnable_keys(conf, {}) == {"caltrans-lookahead", "caltrans-ccop"}      # no mailbox yet
    mail = {k: "x" for k in ("LEADS_GMAIL_CLIENT_ID", "LEADS_GMAIL_CLIENT_SECRET", "LEADS_GMAIL_REFRESH_TOKEN")}
    assert bc.runnable_keys(conf, mail) == {"caltrans-lookahead", "caltrans-ccop", "planetbids-email"}
    # the bot-walled portal scrapers stay off
    assert not any(s.verified for s in conf.sources if s.platform == "planetbids")


def test_review_status_values_are_validated():
    with pytest.raises(ValueError):
        dashboard.set_review(None, "u", 1, "bidding")


# -- API authorization -----------------------------------------------------------------

@pytest.fixture
def client(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from api import auth, bids, db
    app = FastAPI()
    app.include_router(bids.router)
    calls = {}

    class _Ctx:
        def __enter__(self):
            return object()

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(db, "HAS_DB", True)
    monkeypatch.setattr(db, "_conn", lambda: _Ctx())
    monkeypatch.setattr(dashboard, "fetch", lambda c, user, lead_id=None:
                        calls.setdefault("fetch", []).append(user) or
                        ([_lead(BIDS["caltrans-ccop"]["05-1K680"], lead_id=7)] if lead_id in (None, 7) else []))
    monkeypatch.setattr(dashboard, "last_collected", lambda c: "2026-11-15T18:18:07+00:00")
    monkeypatch.setattr(dashboard, "set_review", lambda c, user, lid, st:
                        calls.setdefault("review", []).append((user, lid, st)) or lid == 7)
    return TestClient(app), calls, auth


def _server_mode(monkeypatch, auth, user, admin):
    monkeypatch.setattr(auth, "CLERK_DOMAIN", "example.clerk.accounts.dev")
    monkeypatch.setattr(auth, "ADMIN_IDS", {"admin_1"} if admin else set())

    from fastapi import Request

    def fake_require_user(request: Request):
        if user is None:
            from fastapi import HTTPException
            raise HTTPException(status_code=401, detail="Authentication required")
        request.state.clerk_email, request.state.clerk_admin = None, False
        return user
    return fake_require_user


@pytest.mark.parametrize("user,admin,code", [(None, False, 401), ("cust_1", False, 403), ("admin_1", True, 200)])
def test_server_requires_vista_admin(client, monkeypatch, user, admin, code):
    c, calls, auth = client
    c.app.dependency_overrides[auth.require_user] = _server_mode(monkeypatch, auth, user, admin)
    assert c.get("/api/bids/opportunities").status_code == code
    assert c.put("/api/bids/opportunities/7/review", json={"status": "interested"}).status_code == code
    if code != 200:
        assert "fetch" not in calls and "review" not in calls          # nothing read or written


def test_local_mode_and_review_round_trip(client, monkeypatch):
    c, calls, auth = client
    monkeypatch.setattr(auth, "CLERK_DOMAIN", "")
    r = c.get("/api/bids/opportunities?review=all&sort=deadline")
    assert r.status_code == 200 and r.json()["opportunities"][0]["display_id"] == "05-1K6804"
    assert r.json()["counts"]["all"] == 1 and r.json()["counties"] == ["San Luis Obispo"]
    assert r.json()["last_collected_at"].startswith("2026-11-15")
    assert c.get("/api/bids/opportunities").status_code == 200           # default sort: value
    assert c.get("/api/bids/opportunities?sort=profit").status_code == 422
    assert c.put("/api/bids/opportunities/7/review", json={"status": "interested"}).json() == \
        {"id": 7, "review": "interested"}
    assert calls["review"] == [("local", 7, "interested")]
    assert c.put("/api/bids/opportunities/7/review", json={"status": "bidding"}).status_code == 422
    assert c.put("/api/bids/opportunities/99/review", json={"status": "reviewed"}).status_code == 404
    assert c.get("/api/bids/opportunities/7").json()["source_facts"][0]["platform"] == "caltrans-ccop"
    assert c.get("/api/bids/opportunities/99").status_code == 404
    assert c.get("/api/bids/opportunities?review=bogus").status_code == 422


def test_no_database_is_a_clear_503(client, monkeypatch):
    c, _, auth = client
    from api import db
    monkeypatch.setattr(auth, "CLERK_DOMAIN", "")
    monkeypatch.setattr(db, "HAS_DB", False)
    r = c.get("/api/bids/opportunities")
    assert r.status_code == 503 and "DATABASE_URL" in r.json()["detail"]


# -- original posting links ----------------------------------------------------------

def test_advertised_lead_exposes_a_validated_project_page_link():
    v = _view(BIDS["caltrans-ccop"]["05-1K680"])
    official = v["links"]["official"]
    assert official["url"] == v["official_url"] and official["is_project_page"]
    assert official["kind"] == "advertisement" and v["links"]["official_missing_reason"] == ""


def test_lookahead_only_lead_says_its_link_is_a_list_not_a_project_page():
    v = _view(BIDS["caltrans-lookahead"]["07-2913A"])
    assert v["links"]["official"]["kind"] == "list"
    assert v["links"]["official"]["is_project_page"] is False


def test_a_lead_whose_source_published_no_link_reports_none():
    lead = _lead(BIDS["caltrans-lookahead"]["07-2913A"])
    lead["detail_url"], lead["source_url"] = "", ""
    lead["sources"] = [{**s, "source_url": ""} for s in lead["sources"]]
    v = dashboard.build(lead, today=TODAY)
    assert v["links"]["official"] is None and v["official_url"] == ""
    assert v["links"]["official_missing_reason"]


def test_a_malformed_link_is_never_passed_through_to_the_ui():
    lead = _lead(BIDS["caltrans-lookahead"]["07-2913A"])
    lead["detail_url"], lead["source_url"] = "javascript:alert(1)", "/relative/path"
    lead["sources"] = [{**s, "source_url": "not a url"} for s in lead["sources"]]
    v = dashboard.build(lead, today=TODAY)
    assert v["links"]["official"] is None and v["links"]["sources"] == []


def test_one_url_reported_by_both_sources_is_listed_once():
    la, cc = BIDS["caltrans-lookahead"]["05-1K451"], BIDS["caltrans-ccop"]["05-1K451"]
    lead = _lead(cc, la)
    lead["sources"] = [{**s, "source_url": cc.source_url} for s in lead["sources"]]
    v = dashboard.build(lead, today=TODAY)
    assert len(v["links"]["sources"]) == 1
    assert set(v["links"]["sources"][0]["platforms"]) == {"caltrans-ccop", "caltrans-lookahead"}


# -- location, distance, radius ------------------------------------------------------

def test_caltrans_county_lead_has_no_location_and_no_distance():
    """Caltrans publishes a county, never a point: no coordinate is invented,
    so the lead carries no distance rather than a misleading one."""
    v = _view(BIDS["caltrans-lookahead"]["07-2913A"])
    assert v["location"] is None and v["distance_miles"] is None


def test_a_city_named_in_the_title_locates_the_lead():
    lead = _lead(BIDS["caltrans-ccop"]["05-1K680"])
    lead["title"] = "Bridge rail replacement in Carpinteria"
    v = dashboard.build(lead, today=TODAY)
    assert v["location"]["is_project_site"] and "Carpinteria" in v["location"]["label"]
    assert v["location"]["basis"] == "listing_place"


def test_distance_is_measured_from_the_searched_zip():
    from leads import geo
    lead = _lead(BIDS["caltrans-ccop"]["05-1K680"])
    lead["title"] = "Storm drain work in Goleta"
    views = dashboard.with_distance([dashboard.build(lead, today=TODAY)], geo.origin("93101"), 60)
    assert 0 < views[0]["distance_miles"] < 20 and views[0]["within_radius"] is True


def test_radius_filter_keeps_unlocated_leads_unless_asked_otherwise():
    from leads import geo
    near = _lead(BIDS["caltrans-ccop"]["05-1K680"], lead_id=11)
    near["title"] = "Culvert repair in Goleta"
    far = _lead(BIDS["caltrans-ccop"]["05-1K680"], lead_id=12)
    far["title"] = "Bridge painting in Redding"
    unknown = _lead(BIDS["caltrans-lookahead"]["07-2913A"], lead_id=13)
    vs = [dashboard.build(x, today=TODAY) for x in (near, far, unknown)]
    origin = geo.origin("93101")

    kept = {v["id"] for v in dashboard.select(vs, origin=origin, radius_miles=60)}
    assert kept == {11, 13}                 # near + unknown location
    strict = {v["id"] for v in dashboard.select(vs, origin=origin, radius_miles=60,
                                                include_unknown_location=False)}
    assert strict == {11}
    assert {v["id"] for v in dashboard.select(vs, origin=origin, radius_miles=500)} == {11, 12, 13}


def test_distance_sort_puts_unknown_locations_last():
    from leads import geo
    near = _lead(BIDS["caltrans-ccop"]["05-1K680"], lead_id=21)
    near["title"] = "Culvert repair in Goleta"
    mid = _lead(BIDS["caltrans-ccop"]["05-1K680"], lead_id=22)
    mid["title"] = "Culvert repair in Oxnard"
    unknown = _lead(BIDS["caltrans-lookahead"]["07-2913A"], lead_id=23)
    vs = [dashboard.build(x, today=TODAY) for x in (unknown, mid, near)]
    order = [v["id"] for v in dashboard.select(vs, sort="distance", origin=geo.origin("93101"))]
    assert order == [21, 22, 23]


# -- relevance filtering -------------------------------------------------------------

def test_excluded_leads_are_filtered_out_but_still_counted():
    keep = _lead(BIDS["caltrans-ccop"]["05-1K680"], lead_id=31)
    drop = _lead(BIDS["caltrans-ccop"]["05-1K680"], lead_id=32)
    drop["title"] = "Janitorial services for the district office"
    vs = [dashboard.build(x, today=TODAY) for x in (keep, drop)]
    assert vs[1]["confidence"]["tier"] == "excluded"
    assert [v["id"] for v in dashboard.select(vs, relevance="exclude_unrelated")] == [31]
    assert [v["id"] for v in dashboard.select(vs, relevance="all")] == [31, 32]
    assert dashboard.counts(vs)["excluded"] == 1


def test_excluded_lead_is_capped_at_low_priority():
    lead = _lead(BIDS["caltrans-ccop"]["05-1K680"])
    lead["title"] = "Office supplies and stationery"
    v = dashboard.build(lead, today=TODAY)
    assert v["priority"]["label"] == "Low"
    assert any("not construction work" in r for r in v["priority"]["reasons"])


# -- API: ZIP / radius contract ------------------------------------------------------

def test_zip_search_echoes_the_origin_and_defaults(client, monkeypatch):
    c, _calls, auth = client
    monkeypatch.setattr(auth, "CLERK_DOMAIN", "")
    body = c.get("/api/bids/opportunities?zip=93101&radius_miles=60").json()
    assert body["origin"] == {"zip": "93101", "label": "93101 Santa Barbara, Santa Barbara County"}
    assert body["default_origin_zip"] == "93101" and body["default_radius_miles"] == 60


@pytest.mark.parametrize("query,needle", [
    ("zip=abcde", "5-digit ZIP"),
    ("zip=10001", "not in the California ZIP dataset"),      # real ZIP, outside the data
    ("zip=93101&radius_miles=0", "between 0 and 500"),
    ("zip=93101&radius_miles=9000", "between 0 and 500"),
    ("radius_miles=60", "a zip is required"),                # radius without an origin
    ("sort=distance", "a zip is required"),
])
def test_bad_location_queries_are_422_with_a_reason(client, monkeypatch, query, needle):
    c, _calls, auth = client
    monkeypatch.setattr(auth, "CLERK_DOMAIN", "")
    r = c.get(f"/api/bids/opportunities?{query}")
    assert r.status_code == 422 and needle in r.json()["detail"]


def test_zip_with_a_plus_four_is_accepted(client, monkeypatch):
    c, _calls, auth = client
    monkeypatch.setattr(auth, "CLERK_DOMAIN", "")
    r = c.get("/api/bids/opportunities?zip=93101-1234")
    assert r.status_code == 200 and r.json()["origin"]["zip"] == "93101"


def test_unknown_relevance_filter_is_rejected_by_the_schema(client, monkeypatch):
    c, _calls, auth = client
    monkeypatch.setattr(auth, "CLERK_DOMAIN", "")
    assert c.get("/api/bids/opportunities?relevance=bogus").status_code == 422
