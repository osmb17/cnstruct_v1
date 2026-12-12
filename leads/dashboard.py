"""Read model for the Vista Bids dashboard, built from persisted discovery data
(bid_leads + bid_lead_sources + contractor tables + per-user review status).

Review status lives in bid_lead_status, keyed by (user, lead id). Discovery
never writes that table, and one project is one lead id however many sources
list it and whatever its stage, so re-runs, moved deadlines, new quantities and
planned -> advertised never reset a decision. A separate "updated since your
review" flag comes from bid_lead_events newer than the review.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any, Optional

from leads import config as cfg
from leads.priority import priority
from leads.rebar_score import rank

REVIEW_STATUSES = ("new", "reviewed", "interested", "not_interested")
ROLE_LABELS = {"plan_holder": "Plan holder", "bidder": "Confirmed bidder",
               "low_bidder": "Low bidder", "awarded": "Awarded contractor"}
ADVERTISED_PLATFORMS = {"caltrans-ccop"}
PLANNED_PLATFORMS = {"caltrans-lookahead"}
_LEAD_COLS = ("id", "agency", "bid_number", "title", "description", "status", "detail_url",
              "source_url", "due_at", "due_text", "posted_text", "est_value", "primary_platform",
              "first_seen_at", "last_seen_at", "last_changed_at", "review_status", "reviewed_at")


# -- queries --------------------------------------------------------------------

def fetch(conn, user_id: str, lead_id: Optional[int] = None) -> list[dict[str, Any]]:
    """Leads with their sources, contractors, events and this user's review."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT l.id, l.agency, l.bid_number, l.title, l.description, l.status, l.detail_url, "
            "l.source_url, l.due_at, l.due_text, l.posted_text, l.est_value, l.primary_platform, "
            "l.first_seen_at, l.last_seen_at, l.last_changed_at, COALESCE(s.status, 'new'), s.updated_at "
            "FROM bid_leads l LEFT JOIN bid_lead_status s ON s.lead_id = l.id AND s.clerk_user_id = %s"
            + (" WHERE l.id = %s" if lead_id is not None else "") + " ORDER BY l.id",
            (user_id, lead_id) if lead_id is not None else (user_id,))
        leads = [dict(zip(_LEAD_COLS, r)) for r in cur.fetchall()]
        ids = [l["id"] for l in leads]
        if not ids:
            return []
        by_id = {l["id"]: {**l, "sources": [], "contractors": [], "events": []} for l in leads}
        cur.execute("SELECT lead_id, source_key, platform, source_url, facts, last_verified_at "
                    "FROM bid_lead_sources WHERE lead_id = ANY(%s) ORDER BY id", (ids,))
        for lid, key, platform, url, facts, verified in cur.fetchall():
            by_id[lid]["sources"].append({"source_key": key, "platform": platform, "source_url": url,
                                          "facts": _json(facts), "last_verified_at": verified})
        cur.execute("SELECT lc.lead_id, c.name, c.is_customer, c.watchlist, lc.role, lc.evidence_url, "
                    "lc.evidence_text, lc.observed_at, lc.source_key FROM bid_lead_contractors lc "
                    "JOIN bid_contractors c ON c.id = lc.contractor_id WHERE lc.lead_id = ANY(%s) "
                    "ORDER BY lc.id", (ids,))
        for lid, name, cust, watch, role, url, text, observed, src in cur.fetchall():
            by_id[lid]["contractors"].append({
                "name": name, "is_customer": bool(cust), "watchlist": bool(watch), "role": role,
                "role_label": ROLE_LABELS.get(role, role),
                "relationship": "Existing customer" if cust else "Potential prospect",
                "evidence_url": url, "evidence_text": text, "source_key": src,
                # the date shown on the public listing; the time part carries no information
                "observed_at": observed.date() if isinstance(observed, datetime) else observed})
        cur.execute("SELECT lead_id, kind, created_at FROM bid_lead_events WHERE lead_id = ANY(%s) "
                    "ORDER BY id", (ids,))
        for lid, kind, created in cur.fetchall():
            by_id[lid]["events"].append({"kind": kind, "created_at": created})
    return list(by_id.values())


