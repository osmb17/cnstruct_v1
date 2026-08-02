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

ORDER_STATUSES = ("new", "opened", "done")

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

    return {
        "template": template.name,
        "inputs": clean_inputs,
        "contact_name": name,
        "company": company,
        "email": email,
        "phone": phone,
        "project": _clip(project, _MAX_CONTACT_LEN, "Project"),
        "notes": _clip(notes, _MAX_NOTES_LEN, "Notes"),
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

def get_link(user_id: Optional[str]) -> str:
    """The caller's order-link token, creating one on first use."""
    from api import db
    if db.HAS_DB:
        token = db.get_order_link(user_id)
        if token is None:
            db.set_order_link(user_id, new_token())
            token = db.get_order_link(user_id)
        return token
    from api import history
    token = history.get_order_link()
    if token is None:
        token = new_token()
        history.set_order_link(token)
    return token


def rotate_link(user_id: Optional[str]) -> str:
    """Replace the caller's token — the old link stops working immediately."""
    token = new_token()
    from api import db
    if db.HAS_DB:
        db.set_order_link(user_id, token)
    else:
        from api import history
        history.set_order_link(token)
    return token


def resolve_link(token: str) -> tuple[bool, Optional[str]]:
    """(valid, owner_user_id). Owner is None in local single-user mode."""
    if not token or len(token) > 64:
        return False, None
    from api import db
    if db.HAS_DB:
        owner = db.find_order_link_owner(token)
        return owner is not None, owner
    from api import history
    return history.order_link_matches(token), None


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
