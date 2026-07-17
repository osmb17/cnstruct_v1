"""
Rule functions for the Rectangular Cage template.

Geometry: rectangular cage (column / pier / pilaster / grade-beam style).
  - Longitudinal bars running the full cage length + embed
  - Closed rectangular ties at uniform spacing over the full length
  - Optional seismic confinement zone at the cage end (closer tie spacing)

Hardcoded constants — source notes (mirrors cage_rules.py conventions):
  EMBED_IN   = 6.0"  ASSUMPTION — common field practice for cage end
                     embedment / dowel projection; match project spec.
  COVER_IN   = 1.5"  CITED — ACI 318-19 Table 20.6.1.3.1: 1.5" for formed
                     concrete not exposed to weather (#11 bar and smaller).
                     Cast-against-earth faces need 3" — flagged for Dane.
  HOOK_ALLOW = 12.0" ASSUMPTION — stock add for the two 135-degree tie hooks
                     (about 6" each for a #4). Vista shop convention pending
                     Dane; verify against ACI 318-19 Table 25.3.2.
  CONF_SPC   = 3.0"  ASSUMPTION — seismic confinement spacing default, same
                     placeholder as the drilled shaft cage.
  CONF_DEP   = 6.0"  ASSUMPTION — confinement zone depth placeholder; real
                     zones run a plastic-hinge length. Verify with project PE.

Formulas (field practice, pending Dane gold barlists):
  long_length = cage_length_in + EMBED_IN
  tie_leg_A   = section_width_in - 2 x COVER_IN
  tie_leg_B   = section_depth_in - 2 x COVER_IN
  tie_stock   = 2 x (A + B) + HOOK_ALLOW          (sum-of-legs convention)
  tie_qty     = floor(cage_length_in / tie_spacing_in) + 1
  conf_qty    = floor(CONF_DEP / CONF_SPC) + 1     (when enabled)
"""

from __future__ import annotations

import math

from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, Params, fmt_inches

# Hardcoded constants (see source notes above)
_EMBED_IN   = 6.0
_COVER_IN   = 1.5
_HOOK_ALLOW = 12.0
_CONF_SPC   = 3.0
_CONF_DEP   = 6.0

_REVIEW = "cage constants are field-practice assumptions — pending Dane gold barlist"


def _tie_dims(p: Params) -> tuple[float, float, float]:
    """Tie legs and stock: A = W-2c, B = D-2c, stock = 2(A+B) + hook allowance."""
    leg_a = p.section_width_in - 2 * _COVER_IN
    leg_b = p.section_depth_in - 2 * _COVER_IN
    stock = 2 * (leg_a + leg_b) + _HOOK_ALLOW
    return leg_a, leg_b, stock


# ---------------------------------------------------------------------------
# L1 — longitudinal bars
# ---------------------------------------------------------------------------

