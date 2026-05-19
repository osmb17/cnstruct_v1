"""
Rules specific to the L Headwall (D89A/D89B one-sided footing).

Most rules are shared with headwall_rules.py.  This file contains only the
rules that differ for the L Headwall geometry — primarily the longitudinal
footing bar (LI), whose plan layout follows the heel of the L-shaped footing.

Formula (Dane Rios, 2026-05-04):
    LI length = (L1 - 3") + (B - 3")
    where L1 = user input footing arm 1 (ft), B = D89A/D89B table heel projection (in)
"""

from __future__ import annotations

import math

from vistadetail.engine.schema import BarRow, Params
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import fmt_inches

# Import D89 table lookup from headwall_rules
from vistadetail.engine.rules.headwall_rules import _d89_by_height


def rule_lhw_long_invert(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    LI — Longitudinal footing bars for the L Headwall.

    For the L Headwall, the footing extends only on the heel side (no toe).
    The LI bar follows the plan geometry of the L-shaped footing:

        leg_a = L1 - 3"   (along footing arm, 3" cover at end)
        leg_b = B  - 3"   (across footing heel, 3" cover at end)
        total = leg_a + leg_b

    Where:
        L1 = p.l1_ft × 12  (user input)
        B  = D89A/D89B table row heel projection

    qty formula:  same as straight headwall
        Pipe:    (H + 12) // 6 + 1
        No-pipe: TABLE

    size: #4 (constant)
    """
    from vistadetail.engine.rules.headwall_rules import _effective_D, _count_lookup

    L1_in   = float(getattr(p, "l1_ft", p.wall_width_ft)) * 12.0
    H       = p.wall_height_ft * 12
    case    = getattr(p, "loading_case", "D89A")
    no_pipe = int(getattr(p, "pipe_qty", 0)) < 1

    row     = _d89_by_height(H, case)
    B       = row["B"]           # D89 table heel projection

    leg_a   = L1_in - 3.0       # L1 minus 3" cover
    leg_b   = B     - 3.0       # B minus 3" cover
    length  = leg_a + leg_b

    if no_pipe:
        D_eff = _effective_D(p)
        cnts  = _count_lookup(D_eff, int(H))
        qty   = cnts.get("li", (int(H) + 12) // 6 + 1)
        log.step(
            f"LI L-hw no-pipe: L1={fmt_inches(L1_in)} B={fmt_inches(B)}  "
            f"leg_a=L1-3\"={fmt_inches(leg_a)}  leg_b=B-3\"={fmt_inches(leg_b)}  "
            f"total={fmt_inches(length)}  qty TABLE={qty}",
            source="LHeadwallRules",
        )
    else:
        H1  = int(H) + 12
        qty = H1 // 6 + 1
        log.step(
            f"LI L-hw pipe: H1=H+12={H1}  ⌊{H1}/6⌋+1={qty}  "
            f"L1={fmt_inches(L1_in)} B={fmt_inches(B)}  "
            f"leg_a=L1-3\"={fmt_inches(leg_a)}  leg_b=B-3\"={fmt_inches(leg_b)}  "
            f"total={fmt_inches(length)}",
            source="LHeadwallRules",
        )

    log.result("LI", f"#4 × {qty} @ {fmt_inches(length)} (L-shape)", source="LHeadwallRules")

    return [BarRow(
        mark="LI", size="#4", qty=qty, length_in=length,
        shape="L",
        leg_a_in=leg_a,   # A = L1 - 3"
        leg_b_in=leg_b,   # B = B_table - 3"
        notes=(f"Long footing L-bar  L1-3\"={fmt_inches(leg_a)} + B-3\"={fmt_inches(leg_b)}"
               + ("  TABLE (no-pipe)" if no_pipe else f"  @6\" oc  H1={fmt_inches(float(int(H)+12))}")),
        source_rule="rule_lhw_long_invert",
    )]
