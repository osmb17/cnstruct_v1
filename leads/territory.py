"""Vista's discovery territory: county matching for listings.

Caltrans writes counties two ways: 2-3 letter codes in the look-ahead
("SB", "SLO", "VEN") and full names on the advertisement portal, sometimes
several in one cell ("Los Angeles,Ventura"). A listing is in territory when
ANY of its counties is configured; multi-county listings are flagged so a
reviewer can check where the work actually is.
"""
from __future__ import annotations

from dataclasses import dataclass

# Caltrans county abbreviations used in the look-ahead (only those needed for
# the configured territory and its neighbours; unknown codes stay unmapped).
CALTRANS_COUNTY_CODES = {
    "SB": "Santa Barbara", "SLO": "San Luis Obispo", "VEN": "Ventura",
    "LA": "Los Angeles", "KER": "Kern", "MON": "Monterey", "SBT": "San Benito",
    "SCR": "Santa Cruz",
}


@dataclass(frozen=True)
class CountyMatch:
    counties: tuple[str, ...]        # as names where known, else as published
    in_territory: bool
    cross_county: bool               # more than one county listed
    outside: tuple[str, ...]         # listed counties outside the territory


def match(published: str, territory: tuple[str, ...]) -> CountyMatch:
    parts = [p.replace("​", "").strip() for p in (published or "").split(",")]
    names = tuple(CALTRANS_COUNTY_CODES.get(p.upper(), p) for p in parts if p)
    wanted = {t.lower() for t in territory}
    inside = [n for n in names if n.lower() in wanted]
    return CountyMatch(
        counties=names,
        in_territory=bool(inside),
        cross_county=len(names) > 1,
        outside=tuple(n for n in names if n.lower() not in wanted),
    )
