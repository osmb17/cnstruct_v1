"""
Section A-A -> SVG. Same drafting system as the other two views.

Everything visual is imported: the fixed sheet, the View and its snapped scale,
style.py, the dimension and leader primitives, and the crossing-resolving mark
placer. This file owns the opening and the barrel, and nothing else.
"""
from __future__ import annotations

from vistadetail.engine.schema import fmt_inches

from . import style as S
from .render_section import _fi, _path_d, _place_marks
from .svg import Canvas, View, _n

TAGS = [
    ("TW",  "pair_top",   "void",  "down"),
    ("CB",  "body_mid",   "void",  "down"),
    ("BUN", "crown_earth", "void", "down"),
    ("VW",  "body_mid",   "left",  "down"),
    ("LW",  "face_air",   "left",  "down"),
    ("LI",  "top_row",    "left",  "up"),
    ("TF",  "toe",        "left",  "up"),
    ("D1",  "heel",       "right", "up"),
]


def render(aa, *, debug: bool = False) -> str:
    sec = aa.sec
    W, F, T, C, zt = aa.W, aa.F, aa.T, aa.C, aa.zt
    x_front, x_earth = C, C + T
    # The barrel runs out to the earth side; the view has to hold it.
    x_break = W
    v = View(0, 0, max(W, x_break), zt)
    c = Canvas(v)

    c.sheet_frame("STRAIGHT HEADWALL  ·  SECTION A-A",
                  f'CALTRANS {sec.case}   ·   DESIGN H = {_fi(sec.H_in)}   ·   '
                  f'{aa.pipe_dia:g}" PIPE',
                  f"SCALE  {v.scale_label}")

    c.ground(v, x_earth, sec.design_z, v.right)

    # ── concrete, with the opening taken out of the stem ──────────────────
    prof = [(0, 0), (W, 0), (W, F), (x_earth, F), (x_earth, aa.invert_z),
            (x_front, aa.invert_z), (x_front, F), (0, F)]
    c.polyline("concrete", [v.p(x, z) for x, z in prof], "conc",
               eid="concrete-below-opening", close=True)
    c.polyline("concrete",
               [v.p(x, z) for x, z in
                ((x_front, aa.crown_z), (x_earth, aa.crown_z),
                 (x_earth, zt), (x_front, zt))],
               "conc", eid="concrete-above-opening", close=True)

    # ── the pipe ──────────────────────────────────────────────────────────
    # Crown and invert run on past the wall as the barrel, hidden behind the
    # fill, and stop at a break. Same convention D89A uses.
    for z, name in ((aa.crown_z, "crown"), (aa.invert_z, "invert")):
        c.polyline("concrete", [v.p(x_earth, z), v.p(x_break, z)], "hidden",
                   eid=f"pipe-{name}")
    c.path("concrete", _break_symbol(v, x_break, aa.invert_z, aa.crown_z),
           "conc", eid="pipe-break")
    px, py = v.p((x_earth + x_break) / 2.0, (aa.crown_z + aa.invert_z) / 2.0)
    c.text("text", px, py, f'{aa.pipe_dia:g}" PIPE', "note")
    cjx, cjy = v.p(x_earth, (aa.crown_z + aa.invert_z) / 2.0)
    c.text("text", cjx + 2.0, cjy - 3.0, "CONST JT", "note", anchor="start")

    # ── steel ─────────────────────────────────────────────────────────────
    for b in aa.bars:
        title = f"{b.gid}  {b.qty} ~ {b.size} x {fmt_inches(b.length_in)}"
        if b.kind == "path":
            c.path("rebar", _path_d(v, b.path), "rebar", eid=f"bar-{b.gid}",
                   title=title)
        else:
            # A bundle is ringed, the way D89A rings each "#4 BARS BUNDLED"
            # pair, so the doubling reads as doubling and not as two bars that
            # happen to be close together.
            if b.gid == "BUN":
                for i in range(0, len(b.dots), 2):
                    (x0, z0), (x1, z1) = b.dots[i], b.dots[i + 1]
                    mx, my = v.p((x0 + x1) / 2.0, (z0 + z1) / 2.0)
                    c.circle("rebar", mx, my, S.DOT_R * 2.6, "bundle",
                             eid=f"bundle-{i // 2}")
            for i, (x, z) in enumerate(b.dots):
                dx, dy = v.p(x, z)
                c.bar_dot(dx, dy, eid=f"bar-{b.gid}-{i}", title=title)

    # ── dimensions ────────────────────────────────────────────────────────
    y1, y2 = v.bottom + S.DIM_OFF_1, v.bottom + S.DIM_OFF_2
    c.dim_h(v, 0, C, 0, y1, f'C = {_fi(C)}', eid="dim-C")
    c.dim_h(v, C, W, 0, y1, f'B = {_fi(sec.row["B"])}', eid="dim-B")
    c.dim_h(v, 0, W, 0, y2, f'W = {_fi(W)}', eid="dim-W")
    c.dim_h(v, x_front, x_earth, zt, v.top - 7.5, f'T = {_fi(T)}', eid="dim-T")

    c.dim_v(v, 0, F, 0, v.left - S.DIM_OFF_1, f'F = {_fi(F)}', eid="dim-F")
    c.dim_v(v, F, sec.design_z, W, v.right + S.DIM_OFF_1,
            f'DESIGN H = {_fi(sec.H_in)}', side="right", eid="dim-H",
            x_ref_b_in=x_earth)
    c.dim_v(v, F, zt, W, v.right + S.DIM_OFF_2, f'H1 = {_fi(sec.h1)}',
            side="right", eid="dim-H1", x_ref_b_in=x_earth)

    # The two dimensions this view exists to carry, both off the plan.
    c.dim_v(v, aa.crown_z, sec.design_z, x_break, v.right + S.DIM_OFF_1,
            f'{_fi(sec.design_z - aa.crown_z)} MIN  (NOTE 8)', side="right",
            eid="dim-cover")
    c.dim_v(v, F, aa.invert_z, x_break, v.right + S.DIM_OFF_1,
            f'{_fi(aa.invert_z - F)} CLR', side="right", eid="dim-clr-ftg")
    c.dim_v(v, aa.invert_z, aa.crown_z, x_front, v.left - S.DIM_OFF_1,
            f'D = {_fi(aa.pipe_dia)}', eid="dim-D")

    # ── bar marks ─────────────────────────────────────────────────────────
    void_in = W - (C + T)
    void_x = (v.p(x_earth + S.VOID_INSET, 0)[0]
              if v.d(void_in) >= S.VOID_MIN_MM else None)
    _place_marks(c, v, aa, void_x, tags=TAGS)

    if debug:
        _debug_layer(c, aa, v)
    return c.to_svg()


