"""Persist bids: dedupe by (agency, bid_number), record changes, log runs.

plan_write() is the pure decision (testable without a database); save() applies
it with psycopg2 against the tables declared in api/db.py.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Optional

from leads.schema import EVIDENCE_OF, TRACKED_FIELDS, Bid, classify, diff
from leads.prefilter import prefilter

# Stored alongside the tracked fields but not change-tracked themselves.
_EVIDENCE_FIELDS = ("source_url", "posted_text", "due_text")


# When two platforms list the same lead, the higher one owns the shared fields
# (title, status, dates, link). Equal priority keeps the original behavior
# (last writer updates). The Caltrans advertisement outranks the look-ahead
# forecast; everything else is 0.
SOURCE_PRIORITY = {"caltrans-ccop": 20, "caltrans-lookahead": 10}
# Published quantities that matter to a rebar supplier. They live in the
# per-source facts, not in tracked fields, so a change is recorded as its own
# "quantity" event (whichever source owns the shared fields).
WATCHED_QUANTITIES = ("bar_reinforcing_steel", "structural_concrete")


def quantity_changes(old_facts: Optional[dict], new_facts: dict) -> dict[str, dict[str, Any]]:
    if not old_facts:
        return {}
    def val(f, k):
        return ((f.get("quantities") or {}).get(k) or {}).get("value")
    return {k: {"old": val(old_facts, k), "new": val(new_facts, k)} for k in WATCHED_QUANTITIES
            if val(old_facts, k) != val(new_facts, k)}


def outranked(existing_primary: str, incoming: str) -> bool:
    return SOURCE_PRIORITY.get(incoming, 0) < SOURCE_PRIORITY.get(existing_primary or "", 0)


@dataclass
class WritePlan:
    action: str                         # insert | update | touch
    event_kind: Optional[str] = None    # None for a plain touch
    changes: dict[str, Any] = field(default_factory=dict)


def plan_write(existing: Optional[dict[str, Any]], bid: Bid) -> WritePlan:
    if existing is None:
        return WritePlan("insert", "new")
    if outranked(existing.get("primary_platform", ""), bid.raw.get("platform", "")):
        return WritePlan("touch")            # evidence goes to bid_lead_sources only
    if existing.get("fingerprint") == bid.fingerprint():
        return WritePlan("touch")
    changes = diff(existing, bid)
    if not changes:                     # fingerprint drift only
        return WritePlan("touch")
    return WritePlan("update", classify(changes), changes)


def connect(dsn: str):
    import psycopg2  # lazy, like api/db.py
    return psycopg2.connect(dsn)


def ensure_schema() -> None:
    """Create/upgrade the bid lead tables via the shared manifest in api/db.py."""
    from api import db
    db.init_db()


def _row_values(bid: Bid) -> dict[str, Any]:
    pf = prefilter(bid.title, bid.description)
    vals: dict[str, Any] = {k: getattr(bid, k) for k in TRACKED_FIELDS + _EVIDENCE_FIELDS}
    vals["documents"] = json.dumps(bid.documents)
    vals.update(
        agency=bid.agency, bid_number=bid.bid_number,
        raw=json.dumps(bid.raw, default=str), fingerprint=bid.fingerprint(),
        prefilter_score=pf.score, prefilter_hits=json.dumps(pf.hits),
    )
    return vals


def save(conn, bid: Bid, source_key: str = "") -> WritePlan:
    """Upsert one bid and append an event when it is new or changed, and keep
    this source's own snapshot in bid_lead_sources. Caller commits (one
    transaction per source run)."""
    platform = bid.raw.get("platform", "")
    with conn.cursor() as cur:
        cols = ("id", "fingerprint", "primary_platform", "due_text") + TRACKED_FIELDS
        cur.execute(
            f"SELECT {', '.join(cols)} FROM bid_leads WHERE agency = %s AND bid_number = %s",
            bid.key,
        )
        row = cur.fetchone()
        existing = dict(zip(cols, row)) if row else None
        plan = plan_write(existing, bid)
        vals = _row_values(bid)

        vals["primary_platform"] = platform
        if plan.action == "insert":
            names = list(vals)
            cur.execute(
                f"INSERT INTO bid_leads ({', '.join(names)}) "
                f"VALUES ({', '.join(['%s'] * len(names))}) RETURNING id",
                [vals[n] for n in names],
            )
            lead_id = cur.fetchone()[0]
        else:
            assert existing is not None
            lead_id = existing["id"]
            demoted = outranked(existing.get("primary_platform", ""), platform)
            if plan.action == "update":
                skip = {"agency", "bid_number", *_unobserved(bid)}
                names = [n for n in vals if n not in skip]
                sets = ", ".join(f"{n} = %s" for n in names)
                cur.execute(
                    f"UPDATE bid_leads SET {sets}, last_seen_at = now(), "
                    f"last_changed_at = now() WHERE id = %s",
                    [vals[n] for n in names] + [lead_id],
                )
            else:
                # Evidence (source URL, verbatim deadline text) stays current
                # even when nothing tracked changed, unless it was not observed.
                skip = _unobserved(bid)
                names = [] if demoted else [n for n in ("source_url", "posted_text", "due_text", "raw")
                                            if n not in skip]
                cur.execute(
                    "UPDATE bid_leads SET last_seen_at = now()"
                    + "".join(f", {n} = %s" for n in names) + " WHERE id = %s",
                    [vals[n] for n in names] + [lead_id],
                )

        if plan.event_kind:
            cur.execute(
                "INSERT INTO bid_lead_events (lead_id, kind, diff) VALUES (%s, %s, %s)",
                (lead_id, plan.event_kind, json.dumps(plan.changes, default=str)),
            )
        if source_key:
            cur.execute("SELECT facts FROM bid_lead_sources WHERE lead_id = %s AND source_key = %s",
                        (lead_id, source_key))
            prev = cur.fetchone()
            prev_facts = (json.loads(prev[0]) if isinstance(prev[0], str) else prev[0]) if prev else None
            qchg = quantity_changes(prev_facts, bid.raw.get("facts", {}))
            if qchg:
                cur.execute("INSERT INTO bid_lead_events (lead_id, kind, diff) VALUES (%s, 'quantity', %s)",
                            (lead_id, json.dumps(qchg, default=str)))
                cur.execute("UPDATE bid_leads SET last_changed_at = now() WHERE id = %s", (lead_id,))
            cur.execute(
                "INSERT INTO bid_lead_sources (lead_id, source_key, platform, source_url, facts) "
                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (lead_id, source_key) DO UPDATE SET "
                "platform = EXCLUDED.platform, source_url = EXCLUDED.source_url, "
                "facts = EXCLUDED.facts, last_verified_at = now()",
                (lead_id, source_key, platform, bid.source_url,
                 json.dumps(bid.raw.get("facts", {}), default=str)),
            )
    return plan


def upsert_contractor(conn, name: str, is_customer: bool = False, watchlist: bool = False) -> int:
    from leads.contractors import name_key
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO bid_contractors (name, name_key, is_customer, watchlist) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (name_key) DO UPDATE SET is_customer = bid_contractors.is_customer OR EXCLUDED.is_customer, "
            "watchlist = bid_contractors.watchlist OR EXCLUDED.watchlist RETURNING id",
            (name.strip(), name_key(name), is_customer, watchlist))
        return cur.fetchone()[0]


def link_contractor(conn, lead_id: int, contractor_id: int, role: str, evidence_url: str,
                    evidence_text: str = "", observed_at=None, source_key: str = "") -> None:
    """Record a contractor's role on a lead. Requires public evidence."""
    from leads.contractors import ROLES
    if role not in ROLES:
        raise ValueError(f"unknown contractor role {role!r}")
    if not (evidence_url or "").startswith("https://"):
        raise ValueError("a contractor role needs the public evidence URL")
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO bid_lead_contractors (lead_id, contractor_id, role, source_key, evidence_url, "
            "evidence_text, observed_at) VALUES (%s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (lead_id, contractor_id, role) DO UPDATE SET evidence_url = EXCLUDED.evidence_url, "
            "evidence_text = EXCLUDED.evidence_text, observed_at = EXCLUDED.observed_at",
            (lead_id, contractor_id, role, source_key, evidence_url, evidence_text, observed_at))


