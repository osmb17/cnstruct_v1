"""Engine-bound curb geometry for the experimental G3/G5 drawings.

G3 and G5 share the fixed-interior G1 box but are *not* G1 drawings: both
have a curb over one long wall.  This module deliberately keeps the curb
contract separate from the base-box renderer so a later sheet cannot quietly
drop the G3 tall verticals or G5 splice dowels.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from vistadetail.engine.bend_types import l_bar_legs

from . import g1_inlet
from .g2_inlet import G2Bar


CURB_RISE = 9.0   # G3 curb-side vertical = H + 12 (Dane 2026-11-25, was H + 15), vs H + 3.


@dataclass(frozen=True)
class CurbContract:
    inlet_type: str
    rise_in: float
    curb_marks: tuple[str, ...]
    regular_vertical_mark: str


def contract(inlet_type: str, bars) -> CurbContract:
    """Validate and expose the non-G1 reinforcement on a curb inlet.

    The renderer must use the returned marks as real drawing obligations; it
    must not substitute G1's all-around VB family for them.
    """
    inlet_type = inlet_type.upper()
    marks = {b.rule_mark: b for b in bars}
    if inlet_type == "G3":
        required = ("VB", "VC", "CH")
        assert set(required) <= set(marks), "G3 engine contract is incomplete"
        vc, vb = marks["VC"], marks["VB"]
        if abs((l_bar_legs(vc)[0] - l_bar_legs(vb)[0]) - CURB_RISE) > 1e-6:
            raise ValueError(f"G3 curb vertical must extend exactly {CURB_RISE:g} inches above VB")
        return CurbContract("G3", CURB_RISE, ("VC", "CH"), "VB")
    if inlet_type == "G5":
        required = ("VB", "CH", "CS")
        assert set(required) <= set(marks), "G5 engine contract is incomplete"
        cs = marks["CS"]
        if cs.bend_type not in {"0", "0B"}:
            raise ValueError("G5 curb splice must retain its custom curb bend type")
        return CurbContract("G5", CURB_RISE, ("CH", "CS"), "VB")
    raise ValueError(f"{inlet_type} is not a curb inlet")


def build(bars, params_raw: dict):
    """Build a fixed-box curb inlet from its engine rows.

    The G1 adapter owns the common D72B box.  Rows are re-keyed only for that
    adapter's shared placement logic; the original rows are retained verbatim
    on ``engine_bars`` and curb-only rows are placed below from their own
    contract.
    """
    inlet_type = str(params_raw["inlet_type"]).upper()
    c = contract(inlet_type, bars)
    shared = [replace(b, source_rule=b.source_rule.replace(
        f"rule_{inlet_type.lower()}_", "rule_g1_")) for b in bars]
    g = g1_inlet.build(shared, params_raw)
    g.inlet_type, g.curb_contract, g.engine_bars = inlet_type, c, list(bars)
    # The engine's 12-inch difference is a bar-leg difference, not a
    # dimensioned curb profile. Withhold curb placement until that profile and
    # the documented 1.5-inch/2-inch G5 offset conflict are resolved.
    g.review_only = True
    g.review_reason = "CURB PROFILE / BAR PLACEMENT UNRESOLVED"
    g.aa_bars = []
    g.plan_bars = []
    return g
