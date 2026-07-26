"""
Rule functions for the Circular Cage template (drilled pier / caisson / shaft).

Geometry:
  - Vertical bars: hole depth minus the TOP and BOTTOM clearances (inputs;
    3" and 3" default reproduces the gold "depth − 6\"")
  - Transverse steel, one of (Waldo's hand bend chart, 2026-07-14):
      T3 Rings  — plain lapped ring, no hooks (dims O = OD, K = lap)
      T13 Rings — lapped ring with 135° hooks (dims C = OD, K = lap, A/G hooks)
      Spiral    — one continuous bar (SPI: A=height, B=OD, C=pitch,
                  D/E = finishing turns top/bottom, J = total turns)
  - Rack braces: U-bars that stiffen the cage for shipping (count is an input)

GOLD — verified 2026-07-14 against VistaProgram/data/gold barlistexpected:
  cage.example.barlist.5ft.tall.3ft.wide.rings16oc.pdf
    verts 4 x #5 4'-6", rings 4 x #5 @16oc OD 2'-6" lap 3'-0", braces 2 x #4
  (gold rings are drawn lapped with no hooks -> T3 is the default)

Verified formulas:
  vert_len   = hole_depth_in − top_clear − bot_clear
  ring_OD    = hole_diameter_in − 2 × 3" cover
  ring_len   = π × OD + 36" lap
  ring_qty   = floor(vert_len / spacing) + 1
  braces     = #4 U: top = ring OD − 1", legs = 12"
               ASSUMPTION — matches all 3'-0"-hole golds (2'-5" top, 1'-0"
               legs); the OD−1/12" generalization is pending Dane.

Spiral (SPI) formulas — field practice pending Dane's drawings:
  J (total turns) = ceil(vert_len / pitch) + D + E, with D = E = 1.5
  finishing turns each end (ACI 318-19 §25.7.3.4 spiral anchorage)
  length = J × π × OD  (helix per-turn length ≈ circumference at this pitch)
T13 hook dims (A = G = 6 bar diameters, min 3") follow ACI 318-19 Table
25.3.2 seismic-hook extensions — pending Dane's drawn chart.
"""

from __future__ import annotations

import math

from vistadetail.engine.hooks import bar_diameter
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, Params, fmt_inches

_PI = math.pi

# Constants (gold-grounded; see docstring)
_LAP_FT       = 3.0     # GOLD — 3'-0" ring lap on every example
_COVER_IN     = 3.0     # GOLD — OD = hole − 6" on every example
_BRACE_LEG_IN = 12.0    # default only — brace_leg_in input; Dane's cages use 24"
_BRACE_BAR    = "#4"    # GOLD — braces are #4 on every example
_SPIRAL_END_TURNS = 1.5  # finishing turns each end (ACI 318-19 §25.7.3.4)

_BRACE_REVIEW  = "rack brace top=OD-1\"/legs=12\" generalized from 3ft-hole golds — pending Dane"
_T13_REVIEW    = "T13 hook dims (6db seismic hook) pending Dane's drawn chart"
_SPIRAL_REVIEW = "spiral turns/length (1.5 finishing turns each end) pending Dane's drawn chart"


def _vert_len_in(p: Params) -> float:
    return p.cage_depth_ft * 12 - p.top_clear_in - p.bot_clear_in


def _ring_dims(p: Params) -> tuple[float, float]:
    OD_in = p.hole_diameter_ft * 12 - 2 * _COVER_IN
    ring_len = _PI * OD_in + _LAP_FT * 12
    return OD_in, ring_len


# ---------------------------------------------------------------------------
# V1 — vertical bars
# ---------------------------------------------------------------------------

