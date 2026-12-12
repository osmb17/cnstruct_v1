"""Links back to the original public posting.

Every lead should hand the estimator a working link to the agency's own page.
Three rules hold throughout:

  * nothing is fabricated. A lead with no usable link reports no link; a
    search page, a portal home page or a guessed detail URL is never
    substituted for the posting the agency actually published.
  * only a real, followable web address survives. Relative paths, `javascript:`
    and other non-HTTP schemes, and blank strings are dropped rather than
    rendered as a dead anchor.
  * the same URL is shown once, with every source that reported it.

`kind` is what the link leads to, so the UI can say so plainly instead of
implying a per-project page where the source only publishes a list
(the Caltrans look-ahead is one spreadsheet export for the whole state).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Optional
from urllib.parse import urlsplit, urlunsplit

ALLOWED_SCHEMES = ("https", "http")

# platform -> what its URL actually points at. Unlisted platforms fall back to
# "posting", which is the honest default for a per-bid detail page.
LINK_KINDS = {
    "planetbids": "posting",
    "planetbids-email": "posting",
    "caltrans-ccop": "advertisement",
    "caltrans-lookahead": "list",
    # not a platform: document locators are collected under this key so they
    # keep their own kind through dedupe().
    "document": "document",
}
KIND_LABELS = {
    "posting": "official posting",
    "advertisement": "official advertisement",
    "list": "source list (no per-project page)",
    "document": "document",
}


@dataclass(frozen=True)
class Link:
    url: str
    kind: str                       # posting | advertisement | list | document
    platforms: tuple[str, ...] = ()  # every source that reported this URL

    @property
    def label(self) -> str:
        return KIND_LABELS.get(self.kind, self.kind)

    @property
    def is_project_page(self) -> bool:
        """False when the link goes to a list rather than this project's page."""
        return self.kind != "list"


def normalize(raw: Any) -> Optional[str]:
    """A followable absolute http(s) URL, or None.

    Trailing whitespace and an empty fragment are removed (they make the same
    posting look like two links); the query is kept, because portal detail
    pages carry their bid id there.
    """
    if not isinstance(raw, str):
        return None
    s = raw.strip()
    if not s or any(c in s for c in "\n\r\t") or " " in s:
        return None
    try:
        parts = urlsplit(s)
    except ValueError:
        return None
    if parts.scheme.lower() not in ALLOWED_SCHEMES or not parts.netloc:
        return None
    if "." not in parts.netloc.rstrip("."):          # needs a real host
        return None
    return urlunsplit((parts.scheme.lower(), parts.netloc, parts.path, parts.query, ""))


def kind_for(platform: str) -> str:
    return LINK_KINDS.get(platform or "", "posting")


def link(url: Any, platform: str = "") -> Optional[Link]:
    norm = normalize(url)
    return None if norm is None else Link(norm, kind_for(platform), (platform,) if platform else ())


def dedupe(candidates: Iterable[tuple[Any, str]]) -> list[Link]:
    """[(url, platform), ...] -> unique Links in first-seen order.

    A URL reported by several sources keeps every platform that reported it,
    and the most specific kind among them (a per-project advertisement beats
    the same URL arriving from a list export).
    """
    out: dict[str, Link] = {}
    for url, platform in candidates:
        norm = normalize(url)
        if norm is None:
            continue
        found = out.get(norm)
        kind = kind_for(platform)
        if found is None:
            out[norm] = Link(norm, kind, (platform,) if platform else ())
            continue
        platforms = found.platforms + ((platform,) if platform and platform not in found.platforms else ())
        best = found.kind if found.is_project_page or not Link(norm, kind).is_project_page else kind
        out[norm] = Link(norm, best, platforms)
    return list(out.values())


@dataclass
class LeadLinks:
    """The link set shown for one lead."""
    official: Optional[Link] = None         # the one to click; None = none published
    sources: list[Link] = field(default_factory=list)
    documents: list[Link] = field(default_factory=list)
    missing_reason: str = ""

    def as_json(self) -> dict[str, Any]:
        return {
            "official": _link_json(self.official),
            "official_missing_reason": self.missing_reason,
            "sources": [_link_json(l) for l in self.sources],
            "documents": [_link_json(l) for l in self.documents],
        }


def _link_json(l: Optional[Link]) -> Optional[dict[str, Any]]:
    if l is None:
        return None
    return {"url": l.url, "kind": l.kind, "label": l.label,
            "is_project_page": l.is_project_page, "platforms": list(l.platforms)}


def collect(detail_url: Any, primary_platform: str,
            source_urls: Iterable[tuple[Any, str]] = (),
            documents: Iterable[dict[str, Any]] = ()) -> LeadLinks:
    """Build a lead's links: the official posting first, then the per-source
    evidence URLs, then any document locators.

    The official link is the lead's own detail URL when it is usable, else the
    most specific source URL available — a real page some source published,
    never an invented one. When nothing usable exists, `missing_reason` says so
    for the UI to print.
    """
    sources = dedupe(source_urls)
    official = link(detail_url, primary_platform)
    if official is None:
        official = next((l for l in sources if l.is_project_page), None) or next(iter(sources), None)
    elif official.url in {l.url for l in sources}:
        merged = next(l for l in sources if l.url == official.url)
        official = Link(official.url, official.kind, merged.platforms)

    reason = ""
    if official is None:
        reason = ("No usable link published by the source"
                  if detail_url in (None, "") else
                  "The source's link could not be used (not a valid web address)")
    return LeadLinks(official, sources, dedupe((d.get("url"), "document") for d in documents or ()), reason)
