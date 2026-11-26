"""
Rule functions for Caltrans CIP Drainage Inlets Type OL / GOL (D72A).

*** PLAN-DERIVED — NO DANE BARLIST YET. ***
Every quantity here comes from the D72A sheet plus Table C (D72G), not from a
hand barlist.  Treat the counts as best-effort until Dane sends OL and GOL
lists; the GT4 precedent says he will correct details.  All rows are
review-flagged.  See docs/ol_gol_inlet_dane_review.md.

Sheet: D72A "CIP DRAINAGE INLETS - TYPES OS, OL AND GOL" (2025 book, PDF
page 228).  Precast twins on D73A.

SHAPE OF THESE UNITS -- a box plus a long extension:

  Both are the OS box with a channel extension running off one side.  The
  extension length L is a DISCRETE plan choice:
      OL  : L = 7', 10', 14' or 21'
      GOL : L = 7' or 10'          (adds a Type 24 grate)

  Wall thickness follows L, annotated directly on Sections B-B/D-D/E-E/F-F:
      T = 6" when L = 7'      T = 9" when L > 7'
  (Note 1 also points at D72G for T; where the two disagree we warn.)

  Box interior:  OL  3'-0" x 3'-6"      -- Section D-D is dimensionally
                                           identical to OS's Section A-A
                 GOL 4'-6" x 2'-11 3/8" -- 4'-6" across (Section E-E), 2'-11 3/8"
                                           along the curb (Type 24 grate)
  Extension interior: 2'-0" wide, depth "Var" (2'-0" Min on Sections B-B/C-C)

WALL STEEL comes from Table C (D72G), which is already stored in
web/caltrans_tables.py.  That table is trustworthy here: its OS, GO and GDO
rows predict Dane's three hand barlists exactly (OS #4@8 horiz + #4@6 vert,
GO #4@9 + #4@6, GDO #4@6 + #4@6 -- all confirmed).  The rows are duplicated
below because the engine must not import from web/.

      OL   H <= 8':  horiz #4 @6, vert #4 @6     (T 6")
           H >  8':  horiz #5 @6, vert #6 @4.5   (T 11")
      GOL  H <= 8':  horiz #5 @6, vert #5 @8     (T 6")
           H >  8':  horiz #6 @5, vert #6 @4.5   (T 11")

THE HEIGHT QUIRK carries over from OS: the cage follows the BOX height (top
of footing to top of box), not H.  Same input, same default, same reasoning
-- see os_inlet_rules.py and docs/os_inlet_dane_review.md.

Bar set:
  Box     bottom mat #5 @6oc each way; verticals per Table C, L-bar with a
          1'-0" foot; horizontals #5 @6oc through the top 2'-0" then per
          Table C below
  Ext     channel U-bars #5 @5oc along L; top slab #4 @10oc each way;
          longitudinals #5 @5oc running L plus a 15" lap into the box
          (Note 5: "Extend all horizontal bars from inlet extensions into
          adjacent concrete elements of main inlet box a minimum of 15"")
"""

from __future__ import annotations
import math
from vistadetail.engine.hooks import bend_reduce
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, Params, fmt_inches

# ---------------------------------------------------------------------------
# Constants (D72A plan geometry)
# ---------------------------------------------------------------------------
_BOX_W_INT: float = 36.0        # 3'-0" box interior, both types
_OL_BOX_L_INT: float = 42.0     # 3'-6" (Section D-D, matches OS)
# GOL box = the D72A plan (owner 2026-11-26): 2'-11 3/8" along the curb (Plan
# Type GOL, Section C-C) x 4'-6" across (Section E-E).  Dane's 11-25 note
# "3'-6" by 2'-10"" matches neither (2'-10" is the OS cover opening, 3'-6" the
# OL inside length); it is open with him (D8).  Before 11-25 the engine used
# 3'-0" across, which was not the plan either.
_GOL_BOX_W_INT: float = 54.0    # 4'-6" across (Section E-E)
_GOL_BOX_L_INT: float = 35.375  # 2'-11 3/8" along the curb, Type 24 grate
_EXT_W_INT: float = 24.0        # 2'-0" extension interior width
_CORNER_LEG: float = 12.0       # 1'-0" corner return on horizontal U-bars
_VERT_FOOT: float = 12.0        # 1'-0" foot on vertical L-bars
_VERT_TOP_CLEAR: float = 3.0    # verticals stop 3" below top of box
_TOP_ZONE_IN: float = 24.0      # "TOP 2'-0" Min ALL AROUND #5 @ 6"
_TOP_SIZE, _TOP_SP = "#5", 6.0
_MAT_SIZE, _MAT_SP = "#5", 6.0  # box bottom mat (Sections A-A / D-D / E-E)
_EXT_WALL_SIZE, _EXT_WALL_SP = "#5", 5.0    # extension walls, "#5 @ 5"
_EXT_SLAB_SIZE, _EXT_SLAB_SP = "#4", 10.0   # extension top slab, "#4 @ 10"
_EXT_LAP_IN: float = 15.0       # Note 5 minimum extension into the box