def set_review(conn, user_id: str, lead_id: int, status: str) -> bool:
    if status not in REVIEW_STATUSES:
        raise ValueError(f"review status must be one of {REVIEW_STATUSES}")
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM bid_leads WHERE id = %s", (lead_id,))
        if cur.fetchone() is None:
            return False
        cur.execute(
            "INSERT INTO bid_lead_status (clerk_user_id, lead_id, status, updated_at) "
            "VALUES (%s, %s, %s, now()) ON CONFLICT (clerk_user_id, lead_id) "
            "DO UPDATE SET status = EXCLUDED.status, updated_at = now()",
            (user_id, lead_id, status))
    return True


# -- view -------------------------------------------------------------------------

def _json(v):
    return json.loads(v) if isinstance(v, str) else (v or {})


def _first(facts: list[dict], key: str):
    return next((f[key] for f in facts if f.get(key) not in (None, "", [])), None)


def _date(s) -> Optional[date]:
    try:
        return date.fromisoformat(str(s)[:10]) if s else None
    except ValueError:
        return None


def ad_state(lead: dict) -> str:
    platform = lead.get("primary_platform") or ""
    if platform in ADVERTISED_PLATFORMS:
        return "advertised"                    # on Caltrans' current advertisement list
    if platform in PLANNED_PLATFORMS:
        return "planned"
    status = (lead.get("status") or "").lower()
    if status in ("bidding", "advertised"):
        return "advertised"
    return "other"


def build(lead: dict, conf=None, today: Optional[date] = None) -> dict[str, Any]:
    conf = conf or cfg.get()
    today = today or date.today()
    sources = sorted(lead["sources"], key=lambda s: s["platform"] not in ADVERTISED_PLATFORMS)
    facts = [s["facts"] for s in sources]
    facts_by = {s["platform"] or s["source_key"]: s["facts"] for s in sources}
    state = ad_state(lead)

    r = rank(lead["title"], lead["description"] or "", facts_by, today)
    bid_open, adv = _first(facts, "bid_open_date"), _first(facts, "expected_advertise_date")
    if state == "advertised" and (bid_open or lead["due_at"] or lead["due_text"]):
        key = {"kind": "bids_open", "date": bid_open or (lead["due_at"].date().isoformat() if lead["due_at"] else None),
               "text": lead["due_text"] or bid_open}
    elif adv:
        key = {"kind": "expected_advertise", "date": adv, "text": _first(facts, "expected_advertise_text")}
    else:
        key = {"kind": None, "date": None, "text": lead["due_text"] or None}

    lb = r.rebar_lb
    if lb and lb > 0:
        rebar = {"pounds": lb, "short_tons": round(lb / 2000, 2), "established": True,
                 "label": f"{lb:,.0f} lb (~{lb / 2000:,.1f} short tons)",
                 "basis": _first(facts, "quantity_basis") or "published by the source"}
    else:
        rebar = {"pounds": None, "short_tons": None, "established": False,
                 "label": "Rebar quantity not established",
                 "basis": "source lists 0 (not yet estimated)" if lb == 0 else "no quantity published"}

    contractors = lead["contractors"]
    p = priority(r, state, _date(key["date"]), key["kind"] or "", lead["title"],
                 lead["description"] or "", contractors, today)

    reviewed_at = lead.get("reviewed_at")
    review = lead.get("review_status") or "new"
    changes = list(dict.fromkeys(e["kind"] for e in lead["events"]     # each kind once, in order
                                 if e["kind"] != "new" and reviewed_at is not None and e["created_at"] > reviewed_at))
    district = _first(facts, "district")
    source_names = {s.key: s.agency for s in conf.sources}
    agency = (f"Caltrans District {district}" if lead["agency"] == "caltrans" and district
              else source_names.get(lead["agency"], lead["agency"]))
    if contractors:
        contractor_note = ""
    elif state == "advertised":
        contractor_note = "Not collected yet: check the plan-holder list on the official listing."
    else:
        contractor_note = "None until Caltrans advertises the project."

    return {
        "id": lead["id"], "project_id": f"{lead['agency']}:{lead['bid_number']}",
        "display_id": _first(facts, "contract_number") or lead["bid_number"],
        "title": lead["title"] or "(no description published)", "agency": agency,
        "county": ", ".join(_first(facts, "counties") or []) or None,
        "cross_county": bool(_first(facts, "cross_county")),
        "route": _first(facts, "route"),
        "ad_state": state, "status_text": lead["status"],
        "key_date": key, "rebar": rebar,
        "structural_concrete_cy": r.structural_concrete_cy if r.structural_concrete_cy else None,
        "estimate_text": lead["est_value"] or None,
        "confidence": {"tier": r.tier, "reasons": r.reasons},
        "priority": {"label": p.label, "points": p.points, "reasons": p.reasons},
        "contractors": [{k: (v.isoformat() if isinstance(v, (date, datetime)) else v)
                         for k, v in c.items()} for c in contractors],
        "contractor_note": contractor_note,
        "review": {"status": review, "updated_at": reviewed_at.isoformat() if reviewed_at else None},
        "updated_since_review": bool(changes), "changes_since_review": changes,
        "official_url": lead["detail_url"],
        "official_url_kind": "advertisement" if state == "advertised" else "look-ahead list",
        "sources": [{"platform": s["platform"], "source_url": s["source_url"],
                     "last_verified_at": s["last_verified_at"].isoformat() if s["last_verified_at"] else None}
                    for s in sources],
        "first_seen_at": lead["first_seen_at"].isoformat() if lead["first_seen_at"] else None,
    }


