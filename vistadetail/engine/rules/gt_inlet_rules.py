"""
Rule functions for Caltrans CIP Drainage Inlets Type GT1 / GT2 / GT3
(D72D, D73D).

Built from Dane Rios's hand barlists (gt1 emailed 2026-07-19, gt2 2026-07-20,
gt3 2026-07-22, Job 1679817).  Per Dane: "these units only have variables on
wall thickness and curbs. But usually stays pretty similar to this layout."
GT3 (Dane 2026-07-22): "Can only go up to 6ft 6in tall for H. Wall thickness
standard is 6in."

Fixed geometry (D72D plan):
  Interior length L = 2'-11 3/8" + 3'-5 3/8" = 76.75"  (tandem Type 18 grate
  bays joined with stove bolts -- no middle wall)
  Interior width  W = 2'-0" (GT1/GT3) / 3'-0" (GT2)
Variables:
  H  -- inlet height, grate to flowline (<= 6'-6" max per D72D section)
  T  -- wall thickness (GT1/GT3 6" nominal, GT2 8" nominal)

Bar lengths follow interior + 2T - 6" (3" clear each end); all three of
Dane's lists confirm this (GT1/GT3 T=6: 2'-6"/6'-11", GT2 T=8: 3'-10"/7'-3").

Bar set (reproduces Dane's barlists exactly at H=6'-6" and nominal T):
  Bottom mat   GT1/GT3 #5@5oc / GT2 #6@4oc, straight, each way
  Verticals    #5 @6oc L-bars all around, 1'-0" foot (Dane mk 500/600)
  Horizontals  #5 @6oc U-bars, 1'-0" corner legs, both directions (mk 501/502)
  Curb verts   GT1/GT2 short bars spliced to verticals, PINNED qty
               (mk 503/400); GT3 full-height extended wall verticals,
               H + 9" leg @6oc along the curb wall (mk 501)
  Curb long.   straight in curb, pinned qty (#4; GT3 #5)

Count scaling (single data point per type): horizontal courses and vertical
counts scale with H and T; curb quantities are pinned to Dane's values
(except GT3 curb verts, which follow floor(l_len/6)+1).  GT3's bottom-mat
counts (22/12) sit above the GT1 count basis -- pinned via mat_qty_add.
Open items tracked in docs/gt_inlet_dane_review.md.  GT4 pending Dane.
"""

from __future__ import annotations
import math
from vistadetail.engine.hooks import bend_reduce
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, Params, fmt_inches

# ---------------------------------------------------------------------------
# Constants (D72D plan geometry)
# ---------------------------------------------------------------------------
_GT_L_INT: float = 76.75     # 2'-11 3/8" + 3'-5 3/8" fixed interior length
_CORNER_LEG: float = 12.0    # 1'-0" corner return leg on horizontal U-bars
_VERT_FOOT: float = 12.0     # 1'-0" foot on vertical L-bars
_H_MAX_IN: float = 78.0      # 6'-6" max height (D72D section)

