"""The shared Bid record every adapter normalizes into, plus change detection.

Identity is (agency key, bid number). Deadlines are timezone-aware datetimes
(so Postgres can sort by them as TIMESTAMPTZ) and the portal's own text is kept
beside each one (posted_text / due_text) so an estimator can always see what
the agency actually printed. A deadline the adapter cannot parse stays None
with its text preserved: an unknown date beats a wrong one.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

# Fields whose change is worth an event (and a digest mention). The verbatim
# texts are excluded: a reformatted date with the same instant is not news.
TRACKED_FIELDS: tuple[str, ...] = (
    "title", "description", "posted_at", "due_at", "prebid_info",
    "est_value", "status", "detail_url", "documents",
)


# Title and link are the minimum a source must observe. Everything else may be
# reported as not observed (e.g. an email alert without a stage or deadline).
_SKIPPABLE = frozenset(TRACKED_FIELDS) - {"title", "detail_url"}
# Verbatim evidence that belongs to a tracked field: skipped together with it.
EVIDENCE_OF = {"due_at": "due_text", "posted_at": "posted_text"}


@dataclass
class Bid:
    agency: str                          # config Source.key
    bid_number: str
    title: str
    detail_url: str                      # human-facing page for this bid
    source_url: str = ""                 # exact URL the data was read from (evidence)
    description: str = ""
    posted_at: Optional[datetime] = None
    posted_text: str = ""
    due_at: Optional[datetime] = None
    due_text: str = ""
    prebid_info: str = ""
    est_value: str = ""                  # verbatim as listed; never inferred
    status: str = ""                     # verbatim portal status
    documents: list[dict[str, str]] = field(default_factory=list)  # [{name, url}]
    raw: dict[str, Any] = field(default_factory=dict)              # source record as received
    # Tracked fields this scrape did not observe (e.g. a detail page that was
    # not fetched). They are neither compared nor overwritten, so a partial
    # scrape never reads as "description removed". Not stored.
    not_observed: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        self.not_observed = tuple(self.not_observed)
        bad = [f for f in self.not_observed if f not in _SKIPPABLE]
        if bad:
            raise ValueError(f"not_observed may only name optional tracked fields, got {bad}")
        for f in self.not_observed:
            if getattr(self, f) not in (None, "", []) or getattr(self, EVIDENCE_OF.get(f, f), "") not in (None, "", []):
                raise ValueError(f"{f} is marked not_observed but has a value")
        self.bid_number = normalize_bid_number(self.bid_number)
        self.title = _clean(self.title)
        self.description = _clean(self.description)
        for name in ("posted_at", "due_at"):
            dt = getattr(self, name)
            if dt is not None and dt.tzinfo is None:
                raise ValueError(f"{name} must be timezone-aware (localize agency time first)")
        self.documents = sorted(
            ({"name": _clean(d.get("name", "")), "url": d.get("url", "")} for d in self.documents),
            key=lambda d: (d["url"], d["name"]),
        )

    @property
    def key(self) -> tuple[str, str]:
        return (self.agency, self.bid_number)

    def tracked(self) -> dict[str, Any]:
        d = asdict(self)
        return {k: d[k] for k in TRACKED_FIELDS}

    def fingerprint(self) -> str:
        d = {k: _norm(v) for k, v in self.tracked().items()}
        if self.due_at is None and self.due_text:
            d["due_text_unparsed"] = self.due_text    # date-only deadlines (see diff)
        blob = json.dumps(d, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()


def normalize_bid_number(raw: str) -> str:
    """Canonical bid number for dedupe: trimmed, inner whitespace collapsed,
    upper-cased. Punctuation is kept ("PW 25-90" and "PW25-90" stay distinct)
    because agencies use it meaningfully and a false merge loses a lead."""
    s = re.sub(r"\s+", " ", (raw or "").strip()).upper()
    if not s:
        raise ValueError("bid without a bid number cannot be deduplicated")
    return s


def _clean(s: str) -> str:
    return re.sub(r"[ \t]+", " ", (s or "").replace("\r\n", "\n")).strip()


def diff(old: dict[str, Any], new: Bid) -> dict[str, dict[str, Any]]:
    """Tracked fields that differ between a stored row and a fresh scrape,
    as {field: {"old": ..., "new": ...}}. Empty dict = unchanged."""
    cur = new.tracked()
    changes = {
        k: {"old": old.get(k), "new": cur[k]}
        for k in TRACKED_FIELDS
        if k not in new.not_observed and _norm(old.get(k)) != _norm(cur[k])
    }
    # A deadline published without a time (e.g. Caltrans "2026-11-18") has no
    # timestamp on either side; its text is then the only evidence of a move.
    if ("due_at" not in changes and "due_at" not in new.not_observed
            and new.due_at is None and old.get("due_at") is None
            and old.get("due_text") and new.due_text and old["due_text"] != new.due_text):
        changes["due_at"] = {"old": old["due_text"], "new": new.due_text}
    return changes


def classify(changes: dict[str, dict[str, Any]]) -> str:
    """Event kind for a change set, most significant first."""
    if "status" in changes:
        return "status"
    if "documents" in changes:
        old = {d["url"] for d in changes["documents"]["old"] or []}
        if any(d["url"] not in old for d in changes["documents"]["new"]):
            return "addendum"
    if "due_at" in changes:
        return "due_date"
    return "changed"


def _norm(v: Any) -> Any:
    """Comparison form. Datetimes compare as UTC instants, so the same deadline
    read back from Postgres (UTC) and freshly scraped (Pacific) is equal."""
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc).isoformat()
    if isinstance(v, (list, dict)):
        return json.dumps(v, sort_keys=True, default=str)
    return str(v)