def select(views: list[dict], review: str = "all", county: Optional[str] = None,
           sort: str = "relevance") -> list[dict]:
    out = [v for v in views if review in ("all", "", None) or v["review"]["status"] == review]
    if county:
        out = [v for v in out if v["county"] and county.lower() in v["county"].lower()]
    if sort == "value":
        # Biggest reinforcing job first. Ranked on published facts only: rebar
        # pounds, then structural concrete (rebar follows it) when no rebar
        # quantity is published, then commercial priority. Not a dollar figure:
        # Vista's price and margin are not in this system.
        # Label before points: a job capped at Low (non-structural scope) can
        # still carry points for being advertised, and must not outrank a Medium.
        label = {"High": 0, "Medium": 1, "Low": 2}
        out.sort(key=lambda v: (-(v["rebar"]["pounds"] or 0), -(v["structural_concrete_cy"] or 0),
                                label[v["priority"]["label"]], -v["priority"]["points"],
                                v["key_date"]["date"] or "9999"))
    elif sort == "deadline":
        out.sort(key=lambda v: (v["key_date"]["date"] is None, v["key_date"]["date"] or "", -v["priority"]["points"]))
    else:
        order = {"High": 0, "Medium": 1, "Low": 2}
        out.sort(key=lambda v: (order[v["priority"]["label"]], -v["priority"]["points"],
                                v["key_date"]["date"] or "9999"))
    return out


def counts(views: list[dict]) -> dict[str, int]:
    c = {s: 0 for s in REVIEW_STATUSES}
    for v in views:
        c[v["review"]["status"]] = c.get(v["review"]["status"], 0) + 1
    c["all"] = len(views)
    return c


def last_collected(conn) -> Optional[str]:
    """When a collector run last finished without an error (ISO), or None."""
    with conn.cursor() as cur:
        cur.execute("SELECT max(created_at) FROM bid_lead_runs WHERE error = ''")
        row = cur.fetchone()
    return row[0].isoformat() if row and row[0] else None