# Table C (D72G) rows, mirrored from web/caltrans_tables.py — see docstring.
#   (horiz_size, horiz_sp, vert_size, vert_sp, T_in)
_TABLE_C: dict[str, dict[str, tuple]] = {
    "OL":  {"low": ("#4", 6.0, "#4", 6.0, 6),
            "high": ("#5", 6.0, "#6", 4.5, 11)},
    "GOL": {"low": ("#5", 6.0, "#5", 8.0, 6),
            "high": ("#6", 5.0, "#6", 4.5, 11)},
}

#   cage_basis  -- "H" (OL, proven by the 7-31 reference barlist) or "box"
#                  (GOL, still carrying the OS box-height model)
#   vert_ext    -- vertical leg = basis + this
_CFG: dict[str, dict] = {
    "OL":  dict(box_l_int=_OL_BOX_L_INT,  lengths=(7.0, 10.0, 14.0, 21.0),
                cage_basis="H", vert_ext=11.0, mat_size="#5", mat_sp=5.0,
                verified=True),
    "GOL": dict(box_l_int=_GOL_BOX_L_INT, box_w_int=_GOL_BOX_W_INT, lengths=(7.0, 10.0),
                cage_basis="box", vert_ext=None, mat_size="#5", mat_sp=5.0,
                verified=False),
}

_VERT_QTY_REVIEW = (
    "vertical qty = full perimeter ring (32), emitted on purpose and flagged "
    "(owner 2026-11-08); Dane's 7-31 barlist prints 25, likely interrupted by "
    "the extension opening — his correction decides the final count")
_EHS_REVIEW = (
    "qty = floor(box width / 6) reproduces his printed 7 at L=7' but that is a "
    "fit to one number, not an understood rule — flagged for Dane (owner "
    "2026-11-08)")

# ---------------------------------------------------------------------------
# DRAFT marks (owner 2026-11-08: "do your best ... so we can get corrected")
#
# Dane's 7-31 OL barlist has four marks whose basis was never established:
# mk504 the bottom-right-corner verticals, mk505 the chamfer floor bars (a
# Type 19 at 10 degrees) and mk506/507 the two right-side section mats.  The
# barlist itself is not in this repo, so these rows are BEST-EFFORT drafts
# built only from geometry this engine already holds and the D72A callouts
# ("#5 @ 5 EACH WAY" on the extension end wall).  Every one carries a review
# flag.  They exist so Dane has something to correct; his numbers replace
# these, not the other way round.
# ---------------------------------------------------------------------------
_DRAFT_REVIEW = (
    "DRAFT best-effort mark (owner 2026-11-08): counts/lengths are inferred, "
    "not from a barlist — Dane to correct")
_JAMB_VERTS: int = 2                  # one bar each side of the extension opening
_FLOOR_CHAMFER_K: float = 6.0         # horizontal step width each end (chart K)
_FLOOR_CHAMFER_DEG: float = 10.0      # "10 degrees" (tracker, mk505)
_END_WALL_SIZE, _END_WALL_SP = "#5", 5.0   # GOL C-C: "#5 @ 5 EACH WAY", end wall
_GOL_BASIS_REVIEW = (
    "GOL cage still follows the box height; the OL reference barlist (same "
    "sheet, same family) follows H instead — pending confirmation")

# mk502: 10'-3" = L(7'-0") + 2'-0" splice + 15" Note 5 lap.
_EXT_SPLICE_IN: float = 24.0
# Pipe opening + hoops: 2 #6 opening bars, 2 #4 hoops at pipe + 6" OD, 1'-0" lap.
_PIPE_BAR_SIZE, _HOOP_SIZE = "#6", "#4"
_PIPE_COVER_IN, _HOOP_LAP_IN = 3.0, 12.0

