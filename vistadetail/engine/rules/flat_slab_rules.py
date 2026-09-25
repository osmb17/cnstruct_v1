"""
Rule functions for Flat Slab template.

Geometry: rectangular slab, single mat, bars each way (EW), straight, no hooks.

Verified formula (from gold barlists):
  qty  = floor(span_in / spacing_in)
  len  = other_dim_in - 2 x cover_in

Examples confirmed:
  10'2" x 3'6" @12oc #5 -> S1: 3 bars @ 9'-8"   S2: 10 bars @ 3'-0"
  10'2" x 4'4" @10oc #5 -> S1: 5 bars @ 9'-8"   S2: 12 bars @ 3'-10"

v3.0: bar size, spacing, and clearance are template inputs (defaults keep the
old #5 @12oc, 3" behavior). Thickness is drawing-only (section cut).
min_bars_each_way (0 = none) enforces an explicit drawing minimum such as
"3 bars EW min": qty = max(calculated, minimum).
"""

from __future__ import annotations

import math

from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, Params, fmt_inches
from vistadetail.engine.estimator_policy import apply_explicit_minimum


# ---------------------------------------------------------------------------
# S1 — bars running the LONG way  (span = length, qty from width)
# ---------------------------------------------------------------------------

def rule_slab_long_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Straight bars spanning the long dimension of the slab.

    Length = slab_length_in - 2 x cover_in
    Qty    = floor(slab_width_in / spacing_in)
    Mark   = S1
    """
    len_in  = p.slab_length_ft * 12
    wid_in  = p.slab_width_ft  * 12
    bar_len = len_in - 2 * p.cover_in
    qty     = math.floor(wid_in / p.spacing_in)
    qty, min_note = apply_explicit_minimum(qty, getattr(p, "min_bars_each_way", 0))
    if min_note:
        log.step(f"S1: {min_note}", source="FlatSlabRules")
    double  = str(getattr(p, "mats", "single")).lower() == "double"
    if double:
        qty *= 2
        log.step("Double mat (T&B): S1 qty ×2", source="FlatSlabRules")

    log.step(
        f"Long bars (S1): length = {len_in:.1f} − 2×{p.cover_in:.1f} clr = {bar_len:.1f} in"
        f" = {fmt_inches(bar_len)}",
        detail="slab_length_ft×12 − 2×clearance",
        source="FlatSlabRules",
    )
    log.step(
        f"Qty S1 = ⌊{wid_in:.1f} ÷ {p.spacing_in:.1f}⌋ = {qty}",
        detail="floor(slab_width_in / spacing_in)",
        source="FlatSlabRules",
    )
    log.result("S1", f"{p.bar_size} × {qty} @ {fmt_inches(bar_len)} [mat EW]",
               detail="long-way bars", source="FlatSlabRules")

    return [BarRow(
        mark="S1",
        size=p.bar_size,
        qty=qty,
        length_in=bar_len,
        shape="Str",
        notes=f"@{p.spacing_in:.0f}oc mat EW{' T&B' if double else ''}, L(={fmt_inches(len_in)}) − 2×{p.cover_in:.0f}\"(clr)" + (f"; {min_note}" if min_note else ""),
        source_rule="rule_slab_long_bars",
    )]


# ---------------------------------------------------------------------------
# S2 — bars running the SHORT way  (span = width, qty from length)
# ---------------------------------------------------------------------------

def rule_slab_short_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Straight bars spanning the short dimension of the slab.

    Length = slab_width_in - 2 x cover_in
    Qty    = floor(slab_length_in / spacing_in)
    Mark   = S2
    """
    len_in  = p.slab_length_ft * 12
    wid_in  = p.slab_width_ft  * 12
    bar_len = wid_in - 2 * p.cover_in
    qty     = math.floor(len_in / p.spacing_in)
    qty, min_note = apply_explicit_minimum(qty, getattr(p, "min_bars_each_way", 0))
    if min_note:
        log.step(f"S2: {min_note}", source="FlatSlabRules")
    double  = str(getattr(p, "mats", "single")).lower() == "double"
    if double:
        qty *= 2
        log.step("Double mat (T&B): S2 qty ×2", source="FlatSlabRules")

    log.step(
        f"Short bars (S2): length = {wid_in:.1f} − 2×{p.cover_in:.1f} clr = {bar_len:.1f} in"
        f" = {fmt_inches(bar_len)}",
        detail="slab_width_ft×12 − 2×clearance",
        source="FlatSlabRules",
    )
    log.step(
        f"Qty S2 = ⌊{len_in:.1f} ÷ {p.spacing_in:.1f}⌋ = {qty}",
        detail="floor(slab_length_in / spacing_in)",
        source="FlatSlabRules",
    )
    log.result("S2", f"{p.bar_size} × {qty} @ {fmt_inches(bar_len)} [mat EW]",
               detail="short-way bars", source="FlatSlabRules")

    return [BarRow(
        mark="S2",
        size=p.bar_size,
        qty=qty,
        length_in=bar_len,
        shape="Str",
        notes=f"@{p.spacing_in:.0f}oc mat EW{' T&B' if double else ''}, W(={fmt_inches(wid_in)}) − 2×{p.cover_in:.0f}\"(clr)" + (f"; {min_note}" if min_note else ""),
        source_rule="rule_slab_short_bars",
    )]


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def rule_validate_flat_slab(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Spacing / clearance / thickness sanity checks."""
    if p.spacing_in > 18.0:
        log.warn(
            f"Spacing {p.spacing_in:.1f} in > 18 in — check ACI §7.7.2.3 max slab spacing",
            detail="ACI 318-19 §7.7.2.3",
            source="Validator",
        )
    else:
        log.ok(
            f"{p.bar_size} @ {p.spacing_in:.0f}\" oc each way  [ACI §7.7.2.3]",
            detail="ACI 318-19 §7.7.2.3",
            source="Validator",
        )

    if p.cover_in < 3.0:
        log.warn(
            f"Clearance {p.cover_in:.1f} in < 3 in — OK for formed faces, but slabs "
            f"cast against earth need 3\"",
            detail="ACI 318-19 Table 20.6.1.3.1",
            source="Validator",
        )
    else:
        log.ok(
            f"Clearance {p.cover_in:.1f} in  [ACI Table 20.6.1.3.1]",
            detail="ACI 318-19 Table 20.6.1.3.1",
            source="Validator",
        )

    if p.slab_thickness_in < 2 * p.cover_in + 1.0:
        log.warn(
            f"Thickness {p.slab_thickness_in:.1f} in leaves no room for a bar between "
            f"2×{p.cover_in:.1f} in clearance",
            detail="thickness must exceed 2×clearance + bar diameter",
            source="Validator",
        )

    return []