def rule_cage_verticals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Verticals run the hole depth minus the top and bottom clearances."""
    depth_in = p.cage_depth_ft * 12
    bar_len  = _vert_len_in(p)
    qty      = int(p.vert_count)

    log.step(
        f"Vert bars (V1): length = {depth_in:.1f} − {p.top_clear_in:g} top clr "
        f"− {p.bot_clear_in:g} bot clr = {bar_len:.1f} in = {fmt_inches(bar_len)}",
        detail="hole depth − top clearance − bottom clearance (gold: 3 and 3)",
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
        notes=f"Cage verts, hole(={fmt_inches(depth_in)}) − {p.top_clear_in:g}\"(top) "
              f"− {p.bot_clear_in:g}\"(bot)",
        source_rule="rule_cage_verticals",
    )]


# ---------------------------------------------------------------------------
# H1 — transverse steel: T3 rings / T13 rings / spiral
# ---------------------------------------------------------------------------

def rule_cage_hoops_standard(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Rings (T3 plain-lap or T13 hooked-lap) or one continuous spiral."""
    vert_len = _vert_len_in(p)
    OD_in, ring_len = _ring_dims(p)
    ttype = str(getattr(p, "transverse_type", "T3 Rings"))

    log.step(
        f"Transverse OD = {p.hole_diameter_ft * 12:.1f} − 2×{_COVER_IN:.0f} cover "
        f"= {OD_in:.1f} in = {fmt_inches(OD_in)}",
        detail="hole diameter − 2×3in cover — gold",
        source="CageRules",
    )

    if ttype == "Spiral":
        pitch = p.ring_spacing_in
        body_turns = vert_len / pitch
        J = math.ceil(body_turns + 2 * _SPIRAL_END_TURNS)
        length = J * _PI * OD_in
        log.step(
            f"Spiral: J = ⌈{vert_len:.0f} ÷ {pitch:g} + {2 * _SPIRAL_END_TURNS:g} "
            f"finishing⌉ = {J} turns",
            detail="body turns + 1.5 finishing turns each end (ACI §25.7.3.4)",
            source="CageRules",
        )
        log.step(
            f"Spiral length = {J} × π × {OD_in:.1f} = {length:.0f} in = {fmt_inches(length)}",
            detail="one continuous bar, ≈ circumference per turn",
            source="CageRules",
        )
        log.result("H1", f"{p.ring_bar_size} × 1 spiral @ {fmt_inches(length)}",
                   detail=f"pitch {pitch:g}\", {J} turns", source="CageRules")
        return [BarRow(
            mark="H1",
            size=p.ring_bar_size,
            qty=1,
            length_in=length,
            shape="SPI",
            bend_type="SPI",
            leg_a_in=vert_len,          # A = spiral height
            leg_b_in=OD_in,             # B = OD
            leg_c_in=pitch,             # C = pitch
            # D/E/J are TURN COUNTS, not dimensions — the leg columns format
            # feet-inches (21 would render 1'-9"), so the counts live in notes.
            notes=f"Spiral, OD(={fmt_inches(OD_in)}) pitch {pitch:g}\" "
                  f"J={J} turns total (D=E={_SPIRAL_END_TURNS:g} finishing)",
            source_rule="rule_cage_hoops_standard",
            review_flag=_SPIRAL_REVIEW,
        )]

    # Rings — T3 (plain lap, gold) or T13 (hooked lap)
    zone     = float(getattr(p, "top_zone_len_in", 0.0))
    zone_sp  = float(getattr(p, "top_zone_spacing_in", 3.0))
    if zone > 0:
        # Two-tier schedule: rings @zone_sp through the tight top zone
        # (inclusive of the zone boundary), then @ring_spacing below it.
        # Gold pattern "first 6in @3oc then @12oc" (VistaProgram pier cages).
        n_tight = math.floor(zone / zone_sp) + 1
        n_rest  = math.floor((vert_len - zone) / p.ring_spacing_in)
        qty = n_tight + n_rest
        log.step(
            f"Qty H1 = (⌊{zone:g} ÷ {zone_sp:g}⌋+1) tight + "
            f"⌊({vert_len:.0f} − {zone:g}) ÷ {p.ring_spacing_in:g}⌋ below "
            f"= {n_tight} + {n_rest} = {qty}",
            detail=f"first {zone:g}\" @{zone_sp:g}oc then @{p.ring_spacing_in:g}oc — gold pier schedule",
            source="CageRules",
        )
    else:
        qty = math.floor(vert_len / p.ring_spacing_in) + 1
        log.step(
            f"Qty H1 = ⌊{vert_len:.0f} ÷ {p.ring_spacing_in:g}⌋ + 1 = {qty}",
            detail="floor(vert run / spacing) + 1 — gold (16oc example)",
            source="CageRules",
        )
    sched_note = (f"first {zone:g}\" @{zone_sp:g}oc then @{p.ring_spacing_in:g}\" oc"
                  if zone > 0 else f"@{p.ring_spacing_in:g}\" oc")

    if ttype == "T13 Rings":
        hook = max(6 * bar_diameter(p.ring_bar_size), 3.0)
        length = ring_len + 2 * hook
        log.step(
            f"T13 ring = π×{OD_in:.1f} + {_LAP_FT * 12:.0f} lap + 2×{hook:.2f} hooks "
            f"= {length:.1f} in = {fmt_inches(length)}",
            detail="lapped ring with 135° hooks, A=G=6db (ACI Table 25.3.2)",
            source="CageRules",
        )
        log.result("H1", f"{p.ring_bar_size} × {qty} @ {fmt_inches(length)} [T13 ring]",
                   detail=f"hooked rings @{p.ring_spacing_in:g}oc", source="CageRules")
        return [BarRow(
            mark="H1",
            size=p.ring_bar_size,
            qty=qty,
            length_in=length,
            shape="Rng",
            bend_type="T13",
            leg_c_in=OD_in,             # C = diameter (T13 chart)
            leg_k_in=_LAP_FT * 12,      # K = lap
            leg_a_in=hook,              # A = hook
            leg_g_in=hook,              # G = hook
            notes=f"T13 rings {sched_note}, OD(={fmt_inches(OD_in)}) "
                  f"+ 3'-0\"(lap) + 2×{fmt_inches(hook)}(hooks)",
            source_rule="rule_cage_hoops_standard",
            review_flag=_T13_REVIEW,
        )]

    # T3 (default; matches every gold)
    log.step(
        f"T3 ring = π×{OD_in:.1f} + {_LAP_FT * 12:.0f} lap = {ring_len:.1f} in"
        f" = {fmt_inches(ring_len)}",
        detail="plain lapped ring, no hooks — gold",
        source="CageRules",
    )
    log.result("H1", f"{p.ring_bar_size} × {qty} @ {fmt_inches(ring_len)} [T3 ring]",
               detail=f"rings @{p.ring_spacing_in:g}oc", source="CageRules")
    return [BarRow(
        mark="H1",
        size=p.ring_bar_size,
        qty=qty,
        length_in=ring_len,
        shape="Rng",
        bend_type="T3",
        leg_o_in=OD_in,                 # O = diameter (T3 chart)
        leg_k_in=_LAP_FT * 12,          # K = lap
        notes=f"T3 rings {sched_note}, OD(={fmt_inches(OD_in)}) + 3'-0\"(lap)",
        source_rule="rule_cage_hoops_standard",
    )]


