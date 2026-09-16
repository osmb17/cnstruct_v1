"""
CURRENT DRAWINGS -- APPROVAL QUEUE

For each structure in a batch and each of its production views:
    correction / reference scan  |  current PDF sheet  |  app-style render  |  debug anchor view
and under them the mark table: MARK | BAR/FAMILY | ANCHOR TYPE | STATUS,
including the bars this view deliberately does NOT mark and why.

The app-style render replays the client's rule (anchor + server tag_layout
direction * reach, label at the leader end) with PIL, so what is shown is the
same placement the app computes from the same data.

    python3 -m experiments.draft.markaudit.approval            # rebuild
"""
from __future__ import annotations

import io, json, math, os
from html import escape
from pathlib import Path

import fitz
from PIL import Image, ImageDraw, ImageFont

from web import bar_zones
from web.pdf_shopdrawings import short_note, suggest_tag_layout
from .audit import CASES, OUT, run_case, tag_join, overlay
from .page import CORRECTIONS

Q = Path(OUT) / "approval"

# Batches in review order. Only structures listed here appear in the queue.
BATCHES = [
    ("BATCH 1", ["GO Inlet", "GDO Inlet", "Straight Headwall"]),
]
APPROVED_REFERENCE = ["G2 Inlet"]

# Why a bar carries no mark on a view (rule_mark -> reason), per template.
# Anything untagged and not listed here is reported as UNEXPLAINED.
OMIT_REASONS = {
    "GO Inlet": {
        "HWT": "not on this cut: horizontals of the width walls, which A-A does not cut",
        "HWB": "not on this cut: horizontals of the width walls, which A-A does not cut",
    },
    "GDO Inlet": {
        "HWT": "not on this cut: horizontals of the width walls, which B-B does not cut",
        "HWB": "not on this cut: horizontals of the width walls, which B-B does not cut",
    },
    "Straight Headwall": {
        "WS": "not drawn; spreader call-out struck on the corrected D89 sheet",
        "ST": "not drawn; 'No call out for standees' (corrected D89 sheet)",
        "PH": "pipe hoop: no view draws the pipe-opening steel",
        "PO": "pipe-opening bars: no view draws the pipe-opening steel",
    },
    "G2 Inlet": {
        "H2": "H-H shows one dot column; H1 takes it (X/Y not separable on this cut)",
        "H4": "H-H shows one dot column; H3 takes it",
        "V2": "H-H shows one vertical line; V1 takes it",
        "PB1": "pipe-opening bars: the ring is the opening, no sheet draws them",
        "PB2": "pipe-opening bars: the ring is the opening, no sheet draws them",
        "BM1@Section H-H (D72B)": "not on this cut: H-H is the deck corner, the floor slab is not drawn",
        "BM2@Section H-H (D72B)": "not on this cut: H-H is the deck corner, the floor slab is not drawn",
    },
}
AMBIGUITIES = {
    "G2 Inlet": ["S500/S501 numbering: Waldo's C-C page and barlist page disagree on which "
                 "mat is S500; placement is settled by bar length, the numbers are his call."],
}
ANCHOR_WORDS = {"dot": "dot", "hline": "bar line (horizontal)", "vline": "bar line (vertical)",
                "ink": "bar (curved)", "fixed": "feature"}
FAMILY = lambda note, bar: short_note(note, getattr(bar, "notes", "") or "") or "-"


def _font(size):
    try:
        return ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", size)
    except Exception:
        return ImageFont.load_default()


