"""PlanetBids adapter (vendors.planetbids.com), one class for every agency portal.

The mapping below was built from real public responses captured from the
County of Santa Barbara portal (43874) on 2026-10-20; sanitized copies live in
leads/tests/fixtures/planetbids/. The portal pages load these JSON:API
endpoints from api-external.prod.planetbids.com/papi/ without a vendor login:

    bids?cid=<portal>&page=N&per_page=30&...   listing, one page per scroll
    bid-details/<bidId>                         one bid's detail
    bid-downloadable-files?bid_id=<bidId>       document list
    bid-addenda?bid_id=<bidId>                  addenda; attachments in included[]

Scope: public listing data only. fetch() drives the public pages the way a
visitor does (load, scroll, open a bid, click its tabs) and keeps the JSON the
pages themselves request; it never calls the API directly, logs in, submits,
or downloads documents. Documents are stored as locators on the bid page.

Detail data (description, pre-bid, estimate, documents) is only fetched for
open bids. When a bid's detail was not observed in a run, those fields are
listed in Bid.not_observed so the stored values are kept, not blanked.
"""
from __future__ import annotations

import html
import logging
import re
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any, Optional
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from leads.adapters.base import Adapter, RawResponse, check_robots
from leads.config import Source
from leads.schema import Bid

log = logging.getLogger("cnstruct.leads.planetbids")

API_HOST = "api-external.prod.planetbids.com"
PORTAL = "https://vendors.planetbids.com/portal"
# stageStr values seen in the portal's Stage filter. Only these get detail fetches.
OPEN_STAGES = frozenset({"Planning", "Bidding"})
MAX_LISTING_PAGES = 4          # 30 per page; open bids sort first
LISTING_TIMEOUT_S = 45.0       # first listing page after the search page loads
PAGE_TIMEOUT_S = 20.0          # each further page / detail / tab response
DETAIL_FIELDS = ("description", "prebid_info", "est_value")
_LOCAL_TS = re.compile(r"^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?$")

# Scroll every scrollable container to its end: the listing loads the next
# page on scroll (verified: page=2 request fires, rows go 30 -> 60).
_SCROLL_JS = """() => {
  const els = [...document.querySelectorAll('*')].filter(e =>
    e.scrollHeight > e.clientHeight + 50 && /auto|scroll/.test(getComputedStyle(e).overflowY));
  els.forEach(e => { e.scrollTop = e.scrollHeight; });
  window.scrollTo(0, document.body.scrollHeight);
}"""


def search_url(source: Source) -> str:
    return f"{PORTAL}/{source.portal_id}/bo/bo-search"


def detail_page_url(source: Source, bid_id: int) -> str:
    return f"{PORTAL}/{source.portal_id}/bo/bo-detail/{bid_id}"


