"""ZIP-code geography for the Vista Bids dashboard: lookup, distance, places.

Two jobs, both deterministic and offline (no geocoding service, no API key):

  * resolve a ZIP the estimator types into a point (`zip_point`), so the
    dashboard can filter by "within N miles of 93101";
  * resolve where a lead actually is (`locate`), from the strongest evidence
    the listing itself provides.

Every resolved location carries its `basis` and `precision_note`, because the
underlying points are ZIP/city centroids, never job sites. A lead whose
location is not established gets `None` — no coordinate is ever guessed from a
county, a route, an agency's address or anything else. Callers must keep those
leads visible rather than silently dropping them (see dashboard.select).

Data: leads/data/ca_zip_centroids.csv (GeoNames via the `zipcodes` package,
CC BY 4.0 — see leads/data/README.md).
"""
from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional

DATA_PATH = Path(__file__).with_name("data") / "ca_zip_centroids.csv"
EARTH_RADIUS_MI = 3958.7613        # mean Earth radius, miles (IUGG mean radius)
ZIP_RE = re.compile(r"^\d{5}$")

# A place name must be at least this long to be matched in listing text, so
# short, ambiguous city names never trigger on a substring of real prose.
MIN_PLACE_LEN = 4
# City names that are also common words in construction scopes. Matching these
# would put a lead in the wrong town, so they are never auto-matched.
AMBIGUOUS_PLACES = frozenset({
    "industry", "commerce", "orange", "riverside", "lakeside", "home garden",
    "mountain view", "shadow hills", "sun village", "rainbow", "weed",
    "cherry valley", "bend", "badger", "big bend", "camp meeker", "crest",
    "mountain center", "hyde park", "oceano", "ocean beach", "freedom",
    # real but generically-named California places: in a scope description
    # these words almost always describe a road or a landform
    "boulevard", "canyon",
})
# A city name directly in front of one of these is a street, not a locality.
_STREET_SUFFIX = re.compile(
    r"\s+(ave|avenue|st|street|rd|road|blvd|boulevard|dr|drive|ln|lane|way|ct|court"
    r"|pl|place|hwy|highway|pkwy|parkway|ter|terrace|cir|circle|trail|pass|tunnel"
    r"|bridge|overcrossing|undercrossing|interchange|canyon|creek|river|ranch)\b",
    re.I)
# A capitalized word straight after the match means the name is part of a
# longer proper noun -- "Alamo Pintado Bridge" is a bridge in Santa Barbara
# County, not the town of Alamo 300 miles away. A locality reference is
# normally followed by punctuation, a lowercase word or the end of the text.
_COMPOUND_NAME = re.compile(r"\s+[A-Z]")
# "Santa Barbara County" names the county, which covers over 100 miles; the
# city of the same name is not where the work necessarily is.
_COUNTY_SUFFIX = re.compile(r"\s+count(y|ies)\b", re.I)


@dataclass(frozen=True)
class Point:
    lat: float
    lon: float


@dataclass(frozen=True)
class ZipRecord:
    zip: str
    point: Point
    city: str
    county: str


@dataclass(frozen=True)
class Origin:
    """A validated search origin the estimator typed."""
    zip: str
    point: Point
    label: str                      # "93101 Santa Barbara, Santa Barbara County"


@dataclass(frozen=True)
class Located:
    """Where a lead is, with the evidence that put it there."""
    point: Point
    label: str                      # human-facing place, e.g. "Goleta, Santa Barbara County"
    basis: str                      # listing_place | agency_place
    evidence: str                   # the text (or agency) the place came from
    precision_note: str

    @property
    def is_project_site(self) -> bool:
        """False for a location taken from the agency rather than the listing:
        the agency's city is where the owner sits, not where the work is."""
        return self.basis == "listing_place"


class UnknownZip(ValueError):
    """The ZIP is well-formed but not in the dataset (or not in California)."""


@lru_cache(maxsize=1)
def _records() -> tuple[ZipRecord, ...]:
    with DATA_PATH.open(newline="") as fh:
        return tuple(
            ZipRecord(r["zip"], Point(float(r["lat"]), float(r["lon"])), r["city"], r["county"])
            for r in csv.DictReader(fh)
        )


@lru_cache(maxsize=1)
def _by_zip() -> dict[str, ZipRecord]:
    return {r.zip: r for r in _records()}


@lru_cache(maxsize=1)
def _places() -> tuple[tuple[str, str, Point], ...]:
    """(match_key, label, point) per city, longest name first.

    A city's point is the mean of its ZIP centroids — a city-level
    approximation, labelled as such wherever it is used.
    """
    groups: dict[tuple[str, str], list[Point]] = {}
    for r in _records():
        if not r.city:
            continue
        groups.setdefault((r.city, r.county), []).append(r.point)
    out = []
    for (city, county), pts in groups.items():
        key = city.casefold()
        if len(key) < MIN_PLACE_LEN or key in AMBIGUOUS_PLACES:
            continue
        out.append((key, f"{city}, {county} County",
                    Point(sum(p.lat for p in pts) / len(pts), sum(p.lon for p in pts) / len(pts))))
    return tuple(sorted(out, key=lambda t: (-len(t[0]), t[0])))


