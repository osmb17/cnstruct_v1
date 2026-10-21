"""Pure helpers of the temporary PlanetBids diagnostic (no browser, no network)."""
from leads.diagnose_planetbids import api_name, hint, safe_url, scrub

API = "https://api-external.prod.planetbids.com/papi"


def test_safe_url_keeps_only_whitelisted_query():
    u = f"{API}/bids?cid=43874&page=2&keyword=x&token=SECRET&access_token=abc"
    assert safe_url(u) == f"{API}/bids?cid=43874&page=2"
    assert safe_url("https://www.google-analytics.com/g/collect?cid=1&uid=me&sid=2") == \
        "https://www.google-analytics.com/g/collect?cid=1"
    assert "SECRET" not in safe_url(f"{API}/oauth/refresh/?refresh_token=SECRET")


def test_scrub_removes_tokens_emails_phones():
    s = scrub("Bearer abc.def auth eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOjF9.sig jane.doe@example.org "
              "805-555-0147 " + "A" * 40)
    for bad in ("abc.def", "eyJ", "jane.doe", "555-0147", "A" * 40):
        assert bad not in s
    assert len(scrub("word " * 200)) == 300


def test_api_name():
    assert api_name(f"{API}/agencies/43874", "43874") == "agencies/{portal}"
    assert api_name(f"{API}/bids?cid=43874&page=1", "43874") == "bids"
    assert api_name(f"{API}/bid-details/146575", "43874") == "bid-details"
    assert api_name(f"{API}/oauth/refresh/", "43874") == "oauth/refresh"
    assert api_name("https://vendors.planetbids.com/assets/x.js", "43874") == ""


def _run(**kw):
    base = {"document_status": 200, "xhr_fetch": [], "failed_requests": [], "console": [],
            "page_errors": [], "bid_rows": 0}
    base.update(kw)
    return base


def _x(api, status):
    return {"api": api, "status": status, "url": f"{API}/{api}", "method": "GET"}


def test_hint_network_block():
    h = hint({"production": _run(failed_requests=[
        {"api": "oauth/refresh", "failure": "net::ERR_CONNECTION_RESET", "url": "u", "type": "fetch"}])})
    assert any("network level" in x for x in h)
    assert any("no variant loaded the listing" in x for x in h)


def test_hint_custom_user_agent():
    h = hint({"production": _run(), "default-ua": _run(xhr_fetch=[_x("bids", 200)], bid_rows=30)})
    assert any("custom user agent" in x for x in h)
    assert any(x.startswith("production: the page made no API requests") for x in h)


def test_hint_js_init_failure_and_server_refusal():
    h = hint({"production": _run(page_errors=["TypeError: x"]),
              "default-ua": _run(xhr_fetch=[_x("oauth/refresh", 403)])})
    assert any("JS error" in x and "initialization" in x for x in h)
    assert any("HTTP [403]" in x for x in h)


def test_hint_headless_only_failure():
    h = hint({"production": _run(), "default-ua": _run(),
              "headed": _run(xhr_fetch=[_x("bids", 200)])})
    assert any("headless detection" in x for x in h)


def test_hint_production_works_points_at_fetch():
    h = hint({"production": _run(xhr_fetch=[_x("bids", 200)], bid_rows=30)})
    assert any("fetch() timing/matching" in x for x in h)
