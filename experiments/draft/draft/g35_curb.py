"""Engine-bound curb geometry for the experimental G3/G5 drawings.

G3 and G5 share the fixed-interior G1 box but are *not* G1 drawings: both
have a curb over one long wall.  This module deliberately keeps the curb
contract separate from the base-box renderer so a later sheet cannot quietly
drop the G3 tall verticals or G5 splice dowels.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from . import g1_inlet
from .g2_inlet import G2Bar


CURB_RISE = 12.0  # D72B rule contract: G3 curb-side vertical = H + 15, vs H + 3.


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
        if abs((vc.leg_a_in - vb.leg_a_in) - CURB_RISE) > 1e-6:
            raise ValueError("G3 curb vertical must extend exactly 12 inches above VB")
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
    g.curb_rise = c.rise_in
    by_mark = {b.rule_mark: b for b in bars}
    x = g.T / 2.0
    z0, z1 = g1_inlet.SLAB_T - g1_inlet.COV_SLAB + 0.375 / 2, g.zt
    if inlet_type == "G3":
        r = by_mark["VC"]
        b = G2Bar("VC", r.size, r.qty, r.length_in, "path", note="CURB SIDE @ 6\" OC")
        b.path = [("M", x + 12, z0), ("L", x, z0), ("L", x, z1 + c.rise_in)]
        b.anchors = {"curb_mid": (x, z1 + c.rise_in * .52)}
        g.aa_bars.append(b)
    else:
        r = by_mark["CS"]
        b = G2Bar("CS", r.size, r.qty, r.length_in, "path", note="CURB SPLICE @ 6\" OC")
        # The engine's custom 0 bend is a 30-in vertical, 6-in offset, 1.5-in
        # crank and 6-in curb leg.  This is the physical profile, not a symbol.
        b.path = [("M", x, z1 - 24), ("L", x, z1 + 6),
                  ("L", x - 1.5, z1 + 12), ("L", x - 7.5, z1 + 12)]
        b.anchors = {"splice": (x - .75, z1 + 9)}
        g.aa_bars.append(b)
    r = by_mark["CH"]
    ch = G2Bar("CH", r.size, r.qty, r.length_in, "dots", note="IN CURB")
    ch.dots = [(x - 0.44, z1 + 3 + i * 3) for i in range(r.qty)]
    ch.anchors = {"curb": ch.dots[1]}
    g.aa_bars.append(ch)
    g.curb_outline = [(0, z1), (0, z1 + c.rise_in), (g.T + 6, z1 + c.rise_in),
                      (g.T + 6, z1 + 6), (g.T, z1)]
    return g
