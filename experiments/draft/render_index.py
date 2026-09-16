"""Regenerate the single local review page for experimental SVG sheets.

Run this after any family renderer.  It discovers generated SVGs rather than
requiring hand-maintained links, so ``out/index.html`` always exposes the
newest sandbox work.
"""
from __future__ import annotations

from html import escape
from pathlib import Path


OUT = Path(__file__).resolve().parent / "out"
FAMILY_NAMES = {
    "g1": "G Inlet, Type G1", "g2": "G2 Inlet", "g2top": "G2 Inlet Top",
    "g3": "G Inlet, Type G3", "g5": "G Inlet, Type G5",
}


def _family(path: Path) -> str:
    return path.parts[0] if len(path.parts) > 1 else "headwall"


def main() -> None:
    sheets = sorted(p.relative_to(OUT) for p in OUT.rglob("*.svg")
                    if "debug" not in p.name)
    groups: dict[str, list[Path]] = {}
    for sheet in sheets:
        groups.setdefault(_family(sheet), []).append(sheet)
    cards, details = [], []
    for family, files in groups.items():
        name = FAMILY_NAMES.get(family, family.replace("_", " ").title())
        first = '#' + family
        cards.append(f'<a class="card" href="{escape(first)}"><b>{escape(name)}</b>'
                     f'<span>{len(files)} generated SVG review sheets</span></a>')
        links = "".join(f'<li><a href="{escape(p.as_posix())}">{escape(p.as_posix())}</a></li>'
                        for p in files)
        status = ("Envelope review only. Reinforcement placement unresolved."
                  if family in {"g3", "g4", "g5", "g6"} else
                  "Concrete region review only; reinforcement and haunch details pending."
                  if family in {"single_box", "double_box"} else
                  "Experimental drawing; review required.")
        previews = ''.join(
            f'<figure><figcaption>{escape(p.stem)}</figcaption>'
            f'<img loading="lazy" src="{escape(p.as_posix())}" '
            f'alt="{escape(p.stem)}" style="width:100%;height:auto"></figure>'
            for p in files)
        schedules = ''.join('<details><summary>Engine schedule: '
                            + escape(p.stem.removeprefix('schedule_'))
                            + '</summary>' + p.read_text() + '</details>'
                            for p in sorted((OUT / family).glob('schedule_*.html')))
        details.append(f'<section id="{escape(family)}"><h2>{escape(name)}</h2>'
                       f'<p>{status}</p>{schedules}{previews}<details>'
                       f'<summary>Individual files</summary><ul>{links}</ul></details></section>')
    try:
        from experiments.draft.markaudit.page import section_html
        mark_section = section_html()
    except Exception as exc:          # the audit is optional; the page is not
        mark_section = f"<p>mark audit unavailable: {escape(str(exc))}</p>"
    html = f"""<!doctype html><meta charset=\"utf-8\"><title>CNSTRUCT drafting sandbox</title>
<style>body{{margin:0;padding:28px;background:#f6f6f7;color:#111;font:15px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif}}h1{{font-size:20px;margin:0 0 6px}}p{{color:#666;margin:0 0 22px}}.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:16px}}.card{{display:block;background:#fff;border:1px solid #dcdce0;border-radius:8px;padding:16px 18px;text-decoration:none;color:#111}}.card:hover{{border-color:#888}}.card b{{display:block;margin-bottom:4px}}.card span{{color:#777;font-size:13px}}h2{{font-size:13px;letter-spacing:.5px;text-transform:uppercase;color:#555;margin:30px 0 10px}}ul{{columns:3;font-size:13px;margin:0;padding-left:18px}}li{{margin-bottom:3px}}a{{color:#2a5db0;text-decoration:none}}</style>
<style>.pair{{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:12px;margin:8px 0}}.pair img{{width:100%;height:auto;border:1px solid #ddd;background:#fff}}figcaption{{font-size:12px;color:#666;margin-bottom:4px}}.tag{{font-size:11px;background:#e8eef8;color:#2a5db0;border-radius:4px;padding:1px 6px;margin-left:6px}}.tag.off{{background:#f3e5e5;color:#a33}}table{{border-collapse:collapse;font-size:12px;margin:6px 0 14px}}td,th{{border:1px solid #ddd;padding:3px 7px;text-align:left}}details{{margin:10px 0}}summary{{cursor:pointer}}ul.amb{{columns:1;font-size:13px;color:#333}}ul.amb li{{margin-bottom:8px}}h3{{font-size:14px;margin:18px 0 6px}}</style>
<h1>CNSTRUCT drafting sandbox: SVG shop drawings</h1><p>Generated experimental sheets. Regenerate with <code>python3 -m experiments.draft.render_index</code> after each renderer run.</p>
<a href="markaudit/approval/index.html" style="display:block;padding:18px 22px;margin:0 0 24px;background:#111;color:#fff;font-size:22px;font-weight:700;text-decoration:none;border-radius:8px">CURRENT DRAWINGS — APPROVAL QUEUE &rarr;<span style="display:block;font-size:13px;font-weight:400;color:#bbb;margin-top:4px">Production sheets next to the corrected reference, app-style render and debug anchors, per view, with the mark table. Open this for approvals.</span></a>{mark_section}<h2>SVG prototype sheets</h2><div class=\"grid\">{''.join(cards)}</div>{''.join(details)}"""
    (OUT / "index.html").write_text(html)
    print(f"wrote {OUT / 'index.html'} ({len(sheets)} sheets)")


if __name__ == "__main__":
    main()