def haversine_miles(a: Point, b: Point) -> float:
    """Great-circle distance in statute miles."""
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    dlat, dlon = lat2 - lat1, math.radians(b.lon - a.lon)
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(min(1.0, h)))


def normalize_zip(raw: str) -> str:
    """'93101-1234' / ' 93101 ' -> '93101'. Raises ValueError on anything else."""
    s = (raw or "").strip()
    s = s.split("-", 1)[0].strip()
    if not ZIP_RE.match(s):
        raise ValueError(f"not a 5-digit ZIP code: {raw!r}")
    return s


def zip_record(raw: str) -> ZipRecord:
    rec = _by_zip().get(normalize_zip(raw))
    if rec is None:
        raise UnknownZip(f"ZIP {normalize_zip(raw)} is not in the California ZIP dataset")
    return rec


def zip_point(raw: str) -> Point:
    return zip_record(raw).point


def origin(raw: str) -> Origin:
    rec = zip_record(raw)
    place = f"{rec.city}, {rec.county} County" if rec.city else f"{rec.county} County"
    return Origin(rec.zip, rec.point, f"{rec.zip} {place}")


def find_place(text: str, territory: tuple[str, ...] = ()) -> Optional[tuple[str, Point, str]]:
    """(label, point, matched_text) for the California city named in text.

    Word-boundary matching against the gazetteer, with two guards that keep a
    lead out of the wrong town:

      * a name used as a street ("Hollister Avenue in Goleta") or as a county
        ("Santa Barbara County") is not a locality, so those matches are
        dropped;
      * when several cities are named, one in the configured territory wins
        over a same-named street or a distant city, then the longest name.

    Returns None when no place is named; the caller must then leave the
    location unknown rather than fall back to a county or an agency address.
    """
    hay = text or ""
    if not hay.strip():
        return None
    wanted = {t.casefold() for t in territory}
    found = []
    for key, label, point in _places():
        for m in re.finditer(rf"(?<![\w-]){re.escape(key)}(?![\w-])", hay, re.I):
            rest = hay[m.end():]
            if _STREET_SUFFIX.match(rest):
                continue                        # "<name> Avenue": a street, not a town
            if _COUNTY_SUFFIX.match(rest):
                continue                        # "<name> County": the county, not the city
            if _COMPOUND_NAME.match(rest):
                continue                        # "Alamo Pintado Bridge": one proper name
            county = label.rsplit(", ", 1)[-1].removesuffix(" County").casefold()
            found.append((0 if county in wanted else 1, -len(key), m.start(), label, point, key))
            break
    if not found:
        return None
    _, _, _, label, point, key = min(found)
    return label, point, key


def place_point(name: str) -> Optional[tuple[str, Point]]:
    """(label, point) for an exact California city name, else None."""
    key = (name or "").strip().casefold()
    return next(((label, point) for k, label, point in _places() if k == key), None)


def locate(title: str, description: str = "", *, agency_place: str = "",
           agency_label: str = "") -> Optional[Located]:
    """Where this lead is, from the best available evidence.

    1. a California city named in the listing itself -> the project's locality;
    2. otherwise the agency's own city, when the caller supplies one, flagged
       as the agency's location and NOT the project site;
    3. otherwise None. A county, a route or a postmile is not turned into a
       coordinate: a county centroid would imply a precision the source does
       not provide, and Santa Barbara County alone spans over 100 miles.
    """
    hit = find_place(f"{title}\n{description}")
    if hit:
        label, point, matched = hit
        return Located(point, label, "listing_place", f"listing names {matched.title()}",
                       "city-level centroid, not the job site")
    if agency_place:
        found = place_point(agency_place)
        if found is None:
            return None
        label, point = found
        return Located(point, label, "agency_place",
                       f"{agency_label or 'agency'} is based in {label}",
                       "agency's own location; the work may be anywhere in its jurisdiction")
    return None


def distance_miles(located: Optional[Located], from_point: Optional[Point]) -> Optional[float]:
    if located is None or from_point is None:
        return None
    return round(haversine_miles(from_point, located.point), 1)


def within(distance: Optional[float], radius_miles: Optional[float]) -> Optional[bool]:
    """True/False inside the radius, or None when the distance is unknown —
    which the caller must treat as 'undecided', never as 'outside'."""
    if radius_miles is None:
        return True
    if distance is None:
        return None
    return distance <= radius_miles


def known_counties() -> Iterable[str]:
    return sorted({r.county for r in _records() if r.county})
