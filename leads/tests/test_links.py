"""Links back to the original posting: missing, malformed and duplicate cases.

The rule under test throughout: a lead either hands over a real agency URL or
says it has none. Nothing is substituted, and no dead anchor is produced.
"""
import pytest

from leads import links

CCOP = "https://cdotprod.service-now.com/cc?id=cc_advertisement_details&ad_id=05-1K6804&active=true"
LOOKAHEAD = "https://tableau-public.dot.ca.gov/t/ProjectManagement/views/24-MonthAdvertiseLookAhead/ProjectList"
PB = "https://vendors.planetbids.com/portal/43874/bo/bo-detail/146575"


# -- normalize --------------------------------------------------------------------

@pytest.mark.parametrize("raw", [
    CCOP, LOOKAHEAD, PB, "http://example.gov/bids/1", " https://example.gov/x ",
])
def test_real_urls_survive(raw):
    assert links.normalize(raw) == raw.strip()


@pytest.mark.parametrize("raw", [
    None, "", "   ", "/portal/43874/bo/bo-detail/1", "bo-detail/1", "example.gov/bids",
    "javascript:alert(1)", "data:text/html,<p>x", "mailto:clerk@example.gov",
    "file:///etc/passwd", "https://", "https:///path", "http://localhost",
    "https://example .gov/x", "https://example.gov/a\nb", 42, {"url": CCOP},
])
def test_malformed_links_are_dropped_not_rendered(raw):
    assert links.normalize(raw) is None


def test_empty_fragment_does_not_make_two_links_of_one_posting():
    assert links.normalize(CCOP + "#") == CCOP


def test_query_is_kept_because_portals_carry_the_bid_id_there():
    assert "ad_id=05-1K6804" in links.normalize(CCOP)


# -- kinds ------------------------------------------------------------------------

def test_a_list_export_is_not_advertised_as_a_project_page():
    l = links.link(LOOKAHEAD, "caltrans-lookahead")
    assert l.kind == "list" and not l.is_project_page
    assert l.label == "source list (no per-project page)"


def test_an_advertisement_is_a_project_page():
    l = links.link(CCOP, "caltrans-ccop")
    assert l.kind == "advertisement" and l.is_project_page


# -- dedupe -----------------------------------------------------------------------

def test_the_same_url_from_two_sources_is_one_link_naming_both():
    out = links.dedupe([(CCOP, "caltrans-ccop"), (CCOP, "caltrans-lookahead")])
    assert len(out) == 1
    assert set(out[0].platforms) == {"caltrans-ccop", "caltrans-lookahead"}


def test_dedupe_keeps_the_most_specific_kind():
    out = links.dedupe([(CCOP, "caltrans-lookahead"), (CCOP, "caltrans-ccop")])
    assert out[0].kind == "advertisement"


def test_dedupe_preserves_order_and_skips_junk():
    out = links.dedupe([(PB, "planetbids"), ("javascript:void(0)", "planetbids"), (CCOP, "caltrans-ccop")])
    assert [l.url for l in out] == [PB, CCOP]


# -- collect ----------------------------------------------------------------------

def test_official_link_is_the_leads_own_detail_page():
    got = links.collect(CCOP, "caltrans-ccop", [(CCOP, "caltrans-ccop")])
    assert got.official.url == CCOP and got.missing_reason == ""


def test_a_missing_link_falls_back_to_a_real_source_url_never_an_invented_one():
    got = links.collect("", "caltrans-lookahead", [(LOOKAHEAD, "caltrans-lookahead")])
    assert got.official.url == LOOKAHEAD and got.official.kind == "list"


def test_a_project_page_is_preferred_over_a_list_when_falling_back():
    got = links.collect(None, "", [(LOOKAHEAD, "caltrans-lookahead"), (CCOP, "caltrans-ccop")])
    assert got.official.url == CCOP


def test_no_usable_link_anywhere_reports_no_link_with_a_reason():
    got = links.collect("", "planetbids", [])
    assert got.official is None
    assert got.missing_reason == "No usable link published by the source"
    assert got.as_json()["official"] is None


def test_a_malformed_detail_url_is_reported_as_unusable():
    got = links.collect("/bo/bo-detail/146575", "planetbids", [])
    assert got.official is None
    assert "not a valid web address" in got.missing_reason


def test_documents_keep_their_own_kind_and_drop_broken_entries():
    got = links.collect(PB, "planetbids", [(PB, "planetbids")], documents=[
        {"name": "Specs", "url": "https://example.gov/specs.pdf"},
        {"name": "Addendum 1", "url": "https://example.gov/specs.pdf"},   # duplicate
        {"name": "Broken", "url": "/relative/plan.pdf"},
        {"name": "Missing", "url": ""},
    ])
    assert [d.url for d in got.documents] == ["https://example.gov/specs.pdf"]
    assert got.documents[0].kind == "document"


def test_official_link_carries_every_platform_that_reported_it():
    got = links.collect(CCOP, "caltrans-ccop",
                        [(CCOP, "caltrans-ccop"), (CCOP, "caltrans-lookahead")])
    assert set(got.official.platforms) == {"caltrans-ccop", "caltrans-lookahead"}


def test_as_json_is_serializable_and_complete():
    got = links.collect(CCOP, "caltrans-ccop", [(CCOP, "caltrans-ccop")]).as_json()
    assert got["official"]["is_project_page"] is True
    assert got["official"]["label"] == "official advertisement"
    assert got["sources"] and got["documents"] == []
