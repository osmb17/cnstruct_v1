"""
Rule functions for Caltrans Retaining Wall Type 1 (B3-1A/B/C).

STANDARD PLAN WALLS ONLY. All bar sizes, spacings, and dimensions come from
the verified 2025 Standard Plan tables in vistadetail/engine/wingwall_tables.py
(B3-1A Case 1, B3-1B Case 2, B3-1C Case 3) — the same data the D84 wingwall
Types A/B/C use, interpreted the same way. Project-engineered walls (varying H,
special geometry/surcharge) should use the generic Retaining Wall template
with custom inputs instead.

Design basis (B3-1):
  AASHTO LRFD 8th Ed w/ CA Amendments (Preface Apr 2019)
  f'c = 3,600 psi, fy = 60,000 psi
  Soil: gamma = 120 pcf, phi = 34 deg
  Cover: 2" stem, 3" footing

Marks:
  CW1  -- c-bars: primary back-face vertical (to h2, or full H)
  CW1S -- short-c: supplemental base verticals (to h1, where listed)
  CW1B -- b-bars: back-face verticals (to h3, or full H where listed)
  CW1A -- a-bars: front-face Zone 1 verticals (tall walls only)
  CW2  -- Zone 1 (top half) horizontal distribution, each face
  CW3  -- Zone 2 (bottom half) horizontal distribution, each face
  CW4  -- toe d-bars (bottom transverse)
  CW5  -- heel d-bars (top transverse)
  CW6  -- footing longitudinal #5 Tot 4
  CW6S -- toe/heel shear stirrups (Cases 2/3 only)
  CW7  -- stem-footing dowels
  CW9  -- shear key U-bars (optional)
  CW10 -- e-bars at expansion joints (B3-1 Note 5)
"""

from __future__ import annotations

import math

from vistadetail.engine.hooks import bar_diameter, min_bend_diameter
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, Params, fmt_inches
from vistadetail.engine.wingwall_tables import lookup_case_row, select_design_h

# Cover per Caltrans B3-1 typical section / ACI 318-19 Table 20.6.1.3.1
_STEM_COVER = 2.0   # inches
_FTG_COVER = 3.0    # inches


def _case_num(p: Params) -> int:
    """'case_1' / 'case_2' / 'case_3' -> 1 / 2 / 3."""
    return int(str(getattr(p, "wall_case", "case_1")).rsplit("_", 1)[-1])


def _row(p: Params) -> dict:
    return lookup_case_row(_case_num(p), p.design_h_ft)


def _parse_zone(spec: str) -> tuple[str, int]:
    """'#5@18' -> ('#5', 18)."""
    size, _, sp = spec.partition("@")
    return size, int(sp)


def _stem_lap_db(h_ft: float) -> int:
    """Caltrans lap class at the stem-footing joint: 35db (<=18') / 45db."""
    return 35 if h_ft <= 18 else 45


# ---------------------------------------------------------------------------
# CW1 family -- stem verticals (c / short-c / b / a), exact per case table
# ---------------------------------------------------------------------------

