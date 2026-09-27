"""
api/feedback.py — the correction flywheel over the classic review store.

The Weekly Feedback Review / Bug List panels were born on the CnstructPRO side
(customer edits to PDF extractions). Classic "Review & correct" edits land in
the reviews store (api/db.py / api/history.py) and are the corrections we
actually learn from first — so this module flattens stored reviews into the
same correction/bug shapes the PRO endpoints serve, letting the panels triage
both sources through one UI.

Triage state lives INSIDE each review row's JSON (a `curation` dict), so no
schema change is needed on either store:

    row["curation"] = {
        "status":      "pending" | "gold" | "bug" | "dismissed",
        "bug_status":  "open" | "resolved",          # only meaningful for bugs
        "resolution":  "...",                         # fix note when resolved
        "resolved_at": "YYYY-MM-DD HH:MM" | None,
    }

Granularity is per review ROW (one logical correction, e.g. "CB outside leg is
T+4"), not per field like PRO — a classic edit often touches 2-3 cells that are
one mistake, and Dane triages the mistake, not the cells.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

# job_id namespace for classic corrections; the frontend routes triage calls by
# this prefix, and it can never collide with PRO's CN_* job ids.
CLASSIC_JOB_PREFIX = "classic-"

TRIAGE_STATUSES = {"pending", "gold", "bug", "dismissed"}
BUG_STATUSES = {"open", "resolved"}

# Canonical field order for diff summaries — mirrors the review grid columns.
_FIELD_ORDER = ["mark", "size", "qty", "length", "shape", "bend",
                "a", "b", "c", "d", "g", "j", "k", "o", "notes"]


def _job_id(review: dict[str, Any]) -> str:
    return f"{CLASSIC_JOB_PREFIX}{review['id']}"


def _job_label(review: dict[str, Any]) -> str:
    """Human label for a review group: template plus whatever job ref exists."""
    ji = review.get("job_info") or {}
    bits = [review.get("template") or "(untitled)"]
    if ji.get("Project"):
        bits.append(ji["Project"])
    if ji.get("Job #"):
        bits.append(f"#{ji['Job #']}")
    return " · ".join(bits)


def _fields_of(d: dict[str, Any] | None) -> dict[str, str]:
    return {k: str(v) for k, v in (d or {}).items()}


def _changed_fields(row: dict[str, Any]) -> list[str]:
    """Field names whose corrected value differs from the original, in grid order."""
    orig, corr = _fields_of(row.get("original")), _fields_of(row.get("corrected"))
    keys = [k for k in _FIELD_ORDER if k in orig or k in corr]
    keys += [k for k in sorted(set(orig) | set(corr)) if k not in keys]
    return [k for k in keys if orig.get(k, "") != corr.get(k, "")]


def _summary(fields: dict[str, str], keys: list[str]) -> str:
    """Compact `k=v` summary of the given keys (blank-safe)."""
    return ", ".join(f"{k}={fields.get(k, '') or '(blank)'}" for k in keys)


def _row_summary(fields: dict[str, str]) -> str:
    """One-line identity for a whole added/deleted bar."""
    keys = [k for k in ("mark", "size", "qty", "length", "shape") if fields.get(k)]
    return _summary(fields, keys) if keys else "(blank row)"


# Detailer-facing names for the review-grid fields (Weekly Review diff lines).
_FIELD_LABELS = {"mark": "Mark", "size": "Size", "qty": "Quantity", "length": "Length",
                 "shape": "Shape", "bend": "Bend #", "notes": "Notes"}


def _label(field: str) -> str:
    return _FIELD_LABELS.get(field, field.upper() if len(field) == 1 else field)


def _changes(status: str, orig: dict[str, str], corr: dict[str, str],
             changed: list[str]) -> list[dict[str, str]]:
    """Per-field Vista → detailer lines for one review row.

    Edited rows list only the changed fields; an added bar lists what the
    detailer entered (Vista had nothing); a deleted bar lists what Vista had.
    """
    if status == "added":
        keys = [k for k in _FIELD_ORDER if corr.get(k)]
        return [{"field": k, "label": _label(k), "vista": "", "detailer": corr[k]} for k in keys]
    if status == "deleted":
        keys = [k for k in ("mark", "size", "qty", "length", "shape") if orig.get(k)]
        return [{"field": k, "label": _label(k), "vista": orig[k], "detailer": ""} for k in keys]
    return [{"field": k, "label": _label(k), "vista": orig.get(k, ""),
             "detailer": corr.get(k, "")} for k in changed]


def _curation(row: dict[str, Any]) -> dict[str, Any]:
    cur = row.get("curation")
    return cur if isinstance(cur, dict) else {}


def flatten_reviews(
    reviews: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Flatten stored reviews into (corrections, job_feedback) — the exact
    shapes the PRO /feedback/corrections endpoint serves, so the panels can
    merge both sources without translation."""
    corrections: list[dict[str, Any]] = []
    job_feedback: list[dict[str, Any]] = []
    for review in reviews:
        jid, label = _job_id(review), _job_label(review)
        created = review.get("created_at") or ""
        note = (review.get("overall_note") or "").strip()
        if note:
            job_feedback.append({"job_id": jid, "comment": note, "low_confidence": False})
        for idx, row in enumerate(review.get("rows") or []):
            status = row.get("status", "edited")
            orig, corr = _fields_of(row.get("original")), _fields_of(row.get("corrected"))
            changed: list[str] = []
            if status == "added":
                field, old, new = "added row", "", _row_summary(corr)
            elif status == "deleted":
                field, old, new = "deleted row", _row_summary(orig), ""
            else:
                changed = _changed_fields(row)
                # A row can be note-only (no cell changed) — still worth triaging.
                field = ", ".join(changed) if changed else "note"
                old, new = _summary(orig, changed), _summary(corr, changed)
            corrections.append({
                "job_id": jid,
                "filename": label,
                "row_idx": idx,
                "field": field,
                "old_value": old,
                "new_value": new,
                "note": (row.get("note") or "").strip(),
                "feed_to_gold": False,
                "curation_status": _curation(row).get("status") or "pending",
                "created_at": created,
                # Classic-only detail for the Weekly Review diff (PRO items
                # simply lack these keys): which bar, and Vista vs detailer.
                "mark": row.get("mark") or corr.get("mark") or orig.get("mark") or "",
                "status": status,
                "changes": _changes(status, orig, corr, changed),
                "source_run_id": review.get("source_run_id") or "",
                "source_row_id": row.get("source_row_id") or "",
            })
    return corrections, job_feedback