def _unobserved(bid: Bid) -> set[str]:
    """Columns a write must leave alone: not-observed fields and their evidence."""
    return {*bid.not_observed, *(EVIDENCE_OF[f] for f in bid.not_observed if f in EVIDENCE_OF)}


class MessageLedger:
    """Processed-message bookkeeping for mailbox sources (bid_lead_messages).
    Writes share the caller's transaction, so a failed source run rolls back
    its bids and its message marks together."""

    def __init__(self, conn):
        self.conn = conn

    def statuses(self, source_key: str, message_ids: list[str]) -> dict[str, str]:
        if not message_ids:
            return {}
        with self.conn.cursor() as cur:
            cur.execute("SELECT message_id, status FROM bid_lead_messages "
                        "WHERE source_key = %s AND message_id = ANY(%s)",
                        (source_key, list(message_ids)))
            return dict(cur.fetchall())

    def record(self, source_key: str, meta: dict[str, Any], status: str, kind: str) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO bid_lead_messages (source_key, message_id, provider_id, received_at, "
                "sender, subject, raw_sha256, status, kind, evidence) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (source_key, message_id) DO UPDATE SET status = EXCLUDED.status, "
                "kind = EXCLUDED.kind, evidence = EXCLUDED.evidence, processed_at = now()",
                (source_key, meta["message_id"], meta.get("provider_id", ""), meta.get("received_at"),
                 meta.get("sender", ""), meta.get("subject", ""), meta.get("raw_sha256", ""),
                 status, kind, json.dumps(meta.get("evidence", {}), default=str)),
            )

    def last_recognized_at(self, source_key: str):
        with self.conn.cursor() as cur:
            cur.execute("SELECT max(received_at) FROM bid_lead_messages "
                        "WHERE source_key = %s AND status = 'parsed'", (source_key,))
            return cur.fetchone()[0]


def last_good_count(conn, source_key: str) -> Optional[int]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT listing_count FROM bid_lead_runs WHERE source_key = %s AND error = '' "
            "ORDER BY id DESC LIMIT 1",
            (source_key,),
        )
        row = cur.fetchone()
    return row[0] if row else None


def record_run(conn, source_key: str, count: int, error: str, counts: dict[str, int]) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO bid_lead_runs (source_key, listing_count, error, actions) "
            "VALUES (%s, %s, %s, %s)",
            (source_key, count, error, json.dumps(counts)),
        )
    conn.commit()
