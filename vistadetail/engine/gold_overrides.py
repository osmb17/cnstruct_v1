"""
Gold CSV Override System — Feature G.

Allows estimators to permanently override the computed barlist for any
template by placing a hand-edited CSV file in:

    vistadetail/overrides/<TemplateSlug>.csv

Where <TemplateSlug> is the template name with spaces replaced by underscores
and special characters stripped, e.g.:
    "Inlet – 9in Wall"  →  "Inlet_9in_Wall.csv"
    "Box Culvert"        →  "Box_Culvert.csv"

Core override CSV columns (legacy files remain readable):
    Mark, Size, Qty, Length, Shape, Bend #,
    Leg A, Leg B, Leg C, Leg D, Leg G, Leg J, Leg K, Leg O,
    Notes, Ref, Review Flag

New saves also preserve Leg E/F/R, Rule Mark and Source Rule. Numeric length
and leg values are inches; formatted feet-inches values remain readable.

Older 3-leg CSVs (Leg A/B/C only, no Bend #) are still read for backward
compatibility — the extra leg/bend columns simply default to empty.

Rules:
  - An existing CSV replaces the complete schedule, without merge, renumbering
    or quantity scaling. Template-wide association is legacy compatibility,
    not evidence of input/revision-specific approval.
  - Malformed files/rows raise ValueError; never substitute computed output for
    an unreadable manual schedule or silently omit a nonblank row.
  - Required scalar data: supported size, positive integer qty and finite,
    positive length. Supplied leg dimensions must be finite and nonnegative.
  - Blank straight-bar marks and legacy/custom bends remain supported. Geometry
    completeness is not inferred or certified here.
  - Every loaded row carries an override origin + content hash in its review
    flag. Existing notes, references, review text and rule identity survive.
  - generate_barlist applies template validation and existing bend/stock review
    gates. These flags are NOT a server-enforced fabrication-release approval.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
from decimal import Decimal, InvalidOperation
import pathlib
import re

from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BAR_SIZES, BarRow

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_OVERRIDES_DIR = pathlib.Path(__file__).resolve().parent.parent / "overrides"


def _slug(template_name: str) -> str:
    """Convert template name to a safe filename slug."""
    slug = re.sub(r"[^\w\s-]", "", template_name)   # strip special chars
    slug = re.sub(r"[\s\-]+", "_", slug.strip())     # spaces/dashes → _
    return slug


def override_path(template_name: str) -> pathlib.Path:
    """Return the expected gold CSV path for a given template name."""
    return _OVERRIDES_DIR / f"{_slug(template_name)}.csv"


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------

def load_gold_override(
    template_name: str,
    log: ReasoningLogger,
) -> list[BarRow] | None:
    """
    Return the gold-override barlist for `template_name`, or None if no
    override file exists.

    Writes a prominent notice to the ReasoningLog when an override is active.
    """
    path = override_path(template_name)
    if not path.exists():
        return None

    bars: list[BarRow] = []
    try:
        content = path.read_bytes()
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""))
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)) or not {"Size", "Qty", "Length"}.issubset(headers):
            raise ValueError("expected unique Size, Qty and Length headers")
        for row in reader:
            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("row does not match CSV header width")
                bar = _row_to_barrow(row)
                if bar is not None:
                    bars.append(bar)
            except ValueError as exc:
                raise ValueError(f"line {reader.line_num}: {exc}") from exc
        if not bars:
            raise ValueError("override contains no bar rows")
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        raise ValueError(f"Invalid gold override {path.name}: {exc}") from exc

    digest = hashlib.sha256(content).hexdigest()
    origin = f"GOLD OVERRIDE {path.name} sha256:{digest}; input/revision approval unverified"
    for bar in bars:
        bar.review_flag = f"{bar.review_flag} | {origin}" if bar.review_flag else origin
    log.step(f"Override source: {path.name} sha256:{digest}")
    log.section("⚠  GOLD OVERRIDE ACTIVE")
    log.step(f"Template '{template_name}' output replaced by: {path.name}")
    log.step(f"Override contains {len(bars)} bar rows.")
    log.step("To disable: delete the file from vistadetail/overrides/")
    log.blank()

    return bars


def _dimension(value: str, column: str, *, positive: bool = False) -> float:
    """CSV bare numbers mean inches; consume the ENTIRE formatted value."""
    raw = value.strip()
    try:
        number = float(raw)
    except ValueError:
        match = re.fullmatch(r"(\d+)\s*'\s*-?\s*(\d+(?:\.\d+)?)(?:\s+(\d+)/(\d+))?\s*\"?", raw)
        if not match:
            # Legacy inches-only values, e.g. 18".
            match_inches = re.fullmatch(r"(\d+(?:\.\d+)?)\s*\"", raw)
            if not match_inches:
                raise ValueError(f"{column}: invalid inches/feet-inches value {raw!r}")
            number = float(match_inches[1])
        else:
            denominator = int(match[4]) if match[4] else 1
            if denominator == 0:
                raise ValueError(f"{column}: zero fraction denominator")
            number = float(match[1]) * 12 + float(match[2])
            number += int(match[3]) / denominator if match[3] else 0
    if not math.isfinite(number) or (number <= 0 if positive else number < 0):
        raise ValueError(f"{column}: must be finite and {'positive' if positive else 'nonnegative'}")
    return number


def _row_to_barrow(row: dict) -> BarRow | None:
    """Parse a complete row; only truly blank rows may be omitted."""
    if not any(str(value or "").strip() for value in row.values()):
        return None
    size = row.get("Size", "").strip()
    if size not in BAR_SIZES:
        raise ValueError(f"Size: unsupported bar size {size!r}")
    try:
        quantity = Decimal(row.get("Qty", "").strip())
    except InvalidOperation as exc:
        raise ValueError("Qty: expected a positive integer") from exc
    if not quantity.is_finite() or quantity <= 0 or quantity != quantity.to_integral_value():
        raise ValueError("Qty: expected a finite positive integer")

    for column in ("Mark", "Shape", "Bend #", "Rule Mark", "Source Rule"):
        if any(ord(char) < 32 or ord(char) == 127 for char in row.get(column, "")):
            raise ValueError(f"{column}: control characters are not permitted")
    legs = {}
    for letter in "ABCDEFGHJKOR":
        raw = row.get(f"Leg {letter}", "").strip()
        legs[f"leg_{letter.lower()}_in"] = _dimension(raw, f"Leg {letter}") if raw else None
    review = row.get("Review Flag", "").strip()
    source = row.get("Source Rule", "").strip()
    if source and source != "gold_override":
        review = f"{review} | original source rule: {source}" if review else f"original source rule: {source}"
    return BarRow(
        mark=row.get("Mark", "").strip(), size=size, qty=int(quantity),
        length_in=_dimension(row.get("Length", ""), "Length", positive=True),
        shape=row.get("Shape", "Str").strip() or "Str",
        bend_type=row.get("Bend #", "").strip(), **legs,
        notes=row.get("Notes", "").strip(), ref=row.get("Ref", "").strip(),
        review_flag=review, source_rule="gold_override",
        rule_mark=row.get("Rule Mark", "").strip(),
    )


# ---------------------------------------------------------------------------
# Write (export current BarList as gold)
# ---------------------------------------------------------------------------

def save_gold_override(
    template_name: str,
    bars: list[BarRow],
) -> pathlib.Path:
    """
    Write the current bars list as a gold-override CSV.
    Creates the overrides directory if it doesn't exist.

    Returns the path of the written file.
    """
    header = ["Mark", "Size", "Qty", "Length", "Shape", "Bend #"]
    header += [f"Leg {letter}" for letter in "ABCDEFGJKOR"]
    header += ["Notes", "Ref", "Review Flag", "Rule Mark", "Source Rule"]
    rows = []
    for bar in bars:
        values = [bar.mark, bar.size, bar.qty, bar.length_in, bar.shape, bar.bend_type]
        values += [getattr(bar, f"leg_{letter.lower()}_in") for letter in "ABCDEFGJKOR"]
        values += [bar.notes, bar.ref, bar.review_flag, bar.rule_mark, bar.source_rule]
        row = dict(zip(header, (str(v) if v is not None else "" for v in values)))
        _row_to_barrow(row)  # Validate all rows before opening/truncating a file.
        rows.append(row)
    if not rows:
        raise ValueError("Cannot save an empty gold override")
    _OVERRIDES_DIR.mkdir(parents=True, exist_ok=True)
    path = override_path(template_name)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)

    return path


def delete_gold_override(template_name: str) -> bool:
    """
    Delete the gold override CSV for the given template.
    Returns True if a file was deleted, False if none existed.
    """
    path = override_path(template_name)
    if path.exists():
        path.unlink()
        return True
    return False


def list_gold_overrides() -> list[dict]:
    """
    Return a list of all active gold overrides with their paths and row counts.
    """
    if not _OVERRIDES_DIR.exists():
        return []
    result = []
    for csv_path in sorted(_OVERRIDES_DIR.glob("*.csv")):
        try:
            with open(csv_path, newline="", encoding="utf-8") as f:
                rows = sum(1 for _ in csv.reader(f)) - 1  # subtract header
        except Exception:
            rows = -1
        result.append({
            "file": csv_path.name,
            "path": str(csv_path),
            "rows": rows,
        })
    return result
