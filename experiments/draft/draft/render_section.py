"""
Section -> SVG. The drawing itself: concrete, steel, dimensions, bar marks.

Annotation PLACEMENT is template-authored: TAGS below says which zone each mark
hangs in and whether its tag sits above or below the steel. Annotation TARGETS
are not authored: every leader ends on a NAMED ANCHOR of a real bar object, so
the arrow follows that steel when the inputs change.

Leader geometry: text on a short horizontal shoulder, then an angled run at a
nominal 30 degrees, then an arrowhead exactly on the anchor. The tag's height is
DERIVED from its anchor and that nominal angle, then pushed apart to a minimum
pitch. Deriving it is what keeps two leaders on one side from crossing: they
stay in the same order as the bars they point at.
"""
from __future__ import annotations

from vistadetail.engine.schema import fmt_inches

from . import style as S
from .svg import Canvas, View, _n

# gid, anchor name, zone, bias
#
#   zone  "left"  / "right" : the fixed tag columns in the sheet margins
#         "void"            : inside the drawing, in the open air over the heel
#   bias  "down" / "up"     : which way the tag sits off its anchor, and so
#                             which way the angled run leans
#
# Wall bars go in the void where there is room for them: a mark set two feet
# from its own bar reads better than the same mark set eight feet away in the
# margin, and it fills the emptiness that made the first pass look sparse.
# Footing marks bias UP so their leaders come down out of the clear air over the
# toe rather than fighting each other inside a 1'-0" slab.
TAGS = [
    ("VW", "body_mid",  "left",  "down"),
    ("LW", "face_air",  "left",  "down"),
    ("LI", "top_row",   "left",  "up"),
    # ST joins the LEFT column. On the right it shared a column with D1, and
    # because their anchors sit 2'-0" apart in x, ordering the column by anchor
    # HEIGHT was not enough to keep the two leaders from crossing near the heel.
    ("ST", "riser",     "left",  "up"),
    ("TF", "toe",       "left",  "up"),
    ("TW", "pair_top",  "void",  "down"),
    ("CB", "body_mid",  "void",  "down"),
    ("WS", "leg_earth", "void",  "down"),
    ("D1", "heel",      "right", "up"),
]

# Tags may range over this band of the sheet; outside it they would foul the
# title block or the top border.
TAG_LO = S.REGION_Y - 8.0
TAG_HI = S.SHEET_H - S.BORDER - S.TITLE_H - 4.0


def _fi(inches: float) -> str:
    """Feet-inches, but a value under a foot reads as inches."""
    if abs(inches) < 12.0:
        return f'{int(round(inches * 8)) / 8.0:g}"'
    return fmt_inches(inches)


def _path_d(view: View, segs) -> str:
    """Section path segments -> an SVG path string in paper mm."""
    out = []
    for seg in segs:
        if seg[0] in ("M", "L"):
            x, y = view.p(seg[1], seg[2])
            out.append(f"{seg[0]} {_n(x)} {_n(y)}")
        elif seg[0] == "A":
            _, r, sweep, ex, ez = seg
            x, y = view.p(ex, ez)
            rr = view.d(r)
            out.append(f"A {_n(rr)} {_n(rr)} 0 0 {sweep} {_n(x)} {_n(y)}")
    return " ".join(out)


def _stack(ys: list[float], lo: float, hi: float) -> list[float]:
    """Push a column of tag heights apart to TAG_MIN_SEP, keeping their order."""
    n = len(ys)
    if n == 0:
        return []
    out, floor = [], lo
    for y in ys:
        v = max(floor, y)
        out.append(v)
        floor = v + S.TAG_MIN_SEP
    ceil = hi
    for k in range(n - 1, -1, -1):
        out[k] = min(out[k], ceil)
        ceil = out[k] - S.TAG_MIN_SEP
    if n > 1 and (hi - lo) < S.TAG_MIN_SEP * (n - 1):
        step = (hi - lo) / (n - 1)
        out = [lo + k * step for k in range(n)]
    return out


def _tag_heights(items, knee: float) -> list[float]:
    """Ideal tag height per item, then pushed apart to the minimum pitch.

    30 degrees is the target slope, but a mark in the sheet margin can sit 70 mm
    from its bar and a true 30 degrees there would throw the tag off the sheet.
    The rise is capped: short leaders get the full angle, long ones get as much
    as the cap allows, and none of them comes out flat.
    """
    ideals = []
    for anchor_mm, _b, _gid, bias in items:
        rise = min(abs(anchor_mm[0] - knee) * S.LEADER_TAN, S.LEADER_RISE_MAX)
        ideals.append(anchor_mm[1] + (rise if bias == "down" else -rise))
    return _stack(ideals, TAG_LO, TAG_HI)


