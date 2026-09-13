"""
G2 Inlet Top -> SVG. Section H-H (the deck cut) is this file's; the plan reuses
base G2's renderer with a different title and tag table.
"""
from __future__ import annotations

from vistadetail.engine.schema import fmt_inches

from . import style as S
from .g2_top import DECK_FILLET, DECK_T, EXIST_STUB, FRAME_SEAT
from .render_g2 import _View, _debug, _fi, render_plan
from .render_section import _path_d, _place_marks
from .svg import Canvas, View

HH_TAGS = [
    ("B1",  "mid",       "right", "up"),
    ("HP1", "right_leg", "right", "down"),
    ("A1",  "mid",       "right", "down"),
    ("RA1", "vert_mid",  "left",  "down"),
    ("V1",  "body_mid",  "left",  "down"),
    ("H1",  "right_top", "right", "down"),
    ("H3",  "left_mid",  "left",  "down"),
    ("V2",  "body_mid",  "right", "down"),
]
PLAN_TAGS = [
    ("RA1", "corner_ur", "right", "up"),
    ("HP1", "mid",       "left",  "down"),
    ("A1",  "low_end",   "left",  "up"),
    ("B1",  "high_end",  "right", "down"),
]


def render_hh(g, *, debug: bool = False) -> str:
    X, T, H = g.X, g.T, g.H
    v = View(0, -EXIST_STUB, X, H)
    c = Canvas(v)
    c.sheet_frame("G2 INLET TOP  ·  SECTION H-H",
                  f'CALTRANS D72B   ·   X = {_fi(X)}   ·   H = {_fi(H)}   ·   '
                  f'T = {_fi(T)}   ·   {g.grate_type.upper()}',
                  f"SCALE  {v.scale_label}")

    # ── existing box, below the joint ──────────────────────────────────────
    for x0, x1 in ((0.0, T), (X - T, X)):
        c.polyline("concrete", [v.p(x, z) for x, z in
                                ((x0, -EXIST_STUB), (x0, 0), (x1, 0), (x1, -EXIST_STUB))],
                   "constr", eid=f"existing-{'l' if x0 == 0 else 'r'}")
    px, py = v.p(X / 2.0, -EXIST_STUB / 2.0)
    c.text("text", px, py + 0.8, "EXISTING BOX", "note")
    c.polyline("concrete", [v.p(0, 0), v.p(X, 0)], "constr", eid="joint")

    # ── the extension: two walls, the deck over L1, the grate seat ─────────
    dz0 = g.deck_z0
    deck_x1 = g.deck_x1
    fil = min(DECK_FILLET, max(0.0, deck_x1 - T), max(0.0, H - dz0))
    left = [(0, 0), (T, 0), (T, dz0 - fil), (T + fil, dz0), (deck_x1, dz0),
            (deck_x1, H), (0, H)]
    c.polyline("concrete", [v.p(x, z) for x, z in left], "conc",
               eid="wall-left-and-deck", close=True)
    c.polyline("concrete", [v.p(x, z) for x, z in
                            ((X - T, 0), (X, 0), (X, H), (X - T, H))],
               "conc", eid="wall-right", close=True)
    gx0 = X - T - max(0.0, min(g.grate_ded, g.x_in))
    if gx0 > deck_x1:
        c.polyline("concrete", [v.p(gx0, H), v.p(X - T, H)], "hidden", eid="grate-seat")
        px, py = v.p((gx0 + X - T) / 2.0, H)
        c.text("text", px, py - 2.2, f"GRATE {g.grate_type.upper()}", "note")

    # ── steel ─────────────────────────────────────────────────────────────
    for b in g.cc_bars:
        title = f"{b.gid}  {b.qty} ~ {b.size} x {fmt_inches(b.length_in)}"
        if b.kind == "path":
            c.path("rebar", _path_d(v, b.path), "rebar", eid=f"bar-{b.gid}", title=title)
        else:
            for i, (x, z) in enumerate(b.dots):
                px, py = v.p(x, z)
                c.bar_dot(px, py, eid=f"bar-{b.gid}-{i}", title=title)

    # ── dimensions ────────────────────────────────────────────────────────
    y1, y2 = v.bottom + S.DIM_OFF_1, v.bottom + S.DIM_OFF_2
    c.dim_h(v, 0, T, -EXIST_STUB, y1, f'T = {_fi(T)}', eid="dim-T")
    c.dim_h(v, T, X - T, -EXIST_STUB, y1, f'{_fi(g.x_in)}', eid="dim-xin")
    c.dim_h(v, 0, X, -EXIST_STUB, y2, f'X = {_fi(X)}', eid="dim-X")
    c.dim_v(v, 0, H, X, v.right + S.DIM_OFF_1, f'H = {_fi(H)}', side="right", eid="dim-H")
    if H > DECK_T:
        c.dim_v(v, dz0, H, 0, v.left - S.DIM_OFF_1, f'{_fi(DECK_T)}', eid="dim-deck")
    if g.gut_dim > 0:
        c.dim_h(v, 0, min(g.gut_dim, deck_x1), H, v.top - 7.5,
                f'GUT = {_fi(g.gut_dim)}', eid="dim-gut")

    _place_marks(c, v, _View(g.cc_bars), None, tags=HH_TAGS)
    if debug:
        _debug(c, v, g.cc_bars)
    return c.to_svg()


def render_top_plan(g, *, debug: bool = False) -> str:
    return render_plan(g, debug=debug, title="G2 INLET TOP  ·  PLAN", tags=PLAN_TAGS)
