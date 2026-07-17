"""
Rule functions for Drilled Shaft Cage (circular) template.

Geometry: circular cage for a drilled pier / caisson.
  - Vertical bars stopping 6" short of the hole depth (3" clear each end)
  - Rings (hoops) over the vertical-bar run
  - Optional confinement zone: first 6" of cage @ 3" oc, REPLACING the top of
    the standard run (not added on top of it)
  - Rack braces: two U-bars that stiffen the cage for shipping/handling

GOLD — verified 2026-07-14 against VistaProgram/data/gold barlistexpected:
  cage.example.barlist.5ft.tall.3ft.wide.rings16oc.pdf
    verts 4 x #5 4'-6", rings 4 x #5 @16oc OD 2'-6" lap 3'-0", braces 2 x #4
  cage.barlist.6ft.tall.3ft.wide.pdf
    verts 5'-6", rings 8 (first 6" @3oc then @12oc), braces 2'-5" + 1'-0" legs
  cage.barlist.hole.8ft.tall.3ft.wide.pdf
    verts 7'-6", rings 10, same braces

Verified formulas:
  vert_len   = hole_depth_in − 6"          (3" clear top and bottom)
  ring_OD    = hole_diameter_in − 2 × 3" cover
  ring_len   = π × OD + 36" lap
  ring_qty   = floor(vert_len / spacing) + 1                 (no confinement)
  ring_qty   = 3 + floor((vert_len − 6) / spacing)           (with confinement:
               rings at 0/3/6, then standard spacing to the cage end)
  braces     = 2 × #4 U: top = ring OD − 1", legs = 12"
               ASSUMPTION — matches all 3'-0"-hole golds (2'-5" top, 1'-0"
               legs); the OD−1/12" generalization is pending Dane.
"""

from __future__ import annotations

import math

from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, Params, fmt_inches

_PI = math.pi

# Constants (gold-grounded; see docstring)
_END_CLEAR_IN = 6.0     # verts stop 6" short of hole depth (3" each end)
_LAP_FT       = 3.0     # GOLD — 3'-0" ring lap on every example
_COVER_IN     = 3.0     # GOLD — OD = hole − 6" on every example
_CONF_SPC     = 3.0     # GOLD — "first 6in @3in OC"
_CONF_DEP     = 6.0
_BRACE_LEG_IN = 12.0    # ASSUMPTION — 1'-0" legs on all 3ft-hole golds
_BRACE_BAR    = "#4"    # GOLD — braces are #4 on every example

_BRACE_REVIEW = "rack brace top=OD-1\"/legs=12\" generalized from 3ft-hole golds — pending Dane"


def _vert_len_in(p: Params) -> float:
    return p.cage_depth_ft * 12 - _END_CLEAR_IN


def _ring_dims(p: Params) -> tuple[float, float]:
    OD_in = p.hole_diameter_ft * 12 - 2 * _COVER_IN
    ring_len = _PI * OD_in + _LAP_FT * 12
    return OD_in, ring_len


# ---------------------------------------------------------------------------
# V1 — vertical bars
# ---------------------------------------------------------------------------

def rule_cage_verticals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Verticals run the hole depth minus 6" (3" clear each end). GOLD."""
    depth_in = p.cage_depth_ft * 12
    bar_len  = _vert_len_in(p)
    qty      = int(p.vert_count)

    log.step(
        f"Vert bars (V1): length = {depth_in:.1f} − {_END_CLEAR_IN:.0f} end clear "
        f"= {bar_len:.1f} in = {fmt_inches(bar_len)}",
        detail="hole depth − 6in (3in clear top and bottom) — gold barlists",
        source="CageRules",
    )
    log.step(
        f"Qty V1 = {qty}  (vert_count input)",
        detail="set by drilled shaft design / detailing standard",
        source="CageRules",
    )
    log.result("V1", f"{p.vert_bar_size} × {qty} @ {fmt_inches(bar_len)} [vert]",
               detail="longitudinal cage bars", source="CageRules")

    return [BarRow(
        mark="V1",
        size=p.vert_bar_size,
        qty=qty,
        length_in=bar_len,
        shape="Str",
        notes=f"Cage verts, hole(={fmt_inches(depth_in)}) − 6\"",
        source_rule="rule_cage_verticals",
    )]


# ---------------------------------------------------------------------------
# H1 — rings (single line item; confinement folds into the count)
# ---------------------------------------------------------------------------

def rule_cage_hoops_standard(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Rings over the vertical run. With the confinement zone on, the first
    6" runs @ 3" oc and REPLACES the top of the standard run (gold: 6ft hole
    @12oc → 8 rings; 8ft → 10)."""
    vert_len = _vert_len_in(p)
    OD_in, ring_len = _ring_dims(p)

    log.step(
        f"Ring OD = {p.hole_diameter_ft * 12:.1f} − 2×{_COVER_IN:.0f} cover "
        f"= {OD_in:.1f} in = {fmt_inches(OD_in)}",
        detail="hole diameter − 2×3in cover — gold",
        source="CageRules",
    )
    log.step(
        f"Ring length = π×{OD_in:.1f} + {_LAP_FT * 12:.0f} lap = {ring_len:.1f} in"
        f" = {fmt_inches(ring_len)}",
        detail="circumference + 3ft lap — gold",
        source="CageRules",
    )

    if bool(p.has_confinement_zone):
        qty = 3 + math.floor((vert_len - _CONF_DEP) / p.ring_spacing_in)
        note = (f"Rings: first {fmt_inches(_CONF_DEP)} @{_CONF_SPC:.0f}\" oc, "
                f"then @{p.ring_spacing_in:.0f}\" oc")
        log.step(
            f"Qty H1 = 3 (first 6\" @3oc) + ⌊({vert_len:.0f} − 6) ÷ "
            f"{p.ring_spacing_in:.0f}⌋ = {qty}",
            detail="confinement zone replaces the top of the standard run — gold",
            source="CageRules",
        )
    else:
        qty = math.floor(vert_len / p.ring_spacing_in) + 1
        note = f"Rings @{p.ring_spacing_in:.0f}\" oc"
        log.step(
            f"Qty H1 = ⌊{vert_len:.0f} ÷ {p.ring_spacing_in:.0f}⌋ + 1 = {qty}",
            detail="floor(vert run / spacing) + 1 — gold (16oc example)",
            source="CageRules",
        )

    log.result("H1", f"{p.ring_bar_size} × {qty} @ {fmt_inches(ring_len)} [ring]",
               detail=note, source="CageRules")

    return [BarRow(
        mark="H1",
        size=p.ring_bar_size,
        qty=qty,
        length_in=ring_len,
        shape="Rng",
        notes=f"{note}, OD(={fmt_inches(OD_in)}) + 3'-0\"(lap)",
        source_rule="rule_cage_hoops_standard",
    )]


