"""
Rule functions for Caltrans CIP Drainage Inlets Type GO / GDO (D72E).

Built from Dane Rios's hand barlists (both emailed 2026-07-26, Job 1679817,
For: Greg Flores, dated 7-17-26).  Dane: "both units are able to go above 8ft
if needed.  For 8ft and below for vert height, GO has Horiz #4 @9oc and Verts
#4 @6oc.  GDO horiz #4 @6oc and verts #4 @6oc."

Sheet: D72E "CIP DRAINAGE INLETS - TYPES GO AND GDO" (2025 book, PDF p232).
The precast twins live on D73E; these templates model the CIP family, same
call the G1/G3/G5 and GT rebuilds made.

Fixed geometry (D72E plan):
  Interior length L = 2'-11 3/8" = 35.375"  (grate direction, Type 24 grate --
  identical on both units)
  Interior width  W = 2'-8" (GO) / 4'-9" (GDO)
Variables:
  H  -- inlet height, grate to flowline
  T  -- wall thickness (6" standard on both of Dane's lists)

Bar lengths = interior + 2T - 6" (3" clear each end), rounded up to the inch --
the same form the GT family confirmed.  Both lists check out exactly at T=6":
  GO   32 + 12 - 6 = 38 = 3'-2";  ceil(35.375 + 12 - 6) = 42 = 3'-6"
  GDO  57 + 12 - 6 = 63 = 5'-3";  same 3'-6" in the grate direction

Bar set (reproduces Dane's barlists at H=6'-6", T=6"):
  Bottom mat    #6 @4oc, straight, each way
  Verticals     #4 @6oc L-bars all around, 1'-0" foot, leg = H + 5" (mk 400)
  Horiz top 2ft #5 @6oc U-bars, 1'-0" corner legs (mk 501/502)
  Horiz below   #4 U-bars, 1'-0" corner legs -- GO @9oc, GDO @6oc (mk 401/402)

The count rules are the GT family's, and they reproduce Dane exactly on every
line EXCEPT the GDO below-top horizontals -- see `_GDO_BELOW_TOP_NOTE` and
docs/go_inlet_dane_review.md.
"""

from __future__ import annotations
import math
from vistadetail.engine.hooks import bend_reduce
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, Params, fmt_inches

# ---------------------------------------------------------------------------
# Constants (D72E plan geometry)
# ---------------------------------------------------------------------------
_GO_L_INT: float = 35.375    # 2'-11 3/8" grate-direction interior, both units
_CORNER_LEG: float = 12.0    # 1'-0" corner return on the horizontal U-bars
_VERT_FOOT: float = 12.0     # 1'-0" foot on the vertical L-bars
_TOP_ZONE_IN: float = 24.0   # "TOP 2'-0" Min" band carrying the heavier #5s
_H_CONFIRMED_FT: float = 8.0  # Dane confirmed the schedule at/below 8'-0"

_GDO_BELOW_TOP_NOTE = (
    "GDO below-top horiz qty follows the stated @6oc; the reference sheet "
    "prints 14, the same as GO's @9oc count -- likely not updated when the "
    "spacing changed. Pending confirmation"
)

#   w_int      -- fixed interior width
#   t_nom      -- nominal wall thickness on the plan
#   below_sp   -- below-top horizontal spacing (the one real GO/GDO difference)
_GO_CFG: dict[str, dict] = {
    "GO":  dict(w_int=32.0, t_nom=6.0, below_sp=9.0),   # 2'-8" interior
    "GDO": dict(w_int=57.0, t_nom=6.0, below_sp=6.0),   # 4'-9" interior
}

_MAT_SIZE, _MAT_SP = "#6", 4.0     # bottom mat, both units
_VERT_SIZE, _VERT_SP = "#4", 6.0   # verticals all around, both units
_VERT_EXT = 5.0                    # leg = H + 5" (6'-11" at H=6'-6")
_TOP_SIZE, _TOP_SP = "#5", 6.0     # top 2'-0" horizontals
_BELOW_SIZE = "#4"                 # below-top horizontals


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _interior_in(p: Params, field: str, plan_in: float) -> float:
    """An entered interior (ft) in inches, else the plan's."""
    v = getattr(p, field, None)
    return plan_in if v in (None, "") else float(v) * 12.0


