"""
Rule functions for the unified Caltrans Box Culvert Wingwall template (A-E).

Re-derived directly from the 2025 Standard Plan sheets (D84, D85, B3-1A/B/C),
following the bar-modeling conventions already used by the Caltrans Retaining
Wall rules (caltrans_ret_wall_rules.py): straight bars with footing embedment,
distribution steel each face, toe/heel footing bars, footing longitudinals,
and stem-footing dowels. Bar SIZES / SPACINGS / COUNTS are exact from the
verified B3-1 and D85 tables (wingwall_tables.py).

Dispatch model: the template runs a fixed ordered rule list; each rule checks
p.wingwall_type and returns [] when it does not apply.

Type map
  A / B / C  STRAIGHT wingwall (D84). The stem is a Retaining Wall Type 1
             (B3-1A/B/C, chosen by the design load case 1/2/3): cantilever
             stem on a toe/heel footing, plus a D84 parapet and box connection.
  D          STRAIGHT wingwall (D85). Wall panel founded on the RCB bottom slab
             (D85 Note 1) -- NO separate spread footing.
  E          STEPPED wingwall (D85), Type E "k"/"L" table; also slab-founded.

Detailing assumptions (lengths/laps/shapes not dimensioned on the sheet) are
tagged with review_flag for the detailer.
"""

from __future__ import annotations

import math

from vistadetail.engine.hooks import bar_diameter, bend_reduce, crsi_hook_ag
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, Params, fmt_inches
from vistadetail.engine.wingwall_tables import (
    lookup_case_row,
    lookup_type_e_row,
)

# ── Cover / lap constants (Caltrans B3-1 typical section; ACI 318-19 20.6.1.3) ──
_STEM_COVER = 2.0            # stem face clear cover
_FTG_COVER = 3.0            # footing clear cover
_BOX_LAP = 24.0             # "extend longitudinal bars 2'-0" into box" (D84/D85)
_PARAPET_HT = 36.0          # D84 End Elevation: HP 3'-0" min
_CUTOFF_LEG = 36.0          # "k" bars to cutoff wall, 3'-0" leg (D85)
_ABC = ("A", "B", "C")


def _parse_zone(spec: str) -> tuple[str, int]:
    """'#5@18' -> ('#5', 18)."""
    size, _, sp = spec.partition("@")
    return size, int(sp)


def _along_qty(span_in: float, spacing_in: float, cover: float) -> int:
    """Bars spaced along a run of length span_in (clear of cover each end)."""
    return math.floor((span_in - 2 * cover) / spacing_in) + 1


# ===========================================================================
# Shared validate + geometry
# ===========================================================================

def rule_ww_validate(p: Params, log: ReasoningLogger) -> list[BarRow]:
    t = p.wingwall_type
    if p.wall_height_ft <= 0:
        log.warn("H must be > 0", source="WingwallValidate")
    if p.wall_length_ft <= 0:
        log.warn("LOW must be > 0", source="WingwallValidate")
    if t in _ABC and p.wall_height_ft > 36.0:
        log.warn(f"H={p.wall_height_ft}ft exceeds B3-1 table max (36ft) — special design",
                 source="WingwallValidate")
    if t in ("D", "E") and p.wall_height_ft > 14.0:
        log.warn(f"H={p.wall_height_ft}ft exceeds D85 table max (14ft) — extrapolating",
                 source="WingwallValidate")
    return []


def rule_ww_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    t = p.wingwall_type
    if t in _ABC:
        row = lookup_case_row(p.load_case, p.wall_height_ft)
        log.step(
            f"Wingwall Type {t} (straight, D84) — Case {p.load_case}/B3-1"
            f"{'ABC'[int(p.load_case)-1]}. H={p.wall_height_ft}ft -> design H={row['design_h_ft']}ft. "
            f"c={row['c']}@{row['S']}\" d={row['d']} W={fmt_inches(row['W'])} "
            f"T={fmt_inches(row['T'])} F={fmt_inches(row['F'])}",
            source="WingwallGeometry",
        )
    elif t == "D":
        log.step(f"Wingwall Type D (straight, D85, slab-founded). "
                 f"H={p.wall_height_ft}ft LOW={p.wall_length_ft}ft", source="WingwallGeometry")
    else:
        e = lookup_type_e_row(p.wall_height_ft)
        log.step(f"Wingwall Type E (stepped, D85, slab-founded). H={p.wall_height_ft}ft -> "
                 f"table H={e['design_h_ft']}ft. k={e['k_bar']}@{e['k_spacing_in']}\" "
                 f"L={e['L_bar']}x{e['L_num_each_wall']}/wall", source="WingwallGeometry")
    return []


