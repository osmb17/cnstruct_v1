"""Render isolated G3/G5 curb-inlet SVG review sheets."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
OUT = Path(__file__).resolve().parent / "out"

CASES = {"typical": {}, "small": {"y_dim_ft": 2.0},
         "thick": {"y_dim_ft": 6.5, "wall_thick_in": 10.0}}


def main() -> None:
    from experiments.draft.draft import g35_curb, render_g1
    from experiments.draft.render_g1 import bars_for, inputs
    for typ in ("G3", "G5"):
        dest = OUT / typ.lower(); dest.mkdir(parents=True, exist_ok=True)
        for label, over in CASES.items():
            raw = inputs({"inlet_type": typ, **over})
            g = g35_curb.build(bars_for(raw), raw)
            (dest / f"{typ.lower()}_section_{label}.svg").write_text(render_g1.render_aa(g))
            (dest / f"{typ.lower()}_plan_{label}.svg").write_text(render_g1.render_plan(g))
            from experiments.draft.draft.review_sheet import schedule
            (dest / f"schedule_{label}.html").write_text(schedule(g.engine_bars))
            if typ == "G5" and label == "typical":
                from experiments.draft.draft import g5_splice
                cs = next(b for b in g.engine_bars if b.rule_mark == "CS")
                (dest / "g5_cs_crank_detail.svg").write_text(
                    g5_splice.render(g5_splice.build(cs)))
    from experiments.draft.render_index import main as refresh_index
    refresh_index()
    print("wrote G3/G5 SVG review sheets")


if __name__ == "__main__":
    main()