def app_style(png: bytes, zones: dict, tagged: list, layout: dict, width=900) -> Image.Image:
    """Replay DiagramBarTags: anchor + ux/uy * reach*W, label at the leader end."""
    im = Image.open(io.BytesIO(png)).convert("RGB")
    s = width / im.width
    im = im.resize((width, int(im.height * s)))
    W, H = im.size
    pad = 60
    canvas = Image.new("RGB", (W + 2 * pad, H + 2 * pad), (246, 246, 247))
    canvas.paste(im, (pad, pad))
    d = ImageDraw.Draw(canvas)
    fb, fn = _font(12), _font(11)
    placed = []
    items = []
    for zname, bar, note in tagged:
        z = zones[zname]
        items.append((z["y"], z["x"], zname, bar, note))
    items.sort()
    for _y, _x, zname, bar, note in items:
        z = zones[zname]; lay = layout.get(zname, {"ux": 1, "uy": 0, "reach": 0.05})
        ax, ay = pad + z["x"] * W, pad + z["y"] * H
        l1 = f"MK {bar.mark or bar.rule_mark}"; l2 = FAMILY(note, bar)
        w = max(d.textlength(l1, font=fb), d.textlength(l2, font=fn)) + 10
        h = 32
        for step in range(4):
            r = lay["reach"] * W + step * (h + 6)
            px, py = ax + lay["ux"] * r, ay + lay["uy"] * r
            x0 = px - w / 2 + lay["ux"] * w / 2
            y0 = py - h / 2 + lay["uy"] * h / 2
            if not any(x0 < bx + bw + 4 and bx < x0 + w + 4 and y0 < by + bh + 4 and by < y0 + h + 4
                       for bx, by, bw, bh in placed):
                break
        x0 = min(max(0, x0), canvas.width - w); y0 = min(max(0, y0), canvas.height - h)
        placed.append((x0, y0, w, h))
        fx = min(max(ax, x0), x0 + w); fy = min(max(ay, y0), y0 + h)
        d.line([(fx, fy), (ax, ay)], fill=(28, 31, 34), width=2)
        ang = math.atan2(ay - fy, ax - fx)
        for sgn in (1, -1):
            d.line([(ax, ay), (ax - 8 * math.cos(ang + sgn * 0.35), ay - 8 * math.sin(ang + sgn * 0.35))],
                   fill=(28, 31, 34), width=2)
        d.rectangle([x0, y0, x0 + w, y0 + h], fill=(255, 255, 255), outline=(200, 200, 204))
        d.text((x0 + 5, y0 + 3), l1, fill=(20, 20, 20), font=fb)
        d.text((x0 + 5, y0 + 17), l2, fill=(107, 113, 120), font=fn)
    return canvas


def pdf_sheet_png(template: str, tag: str, view_name: str) -> str | None:
    """The PDF page for a view (title matches the sheet header), rendered."""
    p = Path(OUT) / "pdf" / f"{template.replace(' ', '_')}_{tag}.pdf"
    if not p.exists():
        return None
    for pg in fitz.open(p):
        if pg.rect.width > pg.rect.height and view_name.upper() in pg.get_text().upper():
            fn = Q / f"pdf_{template}_{tag}_{view_name}.png".replace(" ", "_").replace("/", "-")
            pg.get_pixmap(dpi=100).save(fn)
            return fn.name
    return None


def build_structure(template: str) -> str:
    blocks = []
    for tag, extra in CASES[template]:
        t, raw, bars, gallery = run_case(template, extra)
        dims = ", ".join(f"{k}={v}" for k, v in extra.items())
        for v in gallery:
            allowed = bar_zones.marks_allowed(template, v["kind"], v["name"])
            slug = f"{template}_{tag}_{v['name']}".replace(" ", "_").replace("/", "-")
            plain = Q / f"plain_{slug}.png"; plain.write_bytes(v["png"])
            corr = CORRECTIONS.get((template, v["name"]))
            corr_html = (f'<figure><figcaption>CORRECTION / REFERENCE</figcaption>'
                         f'<img loading="lazy" src="../markaudit/corrections/{corr}"></figure>'
                         if corr else '<figure><figcaption>CORRECTION / REFERENCE</figcaption>'
                                      '<div class="none">no hand-corrected sheet for this view</div></figure>')
            if not allowed:
                kind = {"iso": "C. ISOMETRIC", "plan": "B. GEOMETRY / OVERVIEW",
                        "detail": "B. GEOMETRY / OVERVIEW"}.get(v["kind"], "B. GEOMETRY / OVERVIEW")
                blocks.append(
                    f'<section class="view nomark"><h3>{escape(template)} / {escape(v["name"])} '
                    f'<span class="cls">{kind}: no reinforcement drawn, no marks</span>'
                    f'<span class="dims">{escape(dims)}</span></h3>'
                    f'<div class="row">{corr_html}<figure><figcaption>CURRENT (no tags)</figcaption>'
                    f'<img loading="lazy" src="{plain.name}"></figure></div></section>')
                continue
            tagged = tag_join(template, v, bars)
            layout = suggest_tag_layout(v["png"], v["zones"])
            appf = Q / f"app_{slug}.png"; app_style(v["png"], v["zones"], tagged, layout).save(appf)
            dbgf = Q / f"debug_{slug}.png"; overlay(v["png"], v["zones"], tagged).save(dbgf)
            pdff = pdf_sheet_png(template, tag, v["name"])
            rows = []
            tagged_marks = set()
            for zname, bar, note in tagged:
                tagged_marks.add(bar.rule_mark)
                kind = v["zones"][zname].get("kind", "?")
                rows.append(f'<tr><td><b>{escape(bar.mark or bar.rule_mark)}</b></td>'
                            f'<td>{escape(bar.rule_mark)} · {escape(FAMILY(note, bar))}</td>'
                            f'<td>{escape(ANCHOR_WORDS.get(kind, kind))} <code>{escape(zname)}</code></td>'
                            f'<td class="ok">EXACT</td></tr>')
            for bar in bars:
                if bar.rule_mark in tagged_marks:
                    continue
                reasons = OMIT_REASONS.get(template, {})
                why = reasons.get(f"{bar.rule_mark}@{v['name']}") or reasons.get(bar.rule_mark)
                cls, status = ("omit", "OMITTED") if why else ("warn", "UNEXPLAINED")
                rows.append(f'<tr class="{cls}"><td>{escape(bar.mark or bar.rule_mark)}</td>'
                            f'<td>{escape(bar.rule_mark)} · {escape(bar.notes[:60])}</td>'
                            f'<td>{escape(why or "not visible on this view")}</td><td>{status}</td></tr>')
            amb = "".join(f'<div class="amb">ENGINEERING / DETAILING AMBIGUITY — NOT APPLIED: {escape(a)}</div>'
                          for a in AMBIGUITIES.get(template, []))
            blocks.append(
                f'<section class="view"><h3>{escape(template)} / {escape(v["name"])} '
                f'<span class="cls">A. REINFORCEMENT DETAIL</span><span class="dims">{escape(dims)}</span></h3>'
                f'<div class="row">{corr_html}'
                f'<figure><figcaption>CURRENT GENERATED PDF</figcaption>'
                + (f'<img loading="lazy" src="{pdff}">' if pdff else '<div class="none">pdf not exported</div>')
                + f'</figure><figure><figcaption>CURRENT APP-STYLE RENDER</figcaption>'
                f'<img loading="lazy" src="{appf.name}"></figure>'
                f'<figure><figcaption>DEBUG ANCHOR VIEW</figcaption><img loading="lazy" src="{dbgf.name}"></figure>'
                f'</div>{amb}<table><tr><th>MARK</th><th>BAR / FAMILY</th><th>ANCHOR TYPE</th><th>STATUS</th></tr>'
                + "".join(rows) + '</table></section>')
    return "".join(blocks)


