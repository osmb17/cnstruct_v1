"""Load leads/config.toml into typed objects. Secrets never live here."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

CONFIG_PATH = Path(__file__).with_name("config.toml")


@dataclass(frozen=True)
class Source:
    key: str            # stable slug; the dedupe namespace ("agency")
    agency: str         # display name
    platform: str       # adapter registry key
    verified: bool = False
    notes: str = ""
    portal_id: str = ""             # PlanetBids portal; "" for mailbox sources
    mailbox_query: str = ""         # mailbox sources: provider search query
    agency_place: str = ""          # the agency's own city; NOT the project site
    quiet_days: int = 0             # mailbox sources: alert after this many days without a recognized alert


@dataclass(frozen=True)
class Keywords:
    positive: dict[str, int]
    negative: tuple[str, ...]
    min_score: int
    strong_score: int


@dataclass(frozen=True)
class Config:
    timezone: ZoneInfo
    radius_miles: float
    origin_zip: str
    user_agent: str
    request_delay_s: float
    max_drop_fraction: float
    keywords: Keywords
    sources: tuple[Source, ...] = field(default_factory=tuple)
    territory_counties: tuple[str, ...] = ()     # county names, e.g. "Santa Barbara"
    vista_customers: tuple[str, ...] = ()        # existing customers (by company name)
    contractor_watchlist: tuple[str, ...] = ()

    def enabled_sources(self, include_unverified: bool = False) -> list[Source]:
        return [s for s in self.sources if s.verified or include_unverified]


def load(path: Path = CONFIG_PATH) -> Config:
    data = tomllib.loads(path.read_text())
    kw = data["keywords"]
    sources = tuple(Source(**s) for s in data.get("sources", []))
    keys = [s.key for s in sources]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate source key in config")
    return Config(
        timezone=ZoneInfo(data["search"]["timezone"]),
        radius_miles=float(data["search"]["radius_miles"]),
        user_agent=data["politeness"]["user_agent"],
        request_delay_s=float(data["politeness"]["request_delay_s"]),
        origin_zip=str(data["search"].get("origin_zip", "")).strip(),
        max_drop_fraction=float(data["alerts"]["max_drop_fraction"]),
        keywords=Keywords(
            positive={k.lower(): int(v) for k, v in kw["positive"].items()},
            negative=tuple(t.lower() for t in kw["negative"]["terms"]),
            min_score=int(kw["min_score"]),
            strong_score=int(kw["strong_score"]),
        ),
        sources=sources,
        territory_counties=tuple(data.get("territory", {}).get("counties", ())),
        vista_customers=tuple(data.get("contractors", {}).get("vista_customers", ())),
        contractor_watchlist=tuple(data.get("contractors", {}).get("watchlist", ())),
    )


@lru_cache(maxsize=1)
def get() -> Config:
    return load()
