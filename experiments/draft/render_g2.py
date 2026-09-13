"""
Render the G2 Inlet representative pass: new SVG plan + Section C-C, the
CURRENT production gallery for the same inputs (before), and a comparison page.

    python3 -m experiments.draft.render_g2

Writes ONLY into experiments/draft/out/g2/. Production renderers are CALLED,
never modified.
"""
from __future__ import annotations

import base64
import contextlib
import io
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLBACKEND", "Agg")
OUT = Path(__file__).resolve().parent / "out" / "g2"

CASES = {
    "default": {},
    "large":   {"x_dim_ft": 8.0, "y_dim_ft": 6.0, "wall_height_ft": 8.0,
                "wall_thick_in": 12},
    "small":   {"x_dim_ft": 3.0, "wall_height_ft": 2.0, "wall_thick_in": 9},
}


def inputs(over: dict) -> dict:
    from vistadetail.engine.templates import TEMPLATE_REGISTRY
    t = TEMPLATE_REGISTRY["G2 Inlet"]
    raw = {i.name: i.default for i in t.inputs if i.default is not None}
    raw.update(over)
    return raw


def bars_for(raw: dict):
    from vistadetail.engine.calculator import generate_barlist
    from vistadetail.engine.reasoning_logger import ReasoningLogger
    from vistadetail.engine.templates import TEMPLATE_REGISTRY
    with contextlib.redirect_stdout(io.StringIO()):
        return generate_barlist(TEMPLATE_REGISTRY["G2 Inlet"], raw,
                                ReasoningLogger(sheet=None), call_ai=False)


def production_gallery(raw: dict) -> list[dict]:
    """The CURRENT views, exactly as /api/diagram builds them."""
    from web import diagram_gallery
    return diagram_gallery.render_gallery(
        "G2 Inlet", diagram_gallery.add_diagram_annotations(dict(raw)))


def main() -> None:
    from experiments.draft.draft import g2_inlet, render_g2
    OUT.mkdir(parents=True, exist_ok=True)
    page = []
    notes: list[str] = []
    for lbl, over in CASES.items():
        raw = inputs(over)
        bars = bars_for(raw)
        g = g2_inlet.build(bars, raw)
        cc = render_g2.render_cc(g)
        plan = render_g2.render_plan(g)
        (OUT / f"g2_section_cc_{lbl}.svg").write_text(cc)
        (OUT / f"g2_plan_{lbl}.svg").write_text(plan)
        (OUT / f"g2_section_cc_{lbl}_debug.svg").write_text(
            render_g2.render_cc(g, debug=True))
        (OUT / f"g2_plan_{lbl}_debug.svg").write_text(
            render_g2.render_plan(g, debug=True))
        before = {}
        for v in production_gallery(raw):
            fn = OUT / f"before_{lbl}_{v['kind']}_{v['name'][:12].replace(' ', '_')}.png"
            fn.write_bytes(v["png"])
            before[v["name"]] = v["png"]
        page.append((lbl, raw, cc, plan, before))
        for n in g.open_conventions():
            if n not in notes:
                notes.append(n)

    (OUT / "compare.html").write_text(_html(page, notes))
    print(f"wrote {OUT}")
    for f in sorted(OUT.iterdir()):
        print(f"  {f.name:44} {f.stat().st_size:>9,} B")
    print("\ndrawing conventions assumed (engine untouched):")
    for n in notes:
        print(f"  · {n}")


def _html(page, notes) -> str:
    def png(b):
        return ('<img alt="" src="data:image/png;base64,'
                + base64.b64encode(b).decode() + '">')

    def card(t, s, body):
        return (f'<figure><figcaption><b>{t}</b><span>{s}</span></figcaption>'
                f'<div class="frame">{body}</div></figure>')

    blocks = []
    for lbl, raw, cc, plan, before in page:
        desc = (f'X = {raw["x_dim_ft"]}&prime; &middot; H = {raw["wall_height_ft"]}&prime; '
                f'&middot; T = {raw["wall_thick_in"]}&Prime; &middot; {raw["grate_type"]}')
        after = (card("AFTER &mdash; SECTION C-C", "vector, fixed A4, shared system", cc)
                 + card("AFTER &mdash; PLAN", "vector, fixed A4, shared system", plan))
        bef = "".join(card(f"BEFORE &mdash; {name}", "current production, raster", png(b))
                      for name, b in before.items()
                      if "Section C-C" in name or "Plan" in name or "Isometric" not in name)
        blocks.append(f"<h2>{lbl.upper()}  &middot;  {desc}</h2>"
                      f'<div class="stack">{after}</div><div class="row">{bef}</div>')
    items = "".join(f"<li>{n}</li>" for n in notes)
    return f"""<!doctype html><meta charset="utf-8"><title>G2 Inlet: before/after</title>
<style>
 body{{margin:0;padding:24px;background:#f6f6f7;color:#111;font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}}
 h1{{font-size:17px;margin:0 0 14px}} h2{{font-size:13px;margin:28px 0 10px;letter-spacing:.5px;text-transform:uppercase;color:#555}}
 .row{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;align-items:start}}
 .stack{{display:grid;grid-template-columns:1fr;gap:14px;margin-bottom:14px}}
 figure{{margin:0;background:#fff;border:1px solid #dcdce0;border-radius:8px;overflow:hidden}}
 figcaption{{padding:9px 12px;border-bottom:1px solid #ececed;font-size:12px;letter-spacing:.4px}}
 figcaption span{{display:block;color:#888;font-weight:400;letter-spacing:0;margin-top:2px}}
 .frame{{padding:10px;display:flex;justify-content:center}} img,svg{{max-width:100%;height:auto}}
 .open{{margin-top:22px;background:#fff;border:1px solid #dcdce0;border-radius:8px;padding:12px 16px;font-size:12.5px;color:#444}}
 .open ul{{margin:8px 0 0;padding-left:18px}} .open li{{margin-bottom:5px}}
 @media (max-width:1100px){{.row{{grid-template-columns:1fr}}}}
</style>
<h1>G2 Inlet &mdash; representative pass, before and after</h1>
{"".join(blocks)}
<div class="open"><b>Drawing conventions this pass had to assume (engine untouched)</b><ul>{items}</ul></div>
"""


if __name__ == "__main__":
    main()
