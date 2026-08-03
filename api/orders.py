"""
api/orders.py — contractor order intake (the shareable order link).

A CNSTRUCT user shares a public link (app.cnstruct.io/order/<token>); a
contractor fills out the structure's questionnaire there — the form renders
straight from the template's InputField schema, so it never drifts from the
engine — and the submission lands as an order in the owner's in-app inbox.
One click then loads the order's inputs into the generator.

This module holds the validation + store dispatch; the HTTP routes live in
api/main.py like every other feature. Storage mirrors history/db:
  - Server (Neon): `orders` + `order_links` tables keyed by clerk_user_id.
  - Desktop / local: SQLite twins in api/history.py (single-user, no owner).

The token is a capability: anyone with the link can submit an order to that
inbox (like a shared form), but can read nothing — the info endpoint returns
only the business name and template list, and submissions are engine-validated
so a contractor gets "H must be ..." at fill time, not the owner a broken order.
"""

from __future__ import annotations

import base64
import re
import secrets
from typing import Any, Optional

from fastapi import HTTPException

ORDER_STATUSES = ("new", "opened", "quoted", "done")
_NEEDED_BY = re.compile(r"^\d{4}-\d{2}-\d{2}$")   # what <input type=date> emits
_CALTRANS_YEAR = re.compile(r"^\d{4}$")           # plan-set year, or '' = not sure
_MAX_LABEL_LEN = 60

# ── Per-template contractor guidance (Waldo/Dane 2026-08-02) ─────────────────
# Shown on the public order form under the notes box: `questions` the
# contractor should answer in their notes, `tips` that explain the inputs.
# Keys are CANONICAL template display names (pinned by a test). Templates not
# listed just show the plain form.
CONTRACTOR_QUESTIONS: dict[str, dict[str, list[str]]] = {
    "G2 Inlet Top": {
        "questions": [
            "How far are you drilling into the existing box for the dowels?",
            "What is the overall height of the existing box, and the height of the new top?",
            "Is the clearance on the outside verticals, or top clearance only?",
        ],
        "tips": [],
    },
    "G2 Expanded Inlet Top": {
        "questions": [
            "How far are you drilling into the existing box for the dowels?",
            "What is the overall height of the existing box, and the height of the new top?",
            "Is the clearance on the outside verticals, or top clearance only?",
        ],
        "tips": [],
    },
    "G1 Inlet": {
        "questions": ["Are the verticals drilled and bonded? If so, how deep (typical is 6\")?"],
        "tips": [],
    },
    "G3 Inlet": {
        "questions": ["Are the verticals drilled and bonded? If so, how deep (typical is 6\")?"],
        "tips": [],
    },
    "G4 Inlet": {
        "questions": ["Are the verticals drilled and bonded? If so, how deep (typical is 6\")?"],
        "tips": [],
    },
    "G5 Inlet": {
        "questions": ["Are the verticals drilled and bonded? If so, how deep (typical is 6\")?"],
        "tips": [],
    },
    "G6 Inlet": {
        "questions": ["Are the verticals drilled and bonded? If so, how deep (typical is 6\")?"],
        "tips": [],
    },
    "GT1 Inlet": {
        "questions": [
            "How far is the embedment?",
            "Is the clearance for top and bottom, or for the verticals?",
        ],
        "tips": [],
    },
    "GT2 Inlet": {
        "questions": [
            "How far is the embedment?",
            "Is the clearance for top and bottom, or for the verticals?",
        ],
        "tips": [],
    },
    "GT3 Inlet": {
        "questions": [
            "How far is the embedment?",
            "Is the clearance for top and bottom, or for the verticals?",
        ],
        "tips": [],
    },
    "GT4 Inlet": {
        "questions": [
            "How far is the embedment?",
            "Is the clearance for top and bottom, or for the verticals?",
        ],
        "tips": [],
    },
    "Straight Headwall": {
        "questions": [],
        "tips": [
            "H is the wall height at the pipe. Caltrans D89 raises the wall ends to H1, "
            "which is H + 1'-0\" minimum; you give H and H1 is derived.",
        ],
    },
    "L Headwall": {
        "questions": [],
        "tips": [
            "H is the wall height at the pipe. Caltrans D89 raises the wall ends to H1, "
            "which is H + 1'-0\" minimum; you give H and H1 is derived.",
        ],
    },
    "Box Culvert": {
        "questions": ["Is there a notch on the side of the box?"],
        "tips": ["Span and Height are INTERIOR (clear) dimensions, not out-to-out."],
    },
    "Double Box Culvert": {
        "questions": ["Is there a notch on the side of the box?"],
        "tips": [
            "Span and Height are INTERIOR (clear) dimensions of each barrel, not out-to-out. "
            "The center wall is separate; it is not part of the span.",
        ],
    },
    "Junction Structure": {
        "questions": [
            "What is the length from the end of the pipe connection to the face of wall (C)?",
            "At what height does each pipe intersect? Is it sitting on the base of the floor?",
            "Is there any skew on the pipes?",
        ],
        "tips": [
            "Junction structure length is 6'-0\" minimum and HB is 5'-6\" minimum "
            "per the standard plan.",
        ],
    },
    "Box Culvert Wingwall": {
        "questions": [
            "What is the length of wall (L)?",
            "Are you connecting to a box culvert? If so, what are the box culvert's dimensions?",
            "Is it the X detail or the Y detail? Detail Y needs the angle of flare.",
        ],
        "tips": [
            "With a box culvert connection, the cutoff wall is 4'-0\" and the parapet "
            "varies per D84 unless your plans note a different size.",
        ],
    },
    "Retaining Wall Type 1": {
        "questions": ["Which load case do your plan notes call for: 1, 2, or 3?"],
        "tips": [],
    },
    "Circular Cage": {
        "questions": [
            "Are the rings uniformly spaced, or are there multiple spacing zones "
            "(top / middle / remainder)? Give each zone's spacing.",
            "What lap length for the rings?",
        ],
        "tips": [],
    },
    "Rectangular Cage": {
        "questions": [
            "Are the rings uniformly spaced, or are there multiple spacing zones "
            "(top / middle / remainder)? Give each zone's spacing.",
            "What lap length for the rings?",
        ],
        "tips": [],
    },
}

