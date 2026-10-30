"""Shop bend-type convention for 90-degree L-bars and U-bars.

Dane Rios, 2026-10-23 (G Inlet correction):

* Right-angle L-bars (engine shape "L", bend type 1) print as bend type 17.
  The long leg goes in C, the short foot in B, and D stays blank.
* U-bars (shape "U", bend type 2) whose tails are both 1'-0" or longer print
  as bend type 17: tails in B and D, body in C. Exactly 1'-0" counts as 17.
* U-bars whose tails are both under 1'-0" stay bend type 2 (A, B, G).

Only the bend number and the letter each value sits under change. Lengths,
quantities and the leg values themselves are untouched, so cut length and
weight (including the aSa leg-sum weight) are identical before and after.

Rules keep building rows in the type 1 / type 2 letter layout; this pass runs
once in ``calculator.generate_barlist`` after rows are merged. Consumers that
need the geometric legs back (the 3D layout) call ``geometric_legs``.
"""
from __future__ import annotations

import copy

TAIL_THRESHOLD_IN = 12.0
_EPS = 1e-6

# Columns that must be empty for a row to be the plain shape we convert.
_L_OTHER = ("leg_c_in", "leg_d_in", "leg_e_in", "leg_f_in", "leg_g_in",
            "leg_j_in", "leg_k_in", "leg_o_in", "leg_r_in")
_U_OTHER = ("leg_c_in", "leg_d_in", "leg_e_in", "leg_f_in",
            "leg_j_in", "leg_k_in", "leg_o_in", "leg_r_in")

STRADDLE_REASON = ("U-bar tails straddle 1'-0\" (one under, one over); kept as "
                   "bend type 2 — confirm the bend type")


def _blank(bar, cols) -> bool:
    return all(getattr(bar, c, None) in (None, 0, 0.0) for c in cols)


def _is_plain_l(bar) -> bool:
    return ((bar.shape or "").strip() == "L"
            and str(bar.bend_type or "").strip() == "1"
            and bar.leg_a_in is not None and bar.leg_b_in is not None
            and _blank(bar, _L_OTHER))


def _is_plain_u(bar) -> bool:
    return ((bar.shape or "").strip() == "U"
            and str(bar.bend_type or "").strip() == "2"
            and bar.leg_a_in is not None and bar.leg_b_in is not None
            and bar.leg_g_in is not None
            and _blank(bar, _U_OTHER))


def convert_bar(bar) -> str:
    """Relabel one row in place. Returns "L17", "U17", "STRADDLE" or ""."""
    if _is_plain_l(bar):
        long_leg, foot = bar.leg_a_in, bar.leg_b_in
        bar.bend_type = "17"
        bar.leg_a_in = None
        bar.leg_b_in = foot
        bar.leg_c_in = long_leg
        bar.leg_d_in = None
        return "L17"
    if _is_plain_u(bar):
        t1, body, t2 = bar.leg_a_in, bar.leg_b_in, bar.leg_g_in
        long1 = t1 >= TAIL_THRESHOLD_IN - _EPS
        long2 = t2 >= TAIL_THRESHOLD_IN - _EPS
        if long1 and long2:
            bar.bend_type = "17"
            bar.leg_a_in = None
            bar.leg_g_in = None
            bar.leg_b_in = t1
            bar.leg_c_in = body
            bar.leg_d_in = t2
            return "U17"
        if long1 != long2:
            if STRADDLE_REASON not in (bar.review_flag or ""):
                bar.review_flag = (f"{bar.review_flag} | {STRADDLE_REASON}"
                                   if bar.review_flag else STRADDLE_REASON)
            return "STRADDLE"
    return ""


def apply_bend_type_convention(bars, log=None) -> dict[str, int]:
    """Apply the convention to every row. Returns counts per outcome."""
    counts = {"L17": 0, "U17": 0, "STRADDLE": 0}
    for bar in bars:
        out = convert_bar(bar)
        if out:
            counts[out] += 1
    if log is not None and any(counts.values()):
        log.step(f"Bend-type convention: {counts['L17']} L-bar row(s) and "
                 f"{counts['U17']} U-bar row(s) -> type 17"
                 + (f"; {counts['STRADDLE']} U row(s) flagged (tails straddle 1'-0\")"
                    if counts["STRADDLE"] else ""))
    return counts


def geometric_legs(bar):
    """Return a copy of *bar* with type-17 rows mapped back to the rules'
    type 1 / type 2 letter layout, for consumers that read legs as geometry
    (``web.rebar3d``). Any other row is returned unchanged (not copied)."""
    if str(bar.bend_type or "").strip() != "17":
        return bar
    shape = (bar.shape or "").strip()
    g = copy.copy(bar)
    if shape == "L":
        g.bend_type = "1"
        g.leg_a_in, g.leg_b_in = bar.leg_c_in, bar.leg_b_in
        g.leg_c_in = g.leg_d_in = None
    elif shape == "U":
        g.bend_type = "2"
        g.leg_a_in, g.leg_b_in, g.leg_g_in = bar.leg_b_in, bar.leg_c_in, bar.leg_d_in
        g.leg_c_in = g.leg_d_in = None
    else:
        return bar
    return g