CSS = """
body{margin:0;padding:24px;background:#f6f6f7;color:#111;font:14px/1.45 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif}
h1{font-size:26px;margin:0 0 4px}h2{font-size:20px;margin:34px 0 8px;padding:6px 10px;background:#111;color:#fff}
h3{font-size:19px;margin:26px 0 8px}.cls{font-size:12px;font-weight:600;color:#2a5db0;margin-left:10px}
.nomark .cls{color:#a33}.dims{display:block;font-size:12px;color:#666;font-weight:400}
.row{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:10px}
figure{margin:0}figcaption{font-size:12px;font-weight:700;color:#444;margin-bottom:4px;letter-spacing:.04em}
img{width:100%;height:auto;border:1px solid #ddd;background:#fff}.none{padding:40px 10px;color:#888;border:1px dashed #ccc;text-align:center}
table{border-collapse:collapse;font-size:13px;margin:8px 0 6px;background:#fff}td,th{border:1px solid #ddd;padding:4px 8px;text-align:left}
td.ok{color:#137333;font-weight:700}tr.omit td{color:#777}tr.warn td{color:#a33;font-weight:600}
.amb{margin:8px 0;padding:8px 10px;background:#fff3cd;border:1px solid #e0b400;font-weight:600}
a{color:#2a5db0}
"""


def main():
    Q.mkdir(parents=True, exist_ok=True)
    parts = [f'<!doctype html><meta charset="utf-8"><title>CNSTRUCT approval queue</title><style>{CSS}</style>',
             '<h1>CURRENT DRAWINGS — APPROVAL QUEUE</h1>',
             '<p>Production sheets as they render now, next to the hand-corrected reference. '
             'Every mark below is one bar record, one visible drawn bar, one leader. '
             'Rebuild: <code>python3 -m experiments.draft.markaudit.render_pdfs &lt;names&gt; && '
             'python3 -m experiments.draft.markaudit.approval</code>. '
             '<a href="../index.html">Back to the sandbox index</a>.</p>']
    for label, names in BATCHES:
        parts.append(f'<h2>{escape(label)}: {escape(", ".join(names))}</h2>')
        for n in names:
            parts.append(build_structure(n))
    parts.append('<h2>APPROVED REFERENCE: G2 Inlet</h2>')
    for n in APPROVED_REFERENCE:
        parts.append(build_structure(n))
    (Q / "index.html").write_text("".join(parts))
    print(Q / "index.html")


if __name__ == "__main__":
    main()