# Field caps: an order is a filled-out questionnaire, not a document drop.
_MAX_INPUT_KEYS = 200
_MAX_VALUE_LEN = 200
_MAX_CONTACT_LEN = 200
_MAX_NOTES_LEN = 4000

# Attachment caps: a few plan sheets, not the whole bid set. PDFs only —
# checked by magic bytes, not the claimed content type.
MAX_FILES = 3
MAX_FILE_BYTES = 10 * 1024 * 1024
_FILENAME_KEEP = re.compile(r"[^A-Za-z0-9._ ()-]")


def new_token() -> str:
    """Unguessable link token (URL-safe, ~16 chars)."""
    return secrets.token_urlsafe(12)


def normalize_order(
    template: Any,
    inputs: dict[str, Any],
    contact: dict[str, str],
    project: str,
    notes: str,
    needed_by: str = "",
    caltrans_year: str = "",
) -> dict[str, Any]:
    """Validate a public submission and flatten it for the store layer.

    `template` is the resolved template object (the caller already 404s an
    unknown name). Unknown input keys are dropped rather than rejected — the
    form only sends schema fields, so extras are noise, not intent.
    """
    if not isinstance(inputs, dict) or len(inputs) > _MAX_INPUT_KEYS:
        raise HTTPException(status_code=422, detail="Invalid order inputs.")
    known = {f.name for f in template.inputs}
    clean_inputs: dict[str, Any] = {}
    for key, val in inputs.items():
        if key not in known:
            continue
        if isinstance(val, str):
            if len(val) > _MAX_VALUE_LEN:
                raise HTTPException(
                    status_code=422, detail=f"Value for {key!r} is too long.")
            clean_inputs[key] = val
        elif isinstance(val, (bool, int, float)):
            clean_inputs[key] = val
        else:
            raise HTTPException(
                status_code=422, detail=f"Invalid value for {key!r}.")

    def _clip(raw: Any, cap: int, label: str) -> str:
        if raw is None:
            return ""
        if not isinstance(raw, str):
            raise HTTPException(status_code=422, detail=f"Invalid {label}.")
        if len(raw) > cap:
            raise HTTPException(status_code=422, detail=f"{label} is too long.")
        return raw.strip()

    contact = contact or {}
    name = _clip(contact.get("name"), _MAX_CONTACT_LEN, "Contact name")
    company = _clip(contact.get("company"), _MAX_CONTACT_LEN, "Company")
    email = _clip(contact.get("email"), _MAX_CONTACT_LEN, "Email")
    phone = _clip(contact.get("phone"), _MAX_CONTACT_LEN, "Phone")
    if not name:
        raise HTTPException(status_code=422, detail="Please add your name.")
    if not email and not phone:
        raise HTTPException(
            status_code=422,
            detail="Please add an email or phone number so we can reach you.")

    needed_by = _clip(needed_by, 10, "Needed-by date")
    if needed_by and not _NEEDED_BY.match(needed_by):
        raise HTTPException(status_code=422, detail="Needed-by date must be YYYY-MM-DD.")
    caltrans_year = _clip(caltrans_year, 4, "Caltrans plan year")
    if caltrans_year and not _CALTRANS_YEAR.match(caltrans_year):
        raise HTTPException(status_code=422, detail="Caltrans plan year must be a 4-digit year.")

    return {
        "template": template.name,
        "inputs": clean_inputs,
        "contact_name": name,
        "company": company,
        "email": email,
        "phone": phone,
        "project": _clip(project, _MAX_CONTACT_LEN, "Project"),
        "notes": _clip(notes, _MAX_NOTES_LEN, "Notes"),
        "needed_by": needed_by,
        "caltrans_year": caltrans_year,
    }


