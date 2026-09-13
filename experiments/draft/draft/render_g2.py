"""
G2 Inlet -> SVG, two views, one drafting system.

Everything visual is imported from the headwall work: sheet, View, scale
ladder, style, dimensions, leaders, the crossing resolver. This file owns only
which bars hang where and the two concrete outlines.
"""
from __future__ import annotations

from vistadetail.engine.schema import fmt_inches

from . import style as S
from .g2_inlet import COV, NOTE8_ZONE, SLAB_T, TOP_ZONE
from .render_section import _fi, _path_d, _place_marks
from .svg import Canvas, View

CC_TAGS = [
    ("H1",  "right_top", "right", "down"),
    ("V2",  "body_mid",  "right", "down"),
    ("H3",  "left_mid",  "left",  "down"),
    ("V1",  "body_mid",  "left",  "down"),
    ("BM1", "left",      "left",  "up"),
    ("BM2", "right",     "right", "up"),
]
PLAN_TAGS = [
    ("RA1", "corner_ur", "right", "down"),
    ("HP1", "right_side", "right", "down"),
    ("A1",  "mid_bar",   "left",  "down"),
    ("B1",  "mid_bar",   "left",  "up"),
]


class _View:
    """Adapter so _place_marks can ask a G2 view for its bars."""
    def __init__(self, bars):
        self._bars = bars

    def bar(self, gid):
        return next((b for b in self._bars if b.gid == gid), None)


def render_cc(g, *, debug: bool = False) -> str:
    X, T, zt = g.X, g.T, g.zt
    v = View(0, 0, X, zt)
    c = Canvas(v)
    c.sheet_frame("G2 INLET  ·  SECTION C-C",
                  f'CALTRANS D72B   ·   X = {_fi(X)}   ·   H = {_fi(g.H)}   ·   '
                  f'T = {_fi(T)}',
                  f"SCALE  {v.scale_label}")

    # ── concrete: slab + two walls, one pour ──────────────────────────────
    prof = [(0, 0), (X, 0), (X, zt), (X - T, zt), (X - T, SLAB_T),
            (T, SLAB_T), (T, zt), (0, zt)]
    c.polyline("concrete", [v.p(x, z) for x, z in prof], "conc",
               eid="concrete-outline", close=True)
    # D72B's optional construction joint / Note 8 line, 8" Max above the slab.
    c.polyline("concrete", [v.p(0, SLAB_T + NOTE8_ZONE), v.p(X, SLAB_T + NOTE8_ZONE)],
               "constr", eid="note8-line")

    # ── steel ─────────────────────────────────────────────────────────────
    for b in g.cc_bars:
        title = f"{b.gid}  {b.qty} ~ {b.size} x {fmt_inches(b.length_in)}"
        if b.kind == "path":
            c.path("rebar", _path_d(v, b.path), "rebar", eid=f"bar-{b.gid}",
                   title=title)
        else:
            for i, (x, z) in enumerate(b.dots):
                px, py = v.p(x, z)
                c.bar_dot(px, py, eid=f"bar-{b.gid}-{i}", title=title)

    # ── dimensions ────────────────────────────────────────────────────────
    y1, y2 = v.bottom + S.DIM_OFF_1, v.bottom + S.DIM_OFF_2
    c.dim_h(v, 0, T, 0, y1, f'T = {_fi(T)}', eid="dim-T-l")
    c.dim_h(v, T, X - T, 0, y1, f'{_fi(g.x_in)}', eid="dim-xin")
    c.dim_h(v, X - T, X, 0, y1, f'T = {_fi(T)}', eid="dim-T-r")
    c.dim_h(v, 0, X, 0, y2, f'X = {_fi(X)}', eid="dim-X")
    c.dim_v(v, SLAB_T, zt, X, v.right + S.DIM_OFF_1, f'H = {_fi(g.H)}',
            side="right", eid="dim-H")
    c.dim_v(v, 0, SLAB_T, X, v.right + S.DIM_OFF_1, f'{_fi(SLAB_T)}',
            side="right", eid="dim-slab")
    c.dim_v(v, SLAB_T, SLAB_T + NOTE8_ZONE, 0, v.left - S.DIM_OFF_1,
            f'{_fi(NOTE8_ZONE)} MAX', eid="dim-note8", tight_text="above")
    c.dim_v(v, zt - min(TOP_ZONE, g.H), zt, 0, v.left - S.DIM_OFF_1,
            f'{_fi(min(TOP_ZONE, g.H))} MIN', eid="dim-topzone")

    _place_marks(c, v, _View(g.cc_bars), None, tags=CC_TAGS)
    if debug:
        _debug(c, v, g.cc_bars)
    return c.to_svg()


