"""PlanetBids email notifications as a bid source (platform "planetbids-email").

STATUS: one recognizer, built from a genuine sample (County of Santa Barbara
"Opportunity Alert" for bid 146656, received 2026-10-21; sanitized copy in
leads/tests/fixtures/planetbids_email/). Every other message type (addenda,
Q&A, reminders, anything else) is still recorded as "unrecognized" and raises
an unrecognized_email alert once; no format is assumed for them.

What is confirmed (PlanetBids vendor guide): new-bid alerts are sent to vendors
whose categories match and contain "project name, invitation number, and a
direct link to the bid". The bid-page URL shape below is verified from the
live portal; it is used only to record links found as evidence and to map a
link's portal to our agency key.

Adding a recognizer: a function (MailMessage) -> dict | None returning
{"kind", "portal_id", "bid_id", "title", "bid_number"} plus any of
{"status", "due_text", "description", "documents"} the email really contains.
Fields it does not return are passed to the Bid as not_observed, so stored
values from other runs are kept.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from leads.adapters.base import Adapter, RawResponse
from leads.adapters.planetbids import detail_page_url, parse_local
from leads.config import Config, Source
from leads.mailbox import GmailMailbox, MailboxError, MailMessage
from leads.schema import Bid

log = logging.getLogger("cnstruct.leads.email")

BID_LINK = re.compile(r"https://vendors\.planetbids\.com/portal/(\d+)/bo/bo-detail/(\d+)")
Recognizer = Callable[[MailMessage], Optional[dict]]
PLANETBIDS_SENDER = "customercare@planetbids.com"
_ALERT_PREFIX = "Opportunity Alert: "
_NEW_OPPORTUNITY = re.compile(r"^(?P<agency>.+?) has a new bidding opportunity that may be of interest to you!$")
_FIELD = re.compile(r"^(?P<name>Title|Posted|Submission Due Date): (?P<value>.+)$")
_CATEGORY = re.compile(r"^(?P<code>\d{4,6}) - (?P<name>.+)$")
# "October 27, 2026 2:00 PM (Pacific)": the only zone label seen. Others are
# kept as text and left unparsed rather than guessed.
_ALERT_TIME = re.compile(r"^(?P<month>[A-Z][a-z]+) (?P<day>\d{1,2}), (?P<year>\d{4}) "
                         r"(?P<hour>\d{1,2}):(?P<minute>\d{2}) (?P<ampm>AM|PM) \(Pacific\)$")
_MONTHS = {m: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August",
     "September", "October", "November", "December"], start=1)}


def parse_alert_time(text: str, tz) -> Optional[datetime]:
    """'October 27, 2026 2:00 PM (Pacific)' -> aware datetime in tz; None when
    the text differs from that shape or the wall time is ambiguous (DST)."""
    m = _ALERT_TIME.match((text or "").strip())
    if not m or m["month"] not in _MONTHS:
        return None
    hour = int(m["hour"]) % 12 + (12 if m["ampm"] == "PM" else 0)
    if not 1 <= int(m["hour"]) <= 12:
        return None
    return parse_local(f"{m['year']}-{_MONTHS[m['month']]:02d}-{int(m['day']):02d} "
                       f"{hour:02d}:{m['minute']}:00", tz)


def recognize_opportunity_alert(msg: MailMessage) -> Optional[dict]:
    """PlanetBids new-bid "Opportunity Alert". Strict: every structural marker
    seen in the genuine sample must be present, or the message is not this kind.
    Extracts only what the email states; no stage, description or documents."""
    if msg.sender != PLANETBIDS_SENDER or not msg.subject.startswith(_ALERT_PREFIX):
        return None
    lines = [ln.strip() for ln in msg.text.splitlines()]
    agency_name = next((m["agency"] for m in map(_NEW_OPPORTUNITY.match, lines) if m), None)
    fields: dict[str, str] = {}
    for m in filter(None, map(_FIELD.match, lines)):
        fields.setdefault(m["name"], m["value"].strip())
    links = find_bid_links("\n".join(msg.links))
    if agency_name is None or not fields.get("Title") or len(links) != 1:
        return None
    title = fields["Title"]
    # Subject = prefix + title [+ " (" + invitation number + ")"]. Verified on the
    # sample against the portal listing (invitationNum 862462 for bid 146656).
    rest = msg.subject[len(_ALERT_PREFIX):].strip()
    if rest == title:
        number = ""
    elif rest.startswith(title + " (") and rest.endswith(")"):
        number = rest[len(title) + 2:-1].strip()
    else:
        return None                       # subject and body disagree: do not guess
    cats: list[dict[str, str]] = []
    if "Notified Categories:" in lines:
        for ln in lines[lines.index("Notified Categories:") + 1:]:
            m = _CATEGORY.match(ln)
            if not m:
                break
            cats.append({"code": m["code"], "name": m["name"]})
    rec = {"kind": "opportunity_alert", "portal_id": links[0]["portal_id"],
           "bid_id": links[0]["bid_id"], "title": title, "bid_number": number,
           "agency_name": agency_name, "categories": cats}
    for name, key in (("Posted", "posted_text"), ("Submission Due Date", "due_text")):
        if fields.get(name):
            rec[key] = fields[name]
    return rec


RECOGNIZERS: tuple[Recognizer, ...] = (recognize_opportunity_alert,)
OPTIONAL_FIELDS = ("status", "due_at", "posted_at", "description", "prebid_info",
                   "est_value", "documents")


def find_bid_links(text: str) -> list[dict[str, str]]:
    seen: dict[tuple[str, str], None] = {}
    for m in BID_LINK.finditer(text or ""):
        seen.setdefault(m.groups(), None)
    return [{"portal_id": p, "bid_id": b} for p, b in seen]


def agency_for_portal(conf: Config, portal_id: str) -> Optional[Source]:
    """The configured PlanetBids source for a portal, so email leads share the
    scraper's (agency, bid_number) identity. None for portals we do not track."""
    return next((s for s in conf.sources if s.platform == "planetbids"
                 and str(s.portal_id) == str(portal_id)), None)