# ---------------------------------------------------------------------------
# B1 — rack braces (shipping/handling stiffeners)
# ---------------------------------------------------------------------------

def rule_cage_rack_braces(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Two #4 U-bars bracing the cage. Gold shows 2'-5" top + 1'-0" legs on
    every 3ft-diameter example; generalized as top = ring OD − 1"."""
    OD_in, _ = _ring_dims(p)
    top  = OD_in - 1.0
    legs = _BRACE_LEG_IN
    length = top + 2 * legs

    log.step(
        f"Rack braces (B1): top = OD − 1\" = {fmt_inches(top)}, "
        f"legs = {fmt_inches(legs)} × 2, stock = {fmt_inches(length)}",
        detail="2 per cage — shipping/handling brace (gold; OD−1 generalization pending Dane)",
        source="CageRules",
    )
    log.result("B1", f"{_BRACE_BAR} × 2 @ {fmt_inches(length)} [rack brace]",
               detail="U-bar cage brace", source="CageRules")

    return [BarRow(
        mark="B1",
        size=_BRACE_BAR,
        qty=2,
        length_in=length,
        shape="U",
        bend_type="2",
        leg_a_in=legs,
        leg_b_in=top,
        leg_g_in=legs,
        notes=f"Rack braces, {fmt_inches(top)} + 2×{fmt_inches(legs)} legs",
        source_rule="rule_cage_rack_braces",
        review_flag=_BRACE_REVIEW,
    )]


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def rule_validate_cage(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Checks: cover, ring spacing, vert count, buildable OD."""
    OD_in, _ = _ring_dims(p)

    log.ok(
        f"Cover {_COVER_IN:.0f} in (cast against earth)  [ACI Table 20.6.1.3.1]",
        detail="ACI 318-19 Table 20.6.1.3.1",
        source="Validator",
    )

    if p.ring_spacing_in > 18.0:
        log.warn(
            f"Ring spacing {p.ring_spacing_in} in > 18 in — check ACI §26.7.2",
            detail="ACI 318-19 §26.7.2 — stirrup/tie max spacing",
            source="Validator",
        )
    else:
        log.ok(
            f"Ring spacing {p.ring_spacing_in} in ≤ 18 in  [ACI §26.7.2]",
            detail="ACI 318-19 §26.7.2",
            source="Validator",
        )

    if int(p.vert_count) < 4:
        log.warn(
            f"Vert count {int(p.vert_count)} < 4 — practical cage minimum is 4 bars",
            detail="ACI 318-19 §18.8.5 (min bars for ductility)",
            source="Validator",
        )
    else:
        log.ok(
            f"Vert count {int(p.vert_count)} ≥ 4  [ACI §18.8.5]",
            detail="ACI 318-19 §18.8.5",
            source="Validator",
        )

    if OD_in < 6.0:
        log.warn(
            f"Ring OD {OD_in:.1f} in < 6 in — cage may be too small to build",
            detail="Practical cage limit — verify hole diameter and cover",
            source="Validator",
        )
    else:
        log.ok(
            f"Ring OD {OD_in:.1f} in = {fmt_inches(OD_in)}  [geometry OK]",
            detail="OD = hole_diameter_in − 2×3in cover",
            source="Validator",
        )

    return []