def render_plan(g, *, debug: bool = False, title: str = "G2 INLET  ·  PLAN",
                tags=None) -> str:
    """Shared with G2 Inlet Top, which passes its own title and tags. Both
    default to the base G2 values, so base output is unchanged by the sharing."""
    X, Y, T = g.X, g.Y, g.T
    v = View(0, 0, X, Y)
    c = Canvas(v)
    c.sheet_frame(title,
                  f'CALTRANS D72B   ·   X = {_fi(X)}   ·   Y = {_fi(Y)}   ·   '
                  f'{g.grate_type.upper()}',
                  f"SCALE  {v.scale_label}")

    # ── concrete ──────────────────────────────────────────────────────────
    c.polyline("concrete", [v.p(x, y) for x, y in ((0, 0), (X, 0), (X, Y), (0, Y))],
               "conc", eid="outer", close=True)
    c.polyline("concrete", [v.p(x, y) for x, y in
                            ((T, T), (X - T, T), (X - T, Y - T), (T, Y - T))],
               "conc", eid="inner", close=True)
    # the grate, against the right interior wall (D72B)
    gx0 = X - T - max(0.0, min(g.grate_ded, g.x_in))
    c.polyline("concrete", [v.p(x, y) for x, y in
                            ((gx0, T), (X - T, T), (X - T, Y - T), (gx0, Y - T))],
               "conc2", eid="grate", close=True)
    n_slots = 7
    for i in range(1, n_slots):
        gx = gx0 + (X - T - gx0) * i / n_slots
        c.polyline("concrete", [v.p(gx, T + 2.0), v.p(gx, Y - T - 2.0)], "constr")
    px, py = v.p((gx0 + X - T) / 2.0, Y / 2.0)
    c.text("text", px, py + 0.8, f"GRATE {g.grate_type.upper()}", "note")

    # ── steel ─────────────────────────────────────────────────────────────
    for b in g.plan_bars:
        title = f"{b.gid}  {b.qty} ~ {b.size} x {fmt_inches(b.length_in)}"
        for i, ((x0, y0), (x1, y1)) in enumerate(b.lines):
            c.polyline("rebar", [v.p(x0, y0), v.p(x1, y1)], "rebar",
                       eid=f"bar-{b.gid}-{i}", title=title)

    # ── dimensions ────────────────────────────────────────────────────────
    y1, y2 = v.bottom + S.DIM_OFF_1, v.bottom + S.DIM_OFF_2
    c.dim_h(v, 0, T, 0, y1, f'T = {_fi(T)}', eid="dim-T")
    c.dim_h(v, T, X - T, 0, y1, f'{_fi(g.x_in)}', eid="dim-xin")
    c.dim_h(v, 0, X, 0, y2, f'X = {_fi(X)}', eid="dim-X")
    c.dim_v(v, T, Y - T, X, v.right + S.DIM_OFF_1, f'{_fi(g.y_in)}',
            side="right", eid="dim-yin")
    c.dim_v(v, 0, Y, X, v.right + S.DIM_OFF_2, f'Y = {_fi(Y)}', side="right",
            eid="dim-Y")
    if g.L1 > 0:
        c.dim_h(v, T, T + g.L1, Y - T, v.top - 7.5, f'L1 = {_fi(g.L1)}',
                eid="dim-L1")

    _place_marks(c, v, _View(g.plan_bars), None,
                 tags=PLAN_TAGS if tags is None else tags)
    if debug:
        _debug(c, v, g.plan_bars)
    return c.to_svg()


def _debug(c: Canvas, v: View, bars) -> None:
    c.rect("debug", S.REGION_X, S.REGION_Y, S.REGION_W, S.REGION_H, "dbg")
    for b in bars:
        for name, (x, z) in b.anchors.items():
            px, py = v.p(x, z)
            c.circle("debug", px, py, 1.35, "dbg")
            c.text("debug", px + 1.9, py - 0.7, f"{b.gid}.{name}", "dbgtext",
                   anchor="start")