def _crosses(p1, p2, q1, q2) -> bool:
    """Do segments p1-p2 and q1-q2 properly intersect?"""
    def side(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2 = side(p1, p2, q1), side(p1, p2, q2)
    d3, d4 = side(q1, q2, p1), side(q1, q2, p2)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def _place_marks(c: Canvas, v: View, sec, void_x: float | None,
                 hidden: frozenset = frozenset(), tags=None):
    """Resolve every tag to a column, derive its height, and draw the leaders.

    Shared by the section and the elevation. It only needs the view's objects to
    answer ``bar(gid)`` and carry ``anchors`` and ``tag``, which is why the
    elevation reuses it wholesale instead of growing a second placer that would
    have to be kept in step.
    """
    cols: dict[str, list] = {}
    for gid, anchor, zone, bias in (TAGS if tags is None else tags):
        b = sec.bar(gid)
        if b is None or anchor not in b.anchors or gid in hidden:
            continue                       # a mark this cut does not show
        if zone == "void" and void_x is None:
            zone = "right"                 # no room in the void: use the margin
        tag_x = {"left": S.TAG_L_X, "right": S.TAG_R_X,
                 "void": void_x}[zone]
        side = "left" if zone == "left" else "right"
        cols.setdefault((tag_x, side), []).append(
            (v.p(*b.anchors[anchor]), b, gid, bias))

    for (tag_x, side), items in sorted(cols.items()):
        knee = tag_x + (S.LEADER_STUB if side == "left" else -S.LEADER_STUB)
        # Start from a FAN ordering: the slope each leader would need from the
        # middle of the tag band. Sorting by anchor HEIGHT alone is only safe
        # when the targets are a similar distance away, and they are not (LI is
        # tagged 3" in from the toe, ST 2'-5" in), so the short steep leader
        # dives under the long shallow one.
        mid = (TAG_LO + TAG_HI) / 2.0
        items.sort(key=lambda it: (it[0][1] - mid) / max(1e-6, abs(it[0][0] - knee)))

        # The fan is a good guess, not a guarantee: it measures the slope from
        # one shared origin, while each tag ends up at its own height. So place,
        # test the drawn segments for real intersections, swap the offending
        # pair and place again. Bounded, and it settles in one or two passes.
        ys = _tag_heights(items, knee)
        for _ in range(len(items) * len(items)):
            hit = next(((i) for i in range(len(items) - 1)
                        if _crosses((knee, ys[i]), items[i][0],
                                    (knee, ys[i + 1]), items[i + 1][0])), None)
            if hit is None:
                break
            items[hit], items[hit + 1] = items[hit + 1], items[hit]
            ys = _tag_heights(items, knee)

        for (anchor_mm, b, gid, _bias), ty in zip(items, ys):
            c.leader(anchor_mm, tag_x, ty, b.tag, side=side, eid=f"leader-{gid}")


def render(sec, *, debug: bool = False, show_st: bool = True) -> str:
    W, F, T, C, zt = sec.W, sec.F, sec.T, sec.C, sec.zt
    v = View(0, 0, W, zt)
    c = Canvas(v)
    x_front, x_earth = C, C + T
    hidden = frozenset() if show_st else frozenset({"ST"})

    c.sheet_frame("STRAIGHT HEADWALL  ·  TYPICAL SECTION",
                  f'CALTRANS {sec.case}   ·   L = {_fi(sec.L_in)}   ·   '
                  f'H = {_fi(sec.H_in)}',
                  f"SCALE  {v.scale_label}")

    # ── earth ─────────────────────────────────────────────────────────────
    # Backfill is on the heel side, so the LEFT stem face is the exposed one.
    # The surface sits ON the design-H line: that is what DESIGN "H" measures up
    # to on D89A, and the 1'-0" Min above it is freeboard.
    c.ground(v, x_earth, sec.design_z, v.right)

    # ── concrete ──────────────────────────────────────────────────────────
    # One outline for the whole T: stem and footing are a single pour, so no
    # line is drawn across the joint.
    prof = [(0, 0), (W, 0), (W, F), (x_earth, F), (x_earth, zt),
            (x_front, zt), (x_front, F), (0, F)]
    c.polyline("concrete", [v.p(x, z) for x, z in prof], "conc",
               eid="concrete-outline", title="Headwall section, cast monolithic",
               close=True)

    # ── steel ─────────────────────────────────────────────────────────────
    for b in sec.bars:
        if b.gid in hidden:
            continue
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
    c.dim_h(v, 0, C, 0, y1, f'C = {_fi(C)}', eid="dim-C")
    c.dim_h(v, C, W, 0, y1, f'B = {_fi(sec.row["B"])}', eid="dim-B")
    c.dim_h(v, 0, W, 0, y2, f'W = {_fi(W)}', eid="dim-W")

    # Cover reads as a real dimension in the lane beside F, so it can never be
    # mistaken for a bar mark and nothing crosses the concrete to reach it.
    # It measures CLEAR cover: bottom of pour to the bottom of the lowest bar,
    # which is what "3" CLR" means on the reference sheet, not the bar centre.
    c.dim_v(v, 0, sec.cover_bot, 0, v.left - S.DIM_OFF_1,
            f'{_fi(sec.cover_bot)} CLR', eid="dim-clr", tight_text="below")
    c.dim_v(v, 0, F, 0, v.left - S.DIM_OFF_2, f'F = {_fi(F)}', eid="dim-F")

    # The D89A stack, inboard to outboard: DESIGN "H" to the design line, then
    # H1 to the top of wall, both bottoming out on the TOP OF FOOTING, with the
    # 1'-0" Min extension called out between them. F is dimensioned separately
    # on the left, exactly as the plan does it.
    c.dim_v(v, F, sec.design_z, W, v.right + S.DIM_OFF_1,
            f'DESIGN H = {_fi(sec.H_in)}', side="right", eid="dim-H",
            x_ref_b_in=x_earth)
    c.dim_v(v, F, zt, W, v.right + S.DIM_OFF_2, f'H1 = {_fi(sec.h1)}',
            side="right", eid="dim-H1", x_ref_b_in=x_earth)
    # The freeboard shares DESIGN H's lane and simply stacks on top of it, which
    # is how D89A arranges the two.
    c.dim_v(v, sec.design_z, zt, x_earth, v.right + S.DIM_OFF_1,
            f'{_fi(zt - sec.design_z)} MIN', side="right", eid="dim-freeboard")

    c.dim_h(v, x_front, x_earth, zt, v.top - 7.5, f'T = {_fi(T)}', eid="dim-T")

    # ── notes ─────────────────────────────────────────────────────────────
    px, py = v.p(x_front, zt - 9.0)
    c.leader((px, py), S.TAG_L_X, py - S.LEADER_RISE_MAX, '2" CLR TYP',
             side="left", eid="note-cover")

    # ── bar marks ─────────────────────────────────────────────────────────
    void_in = W - (C + T)
    void_x = (v.p(x_earth + S.VOID_INSET, 0)[0]
              if v.d(void_in) >= S.VOID_MIN_MM else None)
    # A bar left off the drawing must lose its mark too, or the leader points at
    # steel that is not there.
    _place_marks(c, v, sec, void_x, hidden=hidden)

    if debug:
        _debug_layer(c, sec, v, void_x)
    return c.to_svg()


def _debug_layer(c: Canvas, sec, v: View, void_x) -> None:
    """Anchors, ids and geometry points, over the finished drawing."""
    for x, z in [(0, 0), (sec.W, 0), (sec.W, sec.F), (sec.C + sec.T, sec.F),
                 (sec.C + sec.T, sec.zt), (sec.C, sec.zt), (sec.C, sec.F),
                 (0, sec.F)]:
        px, py = v.p(x, z)
        c.polyline("debug", [(px - 1.1, py), (px + 1.1, py)], "dbg")
        c.polyline("debug", [(px, py - 1.1), (px, py + 1.1)], "dbg")
    c.rect("debug", S.REGION_X, S.REGION_Y, S.REGION_W, S.REGION_H, "dbg")
    if void_x:
        c.polyline("debug", [(void_x, v.top), (void_x, v.bottom)], "dbg")
    for b in sec.bars:
        for name, (x, z) in b.anchors.items():
            px, py = v.p(x, z)
            c.circle("debug", px, py, 1.35, "dbg")
            c.text("debug", px + 1.9, py - 0.7, f"{b.gid}.{name}", "dbgtext",
                   anchor="start")
        for x, z in b.dots:
            px, py = v.p(x, z)
            c.polyline("debug", [(px - 1.6, py - 1.6), (px + 1.6, py + 1.6)],
                       "dbg")