# ---------------------------------------------------------------------------
# Extension floor Z-bar -- bend Type 16 (Sections B-B OL / C-C GOL)
#
# The #5 @ 5 longitudinal in the sloped extension floor: it drops E into the
# box wall (Note 5's 15" lap), runs up the 10%-min floor as the diagonal D and
# turns up the far end wall as C.  Rules from the 2026-11 engineering notes
# ("For GOL and OL, Section B-B and Section C-C ... type 16 bend z-bar"):
#
#   E   = 15" always                         (= Note 5's 15" min lap)
#   C   = 20" usual, or 2'-0" (Waldo 2026-11-07: "c is the 20"")
#                                            -> an input, default 20"
#   run = L + 3" - 3'-3"     ("from bottom") -> chart H (perpendicular to C/E)
#   rise = H_inlet + 6"(top) - 2'-3" - 20"   -> chart K (parallel to C/E)
#   D   = sqrt(run^2 + rise^2)
#
# The notes write the run as "H" and the inlet height as "H" too; the code
# keeps them apart (zb_run / h_in).  With C and E vertical, the chart's H
# (offset across the legs) is the horizontal run and K (offset along the
# legs) is the vertical rise, so the notes' letters match the Type 16 chart.
# H (run) and K (rise) are both columns since 2026-11-10 (Dane asked for H
# and K outputs); with C, D and E they reach the UI, PDF and aSa. The notes
# keep the formulas.  The 2'-0" right angle the notes also mention is NOT
# emitted: which bar family carries it is not established (Dane question).
# ---------------------------------------------------------------------------
_ZB_SIZE, _ZB_SP = "#5", 5.0          # "#5 @ 5" on the sloped floor
_ZB_E_IN: float = 15.0                # E always 15" (Note 5 lap)
_ZB_C_CHOICES: tuple[float, ...] = (20.0, 24.0)
_ZB_RUN_ADD, _ZB_RUN_DED = 3.0, 39.0  # run = L + 3" - 3'-3"
_ZB_TOP_ADD, _ZB_TOP_DED, _ZB_LOW_DED = 6.0, 27.0, 20.0  # rise = H + 6" - 2'-3" - 20"
_ZB_REVIEW = (
    "DRAFT - NEEDS ENGINEERING REVIEW: Type 16 Z-bar from the 2026-11 engineering notes (count confirmed by "
    "Waldo 2026-11-07); run/rise rules pending Dane — see "
    "docs/ol_gol_inlet_dane_review.md")


def zbar_dims(ext_len_in: float, h_in: float, c_in: float) -> dict[str, float]:
    """Type 16 Z-bar legs for an OL/GOL extension floor (inches).

    ``ext_len_in`` is the plan L, ``h_in`` the inlet height H, ``c_in`` the end
    leg C (20" or 2'-0").  Returns run (chart H), rise (chart K), D, C, E.
    D is the exact hypotenuse; callers round it for fabrication.
    """
    run = ext_len_in + _ZB_RUN_ADD - _ZB_RUN_DED
    rise = h_in + _ZB_TOP_ADD - _ZB_TOP_DED - _ZB_LOW_DED
    return {"run": run, "rise": rise, "d": math.hypot(run, rise),
            "c": c_in, "e": _ZB_E_IN}


def _zbar_rows(p: Params, log: ReasoningLogger, label: str,
               rule: str) -> list[BarRow]:
    """The extension-floor Type 16 Z-bar, or nothing when it cannot exist."""
    c_in = float(getattr(p, "zbar_c_in", _ZB_C_CHOICES[0]))
    if not any(abs(c_in - v) < 1e-9 for v in _ZB_C_CHOICES):
        log.warn(
            f"{label} Z-bar skipped: C = {fmt_inches(c_in)} is not one of the "
            f"documented end legs (20\" or 2'-0\").", source=f"{label}ExtBars")
        return []
    z = zbar_dims(p.ext_len_in, p.h_in, c_in)
    if z["run"] <= 0 or z["rise"] <= 0:
        log.warn(
            f"{label} Z-bar skipped: run L+3\"-3'-3\" = {fmt_inches(z['run'])}, "
            f"rise H+6\"-2'-3\"-20\" = {fmt_inches(z['rise'])}; the Type 16 "
            f"rules need both positive (H too low or L too short).",
            source=f"{label}ExtBars")
        return []
    d_in = float(math.ceil(z["d"]))           # whole inch, like every bar here
    stock = z["e"] + d_in + c_in - bend_reduce("shape_2", _ZB_SIZE)
    qty = int(math.floor(p.ext_span / _ZB_SP)) + 1
    log.step(
        f"{label} floor Z-bar (Type 16) {_ZB_SIZE}@{_ZB_SP:.0f}: "
        f"run(H) = L({fmt_inches(p.ext_len_in)}) + 3\" - 3'-3\" = "
        f"{fmt_inches(z['run'])}; rise(K) = H({fmt_inches(p.h_in)}) + 6\" - "
        f"2'-3\" - 20\" = {fmt_inches(z['rise'])}; D = sqrt(H^2 + K^2) = "
        f"{z['d']:.2f}\" -> {fmt_inches(d_in)}; E {fmt_inches(z['e'])} + D + "
        f"C {fmt_inches(c_in)} - 2 bends = {fmt_inches(stock)}; qty = "
        f"floor({fmt_inches(p.ext_span)}/5)+1 = {qty}",
        source=f"{label}ExtBars")
    return [BarRow(
        mark="EZ", size=_ZB_SIZE, qty=qty, length_in=stock, shape="Z",
        bend_type="16", leg_c_in=c_in, leg_d_in=d_in, leg_e_in=z["e"],
        leg_h_in=z["run"], leg_k_in=z["rise"],
        notes=(f"Extension floor Z-bar @{_ZB_SP:.0f}oc (Type 16): "
               f"H(=L+3\"-3'-3\"={fmt_inches(z['run'])}) "
               f"K(=H+6\"-2'-3\"-20\"={fmt_inches(z['rise'])}) "
               f"D=sqrt(H^2+K^2), E=15\" into box wall (Note 5)"),
        source_rule=rule, review_flag=_ZB_REVIEW)]