def flatten_bugs(
    reviews: list[dict[str, Any]], status_filter: str | None = None
) -> list[dict[str, Any]]:
    """Bug-triaged corrections in the PRO BugItem shape (open → resolved)."""
    corrections, _ = flatten_reviews(reviews)
    by_key = {(c["job_id"], c["row_idx"]): c for c in corrections}
    bugs: list[dict[str, Any]] = []
    for review in reviews:
        jid = _job_id(review)
        for idx, row in enumerate(review.get("rows") or []):
            cur = _curation(row)
            if cur.get("status") != "bug":
                continue
            bug_status = cur.get("bug_status") or "open"
            if status_filter and bug_status != status_filter:
                continue
            item = by_key[(jid, idx)]
            bugs.append({
                "job_id": jid,
                "filename": item["filename"],
                "row_idx": idx,
                "field": item["field"],
                "old_value": item["old_value"],
                "new_value": item["new_value"],
                "note": item["note"],
                "created_at": item["created_at"],
                "status": bug_status,
                "resolution": cur.get("resolution") or "",
                "resolved_at": cur.get("resolved_at"),
            })
    return bugs


def parse_classic_job_id(job_id: str) -> int | None:
    """Review id from a classic job_id, or None if it isn't ours."""
    if not job_id.startswith(CLASSIC_JOB_PREFIX):
        return None
    try:
        return int(job_id[len(CLASSIC_JOB_PREFIX):])
    except ValueError:
        return None


def apply_triage(rows: list[dict[str, Any]], row_idx: int, status: str) -> bool:
    """Set a row's triage status in place. Returns False for a bad index."""
    if status not in TRIAGE_STATUSES:
        raise ValueError(f"Unknown triage status {status!r}")
    if not 0 <= row_idx < len(rows):
        return False
    cur = dict(_curation(rows[row_idx]))
    cur["status"] = status
    if status == "bug":
        cur.setdefault("bug_status", "open")
    rows[row_idx]["curation"] = cur
    return True


def apply_bug_status(
    rows: list[dict[str, Any]], row_idx: int, status: str, resolution: str = ""
) -> bool:
    """Move a bug open ↔ resolved (with an optional fix note). Only rows already
    triaged 'bug' qualify — re-triaged rows leave the bug list instead."""
    if status not in BUG_STATUSES:
        raise ValueError(f"Unknown bug status {status!r}")
    if not 0 <= row_idx < len(rows):
        return False
    cur = dict(_curation(rows[row_idx]))
    if cur.get("status") != "bug":
        return False
    cur["bug_status"] = status
    if status == "resolved":
        cur["resolution"] = resolution.strip()
        cur["resolved_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    else:
        cur["resolution"] = ""
        cur["resolved_at"] = None
    rows[row_idx]["curation"] = cur
    return True


def carry_curation(
    old_rows: list[dict[str, Any]], new_rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Preserve triage across a review re-save.

    'Update review' replaces rows wholesale with fresh drafts that carry no
    curation — without this, adding one more correction would silently wipe a
    week's triage. Rows are matched by (mark, status); the first unclaimed old
    match donates its curation. Unmatched new rows start pending, as they should.
    """
    donors: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in old_rows or []:
        cur = _curation(row)
        if cur:
            donors.setdefault((row.get("mark", ""), row.get("status", "")), []).append(cur)
    out = []
    for row in new_rows or []:
        if not _curation(row):
            pool = donors.get((row.get("mark", ""), row.get("status", "")))
            if pool:
                row = {**row, "curation": pool.pop(0)}
        out.append(row)
    return out
