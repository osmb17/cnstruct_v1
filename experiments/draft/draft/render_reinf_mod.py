"""
Reinforcement Modification -> SVG. Same drafting system as the other three.

Sheet, View, scale ladder, style, dimensions, leaders and the crossing resolver
are all imported. This file owns the opening, the diamond, the hoop, the weep
hole and the A-A markers, and nothing else.
"""
from __future__ import annotations

import math

from vistadetail.engine.schema import fmt_inches

from . import style as S
from .render_section import _fi, _place_marks
from .svg import Canvas, View, _n

# All three right-hand marks target the added steel, so they naturally want the
# same corner of the sheet. Spreading them over anchors the bars ALREADY carry,
# at the crown, the springline and below, makes the group read as three separate
# calls rather than three lines into one spot. The targets are unchanged in
# kind: still the hoop, still a diamond side, still the crown bundle.
TAGS = [
    ("BUN",  "crown",       "right", "up"),      # above the opening
    ("PH",   "right",       "right", "down"),    # on the springline
    ("DIAG", "lower_right", "right", "down"),    # below it
    ("VW",   "mid_bar",     "left",  "down"),
    ("LW",   "mid_bar",     "left",  "down"),
]


def render(rm, *, debug: bool = False) -> str:
    sec, elev = rm.sec, rm.elev
    L, F, zt = rm.L, rm.F, rm.zt
    cx, cz = rm.pipe_cx, rm.pipe_cz
    v = View(rm.win_x0, 0, rm.win_x1, zt)
    c = Canvas(v)

    c.sheet_frame("STRAIGHT HEADWALL  ·  REINFORCEMENT MODIFICATION",
                  f'CALTRANS {sec.case}   ·   {rm.pipe_dia:g}" PIPE   ·   '
                  f'DESIGN H = {_fi(sec.H_in)}',
                  f"SCALE  {v.scale_label}")

    # ── concrete ──────────────────────────────────────────────────────────
    # Only REAL edges are drawn heavy. Where the window cuts the wall rather
    # than reaching its end, no line goes in: an outline there would claim a
    # concrete edge that is not there.
    wx0, wx1 = rm.win_x0, rm.win_x1
    left_real, right_real = rm.win_clamped
    c.polyline("concrete", [v.p(wx0, 0), v.p(wx1, 0)], "conc", eid="wall-bottom")
    c.polyline("concrete", [v.p(wx0, zt), v.p(wx1, zt)], "conc", eid="wall-top")
    # A real wall end gets a real edge. A side where the WINDOW cuts the wall
    # instead gets a break, which is what the reference uses and what stops the
    # detail claiming a concrete edge that is not there.
    for x_in, real, tag in ((wx0, left_real, "l"), (wx1, right_real, "r")):
        if real:
            c.polyline("concrete", [v.p(x_in, 0), v.p(x_in, zt)], "conc",
                       eid=f"wall-end-{tag}")
        else:
            _break_v(c, v, x_in, 0.0, zt, eid=f"wall-break-{tag}")
    c.polyline("concrete", [v.p(wx0, F), v.p(wx1, F)], "constr",
               eid="top-of-footing")
    c.polyline("concrete", [v.p(wx0, sec.design_z), v.p(wx1, sec.design_z)],
               "constr", eid="design-h-line")

    # ── the opening ───────────────────────────────────────────────────────
    ox, oy = v.p(cx, cz)
    c.circle("concrete", ox, oy, v.d(rm.pipe_dia / 2.0), "conc",
             eid="pipe-opening", title=f'{rm.pipe_dia:g}" pipe opening')
    if rm.weep:
        wx, wz, wr = rm.weep
        px, py = v.p(wx, wz)
        c.circle("concrete", px, py, max(0.7, v.d(wr)), "conc", eid="weep-hole",
                 title="weep hole (schematic)")
        c.text("text", px + 3.0, py + 0.8, "WEEP HOLE, TYP", "note",
               anchor="start")

    # ── steel ─────────────────────────────────────────────────────────────
    for b in rm.bars:
        title = f"{b.gid}  {b.qty} ~ {b.size} x {fmt_inches(b.length_in)}"
        # Note 4 steel reads heavier than the wall grid it is added to.
        cls = "rebaradd" if b.gid in ("DIAG", "BUN", "PH") else "rebar"
        for i, ((x0, z0), (x1, z1)) in enumerate(b.lines):
            c.polyline("rebar", [v.p(x0, z0), v.p(x1, z1)], cls,
                       eid=f"bar-{b.gid}-{i}", title=title)
        for i, (ccx, ccz, r) in enumerate(b.circles):
            px, py = v.p(ccx, ccz)
            c.circle("rebar", px, py, v.d(r), cls,
                     eid=f"bar-{b.gid}-c{i}", title=title)
        for i, (x, z) in enumerate(b.dots):
            px, py = v.p(x, z)
            c.bar_dot(px, py, eid=f"bar-{b.gid}-d{i}", title=title)

    # ── the A-A cut ───────────────────────────────────────────────────────
    _aa_markers(c, v, rm)

    # ── dimensions ────────────────────────────────────────────────────────
    c.dim_h(v, cx - rm.pipe_dia / 2.0, cx + rm.pipe_dia / 2.0, cz,
            v.p(0, cz)[1], f'D = {_fi(rm.pipe_dia)}', eid="dim-D")
    c.dim_v(v, F, sec.design_z, wx0, v.left - S.DIM_OFF_1,
            f'DESIGN H = {_fi(sec.H_in)}', eid="dim-H", label_frac=0.38)
    c.dim_v(v, F, zt, wx0, v.left - S.DIM_OFF_2, f'H1 = {_fi(sec.h1)}',
            eid="dim-H1", label_frac=0.66)
    c.dim_v(v, sec.design_z, rm.crown_z, wx1, v.right + S.DIM_OFF_1,
            f'{_fi(sec.design_z - rm.crown_z)} MIN  (NOTE 8)', side="right",
            eid="dim-cover")

    # ── bar marks ─────────────────────────────────────────────────────────
    _place_marks(c, v, rm, None, tags=TAGS)

    if debug:
        _debug_layer(c, rm, v)
    return c.to_svg()


