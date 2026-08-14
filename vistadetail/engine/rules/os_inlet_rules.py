"""
Rule functions for Caltrans CIP Drainage Inlet Type OS (D72A).

Built from Dane Rios's hand barlist emailed 2026-07-27 (Job 1679817, For:
Greg Flores, dated 7-17-26).  NOTE: that sheet's title block reads "GDO" --
it was copied from the GDO sheet -- but the plan view and Dane's email both
say TYPE OS, and the dimensions are the OS ones.  Do not confuse it with the
real GDO template (D72E, 4'-9" interior).

Sheet: D72A "CIP DRAINAGE INLETS - TYPES OS, OL AND GOL" (2025 book, PDF
page 228).  The precast twins are on D73A.  OL and GOL are not built yet.

THE HEIGHT QUIRK (Dane 2026-07-27: "these are funky because the height
doesnt correlate on one side.  We should have a question for what is the
distance from top of footing to top of box"):

  The stated H (grate to flowline) does NOT drive the cage.  On his sheet
  H = 6'-6", yet the verticals are 7'-3" and the below-top horizontals count
  18 -- neither reachable from H.  Both fall out of a BOX HEIGHT of 7'-6"
  measured top-of-footing to top-of-box:

      vertical leg   = 90" - 3" clear      = 87" = 7'-3"   (his number)
      below-top qty  = floor((90 - 24)/8)+1 = 9 courses
                       x 2 walls            = 18           (his number)

  The extra foot is the variable gutter depression (Section A-A shows
  7" Max Var over 6" Max).  `box_height_ft` is therefore a real input,
  defaulting to 7'-6" so Dane's sheet reproduces; H stays a separate input
  because it is what the plan calls out.  ASSUMPTION until he confirms --
  see docs/os_inlet_dane_review.md.

Fixed geometry (D72A plan):
  Interior 3'-0" (width) x 3'-6" (length), Type A or B adjacent curb.
Bar lengths = interior + 2T - 6" (3" clear each end), the form the GT and
GO/GDO families already confirmed: at T=6" this gives 3'-6" and 4'-0",
matching his sheet.

Bar set:
  Bottom mat    #5 @6oc, straight, each way
  Verticals     #4 @6oc L-bars all around, 1'-0" foot (mk 400)
  Horiz top 2ft #5 @6oc U-bars, 1'-0" corner legs (mk 501/502)
  Horiz below   #4 @8oc U-bars, 1'-0" corner legs (mk 401/402)

The bottom-mat count basis differs from GO/GDO -- see the review doc.
"""

from __future__ import annotations
import math
from vistadetail.engine.hooks import bend_reduce
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, Params, fmt_inches

# ---------------------------------------------------------------------------
# Constants (D72A plan geometry)
# ---------------------------------------------------------------------------
_OS_W_INT: float = 36.0      # 3'-0" interior width
_OS_L_INT: float = 42.0      # 3'-6" interior length
_T_NOM: float = 6.0
_CORNER_LEG: float = 12.0    # 1'-0" corner return on the horizontal U-bars
_VERT_FOOT: float = 12.0     # 1'-0" foot on the vertical L-bars
_VERT_TOP_CLEAR: float = 3.0  # verticals stop 3" below top of box
_TOP_ZONE_IN: float = 24.0   # "TOP 2'-0" Min" band carrying the heavier #5s

_MAT_SIZE, _MAT_SP = "#5", 6.0
_VERT_SIZE, _VERT_SP = "#4", 6.0
_TOP_SIZE, _TOP_SP = "#5", 6.0
_BELOW_SIZE, _BELOW_SP = "#4", 8.0

