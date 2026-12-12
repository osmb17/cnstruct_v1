"""Email-source plumbing with SYNTHETIC messages. None of these messages
imitates a PlanetBids email; the recognizer used here is a test double that
reads a made-up X-Test header. Real recognizers come from genuine samples."""
import base64
import io
import json
import urllib.error
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

import pytest

from leads import alerts, config as cfg
from leads.adapters import ADAPTERS
from leads.adapters.planetbids_email import (RECOGNIZERS, MemoryLedger, PlanetBidsEmailAdapter,
                                             agency_for_portal, find_bid_links)
from leads.mailbox import GmailMailbox, MailboxError, MailMessage
from leads.schema import Bid
from leads.store import plan_write

NOW = datetime(2026, 10, 21, 12, 0, tzinfo=timezone.utc)
ENV = {"LEADS_GMAIL_CLIENT_ID": "cid", "LEADS_GMAIL_CLIENT_SECRET": "csecret",
       "LEADS_GMAIL_REFRESH_TOKEN": "rtoken"}


def _raw(mid, subject="Synthetic test message", body="hello", html=False):
    m = EmailMessage()
    m["From"] = "Synthetic Sender <sender@example.invalid>"
    m["To"] = "bids@example.invalid"
    m["Subject"] = subject
    m["Message-ID"] = f"<{mid}@example.invalid>"
    m.set_content(body, subtype="html" if html else "plain")
    return m.as_bytes()


def _msg(mid, days_ago=0, **kw):
    return MailMessage.from_bytes(_raw(mid, **kw), provider_id=f"p-{mid}",
                                  received_at=NOW - timedelta(days=days_ago))


def fake_recognizer(msg):
    """Test double: a made-up 'TEST-BID:portal|bid|number|title' body line."""
    for line in msg.text.splitlines():
        if line.startswith("TEST-BID:"):
            portal, bid, number, title = line[len("TEST-BID:"):].split("|")
            return {"kind": "test", "portal_id": portal, "bid_id": bid,
                    "bid_number": number, "title": title}
    return None


class FakeMailbox:
    def __init__(self, msgs=None, error=None):
        self.msgs, self.error, self.queries = msgs or [], error, []

    def fetch(self, query):
        self.queries.append(query)
        if self.error:
            raise self.error
        return list(self.msgs)


@pytest.fixture
def conf():
    return cfg.load()


@pytest.fixture
def source(conf):
    return next(s for s in conf.sources if s.key == "planetbids-email")


def _adapter(conf, msgs=(), recognizers=(), **kw):
    return PlanetBidsEmailAdapter(conf, mailbox=FakeMailbox(list(msgs), **kw),
                                  recognizers=recognizers, now=lambda: NOW)


# -- configuration -------------------------------------------------------------

def test_registered_and_enabled_where_the_mailbox_is_configured(conf, source):
    assert ADAPTERS["planetbids-email"] is PlanetBidsEmailAdapter
    assert source.verified is True                      # the daily collector still skips it without credentials
    assert source in conf.enabled_sources()
    # Only the opportunity-alert recognizer, built from a genuine sample.
    assert [r.__name__ for r in RECOGNIZERS] == ["recognize_opportunity_alert"]


def test_missing_credentials_is_a_mailbox_error():
    with pytest.raises(MailboxError, match="LEADS_GMAIL_REFRESH_TOKEN"):
        GmailMailbox(env={k: v for k, v in ENV.items() if k != "LEADS_GMAIL_REFRESH_TOKEN"})


# -- unrecognized / dedupe -------------------------------------------------------

def test_without_recognizers_every_message_is_unrecognized_and_alerts_once(conf, source):
    a = _adapter(conf, [_msg("m1"), _msg("m2")])
    assert a.collect(source) == []
    assert [k for k, _ in a.warnings].count("unrecognized_email") == 2
    assert {r["status"] for r in a.ledger.rows.values()} == {"unrecognized"}
    a.collect(source)                            # next poll, same messages
    assert [k for k, _ in a.warnings].count("unrecognized_email") == 0


def test_recognized_message_becomes_a_bid_once(conf, source):
    msg = _msg("m1", body="TEST-BID:43874|146575|25STM3 4N03|Synthetic Bridge Repair")
    a = _adapter(conf, [msg], recognizers=(fake_recognizer,))
    (bid,) = a.collect(source)
    assert (bid.agency, bid.bid_number) == ("sb-county", "25STM3 4N03")
    assert bid.detail_url == "https://vendors.planetbids.com/portal/43874/bo/bo-detail/146575"
    assert bid.source_url == "mailbox:p-m1"
    assert set(bid.not_observed) == {"status", "due_at", "posted_at", "description",
                                     "prebid_info", "est_value", "documents"}
    assert a.collect(source) == []               # repeated polling: processed, skipped


def test_previously_unrecognized_message_is_retried_when_a_recognizer_exists(conf, source):
    msg = _msg("m1", body="TEST-BID:43874|1|N-1|Synthetic")
    a = _adapter(conf, [msg])
    a.collect(source)
    a.recognizers = (fake_recognizer,)
    assert len(a.collect(source)) == 1
    assert a.ledger.rows[("planetbids-email", "m1@example.invalid")]["status"] == "parsed"


def test_unknown_portal_is_unrecognized_not_guessed(conf, source):
    a = _adapter(conf, [_msg("m1", body="TEST-BID:99999|1|N-1|Synthetic")],
                 recognizers=(fake_recognizer,))
    assert a.collect(source) == []
    assert a.warnings[0][0] == "unrecognized_email"