def _go_geometry(p: Params, log: ReasoningLogger, label: str) -> None:
    """Fixed-interior GO/GDO geometry.  Stores h_in, t_in, w_len, l_len."""
    cfg  = _GO_CFG[label]
    h_in = p.y_dim_ft * 12.0
    t_in = max(cfg["t_nom"], getattr(p, "wall_thick_in", cfg["t_nom"]))
    # Owner 2026-11-25: the interior can be edited ("they went 4'-0" instead
    # of 4'-9" and still use the GDO").  The plan interior is the default;
    # the GO/GDO bar schedule is kept and a changed interior is warned.
    w_int = _interior_in(p, "int_width_ft", cfg["w_int"])
    l_int = _interior_in(p, "int_length_ft", _GO_L_INT)
    w_len = math.ceil(w_int + 2.0 * t_in - 6.0)
    l_len = math.ceil(l_int + 2.0 * t_in - 6.0)
    setattr(p, "w_int_in", w_int)
    setattr(p, "l_int_in", l_int)
    if abs(w_int - cfg["w_int"]) > 0.01 or abs(l_int - _GO_L_INT) > 0.01:
        log.warn(f"{label}: interior {fmt_inches(w_int)} x {fmt_inches(l_int)} is not "
                 f"the D72E {fmt_inches(cfg['w_int'])} x {fmt_inches(_GO_L_INT)}. "
                 f"The {label} bar schedule is kept; lengths and counts follow the "
                 f"entered interior.", source=f"{label}Geometry")

    setattr(p, "h_in", h_in)
    setattr(p, "t_in", t_in)
    setattr(p, "w_len", float(w_len))
    setattr(p, "l_len", float(l_len))
    setattr(p, "n_struct", 1)   # rules build PER UNIT; calculator applies n

    log.step(
        f"{label} geometry (interior {fmt_inches(w_int)} x "
        f"{fmt_inches(l_int)}, Type 24 grate): H={fmt_inches(h_in)}, "
        f"T={t_in:.0f}\". Bar lengths = interior + 2T - 6\"(clr): "
        f"W-dir {fmt_inches(w_len)}, L-dir {fmt_inches(l_len)}",
        source=f"{label}Geometry",
    )
    log.result("GEOMETRY",
               f"H={fmt_inches(h_in)}, T={t_in:.0f}\", bars "
               f"{fmt_inches(w_len)} x {fmt_inches(l_len)}",
               source=f"{label}Geometry")


