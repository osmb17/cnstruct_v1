"""
G Inlet (G1) -> SVG, two views, one drafting system.

Everything visual comes from the shared system (sheet, View, scale ladder,
style, dimensions, leaders, the crossing resolver). This file owns only which
bars hang where and the two concrete outlines.
"""
from __future__ import annotations

from vistadetail.engine.schema import fmt_inches

from . import style as S
from .g1_inlet import GRATE_FRAME, SLAB_T, TOP_ZONE
from .render_g2 import _View, _debug
from .render_section import _fi, _path_d, _place_marks
from .svg import Canvas, View

AA_TAGS = [
    ("TL",  "right_2",   "right", "down"),
    ("VB",  "right_mid", "right", "down"),
    ("HL",  "left_mid",  "left",  "down"),
    ("BM1", "left",      "left",  "up"),
    ("BM2", "right",     "right", "up"),
]
PLAN_TAGS = [
    ("TL", "bot_right", "right", "down"),
    ("TW", "left_low",  "left",  "down"),
    ("VB", "left_high", "left",  "up"),
]


def render_aa(g, *, debug: bool = False) -> str:
    if getattr(g, "review_only", False):
        from .review_sheet import envelope
        return envelope(f"{g.inlet_type} · BASE BOX ENVELOPE · CURB UNRESOLVED",
                        g.W, g.H, horizontal_label="W exterior", vertical_label="H")
    T, W, zt = g.T, g.W, g.zt
    v = View(0, 0, W, zt + float(getattr(g, "curb_rise", 0.0)))
    c = Canvas(v)
    inlet_type = getattr(g, "inlet_type", "G1")
    section = "B-B" if inlet_type == "G3" else "A-A"
    c.sheet_frame(f"G INLET  ·  TYPE {inlet_type}  ·  SECTION {section}",
                  f'CALTRANS D72B   ·   H = {_fi(g.H)}   ·   T = {_fi(T)}   ·   '
                  f"INTERIOR 3'-0\" x 2'-0\"",
                  f"SCALE  {v.scale_label}")

    # ── concrete: slab + the two long walls, one pour ─────────────────────
    prof = [(0, 0), (W, 0), (W, zt), (W - T, zt), (W - T, SLAB_T),
            (T, SLAB_T), (T, zt), (0, zt)]
    c.polyline("concrete", [v.p(x, z) for x, z in prof], "conc",
               eid="concrete-outline", close=True)
    # D72B's optional construction joint at the flowline.
    c.polyline("concrete", [v.p(0, SLAB_T), v.p(W, SLAB_T)], "constr",
               eid="const-jt")
    # the grate, a heavy line across the opening at the top of wall (D72B)
    c.polyline("concrete", [v.p(T, zt), v.p(W - T, zt)], "conc", eid="grate")
    if hasattr(g, "curb_outline"):
        c.polyline("concrete", [v.p(x, z) for x, z in g.curb_outline], "conc",
                   eid="curb-outline", close=True)

    # ── steel ─────────────────────────────────────────────────────────────
    for b in g.aa_bars:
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
    c.dim_h(v, T, W - T, 0, y1, "2'-0\"", eid="dim-win")
    c.dim_h(v, W - T, W, 0, y1, f'T = {_fi(T)}', eid="dim-T-r")
    c.dim_h(v, 0, W, 0, y2, f'{_fi(W)}', eid="dim-W")
    c.dim_v(v, SLAB_T, zt, W, v.right + S.DIM_OFF_1, f'H = {_fi(g.H)}',
            side="right", eid="dim-H")
    c.dim_v(v, 0, SLAB_T, W, v.right + S.DIM_OFF_1, f'{_fi(SLAB_T)}',
            side="right", eid="dim-slab", tight_text="below")
    c.dim_v(v, zt - min(TOP_ZONE, g.H), zt, 0, v.left - S.DIM_OFF_1,
            f'{_fi(min(TOP_ZONE, g.H))} MIN', eid="dim-topzone")

    _place_marks(c, v, _View(g.aa_bars), None, tags=AA_TAGS)
    if debug:
        _debug(c, v, g.aa_bars)
    return c.to_svg()


