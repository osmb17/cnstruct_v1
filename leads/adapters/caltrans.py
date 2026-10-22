"""Caltrans discovery sources (official, public, no login).

caltrans-lookahead
    Tableau's standard CSV export of the public "Project List" view behind the
    24-Month Advertise Look Ahead dashboard. One row per planned project, with
    Caltrans' own planning quantities. Units come from the dashboard's axis
    labels (Bar Reinforcing Steel and Structural Steel in pounds; Structural
    Concrete, PCC, Aggregate Base, Imported Borrow and Roadway Excavation in
    cubic yards; Asphalt Concrete in tons). These are planning estimates
    published by Caltrans, not takeoffs, and 0 means "none listed".

caltrans-ccop
    https://ccop.dot.ca.gov/allProjects, a server-rendered table of the
    contracts currently advertised (no JavaScript needed). Only Caltrans
    construction contracts (ID "DD-EEEEEP", linked to the advertisement page)
    are kept; Cal eProcure service solicitations (IDs like "07A6506") are
    skipped as non-construction.

Identity: agency "caltrans", bid number "<district>-<EA>" (e.g. "05-1K680").
The advertisement contract number is the district, the 5-character EA and a
final phase digit (05-1K6804 <-> look-ahead District 05, EA 1K680), verified
on three live pairs. Both sources therefore land on the same lead; the store's
source priority keeps the advertisement's title/status/dates authoritative.

Plain HTTPS GETs, one request per source per run, with a descriptive
User-Agent. No API keys, no login, no browser automation.
"""
from __future__ import annotations

import csv
import io
import logging
import re
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from html import unescape
from html.parser import HTMLParser
from typing import Any, Optional

from leads.adapters.base import Adapter, RawResponse
from leads.adapters.planetbids import CollectionError
from leads.config import Source
from leads.schema import Bid
from leads.territory import match

log = logging.getLogger("cnstruct.leads.caltrans")

LOOKAHEAD_VIEW = ("https://tableau-public.dot.ca.gov/t/ProjectManagement/views/"
                  "24-MonthAdvertiseLookAhead/ProjectList")
LOOKAHEAD_CSV = LOOKAHEAD_VIEW + ".csv"
CCOP_URL = "https://ccop.dot.ca.gov/allProjects"
AGENCY = "caltrans"

# CSV column -> (fact key, unit). Units: dashboard axis labels.
QUANTITIES = {
    "Bar Reinforcing Steel": ("bar_reinforcing_steel", "lb"),
    "Structural Concrete": ("structural_concrete", "cy"),
    "Structural Steel": ("structural_steel", "lb"),
    "Portland Cement Concrete": ("portland_cement_concrete", "cy"),
    "Asphalt Concrete": ("asphalt_concrete", "ton"),
    "Aggregate Base": ("aggregate_base", "cy"),
    "Imported Borrow": ("imported_borrow", "cy"),
    "Roadway Excavation": ("roadway_excavation", "cy"),
}
ESTIMATES = {"Roadway Capital Estimate": "roadway_capital_estimate_usd",
             "Bridge Capital Estimate": "bridge_capital_estimate_usd"}
LOOKAHEAD_REQUIRED = {"Project Id", "District", "EA", "County", "Ct Work Desc Long", "Route",
                      "Adv Finish Date", *QUANTITIES, *ESTIMATES}
CONTRACT_ID = re.compile(r"^(?P<district>\d{2})-(?P<ea>[0-9A-Z]{5})(?P<phase>\d)$")
CCOP_LABELS = ("Project ID", "Project Title", "County", "License", "Advertise Date", "Bid Date", "Status")


def http_get(url: str, user_agent: str, timeout_s: float = 60.0) -> RawResponse:
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = resp.read().decode(resp.headers.get_content_charset() or "utf-8", "replace")
            return RawResponse(url, resp.status, datetime.now(timezone.utc),
                               resp.headers.get("Content-Type") or "", body)
    except urllib.error.HTTPError as exc:
        raise CollectionError(f"{url}: HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise CollectionError(f"{url}: unreachable ({type(exc).__name__})") from None


def _num(text: str) -> Optional[float | int]:
    t = (text or "").replace(",", "").strip()
    if not t:
        return None
    try:
        v = float(t)
    except ValueError:
        return None
    return int(v) if v.is_integer() else v


def _us_date(text: str) -> Optional[str]:
    """'10/5/2026 5:00:00 PM' -> '2026-10-05'. Milestone times are a constant
    5:00 PM placeholder, so only the date is kept."""
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})\b", (text or "").strip())
    if not m:
        return None
    try:
        return date(int(m[3]), int(m[1]), int(m[2])).isoformat()
    except ValueError:
        return None


