"""
Unit parsing helpers shared by the engine, the API, and the exporters.
Keeping a single canonical feet-inches parser here avoids drift.

parse_ft_in("5'-6\"")   -> 5.5      (decimal feet)
parse_ft_in("5'-11 3/8") -> 5.9479…
parse_ft_in("1ft 6in")   -> 1.5
parse_ft_in("18\"")      -> 1.5      (inches only — NOT 18 feet)
parse_ft_in("5.5")       -> 5.5
parse_ft_in("")          -> None
"""

from __future__ import annotations

import re

# Separator between feet and inches: ' (straight or unicode prime) and/or -
_SEP = r"(?:['′]\s*-?\s*|-\s*)"

# Word forms detailers actually type: 1ft 6in, 1 FT 6 IN, 6 inches, 18".
_FT_WORD = r"(?:['′]|ft\.?|feet|foot)"
_IN_WORD = r"(?:[\"″]|in\.?|ins|inch|inches)"


def parse_ft_in(s) -> float | None:
    """Parse a feet-inches string to decimal feet.

    Accepted formats:
        5'-6"   5'6   5-6   5' 6"   5.5   5'-11 3/8"   0
        1ft 6in   1 FT 6 IN   1ft6in
        18"   18in   6 inches            (inches only -> feet)
    Returns None if the string cannot be parsed.
    """
    if s is None:
        return None
    # Already numeric — pass straight through.
    if isinstance(s, (int, float)):
        return float(s)

    raw = str(s).strip()
    if not raw:
        return None
    low = raw.lower()

    # ── Feet AND inches in word form: 1ft 6in, 1 foot 6 inches, 1ft6in ──
    m = re.match(r"^(\d+(?:\.\d+)?)\s*" + _FT_WORD +
                 r"\s*(\d+(?:\.\d+)?)\s*" + _IN_WORD + r"?\s*$", low)
    if m:
        return float(m.group(1)) + float(m.group(2)) / 12.0

    # ── Inches ONLY: 18", 18in, 6 inches ────────────────────────────────
    # Must be checked before the trailing-mark strip below, which would
    # otherwise read 18" as 18 FEET — a silent 12x error on a shop drawing.
    m = re.match(r"^(\d+(?:\.\d+)?)\s*" + _IN_WORD + r"\s*$", low)
    if m:
        return float(m.group(1)) / 12.0
    # Inches only with a fraction: 11 3/8"
    m = re.match(r"^(\d+)\s+(\d+)/(\d+)\s*" + _IN_WORD + r"\s*$", low)
    if m:
        return (int(m.group(1)) + int(m.group(2)) / int(m.group(3))) / 12.0

    # ── Feet only in word form: 5ft, 5 feet ─────────────────────────────
    m = re.match(r"^(\d+(?:\.\d+)?)\s*" + _FT_WORD + r"\s*$", low)
    if m:
        return float(m.group(1))

    s = raw.rstrip('"\'').strip()
    # Plain number (decimal feet)
    try:
        return float(s)
    except ValueError:
        pass
    # Feet-inches with fractional inches:  5'-11 3/8  or  2'-11 3/8
    m = re.match(r"(\d+)\s*" + _SEP + r"(\d+)\s+(\d+)/(\d+)", s)
    if m:
        return int(m.group(1)) + (int(m.group(2)) + int(m.group(3)) / int(m.group(4))) / 12.0
    # Feet-inches:  5'-6  or  5'6  or  5-6
    m = re.match(r"(\d+)\s*" + _SEP + r"(\d+(?:\.\d+)?)\s*$", s)
    if m:
        return int(m.group(1)) + float(m.group(2)) / 12.0
    # Just feet with optional tick:  5'  or  5
    m = re.match(r"(\d+(?:\.\d+)?)\s*['′]?\s*$", s)
    if m:
        return float(m.group(1))
    return None