def test_ledger_keeps_metadata_not_body(conf, source):
    a = _adapter(conf, [_msg("m1", body="private body text https://vendors.planetbids.com/"
                                         "portal/43874/bo/bo-detail/146575")])
    a.collect(source)
    row = a.ledger.rows[("planetbids-email", "m1@example.invalid")]
    assert "private body text" not in json.dumps(row, default=str)
    assert row["evidence"]["bid_links"] == [{"portal_id": "43874", "bid_id": "146575"}]
    assert row["sender"] == "sender@example.invalid" and len(row["raw_sha256"]) == 64


# -- alerts ----------------------------------------------------------------------

def test_mailbox_failure_propagates_for_the_error_alert(conf, source):
    a = _adapter(conf, error=MailboxError("Gmail API unreachable: URLError"))
    with pytest.raises(MailboxError):
        a.collect(source)


def test_quiet_mailbox_alerts(conf, source):
    a = _adapter(conf, [])
    a.collect(source)
    assert ("quiet_mailbox", "no recognized bid notification has ever been received") in a.warnings
    old = _msg("m1", days_ago=20, body="TEST-BID:43874|1|N-1|Synthetic")
    a = _adapter(conf, [old], recognizers=(fake_recognizer,))
    a.collect(source)
    assert [k for k, _ in a.warnings] == ["quiet_mailbox"]
    recent = _msg("m2", days_ago=1, body="TEST-BID:43874|2|N-2|Synthetic")
    a = _adapter(conf, [recent], recognizers=(fake_recognizer,))
    a.collect(source)
    assert a.warnings == []


def test_adapter_warnings_become_alerts_without_count_alerts():
    run = alerts.SourceRun("planetbids-email", count=0,
                           warnings=[("unrecognized_email", "x"), ("quiet_mailbox", "y")])
    assert [a.kind for a in alerts.check(run, None, 0.5)] == ["unrecognized_email", "quiet_mailbox"]
    assert alerts.check(alerts.SourceRun("s", error="E", warnings=[("k", "m")]), 5, 0.5)[0].kind == "error"
    assert PlanetBidsEmailAdapter.count_alerts is False


def test_worker_dry_run_alerts_on_unconfigured_mailbox(monkeypatch):
    from leads import worker
    for k in ENV:
        monkeypatch.delenv(k, raising=False)
    assert worker.run(dry_run=True, include_unverified=False, only="planetbids-email") == 1


# -- not_observed for status / deadline ---------------------------------------

def _bid(**kw):
    base = dict(agency="sb-county", bid_number="N-1", title="t", detail_url="u",
                status="Bidding", due_at=NOW, due_text="2026-10-21 05:00:00.000")
    base.update(kw)
    return Bid(**base)


def test_email_lead_without_status_or_deadline_does_not_overwrite_them():
    stored = _bid()
    email = _bid(status="", due_at=None, due_text="", not_observed=("status", "due_at"))
    row = {"id": 1, "fingerprint": stored.fingerprint(), **stored.tracked()}
    assert plan_write(row, email).action == "touch"


def test_not_observed_field_must_be_empty():
    with pytest.raises(ValueError, match="due_at"):
        _bid(not_observed=("due_at",))           # has a deadline and claims it was not seen


# -- Gmail reader against a fake HTTP layer --------------------------------------

class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_gmail_reader_paginates_decodes_and_saves_raw(tmp_path):
    raws = {"g1": _raw("a"), "g2": _raw("b")}
    seen = []

    def opener(req):
        seen.append(req)
        url = req.full_url
        if url.startswith("https://oauth2.googleapis.com/token"):
            return _Resp(json.dumps({"access_token": "AT"}).encode())
        if "messages?" in url:
            body = ({"messages": [{"id": "g1"}], "nextPageToken": "n"} if "pageToken" not in url
                    else {"messages": [{"id": "g2"}]})
            return _Resp(json.dumps(body).encode())
        mid = url.split("/messages/")[1].split("?")[0]
        return _Resp(json.dumps({"raw": base64.urlsafe_b64encode(raws[mid]).decode().rstrip("="),
                                 "internalDate": "1792540800000"}).encode())

    box = GmailMailbox(env={**ENV, "LEADS_EMAIL_RAW_DIR": str(tmp_path)}, opener=opener)
    msgs = box.fetch("label:bid-leads")
    assert [m.message_id for m in msgs] == ["a@example.invalid", "b@example.invalid"]
    assert msgs[0].received_at.tzinfo is not None
    assert len(list(tmp_path.glob("*.eml"))) == 2
    assert all(r.headers.get("Authorization") == "Bearer AT" for r in seen[1:])
    token_req = seen[0]
    assert token_req.get_method() == "POST" and b"grant_type=refresh_token" in token_req.data


def test_gmail_http_errors_do_not_leak_secrets():
    def opener(req):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b"rtoken csecret"))
    with pytest.raises(MailboxError) as exc:
        GmailMailbox(env=ENV, opener=opener).fetch("q")
    assert "401" in str(exc.value)
    assert "rtoken" not in str(exc.value) and "csecret" not in str(exc.value)


def test_html_only_message_text_and_link_evidence():
    m = _msg("h", html=True, body='<p>See <a href="x">https://vendors.planetbids.com/portal/'
                                  '29959/bo/bo-detail/7</a></p>')
    assert find_bid_links(m.text) == [{"portal_id": "29959", "bid_id": "7"}]
    assert agency_for_portal(cfg.load(), "29959").key == "sb-city"
