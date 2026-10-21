"""Adapter contract: one adapter per bid PLATFORM, parameterized by a Source.

    fetch(source)      -> list[RawResponse]   network only; politeness lives here
    parse(response)    -> list[dict]          source records, no network
    normalize(record)  -> Bid                 shared schema, no network

parse/normalize are pure so they can be tested offline against saved real
responses (leads/tests/fixtures/<platform>/). collect() wires the three and
keeps the response URL on every Bid as evidence.
"""
from __future__ import annotations

import urllib.robotparser
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from leads.config import Config, Source
from leads.schema import Bid


@dataclass
class RawResponse:
    url: str
    status: int
    fetched_at: datetime
    content_type: str
    body: Any                 # parsed JSON, or text for HTML


class RobotsDisallowed(RuntimeError):
    pass


def check_robots(url: str, user_agent: str) -> None:
    parts = urlsplit(url)
    rp = urllib.robotparser.RobotFileParser(f"{parts.scheme}://{parts.netloc}/robots.txt")
    rp.read()
    if not rp.can_fetch(user_agent, url):
        raise RobotsDisallowed(f"robots.txt disallows {url}")


class Adapter(ABC):
    platform: str = ""
    count_alerts: bool = True       # zero/drop alerts against the last good run

    def __init__(self, config: Config):
        self.config = config

    @abstractmethod
    def fetch(self, source: Source) -> list[RawResponse]: ...

    @abstractmethod
    def parse(self, source: Source, response: RawResponse) -> list[dict[str, Any]]: ...

    @abstractmethod
    def normalize(self, source: Source, record: dict[str, Any], response: RawResponse) -> Bid: ...

    def collect(self, source: Source) -> list[Bid]:
        bids: list[Bid] = []
        for response in self.fetch(source):
            for record in self.parse(source, response):
                bid = self.normalize(source, record, response)
                if not bid.source_url:
                    bid.source_url = response.url
                bids.append(bid)
        return bids