def _break_symbol(v: View, x_in: float, z0_in: float, z1_in: float) -> str:
    """The cylindrical break D89A draws on the barrel: two opposed arcs."""
    mid = (z0_in + z1_in) / 2.0
    r = v.d(abs(z1_in - z0_in) * 0.42)
    a = v.p(x_in, z1_in)
    b = v.p(x_in, mid)
    d = v.p(x_in, z0_in)
    return (f"M {_n(a[0])} {_n(a[1])} "
            f"A {_n(r)} {_n(r)} 0 0 1 {_n(b[0])} {_n(b[1])} "
            f"A {_n(r)} {_n(r)} 0 0 0 {_n(d[0])} {_n(d[1])}")


def _debug_layer(c: Canvas, aa, v: View) -> None:
    for x, z in ((aa.C, aa.crown_z), (aa.C + aa.T, aa.crown_z),
                 (aa.C, aa.invert_z), (aa.C + aa.T, aa.invert_z)):
        px, py = v.p(x, z)
        c.polyline("debug", [(px - 1.1, py), (px + 1.1, py)], "dbg")
        c.polyline("debug", [(px, py - 1.1), (px, py + 1.1)], "dbg")
    c.rect("debug", S.REGION_X, S.REGION_Y, S.REGION_W, S.REGION_H, "dbg")
    for b in aa.bars:
        for name, (x, z) in b.anchors.items():
            px, py = v.p(x, z)
            c.circle("debug", px, py, 1.35, "dbg")
            c.text("debug", px + 1.9, py - 0.7, f"{b.gid}.{name}", "dbgtext",
                   anchor="start")
