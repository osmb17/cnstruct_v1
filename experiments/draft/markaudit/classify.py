"""
STEP 2 of the mark audit: what does each production leader actually touch?

Wraps diagram_gen._plan_overlay_png so every image-based view reports the base
it drew on and the zone anchors it registered (after the dot snap), then looks
at the base pixels under each anchor and classifies the target:

    DOT     the anchor is on a detected bar dot (a bar seen end-on)
    LINE    the anchor is on ink that is not a dot (a bar drawn in-plane,
            a hoop side, or possibly a concrete edge -- a human decides which)
    BLANK   nothing drawn under the anchor: the leader points at concrete/air

    python3 -m experiments.draft.markaudit.classify
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

from web import diagram_gen as dg
from . import audit

_LOG: list = []
_orig = dg._plan_overlay_png


def _wrapped(fname, title, labels, **kw):
    from web import ink_anchors as ia
    inset = kw.get("inset", 0.0)
    legacy = [z for z in (kw.get("zones") or ()) if not ia.is_spec(z)]
    specs = [z for z in (kw.get("zones") or ()) if ia.is_spec(z)]
    if kw.get("snap_zones", True):
        legacy = dg._on_bars(fname, legacy, inset=inset)
    zones = list(legacy) + dg._resolve_zone_specs(fname, specs, inset=inset)
    _LOG.append({"fname": fname, "inset": inset, "title": title,
                 "zones": [(n, x, y) for n, x, y in zones]})
    return _orig(fname, title, labels, **kw)


dg._plan_overlay_png = _wrapped


def classify(fname, inset, x, y, r_px=4):
    img = dg._plan_base_img(fname, inset)
    if img is None:
        return "NOBASE", None
    ih, iw = img.shape[:2]
    px, py = int(round(x * iw)), int(round((1 - y) * ih))
    dots = dg._bar_dots(fname, inset)
    for dx, dy in dots:
        if abs(dx * iw - px) <= 5 and abs((1 - dy) * ih - py) <= 5:
            return "DOT", (px, py)
    y0, y1 = max(0, py - r_px), min(ih, py + r_px + 1)
    x0, x1 = max(0, px - r_px), min(iw, px + r_px + 1)
    patch = img[y0:y1, x0:x1].mean(axis=2)
    if (patch < 128).any():
        return "LINE", (px, py)
    return "BLANK", (px, py)


def main():
    rows = []
    for tname, cases in audit.CASES.items():
        tag, extra = cases[0]
        _LOG.clear()
        t, raw, bars, gallery = audit.run_case(tname, extra)
        for v in gallery:
            tagged = audit.tag_join(tname, v, bars)
            # find the overlay log entry for this view (same title)
            ent = next((e for e in _LOG if e["title"] == v["name"] or
                        v["name"].upper().startswith(e["title"].split(" —")[0].upper()[:12])), None)
            if not ent:
                continue
            zpos = {n: (x, y) for n, x, y in ent["zones"]}
            for zname, bar, note in tagged:
                if zname not in zpos:
                    continue
                cls, px = classify(ent["fname"], ent["inset"], *zpos[zname])
                rows.append((tname, v["name"], bar.mark or "", bar.rule_mark,
                             zname, cls, px, ent["fname"]))
    for r in rows:
        print(f"{r[0]:18s} | {r[1]:28s} | {r[2]:4s} {r[3]:5s} | {r[4]:18s} | {r[5]:5s} | {r[6]}")
    with open(os.path.join(audit.OUT, "classify.json"), "w") as f:
        json.dump([list(r) for r in rows], f, indent=1)


if __name__ == "__main__":
    main()