def _go_validate(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Validate a GO/GDO inlet (height band, T floor)."""
    cfg = _GO_CFG[label]
    if p.y_dim_ft > _H_CONFIRMED_FT + 0.01:
        log.warn(
            f"{label}: H={p.y_dim_ft:g}ft is above 8'-0\". Dane confirmed these "
            f"units go taller, but the bar schedule (verts @6oc, below-top "
            f"horiz @{cfg['below_sp']:.0f}oc) is only confirmed at 8'-0\" and "
            f"below -- check the spacing for a taller inlet.",
            source=f"{label}Validate")
    if p.y_dim_ft < 2.0:
        log.warn(f"{label}: H={p.y_dim_ft:g}ft is below the practical minimum.",
                 source=f"{label}Validate")
    t = getattr(p, "wall_thick_in", cfg["t_nom"])
    if t < cfg["t_nom"]:
        log.warn(f"{label}: T={t:g}\" is below the {cfg['t_nom']:.0f}\" plan "
                 f"nominal.", source=f"{label}Validate")
    return []


def _go_bottom_mat(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Bottom mat #6 @4oc, straight, each way.

    One rule for every box inlet (owner 2026-11-26, D1): bars 3" clear of
    each outside face, count = floor(crossing bar length / spacing) + 1.
    Same 11/10 (GO) and 11/16 (GDO) as Dane's sheets; the old
    ceil(L_int/4)+2 form only agreed at the plan interior."""
    rule = f"rule_{label.lower()}_bottom_mat"
    qty_short = math.floor(p.l_len / _MAT_SP + 1e-9) + 1
    qty_long  = math.floor(p.w_len / _MAT_SP + 1e-9) + 1

    log.step(
        f"{label} bottom mat @{_MAT_SP:.0f}oc (one rule, 3\" clr each side): "
        f"spans-width qty = floor({fmt_inches(p.l_len)}/{_MAT_SP:.0f})+1 = {qty_short}; "
        f"spans-length qty = floor({fmt_inches(p.w_len)}/{_MAT_SP:.0f})+1 = {qty_long}",
        source=f"{label}BottomMat")
    log.result("BM1", f"{_MAT_SIZE} x {qty_short} @ {fmt_inches(p.w_len)}",
               "Bottom mat, spans width", source=f"{label}BottomMat")
    log.result("BM2", f"{_MAT_SIZE} x {qty_long} @ {fmt_inches(p.l_len)}",
               "Bottom mat, spans length", source=f"{label}BottomMat")
    return [
        BarRow(mark="BM1", size=_MAT_SIZE, qty=qty_short, length_in=p.w_len,
               shape="Str",
               notes=f"Bottom mat @{_MAT_SP:.0f}oc, spans width, run along length",
               source_rule=rule),
        BarRow(mark="BM2", size=_MAT_SIZE, qty=qty_long, length_in=p.l_len,
               shape="Str",
               notes=f"Bottom mat @{_MAT_SP:.0f}oc, spans length, run along width",
               source_rule=rule),
    ]


def _go_verticals(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Verticals #4 @6oc all around, L-bar, 1'-0" foot (Dane mk 400)."""
    rule = f"rule_{label.lower()}_verticals"
    perim = 2.0 * (p.w_len + p.l_len)
    qty   = int(round(perim / _VERT_SP)) + 2
    leg   = p.h_in + _VERT_EXT
    stock = leg + _VERT_FOOT - bend_reduce("shape_1", _VERT_SIZE)

    log.step(
        f"{label} verticals {_VERT_SIZE}@{_VERT_SP:.0f}oc: perim="
        f"{fmt_inches(perim)} -> qty=round(perim/{_VERT_SP:.0f})+2={qty}, "
        f"leg=H+{_VERT_EXT:.0f}\"={fmt_inches(leg)}",
        source=f"{label}Verticals")
    log.result("VB", f"{_VERT_SIZE} x {qty} @ {fmt_inches(stock)}",
               "Verticals all around", source=f"{label}Verticals")
    return [BarRow(
        mark="VB", size=_VERT_SIZE, qty=qty, length_in=stock, shape="L",
        bend_type="1", leg_a_in=leg, leg_b_in=_VERT_FOOT,
        notes=f"Verticals all around @{_VERT_SP:.0f}oc, 1ft foot (mk 400)",
        source_rule=rule)]


def _go_horizontals(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Two-tier horizontals: #5 @6oc through the top 2'-0", #4 below."""
    cfg      = _GO_CFG[label]
    rule     = f"rule_{label.lower()}_horizontals"
    below_sp = cfg["below_sp"]
    rows: list[BarRow] = []

    # Top 2'-0" band: courses = zone / spacing, per wall pair (Dane: 8 each).
    top_courses = int(_TOP_ZONE_IN // _TOP_SP)
    qty_top     = top_courses * 2
    log.step(
        f"{label} top-{_TOP_ZONE_IN:.0f}\" horiz {_TOP_SIZE}@{_TOP_SP:.0f}oc: "
        f"{top_courses} courses x 2 walls = {qty_top} per direction",
        source=f"{label}Horizontals")

    # Below the top band: courses = floor(below_run / sp) + 1, per wall pair.
    below_run   = max(p.h_in - _TOP_ZONE_IN, 0.0)
    below_crs   = int(math.floor(below_run / below_sp)) + 1
    qty_below   = below_crs * 2
    log.step(
        f"{label} below-top horiz {_BELOW_SIZE}@{below_sp:.0f}oc: run="
        f"{fmt_inches(below_run)} -> floor({below_run:.0f}/{below_sp:.0f})+1"
        f"={below_crs} courses x 2 walls = {qty_below} per direction",
        source=f"{label}Horizontals")

    flag = _GDO_BELOW_TOP_NOTE if label == "GDO" else ""
    for mark, mid, wall, mk_top, mk_bel in (
            ("HW", p.w_len, "width",  "501", "401"),
            ("HL", p.l_len, "length", "502", "402")):
        top_stock = 2.0 * _CORNER_LEG + mid - bend_reduce("shape_2", _TOP_SIZE)
        bel_stock = 2.0 * _CORNER_LEG + mid - bend_reduce("shape_2", _BELOW_SIZE)
        rows.append(BarRow(
            mark=f"{mark}T", size=_TOP_SIZE, qty=qty_top, length_in=top_stock,
            shape="U", bend_type="2", leg_a_in=_CORNER_LEG, leg_b_in=mid,
            leg_g_in=_CORNER_LEG,
            notes=f"Horizontal top 2ft @{_TOP_SP:.0f}oc, {wall} walls, "
                  f"1ft corner legs (mk {mk_top})",
            source_rule=rule))
        rows.append(BarRow(
            mark=f"{mark}B", size=_BELOW_SIZE, qty=qty_below,
            length_in=bel_stock, shape="U", bend_type="2",
            leg_a_in=_CORNER_LEG, leg_b_in=mid, leg_g_in=_CORNER_LEG,
            notes=f"Horizontal below top 2ft @{below_sp:.0f}oc, {wall} walls, "
                  f"1ft corner legs (mk {mk_bel})",
            source_rule=rule, review_flag=flag))
        log.result(f"{mark}T", f"{_TOP_SIZE} x {qty_top} @ {fmt_inches(top_stock)}",
                   f"Top 2ft horiz, {wall} walls", source=f"{label}Horizontals")
        log.result(f"{mark}B", f"{_BELOW_SIZE} x {qty_below} @ {fmt_inches(bel_stock)}",
                   f"Below-top horiz, {wall} walls", source=f"{label}Horizontals")
    return rows


# ===========================================================================
# GO  --  2'-8" interior width, below-top horizontals @9oc
# ===========================================================================

def rule_go_validate(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Validate GO inputs."""
    return _go_validate(p, log, "GO")


def rule_go_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GO geometry (fixed 2'-8" x 2'-11 3/8" interior)."""
    _go_geometry(p, log, "GO")
    return []


def rule_go_bottom_mat(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GO bottom mat #6 @ 4" each way."""
    return _go_bottom_mat(p, log, "GO")


def rule_go_verticals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GO verticals #4 @6oc all around."""
    return _go_verticals(p, log, "GO")


def rule_go_horizontals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GO horizontals: #5 @6oc top 2ft, #4 @9oc below."""
    return _go_horizontals(p, log, "GO")


# ===========================================================================
# GDO  --  4'-9" interior width, below-top horizontals @6oc
# ===========================================================================

def rule_gdo_validate(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Validate GDO inputs."""
    return _go_validate(p, log, "GDO")


def rule_gdo_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GDO geometry (fixed 4'-9" x 2'-11 3/8" interior)."""
    _go_geometry(p, log, "GDO")
    return []


def rule_gdo_bottom_mat(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GDO bottom mat #6 @ 4" each way."""
    return _go_bottom_mat(p, log, "GDO")


def rule_gdo_verticals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GDO verticals #4 @6oc all around."""
    return _go_verticals(p, log, "GDO")


def rule_gdo_horizontals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GDO horizontals: #5 @6oc top 2ft, #4 @6oc below."""
    return _go_horizontals(p, log, "GDO")