_PLAN_DERIVED = (
    "PLAN-DERIVED from D72A + Table C (D72G) — no verified barlist for "
    "OL/GOL yet; counts are best-effort, pending review"
)


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _table_c(label: str, h_ft: float) -> tuple:
    """Table C row for this type at this height (H <= 8' vs above)."""
    rows = _TABLE_C[label]
    return rows["high"] if h_ft > 8.0 else rows["low"]


def _plan_t_in(ext_len_ft: float) -> float:
    """Plan-annotated wall thickness: 6" at L=7', 9" above."""
    return 6.0 if ext_len_ft <= 7.0 + 1e-9 else 9.0


def _geometry(p: Params, log: ReasoningLogger, label: str) -> None:
    """Box + extension geometry.  Stores box_h, t_in, spans and lengths."""
    cfg     = _CFG[label]
    h_in    = p.y_dim_ft * 12.0
    box_h   = float(getattr(p, "box_height_ft", 7.5)) * 12.0
    ext_len = float(p.ext_length_ft)
    t_in    = max(_plan_t_in(ext_len),
                  float(getattr(p, "wall_thick_in", _plan_t_in(ext_len))))

    w_int   = cfg.get("box_w_int", _BOX_W_INT)
    w_len   = math.ceil(w_int + 2.0 * t_in - 6.0)
    l_len   = math.ceil(cfg["box_l_int"] + 2.0 * t_in - 6.0)
    ext_span = math.ceil(_EXT_W_INT + 2.0 * t_in - 6.0)

    setattr(p, "h_in", h_in)
    setattr(p, "box_h", box_h)
    setattr(p, "t_in", t_in)
    setattr(p, "w_len", float(w_len))
    setattr(p, "l_len", float(l_len))
    setattr(p, "ext_span", float(ext_span))
    setattr(p, "ext_len_in", ext_len * 12.0)
    setattr(p, "ext_depth", float(getattr(p, "ext_depth_in", 24.0)))
    setattr(p, "n_struct", 1)   # rules build PER UNIT; calculator applies n

    log.step(
        f"{label} geometry: box interior {fmt_inches(w_int)} x "
        f"{fmt_inches(cfg['box_l_int'])}, extension L={ext_len:g}' x "
        f"{fmt_inches(_EXT_W_INT)} interior, T={t_in:.0f}\" "
        f"(plan: 6\" at L=7', 9\" above). Box height {fmt_inches(box_h)} "
        f"(top of footing to top of box) drives the cage, not H "
        f"({fmt_inches(h_in)}). Bar lengths = interior + 2T - 6\"(clr): "
        f"box {fmt_inches(w_len)} x {fmt_inches(l_len)}, "
        f"ext span {fmt_inches(ext_span)}",
        source=f"{label}Geometry")
    log.result("GEOMETRY",
               f"box {fmt_inches(w_len)} x {fmt_inches(l_len)}, "
               f"ext {ext_len:g}' @ {fmt_inches(ext_span)}, T={t_in:.0f}\"",
               source=f"{label}Geometry")