def _iso_date(text: str) -> Optional[str]:
    t = (text or "").strip()
    try:
        return date.fromisoformat(t).isoformat() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t) else None
    except ValueError:
        return None


class _LookaheadBase(Adapter):
    def _territory(self):
        return self.config.territory_counties


class CaltransLookaheadAdapter(_LookaheadBase):
    platform = "caltrans-lookahead"

    def fetch(self, source: Source) -> list[RawResponse]:
        return [http_get(LOOKAHEAD_CSV, self.config.user_agent)]

    def parse(self, source: Source, response: RawResponse) -> list[dict[str, Any]]:
        if response.status != 200 or not isinstance(response.body, str):
            raise CollectionError(f"look-ahead export unusable (HTTP {response.status})")
        reader = csv.DictReader(io.StringIO(response.body.lstrip("﻿")))
        missing = LOOKAHEAD_REQUIRED - set(reader.fieldnames or ())
        if missing:
            raise CollectionError(f"look-ahead export changed: missing columns {sorted(missing)}")
        rows = list(reader)
        if not rows:
            raise CollectionError("look-ahead export has no projects")
        out = []
        for row in rows:
            cm = match(row.get("County", ""), self._territory())
            if not cm.in_territory:
                continue
            if not (row.get("District") or "").strip() or not (row.get("EA") or "").strip():
                log.warning("look-ahead row without District/EA skipped: %s", row.get("Project Id"))
                continue
            out.append({"row": row, "county": cm})
        log.info("look-ahead: %d projects statewide, %d in territory", len(rows), len(out))
        return out

    def normalize(self, source: Source, record: dict[str, Any], response: RawResponse) -> Bid:
        row, cm = record["row"], record["county"]
        district, ea = row["District"].strip().zfill(2), row["EA"].strip().upper()
        desc = (row.get("Ct Work Desc Long") or "").strip()
        quantities = {key: {"value": _num(row.get(col, "")), "unit": unit, "column": col}
                      for col, (key, unit) in QUANTITIES.items()}
        estimates = {key: _num(row.get(col, "")) for col, key in ESTIMATES.items()}
        est_bits = [f"{label} ${estimates[key]:,}" for label, key in
                    (("roadway capital", "roadway_capital_estimate_usd"),
                     ("bridge capital", "bridge_capital_estimate_usd")) if estimates[key]]
        facts = {
            "project_id": (row.get("Project Id") or "").strip(), "district": district, "ea": ea,
            "county_published": row.get("County", "").strip(), "counties": list(cm.counties),
            "cross_county": cm.cross_county, "route": (row.get("Route") or "").strip(),
            "postmile_back": _num(row.get("Bkpm", "")), "postmile_ahead": _num(row.get("Ahpm", "")),
            "expected_advertise_date": _us_date(row.get("Adv Finish Date", "")),
            "expected_advertise_text": (row.get("Adv Finish Date") or "").strip(),
            "ready_to_list_date": _us_date(row.get("Rtl Finish Date", "")),
            "ready_to_list_percent": _num(row.get("Rtl Percent Comp", "")),
            "construction_allocation_date": _us_date(row.get("Construction Allocation", "")),
            "construction_allocation_approved": (row.get("Constr Allo Appr") or "").strip(),
            "quantities": quantities, "estimates": estimates,
            "quantity_basis": "Caltrans planning estimate (24-Month Advertise Look Ahead); not a takeoff",
            "verified_at": response.fetched_at.isoformat(),
        }
        return Bid(
            agency=AGENCY, bid_number=f"{district}-{ea}", title=desc, description=desc,
            detail_url=LOOKAHEAD_VIEW, source_url=response.url,
            status="Planned (24-month advertise look-ahead)",
            est_value=("Caltrans " + "; ".join(est_bits) + " (capital estimates, not rebar value)")
            if est_bits else "",
            not_observed=("posted_at", "due_at", "prebid_info", "documents"),
            raw={"platform": self.platform, "source_key": source.key, "facts": facts, "row": row},
        )


