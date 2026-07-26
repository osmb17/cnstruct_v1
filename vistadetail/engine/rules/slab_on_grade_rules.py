"""
Rule functions for Slab on Grade template.

Geometry: rectangular concrete slab placed directly on compacted subgrade.
Single reinforcing mat.

Formula (same as flat slab, ACI 360R):
  qty  = floor(perpendicular_dim_in / spacing_in)
  len  = span_dim_in - 2 × cover_in

Bar size, spacing, and cover are template inputs (defaults #4 @12oc,
3" cover — cast against earth, ACI 318-19 Table 20.6.1.3.1). All three
real SOG gold jobs (2026-07 VistaProgram sweep) used 3" cover and
16-18" spacing; the old hardcoded 1.5"/#4@12 missed every one of them.

Count convention: floor() (matches the flatslab training set). Real-job
sheets often ship floor()+1 — open Dane question, see
docs/slab_dane_review.md.

Marks:
  G1 — bars spanning the LONG direction  (qty from width)
  G2 — bars spanning the SHORT direction (qty from length)
  G3 — perimeter edge bars (only when has_edge_beam = yes)
"""

from __future__ import annotations

import math

from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, Params, fmt_inches


def _mat_params(p: Params) -> tuple[str, float, float]:
    size    = str(getattr(p, "bar_size", "#4"))
    spacing = float(getattr(p, "spacing_in", 12.0))
    cover   = float(getattr(p, "cover_in", 3.0))
    return size, spacing, cover


# ---------------------------------------------------------------------------
# G1 — bars spanning the LONG way
# ---------------------------------------------------------------------------

def rule_sog_long_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Straight bars spanning the long dimension of the slab.

    Length = slab_length_in - 2 × cover_in
    Qty    = floor(slab_width_in / spacing_in)
    Mark   = G1
    """
    size, spacing, cover = _mat_params(p)
    len_in  = p.slab_length_ft * 12
    wid_in  = p.slab_width_ft  * 12
    bar_len = len_in - 2 * cover
    qty     = math.floor(wid_in / spacing)

    log.step(
        f"Long bars (G1): {len_in:.2f} − 2×{cover:g} cover = {bar_len:.2f} in"
        f" = {fmt_inches(bar_len)}",
        detail="slab_length_ft×12 − 2×cover_in",
        source="SlabOnGradeRules",
    )
    log.step(
        f"Qty G1 = ⌊{wid_in:.2f} ÷ {spacing:g}⌋ = {qty}",
        detail="floor(slab_width_in / spacing_in)",
        source="SlabOnGradeRules",
    )
    if str(getattr(p, "mats", "single")).lower() == "double":
        qty *= 2
        log.step("Double mat (T&B): G1 qty ×2", source="SlabOnGradeRules")
    log.result("G1", f"{size} × {qty} @ {fmt_inches(bar_len)} [long EW]",
               detail="slab long-direction bars", source="SlabOnGradeRules")

    return [BarRow(
        mark="G1",
        size=size,
        qty=qty,
        length_in=bar_len,
        shape="Str",
        notes=f"@{spacing:g}oc EW",
        source_rule="rule_sog_long_bars",
    )]


# ---------------------------------------------------------------------------
# G2 — bars spanning the SHORT way
# ---------------------------------------------------------------------------

def rule_sog_short_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Straight bars spanning the short dimension of the slab.

    Length = slab_width_in - 2 × cover_in
    Qty    = floor(slab_length_in / spacing_in)
    Mark   = G2
    """
    size, spacing, cover = _mat_params(p)
    len_in  = p.slab_length_ft * 12
    wid_in  = p.slab_width_ft  * 12
    bar_len = wid_in - 2 * cover
    qty     = math.floor(len_in / spacing)

    log.step(
        f"Short bars (G2): {wid_in:.2f} − 2×{cover:g} cover = {bar_len:.2f} in"
        f" = {fmt_inches(bar_len)}",
        detail="slab_width_ft×12 − 2×cover_in",
        source="SlabOnGradeRules",
    )
    log.step(
        f"Qty G2 = ⌊{len_in:.2f} ÷ {spacing:g}⌋ = {qty}",
        detail="floor(slab_length_in / spacing_in)",
        source="SlabOnGradeRules",
    )
    if str(getattr(p, "mats", "single")).lower() == "double":
        qty *= 2
        log.step("Double mat (T&B): G2 qty ×2", source="SlabOnGradeRules")
    log.result("G2", f"{size} × {qty} @ {fmt_inches(bar_len)} [short EW]",
               detail="slab short-direction bars", source="SlabOnGradeRules")

    return [BarRow(
        mark="G2",
        size=size,
        qty=qty,
        length_in=bar_len,
        shape="Str",
        notes=f"@{spacing:g}oc EW",
        source_rule="rule_sog_short_bars",
    )]


