"""PlanetBids "Opportunity Alert" recognizer against a sanitized GENUINE sample
(fixtures/planetbids_email/). Negative cases are mutations of that sample, not
guesses at other PlanetBids formats."""
import base64
import io
import json
import urllib.parse
from datetime import datetime, timedelta, timezone
from email import policy
from email.parser import BytesParser
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from leads import config as cfg
from leads.adapters.planetbids_email import (PlanetBidsEmailAdapter, parse_alert_time,
                                             recognize_opportunity_alert)
from leads.mailbox import GmailMailbox, MailMessage
from leads.store import plan_write

FIX = Path(__file__).parent / "fixtures" / "planetbids_email" / "opportunity_alert_sbcounty_146656.eml"
RAW = FIX.read_bytes()
PT = ZoneInfo("America/Los_Angeles")
RECEIVED = datetime(2026, 10, 21, 18, 55, 56, tzinfo=timezone.utc)
TITLE = "MODOC MUP PHASE II LANDSCAPING AND IRRIGATION IMPROVEMENTS IN THE 2ND SUPERVISORIAL DISTRICT"
SUBJECT = f"Opportunity Alert: {TITLE} (862462)"


def _mutate(raw=RAW, mid="sanitized-opportunity-alert-146656@example.invalid", **changes):
    """Copy of the genuine sample with headers/body text replaced."""
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    for header in ("From", "Subject", "Message-ID"):
        if header in changes:
            del msg[header]
            msg[header] = changes[header]
    if "body" in changes:
        old, new = changes["body"]
        html = msg.get_body(("html",)).get_content()
        assert old in html, old
        msg.set_content(html.replace(old, new), subtype="html", charset="utf-8")
    if mid != "sanitized-opportunity-alert-146656@example.invalid":
        del msg["Message-ID"]
        msg["Message-ID"] = f"<{mid}>"
    return MailMessage.from_bytes(msg.as_bytes(), provider_id=f"p-{mid}", received_at=RECEIVED)


GENUINE = MailMessage.from_bytes(RAW, provider_id="p-genuine", received_at=RECEIVED)


class FakeMailbox:
    def __init__(self, msgs):
        self.msgs, self.queries = msgs, []

    def fetch(self, query):
        self.queries.append(query)
        return list(self.msgs)


@pytest.fixture
def conf():
    return cfg.load()


@pytest.fixture
def source(conf):
    return next(s for s in conf.sources if s.key == "planetbids-email")


def _adapter(conf, msgs, now=RECEIVED + timedelta(days=1)):
    return PlanetBidsEmailAdapter(conf, mailbox=FakeMailbox(msgs), now=lambda: now)


# -- the genuine sample --------------------------------------------------------

def test_fixture_is_sanitized():
    text = RAW.decode()
    for private in ("CNSTRUCT", "vistabids", "hotmail", "Received:", "DKIM", "Delivered-To",
                    "Return-Path", "Authentication-Results"):
        assert private not in text


def test_recognizer_extracts_exactly_what_the_email_states():
    rec = recognize_opportunity_alert(GENUINE)
    assert rec == {
        "kind": "opportunity_alert", "portal_id": "43874", "bid_id": "146656",
        "title": TITLE, "bid_number": "862462", "agency_name": "County of Santa Barbara",
        "categories": [{"code": "237310", "name": "Highway, Street, and Bridge Construction"}],
        "posted_text": "September 28, 2026 1:52 PM (Pacific)",
        "due_text": "October 27, 2026 2:00 PM (Pacific)",
    }