class _CcopTable(HTMLParser):
    """Rows of #projectsTable as {data-label: text}, plus the Project ID link."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_table = False
        self.rows: list[dict[str, str]] = []
        self.headers: list[str] = []
        self._row: Optional[dict[str, str]] = None
        self._label: Optional[str] = None
        self._buf: list[str] = []
        self._in_th = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table" and a.get("id") == "projectsTable":
            self.in_table = True
        if not self.in_table:
            return
        if tag == "tr":
            self._row = {}
        elif tag == "th":
            self._in_th, self._buf = True, []
        elif tag == "td" and self._row is not None:
            self._label, self._buf = a.get("data-label", ""), []
        elif tag == "a" and self._row is not None and self._label == "Project ID":
            self._row["_href"] = unescape(a.get("href", ""))

    def handle_endtag(self, tag):
        if not self.in_table:
            return
        if tag == "th" and self._in_th:
            self.headers.append(" ".join("".join(self._buf).split()))
            self._in_th = False
        elif tag == "td" and self._label is not None and self._row is not None:
            self._row[self._label] = " ".join("".join(self._buf).replace("​", "").split())
            self._label = None
        elif tag == "tr" and self._row is not None:
            if any(k != "_href" for k in self._row):
                self.rows.append(self._row)
            self._row = None
        elif tag == "table":
            self.in_table = False

    def handle_data(self, data):
        if self._label is not None or self._in_th:
            self._buf.append(data)


class CaltransCcopAdapter(_LookaheadBase):
    platform = "caltrans-ccop"

    def fetch(self, source: Source) -> list[RawResponse]:
        return [http_get(CCOP_URL, self.config.user_agent)]

    def parse(self, source: Source, response: RawResponse) -> list[dict[str, Any]]:
        if response.status != 200 or not isinstance(response.body, str):
            raise CollectionError(f"CCOP list unusable (HTTP {response.status})")
        table = _CcopTable()
        table.feed(response.body)
        if [h for h in CCOP_LABELS if h not in table.headers]:
            raise CollectionError(f"CCOP table changed: headers {table.headers}")
        if not table.rows:
            raise CollectionError("CCOP table has no projects")
        out, skipped = [], 0
        for row in table.rows:
            cm = match(row.get("County", ""), self._territory())
            if not cm.in_territory:
                continue
            m = CONTRACT_ID.match(row.get("Project ID", ""))
            if not m or "cdotprod.service-now.com" not in row.get("_href", ""):
                skipped += 1                 # Cal eProcure service solicitation
                continue
            out.append({"row": row, "county": cm, "id": m})
        log.info("CCOP: %d listed, %d construction contracts in territory, %d service solicitations skipped",
                 len(table.rows), len(out), skipped)
        return out

    def normalize(self, source: Source, record: dict[str, Any], response: RawResponse) -> Bid:
        row, cm, m = record["row"], record["county"], record["id"]
        facts = {
            "contract_number": row["Project ID"], "district": m["district"], "ea": m["ea"],
            "county_published": row.get("County", ""), "counties": list(cm.counties),
            "cross_county": cm.cross_county, "license": row.get("License", ""),
            "advertise_date": _iso_date(row.get("Advertise Date", "")),
            "bid_open_date": _iso_date(row.get("Bid Date", "")),
            "verified_at": response.fetched_at.isoformat(),
        }
        return Bid(
            agency=AGENCY, bid_number=f"{m['district']}-{m['ea']}", title=row.get("Project Title", ""),
            detail_url=row["_href"], source_url=response.url,
            # Date-only on the portal: no time is published, so no timestamp is invented.
            posted_text=row.get("Advertise Date", ""), due_text=row.get("Bid Date", ""),
            status=row.get("Status", ""),
            not_observed=("description", "prebid_info", "est_value", "documents"),
            raw={"platform": self.platform, "source_key": source.key, "facts": facts,
                 "row": {k: v for k, v in row.items()}},
        )