def rule_rect_cage_longs(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Longitudinal bars running the full cage length + end embed."""
    length_in = p.cage_length_ft * 12
    bar_len   = length_in + _EMBED_IN
    qty       = int(p.long_count)

    log.step(
        f"Longs (L1): length = {length_in:.1f} + {_EMBED_IN} embed = {bar_len:.1f} in"
        f" = {fmt_inches(bar_len)}",
        detail="cage_length_ft x 12 + 6in embed",
        source="RectCageRules",
    )
    log.step(
        f"Qty L1 = {qty}  (long_count input, per schedule call-out)",
        detail="direct count, e.g. 8-#6",
        source="RectCageRules",
    )
    log.result("L1", f"{p.long_bar_size} x {qty} @ {fmt_inches(bar_len)} [long]",
               detail="longitudinal cage bars", source="RectCageRules")

    return [BarRow(
        mark="L1",
        size=p.long_bar_size,
        qty=qty,
        length_in=bar_len,
        shape="Str",
        notes=f"Cage longs, L(={fmt_inches(length_in)}) + {int(_EMBED_IN)}\"(embed)",
        source_rule="rule_rect_cage_longs",
    )]


# ---------------------------------------------------------------------------
# T1 — standard closed ties
# ---------------------------------------------------------------------------

def rule_rect_cage_ties(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Closed rectangular ties at uniform spacing over the full cage length."""
    length_in = p.cage_length_ft * 12
    leg_a, leg_b, stock = _tie_dims(p)
    qty = math.floor(length_in / p.tie_spacing_in) + 1

    log.step(
        f"Tie legs: A = {p.section_width_in:.1f} − 2×{_COVER_IN} = {fmt_inches(leg_a)}, "
        f"B = {p.section_depth_in:.1f} − 2×{_COVER_IN} = {fmt_inches(leg_b)}",
        detail="section − 2 × 1.5in cover each way",
        source="RectCageRules",
    )
    log.step(
        f"Tie stock = 2×({leg_a:.1f} + {leg_b:.1f}) + {_HOOK_ALLOW:.0f} hooks "
        f"= {stock:.1f} in = {fmt_inches(stock)}",
        detail="2(A+B) + 12in hook allowance (two 135° hooks)",
        source="RectCageRules",
    )
    log.step(
        f"Qty T1 = ⌊{length_in:.1f} ÷ {p.tie_spacing_in}⌋ + 1 = {qty}",
        detail="floor(cage_length_in / tie_spacing_in) + 1",
        source="RectCageRules",
    )
    log.result("T1", f"{p.tie_bar_size} x {qty} @ {fmt_inches(stock)} [tie]",
               detail=f"closed ties @{int(p.tie_spacing_in)}oc", source="RectCageRules")

    return [BarRow(
        mark="T1",
        size=p.tie_bar_size,
        qty=qty,
        length_in=stock,
        shape="Rect",
        leg_a_in=leg_a,
        leg_b_in=leg_b,
        notes=f"Closed ties @{int(p.tie_spacing_in)}\" oc, "
              f"A(={fmt_inches(leg_a)}) B(={fmt_inches(leg_b)}) + 12\"(hooks)",
        source_rule="rule_rect_cage_ties",
        review_flag=_REVIEW,
    )]


# ---------------------------------------------------------------------------
# T2 — confinement ties (seismic zone, cage end, closer spacing)
# ---------------------------------------------------------------------------

def rule_rect_cage_ties_confinement(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Extra close-spaced ties in the confinement zone. Same dims as T1."""
    if not bool(p.has_confinement_zone):
        log.step(
            "No confinement zone — T2 skipped",
            detail="has_confinement_zone = False",
            source="RectCageRules",
        )
        return []

    leg_a, leg_b, stock = _tie_dims(p)
    qty = math.floor(_CONF_DEP / _CONF_SPC) + 1

    log.step(
        f"Confinement zone T2: end {_CONF_DEP:.1f} in @ {_CONF_SPC} in oc",
        detail=f"seismic confinement zone: first {fmt_inches(_CONF_DEP)} of cage",
        source="RectCageRules",
    )
    log.step(
        f"Qty T2 = ⌊{_CONF_DEP} ÷ {_CONF_SPC}⌋ + 1 = {qty}",
        detail="floor(6in / 3in) + 1 = 3",
        source="RectCageRules",
    )
    log.result("T2", f"{p.tie_bar_size} x {qty} @ {fmt_inches(stock)} [conf. tie]",
               detail=f"confinement ties @{int(_CONF_SPC)}oc end {fmt_inches(_CONF_DEP)}",
               source="RectCageRules")

    return [BarRow(
        mark="T2",
        size=p.tie_bar_size,
        qty=qty,
        length_in=stock,
        shape="Rect",
        leg_a_in=leg_a,
        leg_b_in=leg_b,
        notes=f"Confinement ties @{int(_CONF_SPC)}\" oc",
        source_rule="rule_rect_cage_ties_confinement",
        review_flag=_REVIEW,
    )]


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def rule_validate_rect_cage(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Sanity checks mirroring the drilled shaft cage validator."""
    leg_a, leg_b, _ = _tie_dims(p)

    log.ok(
        f"Cover {_COVER_IN} in (formed, not exposed)  [ACI Table 20.6.1.3.1]",
        detail="cast-against-earth faces need 3in — verify per project",
        source="Validator",
    )

    if p.tie_spacing_in > 18.0:
        log.warn(
            f"Tie spacing {p.tie_spacing_in} in > 18 in — check ACI §25.7.2",
            detail="ACI 318-19 §25.7.2 — tie max spacing",
            source="Validator",
        )
    else:
        log.ok(
            f"Tie spacing {p.tie_spacing_in} in ≤ 18 in  [ACI §25.7.2]",
            detail="ACI 318-19 §25.7.2",
            source="Validator",
        )

    if int(p.long_count) < 4:
        log.warn(
            f"Long count {int(p.long_count)} < 4 — a rectangular tie needs a bar "
            f"in each corner",
            detail="ACI 318-19 §10.7.3.1 — min 4 bars with rectangular ties",
            source="Validator",
        )
    else:
        log.ok(
            f"Long count {int(p.long_count)} ≥ 4  [ACI §10.7.3.1]",
            detail="ACI 318-19 §10.7.3.1",
            source="Validator",
        )

    if leg_a < 3.0 or leg_b < 3.0:
        log.warn(
            f"Tie legs {fmt_inches(leg_a)} × {fmt_inches(leg_b)} — too small to bend",
            detail="Practical tie limit — verify section and cover",
            source="Validator",
        )
    else:
        log.ok(
            f"Tie legs {fmt_inches(leg_a)} × {fmt_inches(leg_b)}  [geometry OK]",
            detail="leg = section − 2 × 1.5in cover",
            source="Validator",
        )

    return []