def endpoint(url: str) -> tuple[str, dict[str, str]]:
    """('bids' | 'bid-details' | 'bid-downloadable-files' | 'bid-addenda' | other, query)
    for a PlanetBids API URL; ('', {}) for anything else."""
    parts = urlsplit(url)
    if parts.netloc != API_HOST or not parts.path.startswith("/papi/"):
        return "", {}
    path = parts.path[len("/papi/"):].strip("/")
    query = {k: v[0] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
    if path.startswith("bid-details/"):
        path, query["bid_id"] = "bid-details", path.split("/", 1)[1]
    return path, query


class CollectionError(RuntimeError):
    """The scrape did not observe what it needs to call its result complete."""


def wait_for(page, captured: list, predicate, timeout_s: float, step_ms: int = 250) -> bool:
    """Poll until a captured response matches. Uses page.wait_for_timeout, not
    time.sleep: the sync API only delivers response events while Playwright
    is running, so a plain sleep would never see the response arrive."""
    deadline = time.monotonic() + timeout_s
    while True:
        if any(predicate(r) for r in captured):
            return True
        if time.monotonic() >= deadline:
            return False
        page.wait_for_timeout(step_ms)


def capture_summary(responses: list[RawResponse]) -> str:
    counts: dict[str, int] = {}
    for r in responses:
        k = f"{endpoint(r.url)[0] or 'other'}:{r.status}"
        counts[k] = counts.get(k, 0) + 1
    return ", ".join(f"{k} x{n}" for k, n in sorted(counts.items())) or "nothing"


def check_listing_coverage(source: Source, responses: list[RawResponse]) -> None:
    """Refuse to report a result that was never observed. Zero bids is only a
    valid outcome when the portal itself answered page 1 with totalBids == 0;
    a missing, failed or unreadable listing raises, so the worker logs an
    error alert instead of recording a successful empty scrape."""
    listing = [r for r in responses if endpoint(r.url)[0] == "bids"
               and endpoint(r.url)[1].get("cid") == str(source.portal_id)]
    if not listing:
        raise CollectionError(f"{source.key}: no listing response captured "
                              f"(captured: {capture_summary(responses)})")
    ok = [r for r in listing if r.status == 200 and isinstance(r.body, dict)
          and isinstance(r.body.get("data"), list)]
    if not ok:
        raise CollectionError(f"{source.key}: listing responses unusable "
                              f"(statuses {sorted({r.status for r in listing})})")
    total = sum(1 for r in ok for i in r.body["data"]
                if isinstance(i, dict) and isinstance(i.get("attributes"), dict))
    meta = ok[0].body.get("meta") if isinstance(ok[0].body.get("meta"), dict) else {}
    reported = _int(meta.get("totalBids"))
    if total == 0 and reported != 0:
        raise CollectionError(f"{source.key}: listing had no readable bids "
                              f"(portal reported totalBids={meta.get('totalBids')!r})")


def parse_local(text: str, tz: ZoneInfo) -> Optional[datetime]:
    """'2026-10-20 14:00:00.000' (agency wall clock, no offset) -> aware datetime.
    None for unparseable text and for wall times that do not exist or occur
    twice at a DST change: an unknown deadline beats a wrong one."""
    m = _LOCAL_TS.match((text or "").strip())
    if not m:
        return None
    y, mo, d, h, mi, s = (int(g) if g else 0 for g in m.groups())
    try:
        naive = datetime(y, mo, d, h, mi, s)
    except ValueError:
        return None
    dt = naive.replace(tzinfo=tz)
    if dt.astimezone(timezone.utc).astimezone(tz).replace(tzinfo=None) != naive:
        return None                                   # skipped (spring forward)
    if dt.replace(fold=1).utcoffset() != dt.utcoffset():
        return None                                   # repeated (fall back)
    return dt


class _Text(HTMLParser):
    _BLOCK = {"p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4", "ul", "ol"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self._BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        self.handle_starttag(tag, ())

    def handle_data(self, data):
        self.out.append(data)


def html_text(fragment: Any) -> str:
    if not isinstance(fragment, str) or not fragment.strip():
        return ""
    p = _Text()
    p.feed(fragment)
    p.close()
    text = html.unescape("".join(p.out)).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def _int(v: Any) -> Optional[int]:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _str(v: Any) -> str:
    return v.strip() if isinstance(v, str) else ""


class PlanetBidsAdapter(Adapter):
    platform = "planetbids"

    # -- network ------------------------------------------------------------

    def fetch(self, source: Source) -> list[RawResponse]:
        """Visit the public search page (scrolling for more pages while they
        still contain open bids), then each open bid's page and its Documents
        and Addenda tabs, keeping the JSON those pages load.

        Readiness is an explicit wait for the response we need, never
        `networkidle`: the portal's listing request can start after a quiet
        gap, and `networkidle` then returns before it (reproduced locally),
        which used to end the run with zero listings and no error."""
        from playwright.sync_api import sync_playwright

        url = search_url(source)
        check_robots(url, self.config.user_agent)
        delay_ms = self.config.request_delay_s * 1000
        captured: list[RawResponse] = []

        def on_response(resp):
            if not endpoint(resp.url)[0]:
                return
            ctype = resp.headers.get("content-type") or ""
            body: Any = None
            if "json" in ctype:
                try:
                    body = resp.json()
                except Exception as exc:
                    log.warning("%s: unreadable JSON from %s: %s", source.key, resp.url, exc)
            # Non-JSON and unreadable responses are kept (body None) so an
            # error status shows up in the coverage check instead of vanishing.
            captured.append(RawResponse(resp.url, resp.status, datetime.now(timezone.utc),
                                        ctype, body))

        def listing_page(n):
            return lambda r: (endpoint(r.url)[0] == "bids"
                              and endpoint(r.url)[1].get("cid") == str(source.portal_id)
                              and (_int(endpoint(r.url)[1].get("page")) or 1) == n)

        def for_bid(kind, bid_id):
            return lambda r: (endpoint(r.url)[0] == kind
                              and _int(endpoint(r.url)[1].get("bid_id")) == bid_id)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(user_agent=self.config.user_agent)
            page.on("response", on_response)
            page.goto(url, wait_until="domcontentloaded")
            if not wait_for(page, captured, listing_page(1), LISTING_TIMEOUT_S):
                summary = capture_summary(captured)
                title = page.title()
                browser.close()
                raise CollectionError(
                    f"{source.key}: no listing response within {LISTING_TIMEOUT_S}s of "
                    f"loading {url} (page title {title!r}; captured: {summary})")
            for _ in range(MAX_LISTING_PAGES - 1):
                pages = self._listing_pages(source, captured)
                last = max(pages)
                open_count, total = pages[last]
                if open_count == 0 or (total is not None and last >= total):
                    break
                page.wait_for_timeout(delay_ms)
                page.evaluate(_SCROLL_JS)
                if not wait_for(page, captured, listing_page(last + 1), PAGE_TIMEOUT_S):
                    log.warning("%s: scrolling did not load page %d", source.key, last + 1)
                    break
            for bid_id in self._open_bid_ids(source, captured):
                page.wait_for_timeout(delay_ms)
                page.goto(detail_page_url(source, bid_id), wait_until="domcontentloaded")
                if not wait_for(page, captured, for_bid("bid-details", bid_id), PAGE_TIMEOUT_S):
                    log.warning("%s bid %s: detail response not seen", source.key, bid_id)
                for tab, kind in (("Documents", "bid-downloadable-files"),
                                  ("Addenda/Emails", "bid-addenda")):
                    try:
                        page.get_by_role("tab", name=tab).click(timeout=10_000)
                    except Exception as exc:  # recorded as not_observed downstream
                        log.warning("%s bid %s: %s tab: %s", source.key, bid_id, tab, exc)
                        continue
                    if not wait_for(page, captured, for_bid(kind, bid_id), PAGE_TIMEOUT_S):
                        log.warning("%s bid %s: %s response not seen", source.key, bid_id, kind)
            browser.close()
        return captured

    def _listing_records(self, source, responses):
        for r in responses:
            if endpoint(r.url)[0] == "bids":
                yield from (rec for rec in self.parse(source, r) if rec["kind"] == "listing")

    def _listing_pages(self, source, responses) -> dict[int, tuple[int, Optional[int]]]:
        pages: dict[int, tuple[int, Optional[int]]] = {}
        for rec in self._listing_records(source, responses):
            n_open, _ = pages.get(rec["page"], (0, None))
            is_open = _str(rec["attributes"].get("stageStr")) in OPEN_STAGES
            pages[rec["page"]] = (n_open + is_open, rec["total_pages"])
        return pages

    def _open_bid_ids(self, source, responses) -> list[int]:
        seen: dict[int, None] = {}
        for rec in self._listing_records(source, responses):
            if _str(rec["attributes"].get("stageStr")) in OPEN_STAGES:
                seen.setdefault(rec["bid_id"], None)
        return list(seen)

    # -- pure mapping ---------------------------------------------------------

    def parse(self, source: Source, response: RawResponse) -> list[dict[str, Any]]:
        """Flatten one API response into tagged records. Unknown endpoints,
        error statuses, other agencies' data and malformed items yield nothing."""
        kind, query = endpoint(response.url)
        body = response.body
        if not kind or response.status != 200 or not isinstance(body, dict):
            return []
        data = body.get("data")
        items = data if isinstance(data, list) else [data] if isinstance(data, dict) else []
        base = {"url": response.url}
        out: list[dict[str, Any]] = []

        if kind == "bids":
            if query.get("cid") != str(source.portal_id):
                log.warning("%s: listing for portal %r ignored", source.key, query.get("cid"))
                return []
            meta = body.get("meta") if isinstance(body.get("meta"), dict) else {}
            page_no = _int(query.get("page")) or 1
            for item in items:
                rec = self._item(item, "listing", base)
                if rec is None or not _str(rec["attributes"].get("title")):
                    log.warning("%s: malformed listing item skipped: %r", source.key, item)
                    continue
                rec.update(page=page_no, total_pages=_int(meta.get("totalPages")))
                out.append(rec)
            return out

        bid_id = _int(query.get("bid_id"))
        if kind == "bid-details":
            for item in items[:1]:
                rec = self._item(item, "detail", base)
                if rec is None or rec["bid_id"] != bid_id:
                    continue
                rec["categories"] = [
                    {"code": _str(a.get("categoryId")), "name": _str(a.get("categoryName"))}
                    for a in self._included(body, "categories").values()
                ]
                out.append(rec)
        elif kind == "bid-downloadable-files" and bid_id is not None:
            out.append({**base, "kind": "files_seen", "bid_id": bid_id})
            out += [r for r in (self._item(i, "file", base, bid_id) for i in items) if r]
        elif kind == "bid-addenda" and bid_id is not None:
            out.append({**base, "kind": "addenda_seen", "bid_id": bid_id})
            atts = self._included(body, "bid-addendum-attachments")
            for item in items:
                rec = self._item(item, "addendum", base, bid_id)
                if rec is None:
                    continue
                rel = (((item.get("relationships") or {}).get("bidAddendumAttachments") or {})
                       .get("data") or [])
                rec["attachments"] = [atts[r.get("id")] for r in rel
                                      if isinstance(r, dict) and r.get("id") in atts]
                out.append(rec)
        return out

    @staticmethod
    def _item(item: Any, kind: str, base: dict, bid_id: Optional[int] = None):
        if not isinstance(item, dict) or not isinstance(item.get("attributes"), dict):
            return None
        attrs = item["attributes"]
        own = _int(attrs.get("bidId")) if kind in ("file", "addendum") else \
            _int(attrs.get("bidId") or item.get("id"))
        if kind in ("file", "addendum"):
            if own is not None and own != bid_id:
                return None
            own = bid_id
        if own is None:
            return None
        return {**base, "kind": kind, "bid_id": own, "attributes": attrs}

    @staticmethod
    def _included(body: dict, typ: str) -> dict[str, dict]:
        inc = body.get("included") if isinstance(body.get("included"), list) else []
        return {i.get("id"): i["attributes"] for i in inc
                if isinstance(i, dict) and i.get("type") == typ and isinstance(i.get("attributes"), dict)}

    def assemble(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Group parsed records into one merged record per listed bid, in
        listing order. A bid seen on two pages (the list shifted between
        scrolls) is kept once, first sighting wins."""
        merged: dict[int, dict[str, Any]] = {}
        extra: dict[int, dict[str, Any]] = {}
        for rec in records:
            b = rec["bid_id"]
            if rec["kind"] == "listing":
                merged.setdefault(b, {"bid_id": b, "listing": rec["attributes"],
                                      "listing_url": rec["url"]})
                continue
            e = extra.setdefault(b, {})
            if rec["kind"] == "detail":
                e.update(detail=rec["attributes"], detail_url=rec["url"],
                         categories=rec["categories"])
            elif rec["kind"] == "files_seen":
                e.setdefault("files", []); e["files_url"] = rec["url"]
            elif rec["kind"] == "addenda_seen":
                e.setdefault("addenda", []); e["addenda_url"] = rec["url"]
            elif rec["kind"] == "file":
                e.setdefault("files", []).append(rec["attributes"])
            elif rec["kind"] == "addendum":
                e.setdefault("addenda", []).append({**rec["attributes"],
                                                    "attachments": rec["attachments"]})
        for b, m in merged.items():
            m.update(extra.get(b, {}))
        return list(merged.values())

    def collect(self, source: Source) -> list[Bid]:
        responses = self.fetch(source)
        check_listing_coverage(source, responses)
        records = [rec for r in responses for rec in self.parse(source, r)]
        bids: list[Bid] = []
        for rec in self.assemble(records):
            try:
                bids.append(self.normalize(source, rec, None))
            except (ValueError, TypeError, KeyError) as exc:
                log.warning("%s: bid %s skipped: %s", source.key, rec.get("bid_id"), exc)
        return bids

    def normalize(self, source: Source, record: dict[str, Any],
                  response: Optional[RawResponse] = None) -> Bid:
        """Merged record (see assemble) -> Bid. Values come only from the
        fields named here; anything absent stays empty, and absent detail
        responses are reported in not_observed rather than read as empty."""
        bid_id: int = record["bid_id"]
        listing: dict = record.get("listing") or {}
        detail: Optional[dict] = record.get("detail")
        src = detail or listing
        tz = self.config.timezone

        number = _str(src.get("invitationNum")) or _str(listing.get("invitationNum"))
        number_source = "invitationNum"
        if not number:
            number, number_source = f"PB-{bid_id}", "planetbids bidId (no invitation number listed)"
        posted_text = _str(src.get("issueDate"))
        due_text = _str(src.get("bidDueDate"))

        not_observed: list[str] = []
        description = prebid = est = ""
        if detail is None:
            not_observed += DETAIL_FIELDS
        else:
            parts = [html_text(detail.get("scope"))]
            for label in ("details", "notes"):
                t = html_text(detail.get(label))
                if t:
                    parts.append(f"{label.capitalize()}: {t}")
            description = "\n\n".join(p for p in parts if p)
            prebid = self._prebid(detail)
            est = _str(detail.get("estimatedValue"))

        files, addenda = record.get("files"), record.get("addenda")
        detail_url = detail_page_url(source, bid_id)
        if files is None or addenda is None:
            not_observed.append("documents")
            documents: list[dict[str, str]] = []
        else:
            documents = self._documents(detail_url, files, addenda)

        evidence = {k: record[k] for k in ("listing_url", "detail_url", "files_url", "addenda_url")
                    if record.get(k)}
        return Bid(
            agency=source.key,
            bid_number=number,
            title=_str(src.get("title")) or _str(listing.get("title")),
            detail_url=detail_url,
            source_url=record.get("detail_url") or record.get("listing_url") or "",
            description=description,
            posted_at=parse_local(posted_text, tz), posted_text=posted_text,
            due_at=parse_local(due_text, tz), due_text=due_text,
            prebid_info=prebid,
            est_value=est,
            status=_str(src.get("stageStr")),
            documents=documents,
            not_observed=tuple(not_observed),
            raw={
                "platform": "planetbids", "portal_id": str(source.portal_id),
                "bid_id": bid_id, "bid_number_source": number_source,
                "agency_name": source.agency, "department": _str((detail or {}).get("deptName")),
                "listing": listing, "detail": detail, "categories": record.get("categories"),
                "files": files, "addenda": addenda,
                "evidence": evidence, "not_observed": not_observed,
            },
        )

    @staticmethod
    def _prebid(detail: dict) -> str:
        if detail.get("preBidMeeting") != 1:
            return ""
        flag = detail.get("preBidMtgMandatory")
        req = {0: "attendance not required", 1: "attendance required"}.get(
            flag, f"attendance flag {flag!r}")
        bits = [f"Pre-bid meeting {_str(detail.get('preBidMeetingDate'))}".strip(), req]
        loc = _str(detail.get("preBidMtgLocation"))
        if loc:
            bits.append(loc)
        return "; ".join(bits)

    @staticmethod
    def _documents(detail_url: str, files: list[dict], addenda: list[dict]) -> list[dict[str, str]]:
        """Current (non-recalled) documents and addendum attachments. The url is
        a locator on the public bid page (tab + PlanetBids id), not a download
        link: downloads go through the portal."""
        docs: list[dict[str, str]] = []
        for f in files:
            fid = _int(f.get("downloadableFileId"))
            if fid is None or f.get("recalled") is True:
                continue
            name = _str(f.get("fileTitle")) or _str(f.get("filename"))
            if f.get("publiclyVisible") is False:
                name += " (requires login)"
            docs.append({"name": name, "url": f"{detail_url}#bidDocs/{fid}"})
        for a in addenda:
            aid = _int(a.get("addendaId"))
            if aid is None or a.get("recalled") is True:
                continue
            label = f"Addendum {_str(a.get('addendaNum'))}: {_str(a.get('addendaTitle'))}".strip()
            atts = [t for t in a.get("attachments") or []
                    if _int(t.get("attachmentId")) is not None and t.get("recalled") is not True]
            if not atts:
                docs.append({"name": label, "url": f"{detail_url}#bidAddendaAndEmails/addendum-{aid}"})
            for t in atts:
                fname = _str(t.get("fileTitle")) or _str(t.get("filename"))
                docs.append({"name": f"{label} - {fname}",
                             "url": f"{detail_url}#bidAddendaAndEmails/{_int(t['attachmentId'])}"})
        return docs
