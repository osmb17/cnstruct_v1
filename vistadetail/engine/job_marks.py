"""
Job-wide bar marks for a multi-structure export package.

Classic numbers every structure on its own (calculator._apply_numeric_marks):
size x 100 + a running number per (size, bent/straight), straight bars with an
"S" prefix. A package of several structures therefore repeats 400, S500, ...
This module renumbers the rows of a package ONCE, in package order, with the
same convention and counters that continue from one structure to the next.

Past 99 bars of one size and kind, size x 100 + n would run into the next size
(#4 bar 100 -> "500"). There the aSa/shop convention seen in Vista's own aSa
releases takes over: the size digits followed by the running number ("4100",
"5143", "3144"). Concatenation alone is not trusted to be unique, so every
issued mark is decoded back against all supported sizes; a mark that decodes
to more than one (straight, size, n), or is issued twice, blocks the package.

Pure functions only: no database, no engine call, no mutation of the inputs.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Iterable, Sequence

# Bar sizes the Classic engine and BAR_WEIGHT_LB_FT know (ASTM A615 designations).
SUPPORTED_SIZES: tuple[int, ...] = (3, 4, 5, 6, 7, 8, 9, 10, 11, 14, 18)
# Above this many bars of one size and kind the package is refused rather than
# numbered (5-digit marks fit aSa's MarkID and every Classic column; nothing
# real comes near this).
MAX_PER_SERIES = 9999


class JobMarkError(ValueError):
    """The package cannot be numbered without ambiguity; export is blocked."""


def mark_for(size: int, straight: bool, n: int) -> str:
    """Job mark for the n-th (0-based) bar of a (size, straight) series."""
    if size not in SUPPORTED_SIZES:
        raise JobMarkError(f"unsupported bar size #{size}")
    if n < 0 or n > MAX_PER_SERIES:
        raise JobMarkError(f"#{size} {'straight' if straight else 'bent'} series exceeds {MAX_PER_SERIES} marks")
    body = str(size * 100 + n) if n < 100 else f"{size}{n}"
    return ("S" if straight else "") + body


def decode_mark(mark: str) -> list[tuple[bool, int, int]]:
    """Every (straight, size, n) that mark_for could have produced `mark` from."""
    straight = mark.startswith("S")
    digits = mark[1:] if straight else mark
    if not digits.isdigit() or digits.startswith("0"):
        return []
    out = []
    for size in SUPPORTED_SIZES:
        value = int(digits)
        n = value - size * 100
        if 0 <= n < 100 and str(size * 100 + n) == digits:
            out.append((straight, size, n))
        prefix = str(size)
        if digits.startswith(prefix) and len(digits) > len(prefix):
            rest = digits[len(prefix):]
            if not rest.startswith("0"):
                n2 = int(rest)
                if 100 <= n2 <= MAX_PER_SERIES and f"{size}{n2}" == digits:
                    out.append((straight, size, n2))
    return out


def size_number(size: str) -> int:
    try:
        return int(str(size).strip().lstrip("#"))
    except ValueError as exc:
        raise JobMarkError(f"bar size {size!r} is not a #N size") from exc


@dataclass(frozen=True)
class MarkMapping:
    structure_instance_id: str
    row_index: int
    source_row_id: str | None
    original_mark: str
    exported_mark: str


def assign_job_marks(structures: Sequence[tuple[str, Sequence[Any]]]) -> tuple[list[list[Any]], list[MarkMapping]]:
    """
    Renumber every row of a package.

    `structures`: [(structure_instance_id, rows), ...] in package order; rows
    are BarRow-like objects (size, shape, mark; dataclasses) in their approved
    order. Returns (renumbered copies of the rows per structure, mapping).
    Inputs are never modified. Raises JobMarkError when any row cannot be
    numbered or any issued mark is not unique and unambiguous.
    """
    counters: dict[tuple[int, bool], int] = {}
    issued: dict[str, tuple[str, int]] = {}
    out_rows: list[list[Any]] = []
    mapping: list[MarkMapping] = []
    seen_ids: set[str] = set()
    for instance_id, rows in structures:
        if instance_id in seen_ids:
            raise JobMarkError(f"structure instance {instance_id} is included twice")
        seen_ids.add(instance_id)
        renumbered = []
        for index, row in enumerate(rows):
            size = size_number(row.size)
            straight = (row.shape or "Str") == "Str"
            n = counters.get((size, straight), 0)
            mark = mark_for(size, straight, n)
            counters[(size, straight)] = n + 1
            decoded = decode_mark(mark)
            if decoded != [(straight, size, n)]:
                raise JobMarkError(f"mark {mark} is ambiguous ({decoded}); package not numbered")
            if mark in issued:
                raise JobMarkError(f"mark {mark} would be issued twice")
            issued[mark] = (instance_id, index)
            renumbered.append(replace(row, mark=mark))
            mapping.append(MarkMapping(instance_id, index, getattr(row, "source_row_id", None),
                                       str(row.mark or ""), mark))
        out_rows.append(renumbered)
    return out_rows, mapping


def verify_unambiguous(marks: Iterable[str]) -> None:
    """Check a set of issued marks: unique, and each decodes to exactly one series slot."""
    seen = set()
    for m in marks:
        if m in seen:
            raise JobMarkError(f"duplicate mark {m}")
        seen.add(m)
        if len(decode_mark(m)) != 1:
            raise JobMarkError(f"mark {m} is ambiguous")
