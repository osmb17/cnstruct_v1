"""G5 splice crank review: user-approved 2-inch offset, 2026-09-15.

This dimensions the crank only. Its translation/rotation into the curb and
remaining bends require the curb profile; no installation is implied.
"""
from dataclasses import dataclass
from math import isfinite, sqrt

from .svg import Canvas, View
from vistadetail.engine.schema import fmt_inches

DRAWN_OFFSET_IN = 2.0


@dataclass(frozen=True)
class Crank:
    offset: float
    diagonal: float
    rise: float
    schedule_offset: float
    stock_length: float
    qty: int
    size: str


def build(row):
    if row.rule_mark != "CS" or row.bend_type not in {"0", "0B"}:
        raise ValueError("Expected a G5 custom CS dowel")
    diagonal = float(row.leg_d_in)
    if not isfinite(diagonal) or diagonal <= DRAWN_OFFSET_IN:
        raise ValueError("Diagonal must exceed the approved offset")
    return Crank(DRAWN_OFFSET_IN, diagonal,
                 sqrt(diagonal ** 2 - DRAWN_OFFSET_IN ** 2),
                 float(row.leg_c_in), row.length_in, row.qty, row.size)


def render(g):
    v = View(-3, -2, g.offset + 3, g.rise + 2)
    c = Canvas(v)
    c.sheet_frame("G5 · CS CRANK GEOMETRY REVIEW",
                  "LOCAL CRANK ONLY · CURB INSTALLATION PENDING",
                  f"SCALE {v.scale_label}")
    p0, p1 = (0, 0), (g.offset, g.rise)
    c.polyline("rebar", [v.p(*p0), v.p(*p1)], "rebar",
               eid="bar-CS-crank", title="CS local diagonal; remaining bends not shown")
    c.dim_h(v, 0, g.offset, 0, v.bottom + 10,
            'OFFSET = 2"', z_ref_b_in=g.rise, eid="dim-offset")
    mid = v.p(g.offset / 2, g.rise / 2)
    c.leader(mid, 210, 72, f"CS {g.size} · DIAGONAL {fmt_inches(g.diagonal)}",
             side="right", eid="leader-CS")
    c.text("text", 148.5, 150,
           f"Engine: {g.qty} bars · stock {fmt_inches(g.stock_length)} · stored offset {fmt_inches(g.schedule_offset)}",
           "note")
    c.text("text", 148.5, 157,
           "Drawing offset approved at 2 inches; engine stock length unchanged and requires reconciliation.",
           "note")
    return c.to_svg()