def render_plan(g, *, debug: bool = False) -> str:
    if getattr(g, "review_only", False):
        from .review_sheet import envelope
        return envelope(f"{g.inlet_type} · BASE PLAN ENVELOPE · CURB UNRESOLVED",
                        g.L, g.W, horizontal_label="L exterior", vertical_label="W exterior")
    T, L, W = g.T, g.L, g.W
    v = View(0, 0, L, W)
    c = Canvas(v)
    inlet_type = getattr(g, "inlet_type", "G1")
    c.sheet_frame(f"G INLET  ·  TYPE {inlet_type}  ·  PLAN",
                  f'CALTRANS D72B   ·   {_fi(L)} x {_fi(W)}   ·   T = {_fi(T)}   ·   '
                  "GRATE TYPE 24",
                  f"SCALE  {v.scale_label}")

    # ── concrete ──────────────────────────────────────────────────────────
    c.polyline("concrete", [v.p(x, y) for x, y in ((0, 0), (L, 0), (L, W), (0, W))],
               "conc", eid="outer", close=True)
    c.polyline("concrete", [v.p(x, y) for x, y in
                            ((T, T), (L - T, T), (L - T, W - T), (T, W - T))],
               "conc", eid="inner", close=True)
    # the grate frame and grate, filling the opening (D72B: GRATE TYPE 24)
    f = GRATE_FRAME
    c.polyline("concrete", [v.p(x, y) for x, y in
                            ((T + f, T + f), (L - T - f, T + f),
                             (L - T - f, W - T - f), (T + f, W - T - f))],
               "conc2", eid="grate", close=True)
    n_slots = 9
    for i in range(1, n_slots):
        gx = T + f + (L - 2 * T - 2 * f) * i / n_slots
        c.polyline("concrete", [v.p(gx, T + f + 1.5), v.p(gx, W - T - f - 1.5)], "constr")
    px, py = v.p(L / 2.0, W / 2.0)
    c.text("text", px, py + 0.8, "GRATE TYPE 24", "note")

    # ── steel ─────────────────────────────────────────────────────────────
    for b in g.plan_bars:
        title = f"{b.gid}  {b.qty} ~ {b.size} x {fmt_inches(b.length_in)}"
        if b.kind == "lines":
            for i, ((x0, y0), (x1, y1)) in enumerate(b.lines):
                c.polyline("rebar", [v.p(x0, y0), v.p(x1, y1)], "rebar",
                           eid=f"bar-{b.gid}-{i}", title=title)
        else:
            for i, (x, y) in enumerate(b.dots):
                qx, qy = v.p(x, y)
                c.bar_dot(qx, qy, eid=f"bar-{b.gid}-{i}", title=title)

    # ── dimensions ────────────────────────────────────────────────────────
    y1, y2 = v.bottom + S.DIM_OFF_1, v.bottom + S.DIM_OFF_2
    c.dim_h(v, 0, T, 0, y1, f'T = {_fi(T)}', eid="dim-T")
    c.dim_h(v, T, L - T, 0, y1, "3'-0\"", eid="dim-lin")
    c.dim_h(v, L - T, L, 0, y1, f'T = {_fi(T)}', eid="dim-T-r")
    c.dim_h(v, 0, L, 0, y2, f'{_fi(L)}', eid="dim-L")
    c.dim_v(v, T, W - T, L, v.right + S.DIM_OFF_1, "2'-0\"", side="right",
            eid="dim-win")
    c.dim_v(v, 0, W, L, v.right + S.DIM_OFF_2, f'{_fi(W)}', side="right",
            eid="dim-W")

    _place_marks(c, v, _View(g.plan_bars), None, tags=PLAN_TAGS)
    if debug:
        _debug(c, v, g.plan_bars)
    return c.to_svg()
