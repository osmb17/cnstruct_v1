"""Generate dimensioned D80/D81 concrete-region review sheets.

These are explicitly geometry-only reviews pending reinforcement placement.
Run from the repository root: python3 -m experiments.draft.render_boxes.
"""
from pathlib import Path

from .draft.box_culvert import build
from .draft.svg import Canvas, View
from .draft import style as S
from .render_index import main as refresh_index
from vistadetail.engine.schema import fmt_inches

OUT = Path(__file__).resolve().parent / "out"
CASES = {"small": (4, 2, 10), "typical": (8, 6, 10), "large": (14, 12, 20)}


def render(g):
    v = View(0, 0, g.width_in, g.height_in)
    c = Canvas(v)
    standard = "D80" if g.barrels == 1 else "D81"
    c.sheet_frame(f"{standard} · BOX CULVERT · CONCRETE REGION REVIEW",
                  "GEOMETRY ONLY · REINFORCEMENT AND HAUNCH DETAILS PENDING",
                  f"SCALE {v.scale_label}")
    for name, (x, z, w, h) in g.regions:
        c.polyline("concrete", [v.p(x, z), v.p(x+w, z),
                                v.p(x+w, z+h), v.p(x, z+h)],
                   "conc", eid=name, close=True)
    for i in range(g.barrels):
        x = g.wall_in + i * (g.span_in + g.wall_in)
        c.dim_h(v, x, x+g.span_in, g.invert_in,
                v.bottom+S.DIM_OFF_1, f"S = {fmt_inches(g.span_in)}",
                eid=f"span-{i}")
    c.dim_h(v, 0, g.width_in, 0, v.bottom+S.DIM_OFF_2,
            fmt_inches(g.width_in), eid="overall-width")
    c.dim_v(v, g.invert_in, g.invert_in+g.clear_height_in, g.width_in,
            v.right+S.DIM_OFF_1, f"H = {fmt_inches(g.clear_height_in)}",
            side="right", eid="clear-height")
    c.text("text", 148.5, 175,
           f"T1 roof {fmt_inches(g.roof_in)} · T2 walls {fmt_inches(g.wall_in)} · T3 invert {fmt_inches(g.invert_in)}",
           "note")
    return c.to_svg()


def main():
    for kind, folder in (("Box Culvert", "single_box"),
                         ("Double Box Culvert", "double_box")):
        dest = OUT / folder
        dest.mkdir(parents=True, exist_ok=True)
        for label, (span, height, cover) in CASES.items():
            g = build(kind, dict(span_ft=span, height_ft=height,
                                 max_earth_cover_ft=cover))
            (dest / f"geometry_{label}.svg").write_text(render(g))
    refresh_index()


if __name__ == "__main__":
    main()