_BOX_H_REVIEW = (
    "box height (top of footing to top of box) drives the verticals and the "
    "below-top count; the 7'-6\" default is inferred from the reference "
    "barlist, not stated -- pending confirmation"
)
_MAT_REVIEW = (
    "OS bottom-mat count = floor(interior/spacing)+1, a different basis from "
    "the GO/GDO sheets (ceil+2) on the same job -- pending confirmation"
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _os_box_h_in(p: Params) -> float:
    """Top of footing to top of box, in inches (the dimension that governs)."""
    return float(getattr(p, "box_height_ft", 7.5)) * 12.0


def rule_os_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Fixed-interior OS geometry.  Stores h_in, box_h, t_in, w_len, l_len."""
    h_in  = p.y_dim_ft * 12.0
    box_h = _os_box_h_in(p)
    t_in  = max(_T_NOM, getattr(p, "wall_thick_in", _T_NOM))
    w_len = math.ceil(_OS_W_INT + 2.0 * t_in - 6.0)
    l_len = math.ceil(_OS_L_INT + 2.0 * t_in - 6.0)

    setattr(p, "h_in", h_in)
    setattr(p, "box_h", box_h)
    setattr(p, "t_in", t_in)
    setattr(p, "w_len", float(w_len))
    setattr(p, "l_len", float(l_len))
    setattr(p, "n_struct", 1)   # rules build PER UNIT; calculator applies n

    log.step(
        f"OS geometry (fixed interior {fmt_inches(_OS_W_INT)} x "
        f"{fmt_inches(_OS_L_INT)}): H={fmt_inches(h_in)} (grate to flowline), "
        f"box height={fmt_inches(box_h)} (top of footing to top of box), "
        f"T={t_in:.0f}\". Bar lengths = interior + 2T - 6\"(clr): "
        f"{fmt_inches(w_len)} x {fmt_inches(l_len)}",
        detail="the box height governs the cage, NOT H — Dane 2026-07-27",
        source="OSGeometry",
    )
    log.result("GEOMETRY",
               f"H={fmt_inches(h_in)}, box={fmt_inches(box_h)}, "
               f"bars {fmt_inches(w_len)} x {fmt_inches(l_len)}",
               source="OSGeometry")
    return []


def rule_os_validate(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Validate OS inputs (box height vs H, wall thickness)."""
    h_in, box_h = p.y_dim_ft * 12.0, _os_box_h_in(p)
    if box_h < h_in - 0.01:
        log.warn(
            f"OS: box height {fmt_inches(box_h)} is less than H "
            f"{fmt_inches(h_in)}. The box measured top of footing to top of "
            f"box should be at least H — check both dimensions.",
            source="OSValidate")
    elif box_h > h_in + 24.0:
        log.warn(
            f"OS: box height {fmt_inches(box_h)} is more than 2'-0\" above H "
            f"{fmt_inches(h_in)}. Dane's sheet runs 1'-0\" of gutter "
            f"depression — confirm the extra depth is intended.",
            source="OSValidate")
    t = getattr(p, "wall_thick_in", _T_NOM)
    if t < _T_NOM:
        log.warn(f"OS: T={t:g}\" is below the {_T_NOM:.0f}\" plan nominal.",
                 source="OSValidate")
    return []


def rule_os_bottom_mat(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Bottom mat #5 @6oc, straight, each way.

    Each direction's count is set by the PERPENDICULAR interior:
    floor(interior / spacing) + 1.  Reproduces Dane's 8 and 7.
    """
    rule = "rule_os_bottom_mat"
    qty_w = math.floor(_OS_L_INT / _MAT_SP) + 1   # bars spanning the width
    qty_l = math.floor(_OS_W_INT / _MAT_SP) + 1   # bars spanning the length

    log.step(
        f"OS bottom mat @{_MAT_SP:.0f}oc: spans-width qty = "
        f"floor({_OS_L_INT:.0f}/{_MAT_SP:.0f})+1 = {qty_w}; spans-length qty = "
        f"floor({_OS_W_INT:.0f}/{_MAT_SP:.0f})+1 = {qty_l}",
        detail="count from the perpendicular interior — differs from GO/GDO",
        source="OSBottomMat")
    log.result("BM1", f"{_MAT_SIZE} x {qty_w} @ {fmt_inches(p.w_len)}",
               "Bottom mat, spans width", source="OSBottomMat")
    log.result("BM2", f"{_MAT_SIZE} x {qty_l} @ {fmt_inches(p.l_len)}",
               "Bottom mat, spans length", source="OSBottomMat")
    return [
        BarRow(mark="BM1", size=_MAT_SIZE, qty=qty_w, length_in=p.w_len,
               shape="Str",
               notes=f"Bottom mat @{_MAT_SP:.0f}oc, spans width, run along length",
               source_rule=rule, review_flag=_MAT_REVIEW),
        BarRow(mark="BM2", size=_MAT_SIZE, qty=qty_l, length_in=p.l_len,
               shape="Str",
               notes=f"Bottom mat @{_MAT_SP:.0f}oc, spans length, run along width",
               source_rule=rule, review_flag=_MAT_REVIEW),
    ]


def rule_os_verticals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Verticals #4 @6oc all around, L-bar, 1'-0" foot (Dane mk 400).

    Leg is driven by the BOX height, not H: box_h - 3" clear at the top.
    """
    rule  = "rule_os_verticals"
    perim = 2.0 * (p.w_len + p.l_len)
    qty   = int(round(perim / _VERT_SP)) + 2
    leg   = p.box_h - _VERT_TOP_CLEAR
    stock = leg + _VERT_FOOT - bend_reduce("shape_1", _VERT_SIZE)

    log.step(
        f"OS verticals {_VERT_SIZE}@{_VERT_SP:.0f}oc: perim={fmt_inches(perim)} "
        f"-> qty=round(perim/{_VERT_SP:.0f})+2={qty}; leg = box height "
        f"{fmt_inches(p.box_h)} - {_VERT_TOP_CLEAR:.0f}\"(clr) = {fmt_inches(leg)}",
        detail="leg follows the box height, not H — Dane 2026-07-27",
        source="OSVerticals")
    log.result("VB", f"{_VERT_SIZE} x {qty} @ {fmt_inches(stock)}",
               "Verticals all around", source="OSVerticals")
    return [BarRow(
        mark="VB", size=_VERT_SIZE, qty=qty, length_in=stock, shape="L",
        bend_type="1", leg_a_in=leg, leg_b_in=_VERT_FOOT,
        notes=f"Verticals all around @{_VERT_SP:.0f}oc, 1ft foot, "
              f"leg = box({fmt_inches(p.box_h)}) - 3\"(clr) (mk 400)",
        source_rule=rule, review_flag=_BOX_H_REVIEW)]


def rule_os_horizontals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Two-tier horizontals: #5 @6oc through the top 2'-0", #4 @8oc below.

    The below-top run is measured down the BOX height, not H.
    """
    rule = "rule_os_horizontals"
    rows: list[BarRow] = []

    top_courses = int(_TOP_ZONE_IN // _TOP_SP)
    qty_top     = top_courses * 2
    log.step(
        f"OS top-{_TOP_ZONE_IN:.0f}\" horiz {_TOP_SIZE}@{_TOP_SP:.0f}oc: "
        f"{top_courses} courses x 2 walls = {qty_top} per direction",
        source="OSHorizontals")

    below_run = max(p.box_h - _TOP_ZONE_IN, 0.0)
    below_crs = int(math.floor(below_run / _BELOW_SP)) + 1
    qty_below = below_crs * 2
    log.step(
        f"OS below-top horiz {_BELOW_SIZE}@{_BELOW_SP:.0f}oc: run = box "
        f"{fmt_inches(p.box_h)} - {_TOP_ZONE_IN:.0f}\" = {fmt_inches(below_run)} "
        f"-> floor({below_run:.0f}/{_BELOW_SP:.0f})+1 = {below_crs} courses "
        f"x 2 walls = {qty_below} per direction",
        detail="run measured down the box height, not H",
        source="OSHorizontals")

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
            notes=f"Horizontal below top 2ft @{_BELOW_SP:.0f}oc, {wall} walls, "
                  f"1ft corner legs (mk {mk_bel})",
            source_rule=rule, review_flag=_BOX_H_REVIEW))
        log.result(f"{mark}T", f"{_TOP_SIZE} x {qty_top} @ {fmt_inches(top_stock)}",
                   f"Top 2ft horiz, {wall} walls", source="OSHorizontals")
        log.result(f"{mark}B", f"{_BELOW_SIZE} x {qty_below} @ {fmt_inches(bel_stock)}",
                   f"Below-top horiz, {wall} walls", source="OSHorizontals")
    return rows