def test_sample_produces_exactly_one_bid_with_scraper_identity(conf, source):
    a = _adapter(conf, [GENUINE])
    (bid,) = a.collect(source)
    assert (bid.agency, bid.bid_number) == ("sb-county", "862462")      # same key as the portal listing
    assert bid.title == TITLE
    assert bid.detail_url == "https://vendors.planetbids.com/portal/43874/bo/bo-detail/146656"
    # Matches the portal's own listing for bid 146656 (issueDate 2026-09-28 13:52,
    # bidDueDate 2026-10-27 14:00, agency local time).
    assert bid.posted_at == datetime(2026, 9, 28, 13, 52, tzinfo=PT)
    assert bid.due_at == datetime(2026, 10, 27, 14, 0, tzinfo=PT)
    assert bid.due_text == "October 27, 2026 2:00 PM (Pacific)"
    assert set(bid.not_observed) == {"status", "description", "prebid_info", "est_value", "documents"}
    assert bid.status == "" and bid.raw["agency_name"] == "County of Santa Barbara"
    assert bid.raw["bid_number_source"] == "email subject"


def test_recognition_clears_both_alerts(conf, source):
    a = _adapter(conf, [GENUINE])
    a.collect(source)
    assert a.warnings == []                                  # no unrecognized_email, no quiet_mailbox
    row = a.ledger.rows[(source.key, "sanitized-opportunity-alert-146656@example.invalid")]
    assert (row["status"], row["kind"]) == ("parsed", "opportunity_alert")
    assert row["evidence"]["bid_links"] == [{"portal_id": "43874", "bid_id": "146656"}]


def test_quiet_mailbox_returns_after_quiet_days(conf, source):
    a = _adapter(conf, [GENUINE], now=RECEIVED + timedelta(days=source.quiet_days + 1))
    a.collect(source)
    assert [k for k, _ in a.warnings] == ["quiet_mailbox"]


def test_reprocessing_does_not_duplicate(conf, source):
    a = _adapter(conf, [GENUINE])
    (first,) = a.collect(source)
    assert a.collect(source) == []                           # same Message-ID: skipped
    resent = _mutate(mid="resent-copy@example.invalid")      # same alert, new Message-ID
    a.mailbox.msgs = [GENUINE, resent]
    (again,) = a.collect(source)
    stored = {"id": 1, "fingerprint": first.fingerprint(), **first.tracked()}
    assert plan_write(stored, again).action == "touch"       # same identity, no new event


def test_alert_keeps_stored_stage_and_scraper_detail(conf, source):
    (email_bid,) = _adapter(conf, [GENUINE]).collect(source)
    stored = {**email_bid.tracked(), "status": "Bidding", "description": "Scope from the portal",
              "documents": [{"name": "Specs", "url": "u"}]}
    stored["fingerprint"], stored["id"] = "from-scraper", 1
    assert plan_write(stored, email_bid).action == "touch"


def test_moved_deadline_in_a_later_alert_is_a_due_date_event(conf, source):
    (first,) = _adapter(conf, [GENUINE]).collect(source)
    moved = _mutate(mid="later@example.invalid",
                    body=("October 27, 2026 2:00 PM (Pacific)", "November 3, 2026 2:00 PM (Pacific)"))
    (later,) = _adapter(conf, [moved]).collect(source)
    plan = plan_write({"id": 1, "fingerprint": first.fingerprint(), **first.tracked()}, later)
    assert (plan.event_kind, set(plan.changes)) == ("due_date", {"due_at"})


# -- everything else stays unrecognized ------------------------------------------

@pytest.mark.parametrize("changes", [
    {"From": "Someone <someone@example.invalid>"},                              # not PlanetBids
    {"Subject": f"Addendum Notice: {TITLE} (862462)"},                          # other PlanetBids kind
    {"Subject": f"Opportunity Alert: SOME OTHER PROJECT (862462)"},             # subject/body disagree
    {"body": ("has a new bidding opportunity", "has updated an opportunity")},  # marker missing
    {"body": ('href="https://vendors.planetbids.com/portal/43874/bo/bo-detail/146656"', 'href="https://example.invalid/"')},
    {"body": ("<strong>Title</strong>: ", "<strong>Name</strong>: ")},
])
def test_non_matching_messages_stay_unrecognized(conf, source, changes):
    m = _mutate(mid="variant@example.invalid", **changes)
    assert recognize_opportunity_alert(m) is None
    a = _adapter(conf, [m])
    assert a.collect(source) == []
    assert [k for k, _ in a.warnings] == ["unrecognized_email", "quiet_mailbox"]


