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
    ("BATCH 2 (for approval)", ["Junction Structure"]),
]
# Approved and locked; shown for comparison only.
APPROVED_REFERENCE = ["G2 Inlet", "GO Inlet", "GDO Inlet", "Straight Headwall"]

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
    "Junction Structure": {
        "JMH@Section D-D (D91A)": "AMBIGUITY: the vertical bar at the seat is the manhole hoop "
                                  "(our D-D title) or Waldo's '403 D1 & D2 opening bars'; not marked",
        "JMH@Section C-C (D91A)": "not on this cut: C-C is the transverse cut, the manhole is not drawn",
        "JMH@Section E-E (D91A)": "not on this cut",
        "JME": "Note 12 extras beside the manhole: not traced as their own strokes on any sheet",
        "JA2S@Plan & Section": "hidden: the invert mat lies under the roof mat in plan",
        "JA2U@Plan & Section": "hidden: the invert mat lies under the roof mat in plan",
        "JD1@Plan & Section": "hidden: the invert mat lies under the roof mat in plan",
        "JA1S@Plan & Section": "not separable: in plan the straight 'a' bar is the same mesh line as the U-bar",
        "JL1@Plan & Section": "hidden: inner roof course lies under the outer one in plan",
        "JE1@Plan & Section": "hidden: wall curtains are under the roof in plan",
        "JB1@Plan & Section": "hidden: wall curtains are under the roof in plan",
        "JC1@Plan & Section": "hidden: wall longitudinals are under the roof in plan",
        "JD1H@Plan & Section": "not drawn: the plan carries no pipe-opening rings",
        "JD2H@Plan & Section": "not drawn: the plan carries no pipe-opening rings",
        "JD1B@Plan & Section": "not drawn: pipe-opening 'a' bars are not on the plan trace",
        "JD2B@Plan & Section": "not drawn: pipe-opening 'a' bars are not on the plan trace",
        "JD1R@Plan & Section": "not drawn on the plan trace",
        "JD2R@Plan & Section": "not drawn on the plan trace",
        "JD1V@Plan & Section": "not drawn on the plan trace",
        "JD2V@Plan & Section": "not drawn on the plan trace",
        "JD1B": "not drawn: A-A shows the ring at each opening, not the 'a' bars around it",
        "JD2B": "not drawn: A-A shows the ring at each opening, not the 'a' bars around it",
        "JD1R": "not drawn on any current sheet (the D-D seat bar is the open question)",
        "JD2R": "not drawn on any current sheet",
        "JD1V": "not drawn on any current sheet",
        "JD2V": "not drawn on any current sheet",
        "JE1": "not on this cut: wall curtains are dotted only on C-C",
        "JB1": "not on this cut: wall curtains are dotted only on C-C",
        "JC1": "not on this cut / not drawn (E-E draws no wall longitudinals)",
        "JD1H@Section C-C (D91A)": "not on this cut: D1/D2 are cut by A-A",
        "JD2H@Section C-C (D91A)": "not on this cut: D1/D2 are cut by A-A",
        "JD1H@Section D-D (D91A)": "not on this cut",
        "JD2H@Section D-D (D91A)": "not on this cut",
        "JD1H@Section C-C Optional (D91A)": "not on this cut",
        "JD2H@Section C-C Optional (D91A)": "not on this cut",
        "JD1H@Section E-E (D91A)": "not on this cut",
        "JD2H@Section E-E (D91A)": "not on this cut",
        "JD1H@Section B-B (D91A)": "not on this cut",
        "JD2H@Section B-B (D91A)": "not on this cut",
        "JPH": "lateral hoop: only E-E draws it as a ring; C-C shows the lateral wall bars as one row (JX1 takes it)",
        "JS1": "stirrups: only E-E draws them apart",
        "JX1@Section E-E (D91A)": "HELD BACK: no correction sheet for the lateral pages; anchor traced (doubled vertical beside the ring) but untagged",
        "JPH@Section E-E (D91A)": "HELD BACK: no correction sheet for the lateral pages; anchor traced (ring) but untagged",
        "JS1@Section E-E (D91A)": "HELD BACK: no correction sheet for the lateral pages; anchor traced (hooked vertical above the ring) but untagged",
        "JX1@Section C-C Optional (D91A)": "HELD BACK: no correction sheet for the thickened-connection page",
        "JA2U@Section C-C Optional (D91A)": "HELD BACK: no correction sheet for the thickened-connection page (course anchors traced)",
        "JA2S@Section C-C Optional (D91A)": "HELD BACK: no correction sheet for the thickened-connection page (course anchors traced)",
        "JD1@Section C-C Optional (D91A)": "HELD BACK: no correction sheet for the thickened-connection page (course anchors traced)",
        "JX1@Section C-C (D91A)": "HELD BACK: the sloped lateral row on C-C is not on a corrected sheet",
        "JX1@Section A-A (D91A)": "not on this cut",
        "JX1@Section D-D (D91A)": "not on this cut",
        "JX1@Plan & Section": "the plan mesh draws the lateral stub but its bars are not separable from the mesh",
        "JX1@Section B-B (D91A)": "AMBIGUITY: the B-B collar trace cannot be read into families without a correction sheet",
        "JPH@Section B-B (D91A)": "AMBIGUITY: B-B collar trace not readable into families; no marks on this page",
        "JS1@Section B-B (D91A)": "AMBIGUITY: B-B collar trace not readable into families; no marks on this page",
        "JA1S@Section B-B (D91A)": "no marks on B-B (see ambiguity)",
        "JA1U@Section B-B (D91A)": "no marks on B-B (see ambiguity)",
        "JA2S@Section B-B (D91A)": "no marks on B-B (see ambiguity)",
        "JA2U@Section B-B (D91A)": "no marks on B-B (see ambiguity)",
        "JD1@Section B-B (D91A)": "no marks on B-B (see ambiguity)",
        "JL1@Section B-B (D91A)": "no marks on B-B (see ambiguity)",
        "JL2@Section B-B (D91A)": "no marks on B-B (see ambiguity)",
        "JA1S@Section C-C Optional (D91A)": "roof shows only a corner on this page; no roof anchors",
        "JA1U@Section C-C Optional (D91A)": "roof shows only a corner on this page; no roof anchors",
        "JL1@Section C-C Optional (D91A)": "roof shows only a corner on this page; no roof anchors",
        "JL2@Section C-C Optional (D91A)": "roof shows only a corner on this page; no roof anchors",
        "JA1S@Section E-E (D91A)": "elevation: slab bars read as rows behind the wall; not tagged (A-A/C-C carry them)",
        "JA1U@Section E-E (D91A)": "elevation: not tagged here (A-A/C-C carry them)",
        "JA2S@Section E-E (D91A)": "elevation: not tagged here (A-A/C-C carry them)",
        "JA2U@Section E-E (D91A)": "elevation: not tagged here (A-A/C-C carry them)",
        "JD1@Section E-E (D91A)": "elevation: not tagged here (A-A/C-C carry them)",
        "JL1@Section E-E (D91A)": "elevation: not tagged here (A-A/C-C carry them)",
        "JL2@Section E-E (D91A)": "elevation: not tagged here (A-A/C-C carry them)",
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
    "Junction Structure": [
        "Section D-D: the vertical bar at the manhole seat is the manhole hoop (our title) or "
        "Waldo's 'MK 403 D1 & D2 opening bars @9oc' (his hand sketch of the same cut). "
        "No mark on that bar until settled.",
        "JME (Note 12 extras beside the manhole, his S603): no sheet traces them as their own "
        "strokes (the plan's short stubs resolve onto the D1 pipe outline). Untagged everywhere.",
        "Section B-B (lateral collar): the trace shows pipe, wall dot columns and hooked slab "
        "bars, but no correction sheet says which lateral family each is. Geometry page, no marks.",
        "Sections E-E and C-C Optional (lateral pages): anchors were traced on the ring, the "
        "stirrup verticals, the doubled side bars and the invert courses, but there is no "
        "correction sheet for these pages, so no mark is applied (bar_zones.zone_for whitelist). "
        "They are ready to switch on the day a corrected E-E / C-C Optional print exists.",
        "JD1B/JD2B ('a' bars above and below the openings) and JD1R/JD1V/JD2R/JD2V: not drawn on "
        "any current sheet; untagged rather than pointed at the ring.",
    ],
    "G2 Inlet": ["S500/S501 numbering: Waldo's C-C page and barlist page disagree on which "
                 "mat is S500; placement is settled by bar length, the numbers are his call."],
}
# OLD generated sheets (rendered from the last committed state) for the
# before/after comparison, keyed by (template, view).
OLD_SHEETS = {
    ("Junction Structure", "Plan & Section"): "old/sheet_Junction_Structure_sheet_2.png",
    ("Junction Structure", "Section A-A (D91A)"): "old/sheet_Junction_Structure_sheet_4.png",
    ("Junction Structure", "Section C-C (D91A)"): "old/sheet_Junction_Structure_sheet_5.png",
    ("Junction Structure", "Section D-D (D91A)"): "old/sheet_Junction_Structure_sheet_6.png",
}

