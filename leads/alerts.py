"""Scraper health checks: catch breakage that would otherwise look like a quiet day.

A portal layout change rarely raises; it usually returns nothing. So besides
errors we alert when a source that had listings on its last good run returns
none, or drops sharply. Delivery is the scheduled job failing (GitHub emails
the repo owner); the alert text goes to the log and the job summary.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class SourceRun:
    source_key: str
    count: int = 0
    error: str = ""                 # "" = fetched and parsed without raising


@dataclass
class Alert:
    source_key: str
    kind: str                       # error | zero_results | count_drop
    message: str


def check(run: SourceRun, previous_count: Optional[int], max_drop_fraction: float) -> list[Alert]:
    """previous_count = listing count of this source's last successful run
    (None when there is no history yet)."""
    if run.error:
        return [Alert(run.source_key, "error", run.error)]
    if previous_count is None or previous_count == 0:
        return []
    if run.count == 0:
        return [Alert(run.source_key, "zero_results",
                      f"0 listings (last good run had {previous_count}); layout or endpoint change?")]
    if run.count < previous_count * (1 - max_drop_fraction):
        return [Alert(run.source_key, "count_drop",
                      f"{run.count} listings vs {previous_count} on last good run")]
    return []