def _break_v(c: Canvas, v: View, x_in: float, z0_in: float, z1_in: float, *,
             eid=None) -> None:
    """A conventional long-break down a cut edge: one restrained zigzag.

    The kink is PAPER sized, like every other annotation graphic, so it stays
    the same on the sheet whatever scale the detail lands at.
    """
    x, y1 = v.p(x_in, z1_in)
    _x, y0 = v.p(x_in, z0_in)
    mid = (y0 + y1) / 2.0
    w, h = 1.7, 2.6                      # mm
    c.polyline("concrete", [(x, y1), (x, mid - h),
                            (x + w, mid - h / 3.0), (x - w, mid + h / 3.0),
                            (x, mid + h), (x, y0)], "conc2", eid=eid)


def _aa_markers(c: Canvas, v: View, rm) -> None:
    """The A-A cut, drawn where D89A puts it: vertical through the opening
    centre, bubbles top and bottom, flags pointing right."""
    cx = rm.pipe_cx
    r = max(2.6, v.d(7.0))                 # readable at any snapped scale
    for z, above in ((rm.zt, True), (0.0, False)):
        bx, by = v.p(cx, z)
        oy = by - r * 1.8 if above else by + r * 1.8
        c.circle("dim", bx, oy, r, "aamark", eid=f"aa-bubble-{'t' if above else 'b'}")
        c.text("text", bx, oy + r * 0.42, "A", "aatext")
        # the flag: a solid wedge pointing in the view direction (right)
        tip = (bx + r * 2.4, oy - r * 0.34)
        c.polyline("dim", [(bx + r * 0.9, oy - r * 0.9), tip,
                           (bx + r * 0.9, oy + r * 0.22)], "aaflag", close=True)
        stub = (bx, by)
        c.polyline("dim", [(bx, oy + (r if above else -r)), stub], "aastem")


def _debug_layer(c: Canvas, rm, v: View) -> None:
    c.rect("debug", S.REGION_X, S.REGION_Y, S.REGION_W, S.REGION_H, "dbg")
    for x, z in ((rm.pipe_cx, rm.crown_z), (rm.pipe_cx, rm.invert_z),
                 (rm.pipe_cx, rm.pipe_cz)):
        px, py = v.p(x, z)
        c.polyline("debug", [(px - 1.4, py), (px + 1.4, py)], "dbg")
        c.polyline("debug", [(px, py - 1.4), (px, py + 1.4)], "dbg")
    for b in rm.bars:
        for name, (x, z) in b.anchors.items():
            px, py = v.p(x, z)
            c.circle("debug", px, py, 1.35, "dbg")
            c.text("debug", px + 1.9, py - 0.7, f"{b.gid}.{name}", "dbgtext",
                   anchor="start")