# ---------------------------------------------------------------------------
# G3 — perimeter / thickened-edge bars (optional)
# ---------------------------------------------------------------------------

def rule_sog_edge_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Continuous bars running in a thickened perimeter edge beam.

    Two long sides + two short sides, edge_bars_per_side each:
      G3 (long):  qty = 2 × edge_bars_per_side @ slab_length − 2×cover
      G3 (short): qty = 2 × edge_bars_per_side @ slab_width  − 2×cover

    Only generated when has_edge_beam = yes.
    """
    if str(getattr(p, "has_edge_beam", "no")).lower() != "yes":
        log.step("No thickened edge beam — G3 skipped",
                 detail="has_edge_beam = no", source="SlabOnGradeRules")
        return []

    _, _, cover = _mat_params(p)
    size    = str(getattr(p, "edge_bar_size", "#4"))
    n_side  = int(getattr(p, "edge_bars_per_side", 2))
    len_in  = p.slab_length_ft * 12
    wid_in  = p.slab_width_ft  * 12
    long_len  = len_in - 2 * cover
    short_len = wid_in - 2 * cover

    log.step(
        f"Edge bars (G3): {n_side}/side — long 2×{n_side} @ {fmt_inches(long_len)}, "
        f"short 2×{n_side} @ {fmt_inches(short_len)}",
        detail="thickened-edge perimeter bars",
        source="SlabOnGradeRules",
    )
    log.result("G3", f"{size} × {4 * n_side} perimeter edge bars",
               detail="thickened-edge bars", source="SlabOnGradeRules")

    return [
        BarRow(
            mark="G3",
            size=size,
            qty=2 * n_side,
            length_in=long_len,
            shape="Str",
            notes="Thickened edge, long sides",
            source_rule="rule_sog_edge_bars",
        ),
        BarRow(
            mark="G3",
            size=size,
            qty=2 * n_side,
            length_in=short_len,
            shape="Str",
            notes="Thickened edge, short sides",
            source_rule="rule_sog_edge_bars",
        ),
    ]


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def rule_validate_sog(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    ACI 360R-10 / ACI 318-19 checks for slab on grade.
    """
    size, spacing, cover = _mat_params(p)

    if cover < 3.0:
        log.warn(
            f"Cover {cover:g} in < 3 in — SOG is cast against earth"
            f" (ACI 318-19 Table 20.6.1.3.1 requires 3 in)",
            detail="ACI 318-19 Table 20.6.1.3.1",
            source="Validator",
        )
    else:
        log.ok(
            f"{size}@{spacing:g}oc, {cover:g}\" cover  [ACI 318-19 §26.4.1 / Table 20.6.1.3.1]",
            detail="ACI 318-19 §26.4.1 / Table 20.6.1.3.1",
            source="Validator",
        )

    if p.slab_thickness_in < 4.0:
        log.warn(
            f"Slab thickness {p.slab_thickness_in} in < 4 in — verify design",
            detail="ACI 360R-10: minimum practical SOG thickness is 4 in",
            source="Validator",
        )
    else:
        log.ok(
            f"Slab thickness {p.slab_thickness_in} in  [ACI 360R-10]",
            detail="ACI 360R-10 slab on grade", source="Validator",
        )

    max_sp = min(3 * p.slab_thickness_in, 18.0)
    if spacing > max_sp:
        log.warn(
            f"Spacing {spacing:g} in > min(3t, 18) = {max_sp:g} in  [ACI 318-19 §24.4.3.3]",
            detail="temperature/shrinkage max spacing",
            source="Validator",
        )

    return []