# ===========================================================================
# Types A / B / C — straight wingwall (D84 + B3-1 retaining-wall stem)
# ===========================================================================

def _stem_lap_db(h_ft: float) -> int:
    """Caltrans lap class at the stem-footing construction joint: 35db / 45db."""
    return 35 if h_ft <= 18 else 45


def rule_ww_stem_verticals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    B3-1 stem vertical bars (back/soil face), spaced along the wall at S.

    Heights follow the published cutoff dimensions (top of footing to top of bar):
      c-bars      -> h2  (or full stem height where h2 is blank for that height)
      short-c     -> h1  (supplemental base steel, only where h1 is listed)
      b-bars      -> h3  (or full stem height where b is listed but h3 is blank;
                          in that case b is the continuous full-height bar)
      a-bars      -> front-face Zone 1 (upper half), tall walls only

    Stem bars start at the construction joint and lap the footing dowels
    (lap length, not footing embedment — the dowels carry the footing anchorage).
    """
    if p.wingwall_type not in _ABC:
        return []

    row = lookup_case_row(p.load_case, p.wall_height_ft)
    stem_ht = p.wall_height_ft * 12.0
    lol = p.wall_length_ft * 12.0
    S = row["S"]
    qty = _along_qty(lol, S, _STEM_COVER)

    bars: list[BarRow] = []

    # Stem bars run from the construction joint (top of footing) up to their
    # cutoff height; the footing dowels carry the lap/anchorage below the joint.
    # The back-face bar that reaches the TOP of the wall turns a 90deg hook into
    # the top (R=9", B3-1 / D84 detail) — that hooked bar is a Type 13 bend.
    # Bars that cut off below the top terminate straight.

    def _vert(mark, size, top, *, full, note, flag=""):
        """Build a stem vertical: hooked Type 13 if it reaches the top, else Str."""
        if full:
            hook = crsi_hook_ag(size, 90)                       # top 90deg hook leg
            stock = top + hook - bend_reduce("shape_1", size)
            log.result(mark, f"{size} x {qty} @ {fmt_inches(stock)}",
                       f"{mark} hooked at top (vert {fmt_inches(top)} + hook "
                       f"{fmt_inches(hook)})", source="WingwallStem")
            return BarRow(mark=mark, size=size, qty=qty, length_in=stock,
                          shape="L13", bend_type="13", leg_a_in=top, leg_b_in=hook,
                          notes=note + f"; 90° hook into top of wall (R=9\")",
                          source_rule="rule_ww_stem_verticals", review_flag=flag)
        log.result(mark, f"{size} x {qty} @ {fmt_inches(top)}",
                   f"{mark} (cut off at {fmt_inches(top)})", source="WingwallStem")
        return BarRow(mark=mark, size=size, qty=qty, length_in=top, shape="Str",
                      notes=note, source_rule="rule_ww_stem_verticals", review_flag=flag)

    # c-bars — primary back-face, cut off at h2 (full height where h2 blank)
    c_full = row["h2"] is None
    c_top = stem_ht if c_full else row["h2"]
    bars.append(_vert("WV1", row["c"], c_top, full=c_full,
                      note=f"c-bars primary back-face vert @{S}\" oc, joint to "
                           f"{'full H' if c_full else 'h2='+fmt_inches(row['h2'])}"))

    # short-c bars — supplemental at base, to h1 (never reaches top -> straight)
    if row["h1"] is not None:
        bars.append(_vert("WV2", row["c"], row["h1"], full=False,
                          note=f"short-c supplemental back-face vert @{S}\" oc, joint to "
                               f"h1={fmt_inches(row['h1'])}"))

    # b-bars — to h3, or full height where b is listed but h3 is blank
    if row["b"] is not None:
        b_full = row["h3"] is None
        b_top = stem_ht if b_full else row["h3"]
        flag = "b is full-height bar (h3 blank for this H) — verify" if b_full else ""
        bars.append(_vert("WV3", row["b"], b_top, full=b_full,
                          note=f"b-bars back-face vert @{S}\" oc, joint to "
                               f"{'full H' if b_full else 'h3='+fmt_inches(row['h3'])}",
                          flag=flag))

    # a-bars — front (exposed) face, upper Zone 1, tall walls only
    if row["a"] is not None:
        a_len = stem_ht / 2.0 + _BOX_LAP
        log.result("WV4", f"{row['a']} x {qty} @ {fmt_inches(a_len)}",
                   "a-bars front-face Zone 1", source="WingwallStem")
        bars.append(BarRow(mark="WV4", size=row["a"], qty=qty, length_in=a_len, shape="Str",
                           notes=f"a-bars front-face Zone 1 vert @{S}\" oc (upper half + dev)",
                           source_rule="rule_ww_stem_verticals",
                           review_flag="a-bar front-face Zone 1 length is upper-half estimate — verify"))

    log.step(f"Stem verticals: c={row['c']}->{fmt_inches(c_top)}  b={row['b'] or '-'}  "
             f"a={row['a'] or '-'}  @S={S}\" qty/set={qty}", source="WingwallStem")
    return bars


def rule_ww_stem_horizontals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Stem horizontal distribution bars (B3-1 'S' bars), each face. Zone 1 = top
    half, Zone 2 = bottom half, sizes/spacing exact from the case table. Length
    runs the wall length less stem cover each end.
    """
    if p.wingwall_type not in _ABC:
        return []

    row = lookup_case_row(p.load_case, p.wall_height_ft)
    stem_ht = p.wall_height_ft * 12.0
    bar_len = p.wall_length_ft * 12.0 - 2 * _STEM_COVER
    half = stem_ht / 2.0
    bars: list[BarRow] = []

    for key, name, mark in (("zone1_S", "Zone 1 (top)", "WH1"), ("zone2_S", "Zone 2 (bot)", "WH2")):
        size, sp = _parse_zone(row[key])
        per_face = math.floor(half / sp) + 1
        total = per_face * 2
        log.result(mark, f"{size} x {total} @ {fmt_inches(bar_len)}",
                   f"{name} horiz distribution EF @{sp}\"", source="WingwallStemHoriz")
        bars.append(BarRow(mark=mark, size=size, qty=total, length_in=bar_len, shape="Str",
                           notes=f"{name} horizontal distribution EF @{sp}\" oc",
                           source_rule="rule_ww_stem_horizontals"))
    return bars