def _validate(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Validate OL/GOL inputs (discrete L, box height, T vs Table C)."""
    cfg     = _CFG[label]
    ext_len = float(p.ext_length_ft)
    if not any(abs(ext_len - v) < 1e-9 for v in cfg["lengths"]):
        allowed = ", ".join(f"{v:g}'" for v in cfg["lengths"])
        log.warn(
            f"{label}: L={ext_len:g}' is not a standard extension length. "
            f"D72A tabulates only {allowed} — a non-standard length needs "
            f"engineered detailing.", source=f"{label}Validate")

    h_in, box_h = p.y_dim_ft * 12.0, float(getattr(p, "box_height_ft", 7.5)) * 12.0
    if box_h < h_in - 0.01:
        log.warn(
            f"{label}: box height {fmt_inches(box_h)} is less than H "
            f"{fmt_inches(h_in)} — check both dimensions.",
            source=f"{label}Validate")

    # Plan annotates T by L; Table C sets it by H. Say so when they disagree.
    t_plan  = _plan_t_in(ext_len)
    t_table = _table_c(label, p.y_dim_ft)[4]
    if abs(t_plan - t_table) > 0.01:
        log.warn(
            f"{label}: the D72A annotation gives T={t_plan:.0f}\" for L="
            f"{ext_len:g}', but Table C (D72G) gives T={t_table:.0f}\" at "
            f"H={p.y_dim_ft:g}'. Using {max(t_plan, float(getattr(p, 'wall_thick_in', t_plan))):.0f}\" "
            f"— confirm which governs.", source=f"{label}Validate")
    return []


def _cage_h_in(p: Params, label: str) -> float:
    """Height the cage is measured over.

    OL follows H, proven by the 2026-07-31 reference barlist: at H=6'-0" its
    below-top horizontals come to floor((72-24)/6)+1 = 9 courses x 2 = 18,
    exactly the printed count, where a box-height basis gives 24.  GOL has no
    barlist and still carries the OS box-height model, flagged.
    """
    return p.h_in if _CFG[label]["cage_basis"] == "H" else p.box_h


def _box_bars(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Box bottom mat + verticals + two-tier horizontals."""
    rule = f"rule_{label.lower()}_box_bars"
    cfg  = _CFG[label]
    h_size, h_sp, v_size, v_sp, _ = _table_c(label, p.y_dim_ft)
    verified  = cfg["verified"]
    base_flag = "" if verified else _PLAN_DERIVED
    cage_h    = _cage_h_in(p, label)
    mat_size, mat_sp = cfg["mat_size"], cfg["mat_sp"]
    rows: list[BarRow] = []

    # Count off the PERPENDICULAR bar length: the reference barlist prints
    # 10 x 3'-6" and 9 x 4'-0"  ->  floor(48/5)+1 = 10, floor(42/5)+1 = 9.
    qty_w = math.floor(p.l_len / mat_sp) + 1
    qty_l = math.floor(p.w_len / mat_sp) + 1
    rows.append(BarRow(
        mark="BM1", size=mat_size, qty=qty_w, length_in=p.w_len, shape="Str",
        notes=f"Box bottom mat @{mat_sp:.0f}oc, spans width",
        source_rule=rule, review_flag=base_flag))
    rows.append(BarRow(
        mark="BM2", size=mat_size, qty=qty_l, length_in=p.l_len, shape="Str",
        notes=f"Box bottom mat @{mat_sp:.0f}oc, spans length",
        source_rule=rule, review_flag=base_flag))
    log.step(f"{label} box mat {mat_size}@{mat_sp:.0f}oc: {qty_w} x "
             f"{fmt_inches(p.w_len)} + {qty_l} x {fmt_inches(p.l_len)} "
             f"(count = floor(perpendicular bar / spacing) + 1)",
             source=f"{label}BoxBars")

    perim   = 2.0 * (p.w_len + p.l_len)
    qty_v   = int(round(perim / v_sp)) + 2
    ext     = cfg["vert_ext"]
    leg_v   = cage_h + ext if ext is not None else cage_h - _VERT_TOP_CLEAR
    stock_v = leg_v + _VERT_FOOT - bend_reduce("shape_1", v_size)
    leg_note = (f"leg = H + {ext:.0f}\"" if ext is not None
                else f"leg = box({fmt_inches(p.box_h)}) - 3\"(clr)")
    rows.append(BarRow(
        mark="VB", size=v_size, qty=qty_v, length_in=stock_v, shape="L",
        bend_type="1", leg_a_in=leg_v, leg_b_in=_VERT_FOOT,
        notes=f"Box verticals all around @{v_sp:g}oc (Table C), 1ft foot",
        source_rule=rule,
        review_flag=_VERT_QTY_REVIEW if verified else _GOL_BASIS_REVIEW))
    log.step(f"{label} box verticals {v_size}@{v_sp:g}oc (Table C): "
             f"perim={fmt_inches(perim)} -> qty={qty_v}, {leg_note} = "
             f"{fmt_inches(leg_v)}", source=f"{label}BoxBars")


    # Top band is ONE bar per course per direction (the U-bar wraps the
    # corners) -- the reference barlist prints 5 = floor(24/6)+1, not 8.
    top_qty   = int(math.floor(_TOP_ZONE_IN / _TOP_SP)) + 1
    below_run = max(cage_h - _TOP_ZONE_IN, 0.0)
    below_qty = (int(math.floor(below_run / h_sp)) + 1) * 2
    for mark, mid, wall in (("HW", p.w_len, "width"), ("HL", p.l_len, "length")):
        rows.append(BarRow(
            mark=f"{mark}T", size=_TOP_SIZE, qty=top_qty,
            length_in=2.0 * _CORNER_LEG + mid - bend_reduce("shape_2", _TOP_SIZE),
            shape="U", bend_type="2", leg_a_in=_CORNER_LEG, leg_b_in=mid,
            leg_g_in=_CORNER_LEG,
            notes=f"Box horizontal top 2ft @{_TOP_SP:.0f}oc, {wall} walls, "
                  f"1ft corner legs",
            source_rule=rule, review_flag=base_flag))
        rows.append(BarRow(
            mark=f"{mark}B", size=h_size, qty=below_qty,
            length_in=2.0 * _CORNER_LEG + mid - bend_reduce("shape_2", h_size),
            shape="U", bend_type="2", leg_a_in=_CORNER_LEG, leg_b_in=mid,
            leg_g_in=_CORNER_LEG,
            notes=f"Box horizontal below top 2ft @{h_sp:g}oc (Table C), "
                  f"{wall} walls, 1ft corner legs",
            source_rule=rule, review_flag=base_flag))
    log.step(f"{label} box horiz: top {top_qty}/dir; below {below_qty}/dir "
             f"{h_size}@{h_sp:g}oc over {fmt_inches(below_run)}",
             source=f"{label}BoxBars")
    return rows


def _ext_bars(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Extension channel: U-bars along L, top slab mat, longitudinals.

    Note 5 governs the longitudinals: they run the extension and lap a
    minimum of 15" into the main box.
    """
    rule    = f"rule_{label.lower()}_ext_bars"
    ext_in  = p.ext_len_in
    depth   = p.ext_depth
    rows: list[BarRow] = []

    # Channel U-bars: span the 2'-0" interior, legs up both walls, @5oc along L
    qty_u = int(math.floor(ext_in / _EXT_WALL_SP)) + 1
    stock_u = p.ext_span + 2.0 * depth - bend_reduce("shape_2", _EXT_WALL_SIZE)
    rows.append(BarRow(
        mark="EU", size=_EXT_WALL_SIZE, qty=qty_u, length_in=stock_u,
        shape="U", bend_type="2", leg_a_in=depth, leg_b_in=p.ext_span,
        leg_g_in=depth,
        notes=f"Extension channel U-bars @{_EXT_WALL_SP:.0f}oc along L, "
              f"legs full depth",
        source_rule=rule, review_flag=_PLAN_DERIVED))

    # Extension top slab: #4 @10oc each way
    qty_ts_long  = int(math.floor(p.ext_span / _EXT_SLAB_SP)) + 1
    qty_ts_trans = int(math.floor(ext_in / _EXT_SLAB_SP)) + 1
    rows.append(BarRow(
        mark="ETL", size=_EXT_SLAB_SIZE, qty=qty_ts_long,
        length_in=ext_in + _EXT_LAP_IN, shape="Str",
        notes=f"Extension top slab @{_EXT_SLAB_SP:.0f}oc each way, runs L, "
              f"laps into box (Note 5)",
        source_rule=rule, review_flag=_PLAN_DERIVED))
    rows.append(BarRow(
        mark="ETT", size=_EXT_SLAB_SIZE, qty=qty_ts_trans,
        length_in=p.ext_span, shape="Str",
        notes=f"Extension top slab @{_EXT_SLAB_SP:.0f}oc each way, spans extension width",
        source_rule=rule, review_flag=_PLAN_DERIVED))

    # Extension longitudinals: #5 @5oc up each wall face, L + 15" lap
    qty_el = (int(math.floor(depth / _EXT_WALL_SP)) + 1) * 2
    rows.append(BarRow(
        mark="EL", size=_EXT_WALL_SIZE, qty=qty_el,
        length_in=ext_in + _EXT_LAP_IN, shape="Str",
        notes=f"Extension longitudinals @{_EXT_WALL_SP:.0f}oc, both walls, "
              f"laps into box (Note 5)",
        source_rule=rule, review_flag=_PLAN_DERIVED))

    # mk502: runs the extension, takes a 2'-0" splice, laps 15" into the box.
    splice_len = ext_in + _EXT_SPLICE_IN + _EXT_LAP_IN
    qty_sp = int(math.floor(p.w_len / _TOP_SP))     # reference prints 7
    rows.append(BarRow(
        mark="EHS", size=_EXT_WALL_SIZE, qty=qty_sp, length_in=splice_len,
        shape="L", bend_type="1", leg_a_in=_CORNER_LEG,
        leg_b_in=splice_len - _CORNER_LEG,
        notes=f"Extension horizontal @{_TOP_SP:.0f}oc, splice + lap into box (Note 5)",
        source_rule=rule, review_flag=_EHS_REVIEW))

    rows.extend(_zbar_rows(p, log, label, rule))

    log.step(
        f"{label} extension (L={ext_in / 12:g}', depth {fmt_inches(depth)}): "
        f"{qty_u} U-bars @{_EXT_WALL_SP:.0f}oc, top slab "
        f"{qty_ts_long}+{qty_ts_trans} @{_EXT_SLAB_SP:.0f}oc, {qty_el} "
        f"longitudinals lapping {_EXT_LAP_IN:.0f}\" into the box (Note 5)",
        source=f"{label}ExtBars")
    for r in rows:
        log.result(r.mark, f"{r.size} x {r.qty} @ {fmt_inches(r.length_in)}",
                   (r.notes or "")[:48], source=f"{label}ExtBars")
    return rows


def _pipe_bars(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Pipe-opening bars + hoops (reference barlist: 2 #6 + 2 #4 at OD 3'-0"
    for a 2'-6" pipe, 1'-0" lap)."""
    rule = f"rule_{label.lower()}_pipe_bars"
    dia = float(getattr(p, "pipe_dia_in", 0.0) or 0.0)
    if dia <= 0:
        log.step(f"{label}: no pipe diameter — opening bars and hoops skipped",
                 source=f"{label}PipeBars")
        return []
    od = dia + 2.0 * _PIPE_COVER_IN
    hoop_len = math.pi * od + _HOOP_LAP_IN
    rows = [
        BarRow(mark="PO", size=_PIPE_BAR_SIZE, qty=2,
               length_in=2.0 * _CORNER_LEG + p.l_len
                         - bend_reduce("shape_2", _PIPE_BAR_SIZE),
               shape="U", bend_type="2", leg_a_in=_CORNER_LEG,
               leg_b_in=p.l_len, leg_g_in=_CORNER_LEG,
               notes=f"Pipe opening bars, {fmt_inches(dia)} pipe, 1ft corner legs",
               source_rule=rule, review_flag=_PLAN_DERIVED),
        BarRow(mark="PH", size=_HOOP_SIZE, qty=2, length_in=hoop_len,
               shape="Rng", bend_type="T3", leg_o_in=od, leg_k_in=_HOOP_LAP_IN,
               notes=f"Pipe hoops, {_PIPE_COVER_IN:.0f}\" cover, "
                     f"{_HOOP_LAP_IN:.0f}\" lap",
               source_rule=rule, review_flag=_PLAN_DERIVED),
    ]
    log.step(f"{label} pipe bars: {fmt_inches(dia)} pipe -> hoop OD "
             f"{fmt_inches(od)}, pi x OD + {_HOOP_LAP_IN:.0f}\"(lap) = "
             f"{fmt_inches(hoop_len)}", source=f"{label}PipeBars")
    return rows


def _pending_marks(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """DRAFT rows for the four marks Dane's 7-31 OL barlist has and we could
    not derive (owner 2026-11-08: emit them flagged so he can correct them).

    They are emitted from the LAST rule on purpose: bar marks are numbered in
    emission order within a size, so anything added earlier would renumber
    marks Dane and the shop sheets already use (402 -> 403, the Z-bar 504 ->
    507).  Appended here, every existing mark keeps its number.

    mk504 -> VBC  corner verticals at the extension opening
    mk505 -> EFC  chamfer floor bars, Type 19 at 10 degrees
    mk506/507 -> EEH / EEV  extension end-wall mat, #5 @5 each way
    """
    rule  = f"rule_{label.lower()}_pipe_bars"
    ext_in, depth = p.ext_len_in, p.ext_depth
    h_size, h_sp, v_size, v_sp, _ = _table_c(label, p.y_dim_ft)
    cfg = _CFG[label]

    # -- VBC: same L-bar as the ring verticals (see _box_bars) ---------------
    cage_h = _cage_h_in(p, label)
    ext    = cfg["vert_ext"]
    leg_v  = cage_h + ext if ext is not None else cage_h - _VERT_TOP_CLEAR
    stock_v = leg_v + _VERT_FOOT - bend_reduce("shape_1", v_size)
    rows = [BarRow(
        mark="VBC", size=v_size, qty=_JAMB_VERTS, length_in=stock_v, shape="L",
        bend_type="1", leg_a_in=leg_v, leg_b_in=_VERT_FOOT,
        notes=f"Verticals at the extension-opening corners, {_JAMB_VERTS} "
              f"total, same bar as the ring verticals - DRAFT",
        source_rule=rule, review_flag=_DRAFT_REVIEW)]

    # -- EFC: Type 19, a step of K at each end of the extension width --------
    k_in   = _FLOOR_CHAMFER_K
    ang_in = float(math.ceil(k_in / math.cos(math.radians(_FLOOR_CHAMFER_DEG))))
    o_in   = p.ext_span
    c_in   = o_in - 2.0 * k_in
    qty_fc = int(math.floor(ext_in / _EXT_WALL_SP)) + 1
    rows.append(BarRow(
        mark="EFC", size=_EXT_WALL_SIZE, qty=qty_fc,
        length_in=ang_in + c_in + ang_in, shape="S", bend_type="19",
        leg_b_in=ang_in, leg_c_in=c_in, leg_d_in=ang_in, leg_k_in=k_in,
        leg_o_in=o_in,
        notes=(f"Chamfer floor bars @{_EXT_WALL_SP:.0f}oc along L, Type 19 at "
               f"{_FLOOR_CHAMFER_DEG:.0f}deg: O(={fmt_inches(o_in)}) "
               f"K(={fmt_inches(k_in)}) B=D=K/cos{_FLOOR_CHAMFER_DEG:.0f}"
               f"(={fmt_inches(ang_in)}) C=O-2K(={fmt_inches(c_in)}) - DRAFT"),
        source_rule=rule, review_flag=_DRAFT_REVIEW))

    # -- EEH / EEV: end-wall mat, #5 @5 each way (D72A GOL C-C callout) ------
    qty_h = int(math.floor(depth / _END_WALL_SP)) + 1
    qty_v = int(math.floor(p.ext_span / _END_WALL_SP)) + 1
    rows.append(BarRow(
        mark="EEH", size=_END_WALL_SIZE, qty=qty_h, length_in=p.ext_span,
        shape="Str",
        notes=f"Extension end-wall mat, horizontals @{_END_WALL_SP:.0f}oc, "
              f"span the width - DRAFT",
        source_rule=rule, review_flag=_DRAFT_REVIEW))
    rows.append(BarRow(
        mark="EEV", size=_END_WALL_SIZE, qty=qty_v, length_in=depth,
        shape="Str",
        notes=f"Extension end-wall mat, verticals @{_END_WALL_SP:.0f}oc, "
              f"full depth - DRAFT",
        source_rule=rule, review_flag=_DRAFT_REVIEW))

    log.step(
        f"{label} DRAFT marks (inferred, Dane to correct): {_JAMB_VERTS} corner "
        f"verticals x {fmt_inches(stock_v)}; {qty_fc} Type 19 chamfer floor "
        f"bars x {fmt_inches(ang_in + c_in + ang_in)} (K {fmt_inches(k_in)}, "
        f"{_FLOOR_CHAMFER_DEG:.0f}deg); end-wall mat {qty_h} x "
        f"{fmt_inches(p.ext_span)} + {qty_v} x {fmt_inches(depth)} "
        f"@{_END_WALL_SP:.0f}oc", source=f"{label}PipeBars")
    return rows


# ===========================================================================
# OL  --  3'-0" x 3'-6" box + extension, L = 7'/10'/14'/21', cover and frame
# ===========================================================================

def rule_ol_validate(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Validate OL inputs."""
    return _validate(p, log, "OL")


def rule_ol_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """OL geometry (3'-0" x 3'-6" box + 2'-0" extension)."""
    _geometry(p, log, "OL")
    return []


def rule_ol_box_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """OL box: mat, verticals (Table C #4@6), two-tier horizontals."""
    return _box_bars(p, log, "OL")


def rule_ol_ext_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """OL extension: channel U-bars, top slab, longitudinals, splice bar."""
    return _ext_bars(p, log, "OL")


def rule_ol_pipe_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """OL pipe opening bars + hoops; then the DRAFT marks (see _pending_marks)."""
    return _pipe_bars(p, log, "OL") + _pending_marks(p, log, "OL")


# ===========================================================================
# GOL --  4'-6" x 2'-11 3/8" box + extension, L = 7'/10', Type 24 grate
# ===========================================================================

def rule_gol_validate(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Validate GOL inputs."""
    return _validate(p, log, "GOL")


def rule_gol_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GOL geometry (4'-6" x 2'-11 3/8" grate box + 2'-0" extension)."""
    _geometry(p, log, "GOL")
    return []


def rule_gol_box_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GOL box: mat, verticals (Table C #5@8), two-tier horizontals."""
    return _box_bars(p, log, "GOL")


def rule_gol_ext_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GOL extension: channel U-bars, top slab, longitudinals, splice bar."""
    return _ext_bars(p, log, "GOL")


def rule_gol_pipe_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """GOL pipe opening bars + hoops; then the DRAFT marks (see _pending_marks)."""
    return _pipe_bars(p, log, "GOL") + _pending_marks(p, log, "GOL")