def test_two_bid_links_is_not_guessed(conf):
    two = _mutate(mid="two@example.invalid", body=(
        "for more information.",
        'for more information. <a href="https://vendors.planetbids.com/portal/43874/bo/bo-detail/1">x</a>'))
    assert recognize_opportunity_alert(two) is None


def test_link_to_an_untracked_portal_is_unrecognized(conf, source):
    other = _mutate(mid="other-portal@example.invalid",
                    body=("portal/43874/bo/bo-detail/146656", "portal/11111/bo/bo-detail/146656"))
    a = _adapter(conf, [other])
    assert a.collect(source) == []
    assert a.warnings[0][0] == "unrecognized_email"


def test_subject_without_parenthesized_number_falls_back_to_bid_id(conf, source):
    m = _mutate(mid="nonum@example.invalid", Subject=f"Opportunity Alert: {TITLE}")
    (bid,) = _adapter(conf, [m]).collect(source)
    assert bid.bid_number == "PB-146656"
    assert bid.raw["bid_number_source"].startswith("planetbids bidId")


# -- times -----------------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("October 27, 2026 2:00 PM (Pacific)", datetime(2026, 10, 27, 14, 0, tzinfo=PT)),
    ("December 4, 2026 12:00 PM (Pacific)", datetime(2026, 12, 4, 12, 0, tzinfo=PT)),
    ("March 9, 2026 12:30 AM (Pacific)", datetime(2026, 3, 9, 0, 30, tzinfo=PT)),
    ("November 1, 2026 1:30 AM (Pacific)", None),     # occurs twice (fall back)
    ("March 8, 2026 2:30 AM (Pacific)", None),        # does not exist (spring forward)
    ("October 27, 2026 2:00 PM (Eastern)", None),     # zone label never seen: not guessed
    ("Oct 27, 2026 2:00 PM (Pacific)", None),
    ("October 27, 2026 13:00 PM (Pacific)", None),
])
def test_alert_times(text, expected):
    assert parse_alert_time(text, PT) == expected


def test_unparseable_deadline_keeps_text_and_counts_as_observed(conf, source):
    m = _mutate(mid="tz@example.invalid",
                body=("October 27, 2026 2:00 PM (Pacific)", "October 27, 2026 2:00 PM (Eastern)"))
    (bid,) = _adapter(conf, [m]).collect(source)
    assert bid.due_at is None and bid.due_text == "October 27, 2026 2:00 PM (Eastern)"
    assert "due_at" not in bid.not_observed


# -- only the labelled mailbox is read -------------------------------------------

def test_only_the_configured_sender_query_is_requested(conf, source):
    a = _adapter(conf, [])
    a.collect(source)
    assert a.mailbox.queries == ["from:customercare@planetbids.com newer_than:30d"]

    urls = []

    class _Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req):
        urls.append(req.full_url)
        if "oauth2" in req.full_url:
            return _Resp(json.dumps({"access_token": "AT"}).encode())
        if "messages?" in req.full_url:
            return _Resp(json.dumps({"messages": [{"id": "g1"}]}).encode())
        return _Resp(json.dumps({"raw": base64.urlsafe_b64encode(RAW).decode(),
                                 "internalDate": "1792608956000"}).encode())

    box = GmailMailbox(env={"LEADS_GMAIL_CLIENT_ID": "c", "LEADS_GMAIL_CLIENT_SECRET": "s",
                            "LEADS_GMAIL_REFRESH_TOKEN": "r"}, opener=opener)
    (msg,) = box.fetch(source.mailbox_query)
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(urls[1]).query))
    assert q["q"] == "from:customercare@planetbids.com newer_than:30d"
    assert [u.split("?")[0].rsplit("/", 1)[-1] for u in urls[2:]] == ["g1"]   # only listed ids fetched
    assert recognize_opportunity_alert(msg)["bid_id"] == "146656"