# Per-type constants from Dane's barlists (H=6'-6" nominal).
#   w_int     -- fixed interior width
#   t_nom     -- nominal wall thickness on the plan
#   mat_size  -- bottom mat bar size
#   mat_sp    -- bottom mat spacing
#   vert_ext  -- vertical leg extension past H (into bottom slab; pinned to
#                Dane's lengths -- 6'-8" / 6'-11" / 6'-9" at H=6'-6")
#   vert_qty_add -- additive on round(perim/6) (GT1/GT2 +2; GT3 +1, Dane 39)
#   mat_qty_add  -- (short, long) additive on the GT1/GT2 count basis
#                   (GT3 pinned +4/+5 to hit Dane's 22/12 -- ASSUMPTION,
#                   likely the depression-apron slab; see review doc)
#   curb pinned rows -- see _gt_curb()
_GT_CFG: dict[str, dict] = {
    "GT1": dict(w_int=24.0, t_nom=6.0, mat_size="#5", mat_sp=5.0, vert_ext=2.0,
                vert_mk="500", curb_mk="503",
                curb_qty=50, curb_size="#5", curb_long_qty=4,
                # LEFT AS TRANSCRIBED -- do not "fix" without the sheet.
                # Investigated 2026-11-01: every other type 2 U the engine
                # emits is symmetrical, A = G, with the crosspiece in B
                # (headwall and wingwall spreaders, box-culvert well
                # spreaders, both cage rack braces -- 8 rows, no exceptions),
                # and Dane described this bar as a "symmetrical U", which
                # would make it 0'-6" | 3'-0" | 0'-6". But the letter order
                # below is what TestGTInletDaneBarlists locks to his hand
                # barlist (Job 1679817), and neither that barlist nor the
                # D72D sheet is on disk to say which column held the 3'-0".
                # Changing it would mean editing the lock on his list to
                # match an inference, so it stays as written and carries the
                # question in review instead.
                curb_legs=(36.0, 6.0, 6.0),       # U: 3'-0" | 0'-6" | 0'-6"
                curb_review=(
                    "GT1 curb U letter order unconfirmed: every other type 2 "
                    "U in the engine is symmetrical (legs in A and G, "
                    "crosspiece in B) and Dane called this one a symmetrical "
                    "U, which would make it 0'-6\" | 3'-0\" | 0'-6\". Written "
                    "here as transcribed (3'-0\" in A). Cut length is the "
                    "same either way; check the D72D sheet or Dane's "
                    "original barlist for the column order")),
    "GT2": dict(w_int=36.0, t_nom=8.0, mat_size="#6", mat_sp=4.0, vert_ext=5.0,
                vert_mk="600", curb_mk="400",
                curb_qty=16, curb_size="#4", curb_long_qty=3,
                curb_legs=(36.0, 19.0)),          # L: 3'-0" | 1'-7" (Type E slope)
    "GT3": dict(w_int=24.0, t_nom=6.0, mat_size="#5", mat_sp=5.0, vert_ext=3.0,
                vert_mk="500", curb_mk="501",
                vert_qty_add=1, mat_qty_add=(4, 5),
                curb_size="#5", curb_long_qty=3, curb_long_size="#5",
                curb_ext=9.0),  # curb vert = extended wall vertical, H + 9"
    # GT4: body is plan-derived (D73D sheet + SB3129 job markups) -- GT2
    # (3'-0" interior, T=8", #6@4 mat); the sheet's "#4 Tot 3 ADD" gives the
    # curb longitudinals.  CURB VERT IS DANE'S (2026-07-26): a short L-bar,
    # NOT the height-scaling extended wall vertical GT3 uses.  Dane gave the
    # tail as 2'-0" standing vertically; A (the leg sitting in the curb) is
    # wall-thickness driven per Waldo -- T + curb_leg_a_add.
    # NOTE: Dane's note said 1'-1" for the curb leg, which does not equal
    # T + 10/11 at any T we run; A follows Waldo's rule (see review doc).
    "GT4": dict(w_int=36.0, t_nom=8.0, mat_size="#6", mat_sp=4.0, vert_ext=5.0,
                curb_size="#5", curb_long_qty=3, curb_long_size="#4",
                curb_leg_a_add=11.0,          # (retired 2026-11-25, see curb_leg_a)
                curb_leg_a=24.0,              # Dane 2026-11-25 (E5): "just make the right angle 2x2'"
                curb_tail_in=24.0),           # B = 2'-0" vertical tail (Dane)
}


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _gt_geometry(p: Params, log: ReasoningLogger, label: str) -> None:
    """Fixed-interior GT geometry.  Stores h_in, t_in, w_len, l_len, n_struct."""
    cfg  = _GT_CFG[label]
    h_in = p.y_dim_ft * 12.0
    t_in = max(cfg["t_nom"], getattr(p, "wall_thick_in", cfg["t_nom"]))
    # Bar length = interior + 2T - 6" (3" clear each end), rounded up to inch
    w_len = math.ceil(cfg["w_int"] + 2.0 * t_in - 6.0)
    l_len = math.ceil(_GT_L_INT + 2.0 * t_in - 6.0)
    n = int(getattr(p, "num_structures", 1)) or 1

    setattr(p, "h_in", h_in)
    setattr(p, "t_in", t_in)
    setattr(p, "w_len", float(w_len))
    setattr(p, "l_len", float(l_len))
    setattr(p, "n_struct", 1)   # rules build PER UNIT; calculator applies n

    log.step(
        f"{label} geometry (fixed interior {fmt_inches(cfg['w_int'])} x "
        f"{fmt_inches(_GT_L_INT)}, tandem grate bays 2'-11 3/8\" + 3'-5 3/8\"): "
        f"H={fmt_inches(h_in)}, T={t_in:.0f}\". Bar lengths = interior + "
        f"2T - 6\"(clr): W-dir {fmt_inches(w_len)}, L-dir {fmt_inches(l_len)}",
        source=f"{label}Geometry",
    )
    log.result("GEOMETRY",
               f"H={fmt_inches(h_in)}, T={t_in:.0f}\", bars "
               f"{fmt_inches(w_len)} x {fmt_inches(l_len)}",
               source=f"{label}Geometry")


