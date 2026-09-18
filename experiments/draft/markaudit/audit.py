"""
Mark-anchor audit for the PRODUCTION shop-drawing sheets.

Renders each view of a template exactly as the PDF export does (render_gallery),
then draws, over the same PNG, every registered zone point and the tag join
(mark -> zone) the export would make. This is the DEBUG view: it exists so a
human can verify what reinforcement object each mark actually lands on. Nothing
here ships.

    python3 -m experiments.draft.markaudit.audit            # all cases
    python3 -m experiments.draft.markaudit.audit "G2 Inlet" # one template
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web import bar_zones, diagram_gallery
from web.pdf_shopdrawings import bar_tag_key

OUT = os.path.join(os.path.dirname(__file__), "..", "out", "markaudit")

# Inputs taken off the corrected sheets in VistaSteel/Diagramcorrection
# (2026-09-13 prints), plus one parametric variant per structure.
CASES: dict[str, list[tuple[str, dict]]] = {
    "G2 Inlet": [
        ("sheet", {"x_dim_ft": 5.5, "wall_height_ft": 4, "wall_thick_in": 9,
                   "grate_type": "Type 24"}),
        ("tall", {"x_dim_ft": 7, "wall_height_ft": 6.5, "wall_thick_in": 9,
                  "grate_type": "Type 24"}),
    ],
    "Junction Structure": [
        ("sheet", {"d1_in": 36, "d2_in": 48, "span_ft": 7, "length_ft": 6,
                   "hb_ft": 7, "max_earth_cover_ft": 10, "has_manhole": "yes",
                   "side_pipe_dia_in": "None", "lateral_offset_c_in": 7}),
        ("lateral", {"d1_in": 24, "d2_in": 30, "span_ft": 8, "length_ft": 10,
                     "hb_ft": 8, "max_earth_cover_ft": 10, "has_manhole": "no",
                     "side_pipe_dia_in": "18", "lateral_offset_c_in": 7}),
    ],
    "Straight Headwall": [
        ("sheet", {"wall_width_ft": 8, "wall_height_ft": 3.9167, "pipe_qty": 0}),
        ("pipe", {"wall_width_ft": 12, "wall_height_ft": 6, "pipe_qty": 1,
                  "pipe_dia_in": "24\""}),
    ],
    "GO Inlet": [
        ("sheet", {"y_dim_ft": 6.5, "wall_thick_in": 6}),
        ("short", {"y_dim_ft": 4.0, "wall_thick_in": 6}),
    ],
    "GDO Inlet": [
        ("sheet", {"y_dim_ft": 6.5, "wall_thick_in": 6}),
        ("short", {"y_dim_ft": 4.0, "wall_thick_in": 6}),
    ],
    "Box Culvert": [
        ("sheet", {"span_ft": 5, "height_ft": 2, "max_earth_cover_ft": 10}),
        ("big", {"span_ft": 12, "height_ft": 8, "max_earth_cover_ft": 10}),
    ],
}


def run_case(template_name: str, raw_extra: dict):
    t = TEMPLATE_REGISTRY[template_name]
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    raw.update(raw_extra)
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
    gallery = diagram_gallery.render_gallery(
        t.name, diagram_gallery.add_diagram_annotations(raw))
    return t, raw, bars, gallery


def tag_join(template_name, view, bars):
    """The (zone, bar, note) triples the PDF would draw on this view."""
    zones = view.get("zones") or {}
    table = (bar_zones.zone_map_all(template_name, view["name"])
             or bar_zones.zone_map_all(template_name))
    out = []
    for bar in bars:
        for zname, note in table.get(bar_tag_key(bar), []):
            if zname in zones:
                out.append((zname, bar, note))
    return out


def overlay(png: bytes, zones: dict, tagged: list) -> Image.Image:
    im = Image.open(io.BytesIO(png)).convert("RGB")
    W, H = im.size
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 13)
    except Exception:
        font = ImageFont.load_default()
    by_zone: dict[str, list] = {}
    for zname, bar, _note in tagged:
        by_zone.setdefault(zname, []).append(bar.mark or bar.rule_mark)
    for name, z in zones.items():
        x, y = z["x"] * W, z["y"] * H
        used = name in by_zone
        col = (200, 30, 120) if used else (150, 150, 150)
        # A family anchor (hline_in / vline_in) carries the whole bar it
        # chose: paint that stroke so the reviewer sees WHICH instance of the
        # course got the leader, and a dot at the tip on it.
        if z.get("seg"):
            sx0, sy0, sx1, sy1 = z["seg"]
            d.line([(sx0 * W, sy0 * H), (sx1 * W, sy1 * H)],
                   fill=(255, 140, 0), width=6)
            d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(255, 140, 0), outline=col, width=2)
        r = 7
        d.line([(x - r, y), (x + r, y)], fill=col, width=2)
        d.line([(x, y - r), (x, y + r)], fill=col, width=2)
        d.ellipse([x - 3, y - 3, x + 3, y + 3], outline=col, width=1)
        label = name + (("  <- " + ", ".join(by_zone[name])) if used else "")
        d.text((x + 9, y - 7), label, fill=col, font=font)
    return im


def main(only: str | None = None):
    os.makedirs(OUT, exist_ok=True)
    report = {}
    for tname, cases in CASES.items():
        if only and tname != only:
            continue
        for tag, extra in cases:
            t, raw, bars, gallery = run_case(tname, extra)
            key = f"{tname} [{tag}]"
            report[key] = {"inputs": raw, "views": []}
            for i, v in enumerate(gallery):
                tagged = tag_join(tname, v, bars)
                slug = f"{tname}_{tag}_{i:02d}".replace(" ", "_").replace("/", "-")
                p_plain = os.path.join(OUT, slug + ".png")
                p_debug = os.path.join(OUT, slug + "_debug.png")
                with open(p_plain, "wb") as f:
                    f.write(v["png"])
                overlay(v["png"], v.get("zones") or {}, tagged).save(p_debug)
                report[key]["views"].append({
                    "name": v["name"], "kind": v["kind"],
                    "plain": os.path.basename(p_plain),
                    "debug": os.path.basename(p_debug),
                    "zones": v.get("zones") or {},
                    "tags": [{"mark": b.mark, "rule_mark": b.rule_mark,
                              "rule": b.source_rule, "zone": z, "note": n,
                              "size": b.size, "qty": b.qty,
                              "len": b.length_ft_in}
                             for z, b, n in tagged],
                })
            print(f"{key}: {len(gallery)} views, "
                  f"{sum(len(x['tags']) for x in report[key]['views'])} tags")
    with open(os.path.join(OUT, "report.json"), "w") as f:
        json.dump(report, f, indent=1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