class MemoryLedger:
    """Ledger for dry runs and tests (store.MessageLedger is the DB one)."""

    def __init__(self):
        self.rows: dict[tuple[str, str], dict] = {}

    def statuses(self, source_key, message_ids):
        return {m: self.rows[(source_key, m)]["status"] for m in message_ids
                if (source_key, m) in self.rows}

    def record(self, source_key, meta, status, kind):
        self.rows[(source_key, meta["message_id"])] = {**meta, "status": status, "kind": kind}

    def last_recognized_at(self, source_key):
        times = [r["received_at"] for (k, _), r in self.rows.items()
                 if k == source_key and r["status"] == "parsed" and r.get("received_at")]
        return max(times) if times else None


class PlanetBidsEmailAdapter(Adapter):
    platform = "planetbids-email"
    count_alerts = False            # a day without new bids is normal for email

    def __init__(self, config: Config, mailbox=None, recognizers: tuple[Recognizer, ...] = RECOGNIZERS,
                 now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        super().__init__(config)
        self._mailbox = mailbox
        self.recognizers = recognizers
        self.ledger: Any = MemoryLedger()
        self.warnings: list[tuple[str, str]] = []
        self._now = now

    def bind_ledger(self, ledger) -> None:
        self.ledger = ledger

    @property
    def mailbox(self):
        if self._mailbox is None:
            self._mailbox = GmailMailbox()      # raises MailboxError if not configured
        return self._mailbox

    def fetch(self, source: Source) -> list[RawResponse]:
        if not source.mailbox_query.strip():
            raise MailboxError(f"{source.key}: mailbox_query is not configured")
        msgs = self.mailbox.fetch(source.mailbox_query)
        return [RawResponse(f"mailbox:{m.provider_id or m.message_id}", 200,
                            m.received_at or self._now(), "message/rfc822", m) for m in msgs]

    def parse(self, source: Source, response: RawResponse) -> list[dict[str, Any]]:
        msg: MailMessage = response.body
        for recognize in self.recognizers:
            rec = recognize(msg)
            if rec:
                return [{**rec, "_message": msg}]
        return []

    def collect(self, source: Source) -> list[Bid]:
        self.warnings = []
        responses = self.fetch(source)
        done = self.ledger.statuses(source.key, [r.body.message_id for r in responses])
        bids: list[Bid] = []
        for resp in responses:
            msg: MailMessage = resp.body
            prev = done.get(msg.message_id)
            if prev in ("parsed", "ignored"):
                continue                       # already handled on an earlier poll
            meta = {**msg.meta(), "evidence": {
                "bid_links": find_bid_links("\n".join([msg.text, *msg.links]))}}
            records = self.parse(source, resp)
            bid = None
            if records:
                try:
                    bid = self.normalize(source, records[0], resp)
                except (ValueError, KeyError) as exc:
                    meta["evidence"]["error"] = str(exc)[:200]
            if bid is None:
                self.ledger.record(source.key, meta, "unrecognized", "")
                if prev is None:               # alert once per message
                    self.warnings.append(("unrecognized_email",
                                          f"unrecognized message from {msg.sender or '?'}: "
                                          f"{msg.subject[:120]!r}"))
                continue
            self.ledger.record(source.key, meta, "parsed", records[0].get("kind", ""))
            bids.append(bid)
        self._check_quiet(source)
        return bids

    def _check_quiet(self, source: Source) -> None:
        if source.quiet_days <= 0:
            return
        last = self.ledger.last_recognized_at(source.key)
        if last is None:
            self.warnings.append(("quiet_mailbox", "no recognized bid notification has ever been received"))
        elif self._now() - last > timedelta(days=source.quiet_days):
            self.warnings.append(("quiet_mailbox", f"no recognized bid notification since "
                                                   f"{last.isoformat()} (> {source.quiet_days} days)"))

    def normalize(self, source: Source, record: dict[str, Any],
                  response: Optional[RawResponse] = None) -> Bid:
        msg: MailMessage = record["_message"]
        agency = agency_for_portal(self.config, record["portal_id"])
        if agency is None:
            raise ValueError(f"portal {record['portal_id']!r} is not a configured source")
        bid_id = int(record["bid_id"])
        due_text = record.get("due_text", "")
        posted_text = record.get("posted_text", "")
        given = {k for k in OPTIONAL_FIELDS if record.get(k) not in (None, "", [])}
        if due_text:
            given.add("due_at")       # observed; due_at stays None if the text is unparseable
        if posted_text:
            given.add("posted_at")
        tz = self.config.timezone
        return Bid(
            agency=agency.key,
            bid_number=record.get("bid_number") or f"PB-{bid_id}",
            title=record["title"],
            detail_url=detail_page_url(agency, bid_id),
            source_url=f"mailbox:{msg.provider_id or msg.message_id}",
            description=record.get("description", ""),
            posted_at=parse_alert_time(posted_text, tz) if posted_text else None,
            posted_text=posted_text,
            due_at=parse_alert_time(due_text, tz) if due_text else None,
            due_text=due_text,
            status=record.get("status", ""),
            documents=record.get("documents", []),
            not_observed=tuple(f for f in OPTIONAL_FIELDS if f not in given),
            raw={"platform": "planetbids-email", "bid_id": bid_id, "kind": record.get("kind", ""),
                 "agency_name": record.get("agency_name", ""),
                 "categories": record.get("categories", []),
                 "bid_number_source": "email subject" if record.get("bid_number") else
                                      "planetbids bidId (no invitation number in subject)",
                 "message": {k: v for k, v in msg.meta().items() if k != "received_at"},
                 "received_at": msg.received_at.isoformat() if msg.received_at else None},
        )