def _gt_validate(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Validate a GT inlet (H cap, T range)."""
    cfg = _GT_CFG[label]
    if p.y_dim_ft * 12.0 > _H_MAX_IN + 0.01:
        log.warn(f"{label}: H={p.y_dim_ft:g}ft exceeds the 6'-6\" max for a "
                 f"standard {label} inlet (D72D).", source=f"{label}Validate")
    if p.y_dim_ft < 2.0:
        log.warn(f"{label}: H={p.y_dim_ft:g}ft is below the practical minimum.",
                 source=f"{label}Validate")
    t = getattr(p, "wall_thick_in", cfg["t_nom"])
    if t < cfg["t_nom"]:
        log.warn(f"{label}: T={t:g}\" is below the {cfg['t_nom']:.0f}\" plan "
                 f"nominal for {label}.", source=f"{label}Validate")
    return []


def _gt_bottom_mat(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Bottom mat, straight, each way (GT1 #5@5oc, GT2 #6@4oc)."""
    cfg  = _GT_CFG[label]
    rule = f"rule_{label.lower()}_bottom_mat"
    size, sp = cfg["mat_size"], cfg["mat_sp"]
    # Short bars span W, spaced along the fixed interior length (+1 bar into
    # each end wall); long bars span L, spaced across the W-dir bar length.
    # mat_qty_add: pinned additive to hit Dane's counts (GT3; see review doc).
    add_s, add_l = cfg.get("mat_qty_add", (0, 0))
    qty_short = math.ceil(_GT_L_INT / sp) + 2 + add_s
    qty_long  = math.floor(p.w_len / sp) + 1 + add_l

    log.result("BM1", f"{size} x {qty_short} @ {fmt_inches(p.w_len)}",
               f"Bottom mat @{sp:.0f}oc, spans width", source=f"{label}BottomMat")
    log.result("BM2", f"{size} x {qty_long} @ {fmt_inches(p.l_len)}",
               f"Bottom mat @{sp:.0f}oc, spans length", source=f"{label}BottomMat")
    return [
        BarRow(mark="BM1", size=size, qty=qty_short, length_in=p.w_len,
               shape="Str",
               notes=f"Bottom mat @{sp:.0f}oc, spans width, run along length",
               source_rule=rule),
        BarRow(mark="BM2", size=size, qty=qty_long, length_in=p.l_len,
               shape="Str",
               notes=f"Bottom mat @{sp:.0f}oc, spans length, run along width",
               source_rule=rule),
    ]


def _gt_wall_bars(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Verticals all around + horizontal U-bars both directions (#5 @6oc)."""
    cfg  = _GT_CFG[label]
    rule = f"rule_{label.lower()}_wall_bars"

    # Verticals: L-bar, leg = H + ext (into bottom slab), 1'-0" foot,
    # @6oc around the bar-length perimeter ring (matches Dane: 40 / 46 / 39).
    perim  = 2.0 * (p.w_len + p.l_len)
    qty_v  = int(round(perim / 6.0)) + cfg.get("vert_qty_add", 2)
    leg_v  = p.h_in + cfg["vert_ext"]
    stock_v = leg_v + _VERT_FOOT - bend_reduce("shape_1", "#5")
    mk_note = f" (mk {cfg['vert_mk']})" if "vert_mk" in cfg else ""
    vb = BarRow(mark="VB", size="#5", qty=qty_v, length_in=stock_v, shape="L",
                bend_type="1", leg_a_in=leg_v, leg_b_in=_VERT_FOOT,
                notes=f"Verticals all around @6oc, 1ft foot{mk_note}",
                source_rule=rule)
    log.step(f"{label} verticals #5@6oc: perim={fmt_inches(perim)} -> qty={qty_v}, "
             f"leg=H+{cfg['vert_ext']:.0f}\"={fmt_inches(leg_v)}",
             source=f"{label}WallBars")
    log.result("VB", f"#5 x {qty_v} @ {fmt_inches(stock_v)}",
               "Verticals all around", source=f"{label}WallBars")

    # Horizontals: U-bars with 1'-0" corner legs, both directions,
    # courses = floor(H/6)+2 per wall pair (matches Dane: 30 each at H=6'-6").
    courses = math.floor(p.h_in / 6.0) + 2
    qty_h   = courses * 2
    rows = [vb]
    for mark, mid, wall in (("HW", p.w_len, "width"), ("HL", p.l_len, "length")):
        stock = 2.0 * _CORNER_LEG + mid - bend_reduce("shape_2", "#5")
        rows.append(BarRow(
            mark=mark, size="#5", qty=qty_h, length_in=stock, shape="U",
            bend_type="2", leg_a_in=_CORNER_LEG, leg_b_in=mid,
            leg_g_in=_CORNER_LEG,
            notes=f"Horizontal @6oc, {wall} walls, 1ft corner legs "
                  f"(mk {'501' if mark == 'HW' else '502'})",
            source_rule=rule))
        log.result(mark, f"#5 x {qty_h} @ {fmt_inches(stock)}",
                   f"Horizontal {wall} walls @6oc", source=f"{label}WallBars")
    return rows


def _gt_curb(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Curb verts + longitudinal curb bars.

    GT1/GT2: short bars spliced to the wall verticals, quantities PINNED to
    Dane's barlists (curb config varies by adjacent curb type -- GT1 shows
    Type D, GT2 Type E).  GT3: full-height extended wall verticals (the
    "EXTEND WALL Reinf" callout), leg = H + curb_ext, @6oc along the curb
    wall.  See docs/gt_inlet_dane_review.md.
    """
    cfg  = _GT_CFG[label]
    rule = f"rule_{label.lower()}_curb"

    if "curb_ext" in cfg:   # GT3/GT4: extended wall vertical, L: H+9" | 1'-0"
        leg = p.h_in + cfg["curb_ext"]
        qty = math.floor(p.l_len / 6.0) + 1
        stock = leg + _VERT_FOOT - bend_reduce("shape_1", cfg["curb_size"])
        mk_note = f" (mk {cfg['curb_mk']})" if "curb_mk" in cfg else ""
        cv = BarRow(mark="CV", size=cfg["curb_size"], qty=qty,
                    length_in=stock, shape="L", bend_type="1",
                    leg_a_in=leg, leg_b_in=_VERT_FOOT,
                    notes=f"Curb vert @6oc, extended wall vertical{mk_note}",
                    source_rule=rule)
        cl = BarRow(mark="CL", size=cfg.get("curb_long_size", "#4"),
                    qty=cfg["curb_long_qty"], length_in=p.l_len, shape="Str",
                    notes="Longitudinal in curb", source_rule=rule)
        log.step(f"{label} curb verts = extended wall verticals: "
                 f"leg=H+{cfg['curb_ext']:.0f}\"={fmt_inches(leg)}, "
                 f"qty=floor({fmt_inches(p.l_len)}/6)+1={qty}",
                 source=f"{label}Curb")
        log.result("CV", f"{cv.size} x {cv.qty} @ {fmt_inches(cv.length_in)}",
                   "Curb verts, extended wall verticals", source=f"{label}Curb")
        log.result("CL", f"{cl.size} x {cl.qty} @ {fmt_inches(cl.length_in)}",
                   "Longitudinal in curb", source=f"{label}Curb")
        return [cv, cl]

    if "curb_leg_a_add" in cfg:   # GT4: A = T + add (in curb), B = vert tail
        # Dane 2026-11-25 (E5): a fixed 2'-0" x 2'-0" right angle; the old
        # A = T + 11" (Waldo) stays only if no fixed leg is configured.
        a = cfg.get("curb_leg_a", p.t_in + cfg["curb_leg_a_add"])
        b = cfg["curb_tail_in"]
        qty = math.floor(p.l_len / 6.0) + 1
        stock = a + b - bend_reduce("shape_1", cfg["curb_size"])
        cv = BarRow(mark="CV", size=cfg["curb_size"], qty=qty,
                    length_in=stock, shape="L", bend_type="1",
                    leg_a_in=a, leg_b_in=b,
                    notes="Curb vert @6oc, A leg in curb, vertical tail",
                    source_rule=rule)
        cl = BarRow(mark="CL", size=cfg.get("curb_long_size", "#4"),
                    qty=cfg["curb_long_qty"], length_in=p.l_len, shape="Str",
                    notes="Longitudinal in curb", source_rule=rule)
        log.step(f"{label} curb vert: A = {fmt_inches(a)} (sits in curb; 2'-0\" x 2'-0\" "
                 f"right angle, Dane 2026-11-25), B = {fmt_inches(b)} "
                 f"(vertical tail), qty=floor({fmt_inches(p.l_len)}/6)+1={qty}",
                 source=f"{label}Curb")
        log.result("CV", f"{cv.size} x {cv.qty} @ {fmt_inches(cv.length_in)}",
                   "Curb verts", source=f"{label}Curb")
        log.result("CL", f"{cl.size} x {cl.qty} @ {fmt_inches(cl.length_in)}",
                   "Longitudinal in curb", source=f"{label}Curb")
        return [cv, cl]

    legs = cfg["curb_legs"]

    if len(legs) == 3:      # GT1: U-shape 3'-0" | 0'-6" | 0'-6"
        a, b, g = legs
        stock = a + b + g - bend_reduce("shape_2", cfg["curb_size"])
        cv = BarRow(mark="CV", size=cfg["curb_size"], qty=cfg["curb_qty"],
                    length_in=stock, shape="U", bend_type="2",
                    leg_a_in=a, leg_b_in=b, leg_g_in=g,
                    notes=f"Curb vert @6oc, splice to vertical (mk {cfg['curb_mk']})",
                    review_flag=cfg.get("curb_review", ""),
                    source_rule=rule)
    else:                   # GT2: L-shape 3'-0" | 1'-7" (Type E curb face)
        a, b = legs
        stock = a + b - bend_reduce("shape_1", cfg["curb_size"])
        cv = BarRow(mark="CV", size=cfg["curb_size"], qty=cfg["curb_qty"],
                    length_in=stock, shape="L", bend_type="1",
                    leg_a_in=a, leg_b_in=b,
                    notes=f"Curb vert @6oc, splice to vertical (mk {cfg['curb_mk']})",
                    source_rule=rule)

    cl = BarRow(mark="CL", size=cfg.get("curb_long_size", "#4"),
                qty=cfg["curb_long_qty"],
                length_in=p.l_len, shape="Str",
                notes="Longitudinal in curb", source_rule=rule)

    log.result("CV", f"{cv.size} x {cv.qty} @ {fmt_inches(cv.length_in)}",
               "Curb verts, splice to wall verticals", source=f"{label}Curb")
    log.result("CL", f"{cl.size} x {cl.qty} @ {fmt_inches(cl.length_in)}",
               "Longitudinal in curb", source=f"{label}Curb")
    return [cv, cl]


# ===========================================================================
# GT1  --  2'-0" interior width, T=6" nominal, Type D adjacent curb
# ===========================================================================

# D72D Detail B: "4-#6 x 4'-0" through 7/8" holes in W6 web" at the W6 x 20
# between the tandem grates.  Owner 2026-11-25: "all GTs, we need 4 #6 in
# every single one, just a straight bar 4'-0"".  4 per inlet as the owner
# said (the detail notes "similar opposite end of W6": not doubled here).
_W6_BAR_QTY, _W6_BAR_SIZE, _W6_BAR_LEN = 4, "#6", 48.0


def _gt_w6_bars(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """4-#6 x 4'-0" straight through the W6 web (D72D Detail B)."""
    log.result("W6", f"{_W6_BAR_SIZE} x {_W6_BAR_QTY} @ {fmt_inches(_W6_BAR_LEN)}",
               "Through W6 web, straight (Detail B)", source=f"{label}W6Bars")
    return [BarRow(mark="W6", size=_W6_BAR_SIZE, qty=_W6_BAR_QTY, length_in=_W6_BAR_LEN,
                   shape="Str", notes="4-#6 x 4'-0\" through holes in W6 web (D72D Detail B)",
                   source_rule=f"rule_{label.lower()}_wall_bars")]


def rule_gt1_validate(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Validate GT1 inputs."""
    return _gt_validate(p, log, "GT1")


def rule_gt1_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT1 geometry (fixed 2'-0" x 6'-4 3/4" interior)."""
    _gt_geometry(p, log, "GT1")
    return []


def rule_gt1_bottom_mat(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT1 bottom mat #5 @ 5" each way."""
    return _gt_bottom_mat(p, log, "GT1")


def rule_gt1_wall_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT1 wall bars: #5 verticals + #5 horizontal U-bars @6oc."""
    return _gt_wall_bars(p, log, "GT1") + _gt_w6_bars(p, log, "GT1")


def rule_gt1_curb(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT1 curb: 50 #5 U curb verts + 4 #4 longitudinal."""
    return _gt_curb(p, log, "GT1")


# ===========================================================================
# GT2  --  3'-0" interior width, T=8" nominal, Type E adjacent curb
# ===========================================================================

def rule_gt2_validate(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Validate GT2 inputs."""
    return _gt_validate(p, log, "GT2")


def rule_gt2_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT2 geometry (fixed 3'-0" x 6'-4 3/4" interior)."""
    _gt_geometry(p, log, "GT2")
    return []


def rule_gt2_bottom_mat(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT2 bottom mat #6 @ 4" each way."""
    return _gt_bottom_mat(p, log, "GT2")


def rule_gt2_wall_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT2 wall bars: #5 verticals + #5 horizontal U-bars @6oc."""
    return _gt_wall_bars(p, log, "GT2") + _gt_w6_bars(p, log, "GT2")


def rule_gt2_curb(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT2 curb: 16 #4 L curb verts + 3 #4 longitudinal."""
    return _gt_curb(p, log, "GT2")


# ===========================================================================
# GT3  --  2'-0" interior width, T=6" nominal, gutter flowline depression,
#          curb verts are extended wall verticals (H + 9")
# ===========================================================================

def rule_gt3_validate(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Validate GT3 inputs."""
    return _gt_validate(p, log, "GT3")


def rule_gt3_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT3 geometry (fixed 2'-0" x 6'-4 3/4" interior)."""
    _gt_geometry(p, log, "GT3")
    return []


def rule_gt3_bottom_mat(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT3 bottom mat #5 @ 5" each way (Dane counts 22 / 12)."""
    return _gt_bottom_mat(p, log, "GT3")


def rule_gt3_wall_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT3 wall bars: #5 verticals (H+3") + #5 horizontal U-bars @6oc."""
    return _gt_wall_bars(p, log, "GT3") + _gt_w6_bars(p, log, "GT3")


def rule_gt3_curb(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT3 curb: extended wall verticals (H+9") + 3 #5 longitudinal."""
    return _gt_curb(p, log, "GT3")


# ===========================================================================
# GT4  --  3'-0" interior width, T=8" nominal, tandem Type 24 grates,
#          gutter flowline depression, curb verts are extended wall
#          verticals.  Plan-derived (D73D + SB3129 job markups); no Dane
#          barlist yet -- vert_ext / curb_ext carried from GT2 / GT3.
# ===========================================================================

def rule_gt4_validate(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Validate GT4 inputs."""
    return _gt_validate(p, log, "GT4")


def rule_gt4_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT4 geometry (fixed 3'-0" x 6'-4 3/4" interior)."""
    _gt_geometry(p, log, "GT4")
    return []


def rule_gt4_bottom_mat(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT4 bottom mat #6 @ 4" each way."""
    return _gt_bottom_mat(p, log, "GT4")


def rule_gt4_wall_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT4 wall bars: #5 verticals (H+5") + #5 horizontal U-bars @6oc."""
    return _gt_wall_bars(p, log, "GT4") + _gt_w6_bars(p, log, "GT4")


def rule_gt4_curb(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GT4 curb: extended wall verticals (H+9") + 3 #4 longitudinal
    (D73D Section E-E "#4 Tot 3 ADD" at the gutter depression)."""
    return _gt_curb(p, log, "GT4")