def rule_ww_footing(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Footing steel for A/B/C: toe + heel transverse 'd' bars (full width less
    cover), footing longitudinal #5 Tot 4, and toe/heel shear stirrups
    (Cases 2/3). Sizes/spacings/counts exact; stirrup size/layout flagged.
    """
    if p.wingwall_type not in _ABC:
        return []

    row = lookup_case_row(p.load_case, p.wall_height_ft)
    lol = p.wall_length_ft * 12.0
    W = row["W"] or 0.0
    S = row["S"]
    qty = _along_qty(lol, S, _FTG_COVER)
    d_len = max(W - 2 * _FTG_COVER, 12.0)
    long_len = lol - 2 * _FTG_COVER
    bars: list[BarRow] = []

    log.result("WF1", f"{row['d']} x {qty} @ {fmt_inches(d_len)}",
               "Footing transverse d-bars, toe", source="WingwallFooting")
    bars.append(BarRow(mark="WF1", size=row["d"], qty=qty, length_in=d_len, shape="Str",
                       notes=f"toe d-bars (bottom) @{S}\" oc, full footing width",
                       source_rule="rule_ww_footing"))
    bars.append(BarRow(mark="WF2", size=row["d"], qty=qty, length_in=d_len, shape="Str",
                       notes=f"heel d-bars (top) @{S}\" oc, full footing width",
                       source_rule="rule_ww_footing"))
    bars.append(BarRow(mark="WF3", size="#5", qty=4, length_in=long_len, shape="Str",
                       notes="footing longitudinal #5 Tot 4 (B3-1)",
                       source_rule="rule_ww_footing"))

    toe = row.get("toe_stirrups", 0) or 0
    heel = row.get("heel_stirrups", 0) or 0
    if toe + heel > 0:
        along = math.floor(lol / (2 * S)) + 1   # Note 5: stirrups spaced at 2 x S
        total = (toe + heel) * along
        log.result("WF4", f"#5 x {total}", f"Footing stirrups ({toe} toe + {heel} heel rows)",
                   source="WingwallFooting")
        bars.append(BarRow(mark="WF4", size="#5", qty=total,
                           length_in=max((row["F"] or 12.0) * 2, 12.0), shape="U", bend_type="2",
                           notes=f"footing shear stirrups: {toe} toe + {heel} heel rows @ 2xS "
                                 f"(Note 5); size/qty assumed",
                           source_rule="rule_ww_footing",
                           review_flag="verify stirrup size/qty/spacing vs B3-1 Note 5"))
    return bars


def rule_ww_dowels(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Footing dowels at the stem construction joint (A/B/C). They anchor into the
    footing (depth less cover) and lap the stem c-bars above the joint. Same
    size/spacing as the c-bars; lap per Caltrans (H<=18' -> 35db, H>=20' -> 45db).
    """
    if p.wingwall_type not in _ABC:
        return []

    row = lookup_case_row(p.load_case, p.wall_height_ft)
    lol = p.wall_length_ft * 12.0
    S = row["S"]
    qty = _along_qty(lol, S, _STEM_COVER)
    embed = max((row["F"] or 12.0) - _FTG_COVER, 6.0)
    lap_db = _stem_lap_db(p.wall_height_ft)
    lap_in = math.ceil(lap_db * bar_diameter(row["c"]))
    # Dowel is an L-bar (Type 13): vertical leg = footing embed + lap above the
    # construction joint; 90deg hook foot along the footing bottom mat (R=9").
    vert_leg = embed + lap_in
    hook = crsi_hook_ag(row["c"], 90)
    dowel_len = vert_leg + hook - bend_reduce("shape_1", row["c"])

    log.result("WD1", f"{row['c']} x {qty} @ {fmt_inches(dowel_len)}",
               f"Footing dowels (vert {fmt_inches(vert_leg)} + hook {fmt_inches(hook)})",
               source="WingwallDowels")
    return [BarRow(mark="WD1", size=row["c"], qty=qty, length_in=dowel_len,
                   shape="L13", bend_type="13", leg_a_in=vert_leg, leg_b_in=hook,
                   notes=f"footing dowels @{S}\" oc, embed {fmt_inches(embed)} + "
                         f"{lap_db}db lap to c-bars; 90° hook into footing (R=9\")",
                   source_rule="rule_ww_dowels")]


def rule_ww_parapet(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """D84 parapet-zone bars (Section A-A): #5 hooked @8 EF; #8 Tot 7; #5 Tot 2; #4 Tot 2."""
    if p.wingwall_type not in _ABC:
        return []

    lol = p.wall_length_ft * 12.0
    pf_total = (math.floor(_PARAPET_HT / 8.0) + 1) * 2
    bars = [
        BarRow(mark="WP1", size="#5", qty=pf_total, length_in=lol, shape="Str",
               notes="parapet face bars @8\" oc EF (D84 Sec A-A)", source_rule="rule_ww_parapet"),
        BarRow(mark="WP2", size="#8", qty=7, length_in=lol, shape="Str",
               notes="parapet heavy bars #8 Tot 7 (D84 Sec A-A)", source_rule="rule_ww_parapet"),
        BarRow(mark="WP3", size="#5", qty=2, length_in=lol, shape="Str",
               notes="parapet #5 Tot 2 (D84 Sec A-A)", source_rule="rule_ww_parapet"),
        BarRow(mark="WP4", size="#4", qty=2, length_in=lol, shape="Str",
               notes="parapet cap #4 Tot 2 (D84 End Elevation)", source_rule="rule_ww_parapet"),
    ]
    log.step(f"Parapet (D84): #5x{pf_total} EF, #8x7, #5x2, #4x2 @ LOW={fmt_inches(lol)}",
             source="WingwallParapet")
    return bars


def rule_ww_longitudinals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """D84 continuous longitudinal bars: #5 Cont Tot 4 (2 EF), +2'-0" into box wall."""
    if p.wingwall_type not in _ABC:
        return []
    length = p.wall_length_ft * 12.0 + _BOX_LAP
    log.result("WL1", f"#5 x 4 @ {fmt_inches(length)}", "Longitudinal #5 Cont Tot 4",
               source="WingwallLong")
    return [BarRow(mark="WL1", size="#5", qty=4, length_in=length, shape="Str",
                   notes="longitudinal #5 Cont Tot 4 (2 EF), incl 2'-0\" box lap",
                   source_rule="rule_ww_longitudinals")]


def rule_ww_ties_cutoff(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """D84 box-wall connection ties (#4 Tot 3, Detail X) + toe-of-slope cutoff wall bars."""
    if p.wingwall_type not in _ABC:
        return []
    row = lookup_case_row(p.load_case, p.wall_height_ft)
    lol = p.wall_length_ft * 12.0
    T = row["T"] or 12.0
    tie_len = T + 12.0
    cutoff_qty = math.floor(lol / 12.0) + 1
    bars = [
        BarRow(mark="WT1", size="#4", qty=3, length_in=tie_len, shape="L", bend_type="1",
               leg_a_in=T, leg_b_in=12.0,
               notes="box wall connection ties #4 Tot 3 (D84 Detail X)",
               source_rule="rule_ww_ties_cutoff"),
        BarRow(mark="WC1", size="#4", qty=cutoff_qty, length_in=_CUTOFF_LEG, shape="Str",
               notes="cutoff wall #4 @12± (D84 Note 6: omit if paved channel & skew <=20deg)",
               source_rule="rule_ww_ties_cutoff",
               review_flag="verify cutoff wall bars vs footing step plan B3-5"),
    ]
    log.step("Ties/cutoff (D84): #4 Tot 3 box ties + #4 @12± cutoff wall", source="WingwallTies")
    return bars


# ===========================================================================
# Type D — straight wingwall (D85), founded on RCB bottom slab
# ===========================================================================

# D85 Type D limits (Elevation): box clear span S <= 5'-0" and "H" <= 5'-0";
# wall plan length each side = 1.5 x "H" max (Section C-C; 3'-6" min);
# wall thickness 1'-0", base 2'-0" wide, T3 >= 10" (Section B-B).
_D_WALL_T = 12.0
_D_BASE_W = 24.0


def rule_ww_type_d(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    D85 Type D straight wingwall (Sections B-B / C-C + Elevation):
      #4 @ 9± both faces both ways; #5 Tot 6 at the base; 2-#5 additional +
      #4 Tot 2 in the top (parapet) zone with #4 hoops @9; verticals lap into
      the RCB bottom slab. Box longitudinal bars extend 2'-0" into the
      wingwall and hook into parapet and footing (carried on the box list).
    """
    if p.wingwall_type != "D":
        return []

    h_in = p.wall_height_ft * 12.0
    lol = p.wall_length_ft * 12.0

    if p.wall_height_ft > 5.0:
        log.warn("Type D is limited to \"H\" 5'-0\" Max (D85 Elevation) — "
                 "use Type E or special design", source="WingwallTypeD")
    if lol > 1.5 * h_in:
        log.warn(f"LOW={fmt_inches(lol)} exceeds 1.5 x H = "
                 f"{fmt_inches(1.5 * h_in)} (D85 Section C-C max)",
                 source="WingwallTypeD")

    sp = 9.0
    horiz_pf = math.floor(h_in / sp) + 1
    vert_pf = math.floor(lol / sp) + 1
    vert_len = h_in + _BOX_LAP

    bars = [
        BarRow(mark="WDH", size="#4", qty=horiz_pf * 2, length_in=lol, shape="Str",
               notes="#4 @9± horizontal, both faces (D85 Type D Elevation)",
               source_rule="rule_ww_type_d"),
        BarRow(mark="WDV", size="#4", qty=vert_pf * 2, length_in=vert_len, shape="Str",
               notes="#4 @9± vertical, both faces, incl lap into RCB slab (D85 Type D)",
               source_rule="rule_ww_type_d"),
        BarRow(mark="WDB", size="#5", qty=6, length_in=lol, shape="Str",
               notes="#5 Tot 6 at base of wall (D85 Type D Section B-B)",
               source_rule="rule_ww_type_d"),
        BarRow(mark="WDA", size="#5", qty=2, length_in=lol, shape="Str",
               notes="2-#5 additional bars, top zone (D85 Type D Section B-B)",
               source_rule="rule_ww_type_d"),
        BarRow(mark="WD2", size="#4", qty=2, length_in=lol, shape="Str",
               notes="#4 Tot 2, top zone (D85 Type D Section B-B)",
               source_rule="rule_ww_type_d"),
        # Top-zone hoops around the 2-#5 + #4 Tot 2 (Section B-B "#4 [] @ 9").
        # Hoop legs: wall T - 2x2" cover = 8" wide; depth assumed 12" (parapet
        # detail per D82, Note 3) — flagged.
        BarRow(mark="WDO", size="#4", qty=math.floor(lol / sp) + 1,
               length_in=2 * (8.0 + 12.0), shape="Rect", leg_a_in=12.0, leg_b_in=8.0,
               notes="#4 hoops @9, top zone (D85 Type D Section B-B)",
               source_rule="rule_ww_type_d",
               review_flag="top hoop depth assumed 12\" — parapet per D82 (Note 3)"),
    ]
    log.step(f"Type D (D85): #4@9± EF BW (h/face={horiz_pf}, v/face={vert_pf}), "
             f"#5 Tot 6 base, 2-#5 + #4 Tot 2 top, #4 top hoops @9",
             source="WingwallTypeD")
    log.step("Box longitudinal bars extend 2'-0\" into wingwalls and hook into "
             "parapet/footing (D85 Section C-C) — carried on the box barlist.",
             source="WingwallTypeD")
    return bars


# ===========================================================================
# Type E — stepped wingwall (D85 Type E table), founded on RCB bottom slab
# ===========================================================================

# D85 Type E step geometry: "SLOPE 1 1/2:1 OR AS DIRECTED BY ENGINEER.
# STEPS VARIABLE 1'-0" TO 1'-6"." We model DISCRETE steps: the fewest risers
# that keep each riser <= 18" (so risers land in the plan's 12"-18" range),
# tread = 1.5 x riser (the 1.5:1 slope). Bars within the same step share a
# cut length, exactly as they would be detailed.
_E_SLOPE = 1.5          # horizontal run per 1 vertical drop
_E_MIN_BAR = 12.0       # drop bars shorter than this (top of the envelope)


def _e_steps(h_in: float) -> tuple[float, float]:
    """(riser, tread) for a wall of height h: n = ceil(h/18"), tread = 1.5R."""
    n = max(1, math.ceil(h_in / 18.0))
    riser = h_in / n
    return riser, _E_SLOPE * riser


def _e_env_x(y_in: float, h_in: float, low_in: float) -> float:
    """Horizontal wall extent at elevation y (discrete-step envelope)."""
    riser, tread = _e_steps(h_in)
    if y_in >= h_in:
        return 0.0
    return min(low_in, tread * (math.floor((h_in - y_in) / riser) + 1))


def _e_env_h(x_in: float, h_in: float) -> float:
    """Wall height at distance x from the box face (discrete-step envelope)."""
    riser, tread = _e_steps(h_in)
    return max(0.0, h_in - riser * math.floor(x_in / tread))


def _e_stepped_rows(mark: str, size: str, sp: float, h_in: float, low_in: float,
                    *, horizontal: bool, end_lap: float, note: str,
                    rule: str) -> list[BarRow]:
    """
    Emit step-cut bars on one face as BarRows, aggregating equal lengths
    (bars within the same step share a cut length).

    horizontal=True  -> bars at elevations i*sp, length = envelope x + end_lap
    horizontal=False -> bars at offsets i*sp from box face, length = envelope
                        height + end_lap (lap into the RCB bottom slab)
    """
    counts: dict[float, int] = {}
    n = math.floor((h_in if horizontal else low_in) / sp) + 1
    for i in range(n):
        if horizontal:
            raw = _e_env_x(i * sp, h_in, low_in)
        else:
            raw = _e_env_h(i * sp, h_in)
        if raw < _E_MIN_BAR:
            continue
        length = math.ceil(raw + end_lap)
        counts[length] = counts.get(length, 0) + 1
    rows = []
    for j, (length, qty) in enumerate(sorted(counts.items(), reverse=True), 1):
        rows.append(BarRow(
            mark=f"{mark}{j}" if len(counts) > 1 else mark,
            size=size, qty=qty, length_in=float(length), shape="Str",
            notes=note, source_rule=rule,
            review_flag="step-cut length (risers <=18\", 1.5:1) — verify vs step layout",
        ))
    return rows


def rule_ww_type_e(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    D85 Type E stepped wingwall (single box culvert), per the plan views:

      Outside face: 'k' horizontal bars (Type E table size/spacing) cut to the
                    1.5:1 step envelope, + #4 @12 verticals.
      Inside face:  'e' horizontal bars @12 max (first two steps continued from
                    the box at the RCB e-bar spacing), + 'm' verticals matching
                    the RCB 'a' bars (spans 4-8: same size+spacing; spans
                    10-14: same size, HALF spacing).
      'L' bars:     concentrated along the 1.5:1 slope diagonal (table).
      Plus: #5 along top, extra #4 @12 Tot 3 into the adjoining box,
            #4 hoops @12 max, 2-#4 L at the cutoff wall.
    """
    if p.wingwall_type != "E":
        return []

    from vistadetail.engine.rules.box_culvert_rules import _bc_lookup

    e = lookup_type_e_row(p.wall_height_ft)
    h_in = p.wall_height_ft * 12.0
    lol = p.wall_length_ft * 12.0
    k_size, k_sp = e["k_bar"], float(e["k_spacing_in"])
    L_size, L_cnt = e["L_bar"], e["L_num_each_wall"]

    single = str(getattr(p, "box_config", "Single")).lower() != "multiple"
    span = int(p.box_span_ft)
    rcb = _bc_lookup(span, int(p.box_height_ft), int(p.max_earth_cover_ft), log)
    nm_name = "n" if single else "m"          # single box -> 'n', multiple -> 'm'
    nm_size = rcb["a_s"]
    nm_sp = float(rcb["a_sp"]) if span <= 8 else float(rcb["a_sp"]) / 2.0
    e_sp_box = float(rcb["e_sp"])

    bars: list[BarRow] = []

    # Outside face: 'k' horizontals (table), step-cut, 2'-0" into the box
    bars += _e_stepped_rows("WEk", k_size, k_sp, h_in, lol,
                            horizontal=True, end_lap=_BOX_LAP,
                            note=f"outside-face 'k' bars @{k_sp:g}\" oc, step-cut, "
                                 f"incl 2'-0\" box lap (D85 Type E)",
                            rule="rule_ww_type_e")

    # Outside face: #4 @12 verticals, step-cut, lap into RCB bottom slab
    bars += _e_stepped_rows("WEV", "#4", 12.0, h_in, lol,
                            horizontal=False, end_lap=_BOX_LAP,
                            note="outside-face #4 @12 verticals, step-cut, lap into "
                                 "RCB slab (D85 Type E; extended for 10'-14' spans)",
                            rule="rule_ww_type_e")

    # Inside face horizontals @12 max, step-cut. Single box: 'b' AND 'e' bars
    # continued from the box in the first two steps; multiple box: 'e' bars.
    horiz_lbl = "'b' and 'e' bars" if single else "'e' bars"
    bars += _e_stepped_rows("WEe", "#4", 12.0, h_in, lol,
                            horizontal=True, end_lap=_BOX_LAP,
                            note=f"inside-face {horiz_lbl} @12\" max, step-cut; first two "
                                 f"steps continued from box @{e_sp_box:g}\" (D85 Type E)",
                            rule="rule_ww_type_e")

    # Inside face verticals: 'n' (single) / 'm' (multiple) = RCB 'a' bars
    # (same size+spacing for spans 4-8; same size, HALF spacing for 10-14)
    bars += _e_stepped_rows("WEn" if single else "WEm", nm_size, nm_sp, h_in, lol,
                            horizontal=False, end_lap=_BOX_LAP,
                            note=f"inside-face '{nm_name}' bars {nm_size}@{nm_sp:g}\" "
                                 f"(= RCB 'a' bars{', half spacing' if span >= 10 else ''}), "
                                 f"step-cut, lap into RCB slab (D85 Type E)",
                            rule="rule_ww_type_e")

    # 'L' bars — concentrated along the 1.5:1 slope diagonal
    drop = h_in - _e_env_h(lol, h_in)
    diag = drop * math.sqrt(1.0 + _E_SLOPE ** 2)
    L_len = math.ceil(diag + 2 * _BOX_LAP)
    bars.append(BarRow(mark="WEL", size=L_size, qty=L_cnt, length_in=float(L_len), shape="Str",
                       notes=f"concentrated 'L' bars along 1.5:1 slope, {L_cnt}/wall "
                             f"(D85 Type E table)",
                       source_rule="rule_ww_type_e",
                       review_flag="L-bar diagonal length from slope geometry — verify"))

    # Top bars (Tot 2 per plan)
    bars.append(BarRow(mark="WET", size="#5", qty=2, length_in=lol, shape="Str",
                       notes="#5 along top of wall, Tot 2 (D85 Type E)",
                       source_rule="rule_ww_type_e"))

    # Extra #4 @12 Tot 3 into the adjoining box — MULTIPLE box only
    if not single:
        bars.append(BarRow(mark="WEX", size="#4", qty=3, length_in=lol + _BOX_LAP, shape="Str",
                           notes="extra #4 @12 Tot 3, extend 2'-0\" into adjoining box "
                                 "section (D85 Type E, multiple box)",
                           source_rule="rule_ww_type_e"))

    # Hoops + cutoff 2-#4 L-bars @12 max (cutoff extends back 2 steps)
    bars.append(BarRow(mark="WEO", size="#4", qty=math.floor(lol / 12.0) + 1,
                       length_in=2 * (h_in + 9.0), shape="Rect", leg_a_in=h_in, leg_b_in=9.0,
                       notes="#4 hoops @12 max (D85 Type E End Elevation)",
                       source_rule="rule_ww_type_e"))
    _, tread = _e_steps(h_in)
    cutoff_run = 2 * tread                      # "EXTEND CUTOFF BACK 2 STEPS"
    wcl_qty = 2 * (math.floor(cutoff_run / 12.0) + 1)
    bars.append(BarRow(mark="WCL", size="#4", qty=wcl_qty, length_in=_CUTOFF_LEG + 12.0,
                       shape="L", bend_type="1", leg_a_in=_CUTOFF_LEG, leg_b_in=12.0,
                       notes="2-#4 @12 max at cutoff wall (D85 Type E; cutoff back 2 steps)",
                       source_rule="rule_ww_type_e",
                       review_flag="cutoff 2-#4 leg dims / run assumed — verify"))

    log.step(f"Type E (D85, {'single' if single else 'multiple'} box): "
             f"k={k_size}@{k_sp:g}\" step-cut, #4@12 verts, {horiz_lbl}@12max, "
             f"{nm_name}={nm_size}@{nm_sp:g}\" (RCB a-bars, span={span}'), "
             f"L={L_size}x{L_cnt} diag {fmt_inches(L_len)}, hoops @12",
             source="WingwallTypeE")
    return bars


# ===========================================================================
# Types D / E shared — cutoff wall (slab-founded, no spread footing)
# ===========================================================================

def rule_ww_de_common(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Shared D/E: toe-of-slope cutoff wall. Per D85 Note 1 the wingwall steel
    connects to the RCB bottom slab, so there is NO separate spread footing mat.
    'k' bars run to the cutoff wall with a 3'-0" leg.
    """
    if p.wingwall_type not in ("D", "E"):
        return []

    lol = p.wall_length_ft * 12.0
    qty = math.floor(lol / 12.0) + 1
    log.result("WCK", f"#4 x {qty} @ {fmt_inches(_CUTOFF_LEG)}",
               "Cutoff wall 'k' bars", source="WingwallDECommon")
    log.step("D/E founded on RCB bottom slab (D85 Note 1) — no separate footing mat; "
             "cutoff wall only.", source="WingwallDECommon")
    return [BarRow(mark="WCK", size="#4", qty=qty, length_in=_CUTOFF_LEG, shape="Str",
                   notes="#4 @12± 'k' bars to cutoff wall, 3'-0\" (D85; omit if paved channel)",
                   source_rule="rule_ww_de_common",
                   review_flag="verify cutoff wall bars vs D85 / footing step")]