def rule_ct_rw_stem_vert(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Stem vertical bars per B3-1 case table (same model as D84 wingwalls):
    c-bars to h2 (or full H), short-c to h1, b-bars to h3 (or full H),
    a-bars front-face Zone 1 (tall walls)."""
    row = _row(p)
    case = _case_num(p)
    stem_ht = p.design_h_ft * 12.0
    wall_len = p.wall_length_ft * 12.0
    S = row["S"]
    qty = math.floor((wall_len - 2 * _STEM_COVER) / S) + 1

    bars: list[BarRow] = []

    c_top = row["h2"] if row["h2"] is not None else stem_ht
    log.step(f"B3-1{'ABC'[case-1]} H={row['design_h_ft']}': c={row['c']}@{S}\" "
             f"to {fmt_inches(c_top)}  qty={qty}", source="CaltransRetWallRules")
    log.result("CW1", f"{row['c']} x {qty} @ {fmt_inches(c_top)}",
               source="CaltransRetWallRules")
    bars.append(BarRow(
        mark="CW1", size=row["c"], qty=qty, length_in=c_top, shape="Str",
        notes=f"c-bars primary vert @{S}\" oc, joint to "
              f"{'h2='+fmt_inches(row['h2']) if row['h2'] else 'full H'} "
              f"(B3-1{'ABC'[case-1]})",
        source_rule="rule_ct_rw_stem_vert",
    ))

    if row["h1"] is not None:
        bars.append(BarRow(
            mark="CW1S", size=row["c"], qty=qty, length_in=row["h1"], shape="Str",
            notes=f"short-c supplemental vert @{S}\" oc, joint to h1={fmt_inches(row['h1'])}",
            source_rule="rule_ct_rw_stem_vert",
        ))

    if row["b"] is not None:
        b_top = row["h3"] if row["h3"] is not None else stem_ht
        bars.append(BarRow(
            mark="CW1B", size=row["b"], qty=qty, length_in=b_top, shape="Str",
            notes=f"b-bars vert @{S}\" oc, joint to "
                  f"{'h3='+fmt_inches(row['h3']) if row['h3'] else 'full H'}",
            source_rule="rule_ct_rw_stem_vert",
            review_flag=None if row["h3"] is not None else
                        "b is full-height bar (h3 blank for this H) — verify",
        ))

    if row["a"] is not None:
        a_len = stem_ht / 2.0 + 24.0
        bars.append(BarRow(
            mark="CW1A", size=row["a"], qty=qty, length_in=a_len, shape="Str",
            notes=f"a-bars front-face Zone 1 vert @{S}\" oc (upper half + dev)",
            source_rule="rule_ct_rw_stem_vert",
            review_flag="a-bar front-face Zone 1 length is upper-half estimate — verify",
        ))

    return bars


# ---------------------------------------------------------------------------
# CW2/CW3 -- horizontal distribution by zone, exact per case table
# ---------------------------------------------------------------------------

def rule_ct_rw_stem_horiz(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Stem horizontal distribution ('S' bars): Zone 1 = top half, Zone 2 =
    bottom half, size/spacing exact from the case table, each face."""
    row = _row(p)
    stem_ht = p.design_h_ft * 12.0
    bar_len = p.wall_length_ft * 12.0 - 2 * _STEM_COVER
    half = stem_ht / 2.0
    bars: list[BarRow] = []

    for key, name, mark in (("zone1_S", "Zone 1 (top)", "CW2"),
                            ("zone2_S", "Zone 2 (bot)", "CW3")):
        size, sp = _parse_zone(row[key])
        per_face = math.floor(half / sp) + 1
        total = per_face * 2
        log.result(mark, f"{size} x {total} @ {fmt_inches(bar_len)}",
                   f"{name} horiz EF @{sp}\"", source="CaltransRetWallRules")
        bars.append(BarRow(
            mark=mark, size=size, qty=total, length_in=bar_len, shape="Str",
            notes=f"{name} horizontal distribution EF @{sp}\" oc (B3-1)",
            source_rule="rule_ct_rw_stem_horiz",
        ))
    return bars


# ---------------------------------------------------------------------------
# CW4/CW5/CW6 -- footing: toe/heel d-bars, longitudinal, case 2/3 stirrups
# ---------------------------------------------------------------------------

def rule_ct_rw_toe_heel(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Footing transverse d-bars (toe bottom / heel top) at S over the full
    footing width W, footing longitudinal #5 Tot 4, and toe/heel shear
    stirrups where the case table lists them (Cases 2/3)."""
    row = _row(p)
    wall_len = p.wall_length_ft * 12.0
    S = row["S"]
    W = row["W"] or 0.0
    qty = math.floor((wall_len - 2 * _FTG_COVER) / S) + 1
    d_len = max(W - 2 * _FTG_COVER, 12.0)
    long_len = wall_len - 2 * _FTG_COVER

    log.step(f"Footing: d={row['d']}@{S}\"  W={fmt_inches(W)}  qty={qty}",
             source="CaltransRetWallRules")
    log.result("CW4", f"{row['d']} x {qty} @ {fmt_inches(d_len)} [toe+heel]",
               source="CaltransRetWallRules")

    bars = [
        BarRow(mark="CW4", size=row["d"], qty=qty, length_in=d_len, shape="Str",
               notes=f"toe d-bars bot @{S}\" oc, full footing width (B3-1)",
               source_rule="rule_ct_rw_toe_heel"),
        BarRow(mark="CW5", size=row["d"], qty=qty, length_in=d_len, shape="Str",
               notes=f"heel d-bars top @{S}\" oc, full footing width (B3-1)",
               source_rule="rule_ct_rw_toe_heel"),
        BarRow(mark="CW6", size="#5", qty=4, length_in=long_len, shape="Str",
               notes="footing longitudinal #5 Tot 4 (B3-1)",
               source_rule="rule_ct_rw_toe_heel"),
    ]

    toe = row.get("toe_stirrups", 0) or 0
    heel = row.get("heel_stirrups", 0) or 0
    if toe + heel > 0:
        along = math.floor(wall_len / (2 * S)) + 1   # stirrups @ 2 x S
        total = (toe + heel) * along
        bars.append(BarRow(
            mark="CW6S", size="#5", qty=total,
            length_in=max((row["F"] or 12.0) * 2, 12.0), shape="U", bend_type="2",
            notes=f"footing shear stirrups: {toe} toe + {heel} heel rows @ 2xS (B3-1)",
            source_rule="rule_ct_rw_toe_heel",
            review_flag="verify stirrup size/qty/spacing vs B3-1 Note 5",
        ))
    return bars


# ---------------------------------------------------------------------------
# CW7 -- dowels at the stem-footing construction joint
# ---------------------------------------------------------------------------

def rule_ct_rw_dowels(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Dowels at the stem-footing joint: same size/spacing as the c-bars,
    footing embed (F - cover) + 35db/45db lap by height."""
    row = _row(p)
    wall_len = p.wall_length_ft * 12.0
    S = row["S"]
    qty = math.floor((wall_len - 2 * _STEM_COVER) / S) + 1
    embed = max((row["F"] or 12.0) - _FTG_COVER, 6.0)
    lap_db = _stem_lap_db(p.design_h_ft)
    lap_in = math.ceil(lap_db * bar_diameter(row["c"]))
    bar_len = embed + lap_in

    log.result("CW7", f"{row['c']} x {qty} @ {fmt_inches(bar_len)}",
               f"dowels: embed {fmt_inches(embed)} + {lap_db}db lap",
               source="CaltransRetWallRules")
    return [BarRow(
        mark="CW7", size=row["c"], qty=qty, length_in=bar_len, shape="Str",
        notes=f"stem-footing dowels @{S}\" oc, embed {fmt_inches(embed)} + {lap_db}db lap",
        source_rule="rule_ct_rw_dowels",
    )]


# ---------------------------------------------------------------------------
# CW9 -- shear key bars (optional)
# ---------------------------------------------------------------------------

def rule_ct_rw_shear_key(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Shear key U-bars if requested."""
    if p.shear_key != "yes":
        log.step("No shear key requested", source="CaltransRetWallRules")
        return []

    row = _row(p)
    wall_len = p.wall_length_ft * 12.0
    S = row["S"]
    qty = math.floor((wall_len - 2 * _FTG_COVER) / S) + 1

    # ASSUMPTION: 1'-0" key depth (B3-1 shows a key but publishes no depth
    # table — 12" is common Caltrans practice). Verify per project geotech.
    key_depth = 12.0
    bend_d = min_bend_diameter(row["d"])
    leg = key_depth - _FTG_COVER
    bar_len = max(2 * leg + bend_d, 12.0)

    log.result("CW9", f"{row['d']} x {qty} @ {fmt_inches(bar_len)}",
               source="CaltransRetWallRules")
    return [BarRow(
        mark="CW9", size=row["d"], qty=qty, length_in=bar_len,
        shape="U", bend_type="2", leg_a_in=leg, leg_b_in=bend_d, leg_g_in=leg,
        notes=f"shear key U-bars @{S}\" oc (B3-1)",
        source_rule="rule_ct_rw_shear_key",
        review_flag="key depth 12\" assumed — verify per project geotech",
    )]


# ---------------------------------------------------------------------------
# CW10 -- e-bars: transverse at expansion joints (B3-1 Note 5)
# ---------------------------------------------------------------------------

def rule_ct_rw_e_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Transverse e-bars at expansion joints per B3-1 Note 5:
    #6 @ 10\" x 18'-0\" over 8'-0\" at each expansion joint (H >= 16')."""
    h = select_design_h(p.design_h_ft)
    if h < 16:
        log.step("H < 16': e-bars not required per B3-1 Note 5",
                 source="CaltransRetWallRules")
        return []

    n_joints = max(1, math.floor(p.wall_length_ft / 30.0))
    bars_per_joint = math.floor(96.0 / 10.0) + 1
    qty = n_joints * bars_per_joint
    bar_len = 18.0 * 12.0

    log.result("CW10", f"#6 x {qty} @ {fmt_inches(bar_len)}",
               f"{n_joints} joints x {bars_per_joint}", source="CaltransRetWallRules")
    return [BarRow(
        mark="CW10", size="#6", qty=qty, length_in=bar_len, shape="Str",
        notes="e-bars transverse @ exp joints (B3-1 Note 5)",
        source_rule="rule_ct_rw_e_bars",
    )]


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def rule_validate_ct_rw(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Validate inputs against the B3-1 tables (all three cases supported)."""
    h = p.design_h_ft
    case = _case_num(p)
    if h < 4:
        log.warn(f"Design H = {h}' < 4' minimum per B3-1",
                 source="CaltransRetWallRules")
    if h > 36.5:
        log.warn(f"Design H = {h}' exceeds the B3-1 table (36') — "
                 "special design required", source="CaltransRetWallRules")
    log.step(f"Standard Plan B3-1{'ABC'[case-1]} (Case {case}) — table walls only; "
             "project-engineered walls should use the Retaining Wall (custom "
             "inputs) template.", source="CaltransRetWallRules")
    return []
