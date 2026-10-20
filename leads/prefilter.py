"""Keyword pre-filter: cheap first pass before any LLM scoring (Phase 2).

It only decides whether a listing is worth paying to score, and is tuned to
over-include. Terms and thresholds live in config.toml [keywords]. Negative
terms only reject a listing whose positive evidence is weak (below
strong_score): a re-roof job that also pours "concrete foundations" still
goes through.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Optional

from leads import config as cfg


@dataclass
class PrefilterResult:
    passed: bool
    score: int
    hits: list[str]
    negatives: list[str]


def _find(terms: Iterable[str], text: str) -> list[str]:
    return [t for t in terms if re.search(rf"\b{re.escape(t)}\b", text)]


def prefilter(title: str, description: str = "",
              keywords: Optional[cfg.Keywords] = None) -> PrefilterResult:
    kw = keywords or cfg.get().keywords
    text = f"{title}\n{description}".lower()
    hits = _find(kw.positive, text)
    negs = _find(kw.negative, text)
    score = sum(kw.positive[h] for h in hits)
    passed = score >= kw.min_score and not (negs and score < kw.strong_score)
    return PrefilterResult(passed=passed, score=score, hits=hits, negatives=negs)