def _clean_filename(raw: Any, index: int) -> str:
    """Basename only, printable subset, always ending in .pdf."""
    name = raw if isinstance(raw, str) else ""
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = _FILENAME_KEEP.sub("", name).strip().lstrip(".")
    if not name.lower().endswith(".pdf"):
        name = (name + ".pdf") if name else ""
    return name[:120] or f"attachment-{index + 1}.pdf"


def normalize_files(files: list[Any]) -> list[dict[str, Any]]:
    """Validate public-form attachments into store-ready records.

    Each item carries {name, data} with data as a base64 data URI (or bare
    base64). Decodes, verifies the PDF magic (%PDF-), and enforces the count
    and per-file size caps. Anything that fails rejects the submission — a
    silently dropped plan sheet would read as an order without one.
    """
    files = files or []
    if len(files) > MAX_FILES:
        raise HTTPException(
            status_code=422, detail=f"Please attach at most {MAX_FILES} PDFs.")
    out: list[dict[str, Any]] = []
    for i, f in enumerate(files):
        name = _clean_filename(getattr(f, "name", None) if not isinstance(f, dict)
                               else f.get("name"), i)
        raw = getattr(f, "data", None) if not isinstance(f, dict) else f.get("data")
        if not isinstance(raw, str) or not raw:
            raise HTTPException(status_code=422, detail=f"{name}: missing file data.")
        b64 = raw.split(",", 1)[1] if raw.startswith("data:") else raw
        # Cheap pre-decode cap so an oversized body is rejected before the
        # decode allocates: base64 inflates by 4/3.
        if len(b64) > MAX_FILE_BYTES * 4 // 3 + 16:
            raise HTTPException(
                status_code=422,
                detail=f"{name} is too large (max {MAX_FILE_BYTES // (1024 * 1024)} MB).")
        try:
            data = base64.b64decode(b64, validate=True)
        except Exception:
            raise HTTPException(status_code=422, detail=f"{name}: unreadable file data.")
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(
                status_code=422,
                detail=f"{name} is too large (max {MAX_FILE_BYTES // (1024 * 1024)} MB).")
        if not data.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=422, detail=f"{name} is not a PDF. Only PDFs can be attached.")
        out.append({"filename": name, "content_type": "application/pdf", "data": data})
    return out