# ---------------------------------------------------------------------------
# B1 — rack braces (shipping/handling stiffeners)
# ---------------------------------------------------------------------------

def rule_cage_rack_braces(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """#4 U-bars bracing the cage; count is an input (gold shows 2)."""
    qty = int(getattr(p, "brace_count", 2.0))
    if qty <= 0:
        log.step("Rack braces: count 0 — skipped", source="CageRules")
        return []

    OD_in, _ = _ring_dims(p)
    top  = OD_in - 1.0
    legs = float(getattr(p, "brace_leg_in", _BRACE_LEG_IN))
    length = top + 2 * legs

    log.step(
        f"Rack braces (B1): top = OD − 1\" = {fmt_inches(top)}, "
        f"legs = {fmt_inches(legs)} × 2, stock = {fmt_inches(length)}",
        detail=f"{qty} per cage — shipping/handling brace (gold; OD−1 pending Dane)",
        source="CageRules",
    )
    log.result("B1", f"{_BRACE_BAR} × {qty} @ {fmt_inches(length)} [rack brace]",
               detail="U-bar cage brace", source="CageRules")

    return [BarRow(
        mark="B1",
        size=_BRACE_BAR,
        qty=qty,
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
    """Checks: cover, ring spacing/pitch, vert count, buildable OD."""
    OD_in, _ = _ring_dims(p)

    log.ok(
        f"Cover {_COVER_IN:.0f} in (cast against earth)  [ACI Table 20.6.1.3.1]",
        detail="ACI 318-19 Table 20.6.1.3.1",
        source="Validator",
    )

    if str(getattr(p, "transverse_type", "")) == "Spiral" and p.ring_spacing_in > 3.0:
        # ACI 25.7.3.1: clear spiral pitch <= 3" — flag anything looser.
        log.warn(
            f"Spiral pitch {p.ring_spacing_in:g} in > 3 in — check ACI §25.7.3.1 "
            f"(max 3\" clear pitch)",
            detail="ACI 318-19 §25.7.3.1",
            source="Validator",
        )
    elif p.ring_spacing_in > 18.0:
        log.warn(
            f"Ring spacing {p.ring_spacing_in} in > 18 in — check ACI §26.7.2",
            detail="ACI 318-19 §26.7.2 — stirrup/tie max spacing",
            source="Validator",
        )
    else:
        log.ok(
            f"Transverse spacing {p.ring_spacing_in:g} in  [ACI §26.7.2]",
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
