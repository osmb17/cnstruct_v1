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
        first = files[0].as_posix()
        cards.append(f'<a class="card" href="{escape(first)}"><b>{escape(name)}</b>'
                     f'<span>{len(files)} generated SVG review sheets</span></a>')
        links = "".join(f'<li><a href="{escape(p.as_posix())}">{escape(p.as_posix())}</a></li>'
                        for p in files)
        details.append(f"<h2>{escape(name)}</h2><ul>{links}</ul>")
    html = f"""<!doctype html><meta charset=\"utf-8\"><title>CNSTRUCT drafting sandbox</title>
<style>body{{margin:0;padding:28px;background:#f6f6f7;color:#111;font:15px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif}}h1{{font-size:20px;margin:0 0 6px}}p{{color:#666;margin:0 0 22px}}.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:16px}}.card{{display:block;background:#fff;border:1px solid #dcdce0;border-radius:8px;padding:16px 18px;text-decoration:none;color:#111}}.card:hover{{border-color:#888}}.card b{{display:block;margin-bottom:4px}}.card span{{color:#777;font-size:13px}}h2{{font-size:13px;letter-spacing:.5px;text-transform:uppercase;color:#555;margin:30px 0 10px}}ul{{columns:3;font-size:13px;margin:0;padding-left:18px}}li{{margin-bottom:3px}}a{{color:#2a5db0;text-decoration:none}}</style>
<h1>CNSTRUCT drafting sandbox: SVG shop drawings</h1><p>Generated experimental sheets. Regenerate with <code>python3 -m experiments.draft.render_index</code> after each renderer run.</p><div class=\"grid\">{''.join(cards)}</div>{''.join(details)}"""
    (OUT / "index.html").write_text(html)
    print(f"wrote {OUT / 'index.html'} ({len(sheets)} sheets)")


if __name__ == "__main__":
    main()
