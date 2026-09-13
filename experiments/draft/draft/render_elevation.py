"""
Elevation -> SVG.

Same drafting system as the section, deliberately: the same fixed sheet, the
same View and snapped scale, the same style module, the same dimension and
leader primitives, and the same crossing-resolving mark placer, imported rather
than reimplemented. The only thing this file owns is which bars hang where.
"""
from __future__ import annotations

from vistadetail.engine.schema import fmt_inches

from . import style as S
from .render_section import _fi, _place_marks
from .svg import Canvas, View, _n

# gid, anchor, zone, bias. Same four-tuple the section uses.
#
# The elevation has no interior void to speak of, so every mark hangs in a sheet
# margin. Wall bars go left, footing bars right.
TAGS = [
    ("TW", "mid_bar",  "right", "down"),
    ("VW", "mid_bar",  "left",  "down"),
    ("LW", "mid_bar",  "left",  "down"),
    ("LI", "top_mat",  "left",  "up"),
    ("D1", "heel_dot", "right", "up"),
]


def render(elev, *, debug: bool = False) -> str:
    sec = elev.sec
    L, F, zt = elev.L, elev.F, elev.zt
    v = View(0, 0, L, zt)
    c = Canvas(v)

    c.sheet_frame("STRAIGHT HEADWALL  ·  FRONT ELEVATION",
                  f'CALTRANS {sec.case}   ·   L = {_fi(L)}   ·   '
                  f'DESIGN H = {_fi(sec.H_in)}',
                  f"SCALE  {v.scale_label}")

    # No ground treatment here. The backfill is BEHIND this face, so hatching
    # across the wall would be a lie; the section is where the earth belongs.
    # The design-H line itself is still drawn, below, as a construction line.

    # ── concrete ──────────────────────────────────────────────────────────
    # Wall and footing are one pour and the same length, so the outline is a
    # single rectangle; the top of footing is a construction line inside it, not
    # an edge, so it is drawn lighter.
    c.polyline("concrete", [v.p(x, z) for x, z in
                            ((0, 0), (L, 0), (L, zt), (0, zt))], "conc",
               eid="concrete-outline", title="Headwall elevation", close=True)
    c.polyline("concrete", [v.p(0, F), v.p(L, F)], "constr",
               eid="top-of-footing")
    # The design-H line the freeboard is measured from.
    c.polyline("concrete", [v.p(0, sec.design_z), v.p(L, sec.design_z)],
               "constr", eid="design-h-line")

    # ── pipe openings ─────────────────────────────────────────────────────
    for i, (xc, zc) in enumerate(getattr(elev, "pipe_centres", [])):
        px, py = v.p(xc, zc)
        c.circle("concrete", px, py, v.d(elev.pipe_dia / 2.0), "conc",
                 eid=f"pipe-{i}", title=f'{elev.pipe_dia:g}" pipe')
        c.polyline("dim", [(px, py - v.d(elev.pipe_dia * 0.62)),
                           (px, py + v.d(elev.pipe_dia * 0.62))], "dim")

    # ── steel ─────────────────────────────────────────────────────────────
    for b in elev.bars:
        title = f"{b.gid}  {b.qty} ~ {b.size} x {fmt_inches(b.length_in)}"
        if b.kind == "lines":
            for i, ((x0, z0), (x1, z1)) in enumerate(b.lines):
                c.polyline("rebar", [v.p(x0, z0), v.p(x1, z1)], "rebar",
                           eid=f"bar-{b.gid}-{i}", title=title)
        else:
            for i, (x, z) in enumerate(b.dots):
                px, py = v.p(x, z)
                c.bar_dot(px, py, eid=f"bar-{b.gid}-{i}", title=title)

    # ── dimensions ────────────────────────────────────────────────────────
    # L across the top, exactly as the plan draws it.
    c.dim_h(v, 0, L, zt, v.top - 7.5, f'L = {_fi(L)}', eid="dim-L")

    # The same vertical stack the section carries, so the two views agree on
    # sight: DESIGN H, then H1 above it, F below, freeboard called out.
    c.dim_v(v, F, sec.design_z, L, v.right + S.DIM_OFF_1,
            f'DESIGN H = {_fi(sec.H_in)}', side="right", eid="dim-H")
    c.dim_v(v, F, zt, L, v.right + S.DIM_OFF_2, f'H1 = {_fi(sec.h1)}',
            side="right", eid="dim-H1")
    c.dim_v(v, sec.design_z, zt, L, v.right + S.DIM_OFF_1,
            f'{_fi(zt - sec.design_z)} MIN', side="right", eid="dim-freeboard")
    c.dim_v(v, 0, F, 0, v.left - S.DIM_OFF_1, f'F = {_fi(F)}', eid="dim-F")

    # 1.5H Min from pipe centreline to end of wall (Note 1), when there is a pipe.
    if getattr(elev, "pipe_centres", []):
        xc = elev.pipe_centres[-1][0]
        c.dim_h(v, xc, L, zt, v.top - 15.0,
                f'1.5H MIN = {_fi(1.5 * sec.H_in)}', eid="dim-15h")

    # ── bar marks ─────────────────────────────────────────────────────────
    _place_marks(c, v, elev, None, tags=TAGS)

    if debug:
        _debug_layer(c, elev, v)
    return c.to_svg()


def _debug_layer(c: Canvas, elev, v: View) -> None:
    sec = elev.sec
    for x, z in ((0, 0), (elev.L, 0), (elev.L, elev.zt), (0, elev.zt),
                 (0, sec.F), (elev.L, sec.design_z)):
        px, py = v.p(x, z)
        c.polyline("debug", [(px - 1.1, py), (px + 1.1, py)], "dbg")
        c.polyline("debug", [(px, py - 1.1), (px, py + 1.1)], "dbg")
    c.rect("debug", S.REGION_X, S.REGION_Y, S.REGION_W, S.REGION_H, "dbg")
    for b in elev.bars:
        for name, (x, z) in b.anchors.items():
            px, py = v.p(x, z)
            c.circle("debug", px, py, 1.35, "dbg")
            c.text("debug", px + 1.9, py - 0.7, f"{b.gid}.{name}", "dbgtext",
                   anchor="start")
