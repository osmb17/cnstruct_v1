"""Pipe openings are drawn as smooth curves, not the sheet's polygons
(owner, 2026-11-18: "each pipe inlet outlet lets just make it a simple
circle ... instead of the edges these ones have").

The ring is fitted on the polygon's own vertices, so the opening keeps its
size, place, solid / dashed split and the page's stretch; nothing else on the
page moves.
"""
from __future__ import annotations

import contextlib
import io
import math

import pytest

from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web import diagram_gallery, diagram_gen as dg


def _poly(cx, cy, a, b, n, t0=0.0, sweep=2 * math.pi):
    return [(cx + a * math.cos(t0 + sweep * i / n), cy + b * math.sin(t0 + sweep * i / n))
            for i in range(n + 1)]


def test_fit_ring_reads_circles_and_ovals_and_nothing_else():
    c = dg._fit_ring(_poly(100.0, 50.0, 12.0, 12.0, 8))
    assert c == pytest.approx((100.0, 50.0, 12.0, 12.0), abs=1e-6)
    o = dg._fit_ring(_poly(536.3, 153.8, 16.9, 13.4, 12))
    assert o == pytest.approx((536.3, 153.8, 16.9, 13.4), abs=1e-6)
    assert dg._fit_ring([(0, 0), (5, 0), (10, 0), (15, 0)]) is None       # a straight run


def test_only_pipe_sized_polygons_count_as_openings():
    assert dg._pipe_rings({"lines": [_poly(0, 0, 12, 12, 8)]}) == [pytest.approx((0, 0, 12, 12), abs=1e-6)]
    assert dg._pipe_rings({"lines": [[(0, 0), (0, 10), (10, 10), (10, 0)]]}) == []   # too few vertices
    assert dg._pipe_rings({"lines": [_poly(0, 0, 40, 40, 12)]}) == []     # barrel-sized, not a pipe
    assert dg._pipe_rings({"lines": [_poly(0, 0, 12, 12, 72)]}) == []     # already a smooth curve
    assert dg._pipe_rings({"bars": [_poly(0, 0, 12, 12, 8)]}) == []       # steel is never an opening


# (trace module, key) -> the openings the sheet draws on it
_PIPES = {
    ("d72b_g_sections_trace", "G6EE"): 2,
    ("d72b_g2_sections_trace", "G2CC"): 2,
    ("d72d_gt_sections_trace", "GT2CC"): 2,
    ("d72d_gt_sections_trace", "GT4EE"): 2,
    ("d72a_ol_sections_trace", "BB"): 2,
    ("d91a_junction_sections_trace", "BB"): 1,
    ("d91a_junction_sections_trace", "EE"): 1,
}


@pytest.mark.parametrize("mod, key", sorted(_PIPES))
def test_each_opening_becomes_a_smooth_arc_on_its_own_ring(mod, key):
    import importlib
    raw = getattr(importlib.import_module("web." + mod), key)
    rings = dg._pipe_rings(raw)
    assert len(rings) == _PIPES[(mod, key)]
    out = dg._round_pipes(raw)
    assert out.get("bars") == raw.get("bars")                     # steel untouched
    changed = 0
    for k in ("lines", "hidden", "heavy"):
        for p0, p1 in zip(raw.get(k, ()), out.get(k, ())):
            if p0 is p1:
                continue
            changed += 1
            ring = next(r for r in rings if dg._on_ring(p0, r))
            assert len(p1) >= 13                                   # smooth, not a polygon
            assert dg._on_ring(p1, ring, tol=1e-3)                 # every point on the ring
            assert math.dist(p0[0], p1[0]) < 0.05 and math.dist(p0[-1], p1[-1]) < 0.05   # same run
    assert changed >= 2


def test_steel_bubbles_and_callouts_are_not_openings():
    from web import d72d_gt_sections_trace as gt
    # GT1 B-B's closed octagon is in "bars" (a callout bubble), not concrete linework
    assert dg._pipe_rings(gt.GT1BB) == []


def _view(name, view, **over):
    t = TEMPLATE_REGISTRY[name]
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    raw.update(over)
    with contextlib.redirect_stdout(io.StringIO()):
        gal = diagram_gallery.render_gallery(name, diagram_gallery.add_diagram_annotations(raw))
    return next(v for v in gal if v["name"] == view)


@pytest.mark.parametrize("name, view, over", [
    ("G Inlet", "Section E-E (D72B)", {"inlet_type": "G6"}),
    ("G2 Inlet", "Section C-C (D72B)", {}),
    ("GT2 Inlet", "Section C-C (D72D)", {}),
    ("OL Inlet", "Section B-B (D72A)", {}),
    ("Junction Structure", "Section E-E (D91A)", {"side_pipe_dia_in": 18}),
])
def test_rounding_moves_no_tag_and_no_value(monkeypatch, name, view, over):
    after = _view(name, view, **over)
    monkeypatch.setattr(dg, "_round_pipes", lambda TR, keys=("lines", "hidden", "heavy"): TR)
    monkeypatch.setattr(dg, "_junc_pipe_ring", lambda key: None)
    before = _view(name, view, **over)
    assert {k: (z["x"], z["y"]) for k, z in after["zones"].items()} == \
           {k: (z["x"], z["y"]) for k, z in before["zones"].items()}
    assert [(h["field"], h["x"], h["y"]) for h in after["hotspots"]] == \
           [(h["field"], h["x"], h["y"]) for h in before["hotspots"]]


def test_junction_masks_follow_the_round_bottom():
    ring = dg._junc_pipe_ring("BB")
    cx, cy, a, b = ring
    assert a == pytest.approx(b)                      # B-B: a circle
    half = dg._ring_lower_half(ring)
    assert half[0] == pytest.approx((cx - a, cy)) and half[-1] == pytest.approx((cx + a, cy))
    assert max(y for _, y in half) == pytest.approx(cy + b)
    e = dg._junc_pipe_ring("EE")
    assert e[2] > e[3]                                # E-E: the skewed opening stays an oval
