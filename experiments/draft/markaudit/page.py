"""The MARK ACCURACY section of experiments/draft/out/index.html.

Built from out/markaudit/report.json (audit.py). For each production view:
the shipped sheet, the debug view (every registered anchor as a cross with
its zone name and the marks joined to it), the mark -> zone table, and the
hand-corrected scan it was audited against where one exists.
"""
from __future__ import annotations

import json
from html import escape
from pathlib import Path

from web import bar_zones

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "out"
AUDIT = OUT / "markaudit"

CORRECTIONS = {
    ("G2 Inlet", "Section C-C (D72B)"): "g2_section_cc.png",
    ("G2 Inlet", "Section H-H (D72B)"): "g2_section_hh.png",
    ("GO Inlet", "Section A-A (D72E)"): "go_section_aa.png",
    ("GDO Inlet", "Section B-B (D72E)"): "gdo_section_bb.png",
    ("Box Culvert", "Complete Typical Section (D80)"): "box_d80_section.png",
    ("Straight Headwall", "Typical Section (D89)"): "headwall_d89_section.png",
    ("Straight Headwall", "Elevation & Section"): "headwall_elevation_no_lines.png",
    ("Junction Structure", "Plan & Section"): "junction_plan.png",
    ("Junction Structure", "Section A-A (D91A)"): "junction_section_aa.png",
    ("Junction Structure", "Section C-C (D91A)"): "junction_section_cc.png",
    ("Junction Structure", "Section D-D (D91A)"): "junction_pipe_wall_sketch.png",
    ("Junction Structure", "Section A-A (D91A)"): "junction_section_aa.png",
}

AMBIGUITIES = [
    ("GO A-A / GDO B-B wall families (resolved by bar length)",
     "Waldo wrote 501 (HLT) and 402 (HLB) on the walls of BOTH sections. Each "
     "section cuts the two walls at the ends of its in-page extent; the "
     "5'-3\" HLT bars are the short-wall bars (3'-8\" wall + two 1'-0\" hooks) and "
     "those are the walls both cuts pass through. Applied on both sheets; the "
     "rule notes' 'width walls' wording is what misled the earlier routing."),
    ("Junction Section D-D: manhole seat or pipe wall?",
     "Our D-D page is titled the manhole seat and pointed 602 (manhole hoops) at "
     "the vertical bar beside the seat. Waldo's hand sketch of the same cut "
     "calls that bar 'MK 403 D1 & D2 opening bars @9oc'. Two readings of one "
     "drawn bar, so it now carries NO mark on D-D until settled."),
    ("Junction Note 12 extras at the manhole (JME, his S603)",
     "His plan points S603 at short strokes beside the manhole ring. On our "
     "traced plan the only ink there resolves onto the D1 pipe's dashed "
     "outline, not a bar; JME is untagged on every sheet for now."),
    ("G2 bottom-mat mark numbers",
     "On his C-C he wrote S500 (5-0) on the mat DOTS and S501 (4-0) on the "
     "line; on his barlist page S500 is the 4'-0\" Y mat and S501 the 5'-0\" X "
     "mat. Placement is unaffected (the 4'-0\" bars are the line in C-C, the "
     "5'-0\" bars the dots) but the numbering conflict is his to settle."),
    ("G2 H-H: one dot column, two families",
     "H-H draws one wall dot column and one vertical line. H1/H3 and V1 take "
     "them; H2/H4 and V2 are untagged there rather than sharing a tip."),
    ("Junction C-C lateral wall bars",
     "C-C draws the lateral's wall reinforcement as one sloped dot row. The "
     "additional bars (JX1) take it; the hoop (JPH) and the stirrups (JS1) "
     "are only separable on E-E and are untagged on C-C."),
]


def _fmt_spec(spec):
    return escape(", ".join(str(x) for x in spec))


def section_html() -> str:
    rep_path = AUDIT / "report.json"
    if not rep_path.exists():
        return ""
    report = json.loads(rep_path.read_text())
    blocks = []
    for case, data in report.items():
        tname = case.split(" [")[0]
        blocks.append(f'<h3>{escape(case)}</h3>')
        for v in data["views"]:
            allowed = bar_zones.marks_allowed(tname, v["kind"], v["name"])
            corr = CORRECTIONS.get((tname, v["name"]))
            corr_html = (f'<figure><figcaption>Hand-corrected sheet (Diagramcorrection)'
                         f'</figcaption><img loading="lazy" src="markaudit/corrections/'
                         f'{corr}"></figure>' if corr else "")
            if not allowed:
                blocks.append(
                    f'<details><summary><b>{escape(v["name"])}</b> '
                    f'<span class="tag off">overview: no bar marks</span></summary>'
                    f'<p>Reinforcement is not drawn on this view, so it ships '
                    f'without zones and nothing can hang a leader on it.</p>'
                    f'<div class="pair"><figure><figcaption>Shipped</figcaption>'
                    f'<img loading="lazy" src="markaudit/{v["plain"]}"></figure>'
                    f'{corr_html}</div></details>')
                continue
            rows = "".join(
                f'<tr><td><b>{escape(t["mark"] or t["rule_mark"])}</b></td>'
                f'<td>{escape(t["rule_mark"])}</td><td>{t["qty"]} x {escape(t["size"])} x '
                f'{escape(t["len"])}</td><td><code>{escape(t["zone"])}</code></td>'
                f'<td>{escape(t["note"])}</td></tr>' for t in v["tags"])
            table = (f'<table><tr><th>Mark</th><th>Rule mark</th><th>Bar</th>'
                     f'<th>Anchor (zone)</th><th>Placement note</th></tr>{rows}</table>'
                     if rows else '<p>No bar is routed to this view.</p>')
            blocks.append(
                f'<details {"open" if corr else ""}><summary><b>{escape(v["name"])}</b> '
                f'<span class="tag">{len(v["tags"])} marks</span></summary>'
                f'<div class="pair"><figure><figcaption>Shipped sheet</figcaption>'
                f'<img loading="lazy" src="markaudit/{v["plain"]}"></figure>'
                f'<figure><figcaption>Debug: anchors (magenta = joined to a mark)'
                f'</figcaption><img loading="lazy" src="markaudit/{v["debug"]}"></figure>'
                f'{corr_html}</div>{table}</details>')
    amb = "".join(f'<li><b>{escape(t)}</b> {escape(b)}</li>' for t, b in AMBIGUITIES)
    return (
        '<section id="markaudit"><h2>Mark accuracy: production shop sheets</h2>'
        '<p>Every leader tip on these sheets is resolved on the drawn steel '
        '(web/ink_anchors.py): a spec names the bar (a dot, the k-th dot of a '
        'row, a vertical or horizontal bar line, the line through a dotted row) '
        'and the anchor is wherever that ink actually is. Views that do not draw '
        'their reinforcement carry no marks. Regenerate with '
        '<code>python3 -m experiments.draft.markaudit.audit</code>.</p>'
        '<h3>Engineering / detailing ambiguities (not applied)</h3>'
        f'<ul class="amb">{amb}</ul>' + "".join(blocks) + '</section>')