# ── Store dispatch (Neon on the server, SQLite locally — same as history) ────

def list_links(user_id: Optional[str]) -> list[dict[str, Any]]:
    """The caller's named order links, creating the default one on first use."""
    from api import db
    if db.HAS_DB:
        links = db.list_order_links(user_id)
        if not links:
            db.create_order_link(user_id, new_token(), "")
            links = db.list_order_links(user_id)
        return links
    from api import history
    links = history.list_order_links()
    if not links:
        history.create_order_link(new_token(), "")
        links = history.list_order_links()
    return links


def create_link(user_id: Optional[str], label: str) -> list[dict[str, Any]]:
    label = (label or "").strip()
    if len(label) > _MAX_LABEL_LEN:
        raise HTTPException(status_code=422, detail="Link name is too long.")
    from api import db
    if db.HAS_DB:
        db.create_order_link(user_id, new_token(), label)
    else:
        from api import history
        history.create_order_link(new_token(), label)
    return list_links(user_id)


def delete_link(user_id: Optional[str], link_id: int) -> bool:
    """Kill one link. Its orders stay; the URL just stops working."""
    from api import db
    if db.HAS_DB:
        return db.delete_order_link(user_id, link_id)
    from api import history
    return history.delete_order_link(link_id)


def resolve_link(token: str) -> tuple[bool, Optional[str], str]:
    """(valid, owner_user_id, label). Owner is None in local single-user mode."""
    if not token or len(token) > 64:
        return False, None, ""
    from api import db
    if db.HAS_DB:
        hit = db.find_order_link(token)
        if hit is None:
            return False, None, ""
        return True, hit[0], hit[1]
    from api import history
    label = history.find_order_link(token)
    return (label is not None), None, (label or "")


def save(owner_id: Optional[str], order: dict[str, Any]) -> int:
    from api import db
    if db.HAS_DB:
        return db.save_order(owner_id, order)
    from api import history
    return history.save_order(order)


def list_orders(owner_id: Optional[str]) -> list[dict[str, Any]]:
    from api import db
    if db.HAS_DB:
        return db.list_orders(owner_id)
    from api import history
    return history.list_orders()


def load_order(owner_id: Optional[str], order_id: int) -> Optional[dict[str, Any]]:
    from api import db
    if db.HAS_DB:
        return db.load_order(owner_id, order_id)
    from api import history
    return history.load_order(order_id)


def set_status(owner_id: Optional[str], order_id: int, status: str) -> bool:
    if status not in ORDER_STATUSES:
        raise HTTPException(status_code=422, detail=f"Unknown order status {status!r}")
    from api import db
    if db.HAS_DB:
        return db.set_order_status(owner_id, order_id, status)
    from api import history
    return history.set_order_status(order_id, status)


def delete_order(owner_id: Optional[str], order_id: int) -> None:
    from api import db
    if db.HAS_DB:
        db.delete_order(owner_id, order_id)
    else:
        from api import history
        history.delete_order(order_id)


def save_files(owner_id: Optional[str], order_id: int, files: list[dict[str, Any]]) -> None:
    if not files:
        return
    from api import db
    if db.HAS_DB:
        db.save_order_files(owner_id, order_id, files)
    else:
        from api import history
        history.save_order_files(order_id, files)


def list_files(owner_id: Optional[str], order_id: int) -> list[dict[str, Any]]:
    from api import db
    if db.HAS_DB:
        return db.list_order_files(owner_id, order_id)
    from api import history
    return history.list_order_files(order_id)


def load_file(owner_id: Optional[str], file_id: int):
    """(filename, content_type, bytes) or None."""
    from api import db
    if db.HAS_DB:
        return db.load_order_file(owner_id, file_id)
    from api import history
    return history.load_order_file(file_id)