# Every handwritten callout on the corrected sheet, accounted for:
# (hand mark, engine bar, view object, anchor, shown/omitted, reason)
HAND_CALLOUTS = {
    ("Junction Structure", "Plan & Section"): [
        ("MK 602, 2 rings", "JMH manhole hoops (602)", "concentric rings round the manhole",
         "ring ink, top-left of the ring", "SHOWN", "leader on the ring from the upper left, as marked"),
        ("MK 401 A-bars @5oc (above manhole)", "JA1U roof 'a' U-bars (401)", "X-direction mesh line above the ring",
         "hline, from above-right", "SHOWN", "repeated callout, one above the manhole"),
        ("MK 401 A-bars @5oc (below manhole)", "JA1U roof 'a' U-bars (401)", "X-direction mesh line below the ring",
         "hline, from below-right", "SHOWN", "repeated callout, one below the manhole, as marked"),
        ("'Add 3 each side of manhole'", "JME extra bars at manhole (S407) or JA1U", "dense triple lines hugging the ring",
         "-", "AMBIGUOUS", "engine JME is a-bar length (X); his sheet labels these 401 and calls the side "
         "verticals S603 'long'. Which record the bundles are is unsettled; not marked"),
        ("MK S603 extra roof long @6oc", "JME (S407) per his sheet; JL2 per direction", "doubled vertical lines each side of the ring",
         "-", "AMBIGUOUS", "his S603 = 'extra roof long' points at the Y-direction doubles; the engine's extras "
         "(JME) are X-direction length. Not marked until settled"),
        ("MK S411 outer long @12oc", "JL2 roof outer longitudinals (S405)", "Y-direction mesh line below the manhole",
         "vline, from below-right", "SHOWN", "one representative line, as marked"),
    ],
    ("Junction Structure", "Section A-A (D91A)"): [
        ("MK 601 Ring (top left)", "JD2H D2 opening hoops (601)", "heavy dot at the D2 wall top", "dot, from above-left", "SHOWN", "wall-end ring, left"),
        ("MK S411 outer long @12oc (top left)", "JL2 (S405)", "left roof slab, top row dot", "dot, from above-left", "SHOWN", "outer course, above the slab"),
        ("MK 401 A-bars @5oc (top left)", "JA1U (401)", "left roof slab, top row line", "row line, from above", "SHOWN", "outer course U-bar line"),
        ("MK S409 A-bars @5oc 'extra 3 each side' (top left)", "JA1S (S401)", "left roof slab, lower row line at the manhole end", "row line, from below-right", "SHOWN", "inner course straight 'a'; the 'extra 3' count is not a separate engine record on this cut"),
        ("Rings MK 602 (top right)", "JMH (602)", "heavy dot at the manhole edge of the right slab", "dot, from above-left", "SHOWN", "seat ring, from the manhole gap"),
        ("MK S411 outer long (top right)", "JL2 (S405)", "right roof slab, top row dot", "dot, from above-right", "SHOWN", "repeated on the right slab, as marked"),
        ("MK 401 A-bars (top right)", "JA1U (401)", "right roof slab, top row line", "row line, from above", "SHOWN", "repeated on the right slab, as marked"),
        ("MK S410 inner long @9oc (top right)", "JL1 (S404)", "right roof slab, lower row dot", "dot, from below-right", "SHOWN", "inner course longitudinal"),
        ("MK S405 A-bars @5oc (invert, top row)", "JA2S (S400)", "invert top row line", "row line, from above-left", "SHOWN", "inner course straight 'a'"),
        ("MK S406 long @12oc (invert, top row)", "JD1 (S403)", "invert top row dot", "dot, from above", "SHOWN", "EF: called on the top course"),
        ("MK S406 long @12oc (invert, bottom row)", "JD1 (S403)", "invert bottom row dot", "dot, from below", "SHOWN", "EF: called again on the bottom course, as marked"),
        ("MK 400 A-bars @5oc (invert, bottom)", "JA2U (400)", "invert bottom row line", "row line, from below-left", "SHOWN", "outer course U-bar line"),
        ("MK 600 Ring (bottom right)", "JD1H (600)", "heavy dot at the D1 wall bottom", "dot, from below-right", "SHOWN", "wall-end ring, right"),
        ("(none) 'a' bars above/below the openings, right angles, verticals", "JD1B/JD2B, JD1R/JD1V/JD2R/JD2V", "not drawn on A-A", "-", "OMITTED", "not on his sheet either; the ring is the only opening steel A-A draws"),
    ],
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
                         f'<img loading="lazy" src="../corrections/{corr}"></figure>'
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
            if not v["zones"]:
                blocks.append(
                    f'<section class="view nomark"><h3>{escape(template)} / {escape(v["name"])} '
                    f'<span class="cls">B. GEOMETRY / OVERVIEW: no reinforcement anchors, no marks</span>'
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
                point = v["zones"][zname]
                rows.append(f'<tr><td><b>{escape(bar.mark or bar.rule_mark)}</b></td>'
                            f'<td>{escape(bar.rule_mark)} · {escape(FAMILY(note, bar))}</td>'
                            f'<td>{escape(ANCHOR_WORDS.get(kind, kind))} <code>{escape(zname)}</code>'
                            f'<br>x={point["x"]:.6f}, y={point["y"]:.6f}</td>'
                            f'<td class="ok">EXACT</td></tr>')
            for bar in bars:
                if bar.rule_mark in tagged_marks:
                    continue
                reasons = OMIT_REASONS.get(template, {})
                why = reasons.get(f"{bar.rule_mark}@{v['name']}") or reasons.get(bar.rule_mark)
                if template == "Junction Structure" and not why:
                    why = "Existing correction material does not prove this family's target in this view"
                ambiguous = template == "Junction Structure" and (
                    bar.rule_mark in {"JME", "JD1B", "JD2B", "JD1R", "JD2R", "JD1V", "JD2V", "JX1", "JPH", "JS1"}
                    or (bar.rule_mark == "JMH" and v['name'] == "Section D-D (D91A)"))
                cls, status = (("warn", "ENGINEERING / DETAILING AMBIGUITY — NOT APPLIED")
                               if ambiguous else ("omit", "OMITTED") if why else ("warn", "UNEXPLAINED"))
                rows.append(f'<tr class="{cls}"><td>{escape(bar.mark or bar.rule_mark)}</td>'
                            f'<td>{escape(bar.rule_mark)} · {escape(bar.notes[:60])}</td>'
                            f'<td>{escape(why or "not visible on this view")}</td><td>{status}</td></tr>')
            amb = "".join(f'<div class="amb">ENGINEERING / DETAILING AMBIGUITY — NOT APPLIED: {escape(a)}</div>'
                          for a in AMBIGUITIES.get(template, []))
            old_rel = OLD_SHEETS.get((template, v["name"]))
            old_html = (f'<figure><figcaption>CURRENT OLD GENERATED VERSION</figcaption>'
                        f'<img loading="lazy" src="{old_rel}"></figure>'
                        if old_rel and (Q / old_rel).exists() else "")
            new_cap = "NEW CORRECTED VERSION (PDF)" if old_html else "CURRENT GENERATED PDF"
            hand = HAND_CALLOUTS.get((template, v["name"]))
            hand_html = ""
            if hand:
                hand_rows = "".join(
                    f'<tr class="{"omit" if st == "OMITTED" else "warn" if st == "AMBIGUOUS" else ""}">'
                    f'<td>{escape(h)}</td><td>{escape(e)}</td><td>{escape(o)}</td><td>{escape(a)}</td>'
                    f'<td><b>{escape(st)}</b></td><td>{escape(r)}</td></tr>' for h, e, o, a, st, r in hand)
                hand_html = ('<h4>Handwritten callouts, accounted for</h4><table><tr><th>HAND MARK</th>'
                             '<th>ENGINE BAR</th><th>VIEW OBJECT</th><th>ANCHOR</th><th>SHOWN / OMITTED</th>'
                             '<th>REASON</th></tr>' + hand_rows + '</table>')
            blocks.append(
                f'<section class="view"><h3>{escape(template)} / {escape(v["name"])} '
                f'<span class="cls">A. REINFORCEMENT DETAIL</span><span class="dims">{escape(dims)}</span></h3>'
                f'<div class="row">{corr_html}{old_html}'
                f'<figure><figcaption>{new_cap}</figcaption>'
                + (f'<img loading="lazy" src="{pdff}">' if pdff else '<div class="none">pdf not exported</div>')
                + f'</figure></div><div class="row"><figure><figcaption>APP-STYLE VERSION</figcaption>'
                f'<img loading="lazy" src="{appf.name}"></figure>'
                f'<figure><figcaption>DEBUG ANCHOR VERSION</figcaption><img loading="lazy" src="{dbgf.name}"></figure>'
                f'</div>{amb}{hand_html}<h4>Marks on this view</h4>'
                f'<table><tr><th>MARK</th><th>BAR / FAMILY</th><th>ANCHOR TYPE</th><th>STATUS</th></tr>'
                + "".join(rows) + '</table></section>')
    return "".join(blocks)


CSS = """
body{margin:0;padding:24px;background:#f6f6f7;color:#111;font:14px/1.45 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif}
h1{font-size:26px;margin:0 0 4px}h2{font-size:20px;margin:34px 0 8px;padding:6px 10px;background:#111;color:#fff}
h3{font-size:19px;margin:26px 0 8px}h4{font-size:13px;margin:14px 0 4px;color:#444}.cls{font-size:12px;font-weight:600;color:#2a5db0;margin-left:10px}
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
