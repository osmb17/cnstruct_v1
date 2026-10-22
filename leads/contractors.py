"""Contractor intelligence: names, roles and the watchlist.

Roles on a project are facts with public evidence only, e.g. a Caltrans
advertisement's "Plan Holders" list or a published bid result. Being a Vista
customer or on the watchlist never implies a role on any project. No contact
data is required, and nothing here sends anything to anyone.
"""
from __future__ import annotations

import re

ROLES = ("plan_holder", "bidder", "low_bidder", "awarded")
_SUFFIXES = r"\b(COMPANY|CO|INC|INCORPORATED|LLC|LP|LTD|CORP|CORPORATION|THE)\b"


def name_key(name: str) -> str:
    """'GRANITE CONSTRUCTION COMPANY' and 'Granite Construction, Inc.' -> 'GRANITE CONSTRUCTION'."""
    s = re.sub(r"[^A-Z0-9& ]+", " ", (name or "").upper())
    s = re.sub(_SUFFIXES, " ", s)
    return " ".join(s.split())


def classify(name: str, customers: tuple[str, ...], watchlist: tuple[str, ...]) -> dict[str, bool]:
    k = name_key(name)
    return {"is_customer": k in {name_key(c) for c in customers},
            "watchlist": k in {name_key(w) for w in watchlist}}
