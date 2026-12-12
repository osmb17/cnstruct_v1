"""Bar bends are drawn as the sheet draws them: a small true arc, not a
45-degree cut (Dane, 2026-11-18: G2 Inlet Top Section H-H shows "strange
hexagon-shaped bends instead of normal rebar corners"; owner: "smooth and
curved not hexagon").

D72B draws every bend as a quarter circle. The trace kept only the two ends
of each one, so the replay drew the chord between them. _round_bends puts the
arc back on those same two ends, tangent to both legs. Legs, tails, hook
directions and every other vertex stay where the sheet has them; concrete
chamfers and fillets are not bars and are not touched.
"""
from __future__ import annotations

import contextlib
import io
import math

import pytest

from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web import d72b_g2_sections_trace as g2
from web import diagram_gallery, diagram_gen as dg


def _t(p):
    return [tuple(v) for v in p]


def test_a_chord_between_two_legs_becomes_the_arc_tangent_to_both():
    bar = [(10.0, 0.0), (2.0, 0.0), (0.0, 2.0), (0.0, 10.0)]
    p = _t(dg._round_bends({"bars": [bar]})["bars"][0])
    assert p[0] == bar[0] and p[-1] == bar[-1]                 # both tails as they were
    i, j = p.index(bar[1]), p.index(bar[2])                    # the bend keeps its own two ends
    arc = p[i:j + 1]
    assert len(arc) >= 9                                       # smooth, not one cut
    # the r = 2 circle that touches both legs: centre (2, 2)
    assert all(math.dist(q, (2.0, 2.0)) == pytest.approx(2.0, abs=2e-3) for q in arc)


def test_a_bend_drawn_as_its_own_stroke_reads_its_legs_from_the_bars_it_joins():
    # D72B H-H / G-G draw the L-bar as three strokes: leg, bend, leg
    bars = [[(2.0, 0.0), (10.0, 0.0)], [(2.0, 0.0), (0.0, 2.0)], [(0.0, 10.0), (0.01, 2.01)]]
    out = [_t(p) for p in dg._round_bends({"bars": bars})["bars"]]
    assert out[0] == bars[0] and out[2] == bars[2]
    assert out[1][0] == (2.0, 0.0) and out[1][-1] == (0.0, 2.0) and len(out[1]) >= 9
    assert all(math.dist(q, (2.0, 2.0)) == pytest.approx(2.0, abs=2e-2) for q in out[1])


@pytest.mark.parametrize("bars", [
    [[(30.0, 0.0), (10.0, 0.0), (0.0, 10.0), (0.0, 30.0)]],               # a long sloped leg is a real leg
    [[(10.0, 0.0), (2.0, 0.0), (0.0, 3.2), (0.0, 10.0)]],                 # lopsided: no circle touches both legs
    [[(10.0, 0.0), (2.0, 0.0), (0.0, 2.0)]],                              # no second leg to be tangent to
    [[(0.0, 10.0), (0.0, 0.0), (10.0, 0.0)]],                             # a square corner stays square
    [[(9.0, 0.0), (7.0, 0.0), (5.6, 1.4), (5.6, 3.4), (7.0, 4.8), (9.0, 4.8)]],   # eight-sided ring: every side alike
    [[(2.0, 0.0), (0.0, 2.0)]],                                           # a lone short stroke
])
def test_real_diagonals_square_corners_and_polygons_are_left_alone(bars):
    assert [_t(p) for p in dg._round_bends({"bars": bars})["bars"]] == [_t(p) for p in bars]


def test_the_short_straight_side_between_two_bends_stays_straight():
    # a hoop end: bend, 3.3 straight, bend (D72B C-C hoop)
    hoop = [(20.0, 0.0), (1.05, 0.0), (0.0, 1.05), (0.0, 4.35), (1.05, 5.4), (20.0, 5.4)]
    p = _t(dg._round_bends({"bars": [hoop]})["bars"][0])
    i, j = p.index((0.0, 1.05)), p.index((0.0, 4.35))
    assert j == i + 1                                          # nothing put between the side's two ends
    assert len(p) > len(hoop) + 12                             # both bends rounded


# sheet key -> (bends the sheet draws in its bars, their radius in sheet points)
_SHEET_BENDS = {"G2CC": (8, 1.06), "G2HH": (6, 2.10), "G2GG": (7, 2.10), "G2FF": (8, 1.40)}


@pytest.mark.parametrize("key", sorted(_SHEET_BENDS))
def test_every_g2_sheet_bend_is_a_quarter_circle_on_its_own_two_ends(key):
    raw = getattr(g2, key)
    out = dg._round_bends(raw)
    want, radius = _SHEET_BENDS[key]
    for k in ("lines", "hidden", "dots"):                     # concrete, chamfers, fillets, dots: untouched
        assert out[k] == raw[k]
    assert len(out["bars"]) == len(raw["bars"])
    bends = 0
    for p0, p1 in zip(raw["bars"], out["bars"]):
        q0, q1 = _t(p0), _t(p1)
        pos = [q1.index(v) for v in q0]
        assert pos == sorted(pos) and pos[0] == 0 and pos[-1] == len(q1) - 1   # every traced point kept, in order
        for a, b, i, j in zip(q0, q0[1:], pos, pos[1:]):
            if j == i + 1:
                continue
            bends += 1
            arc = q1[i:j + 1]
            assert len(arc) >= 9
            # a quarter circle about the inside corner, at the sheet's bend radius
            centre = min(((a[0], b[1]), (b[0], a[1])),
                         key=lambda c: max(abs(math.dist(q, c) - math.dist(a, c)) for q in arc))
            assert math.dist(a, centre) == pytest.approx(radius, abs=0.05)
            assert all(math.dist(q, centre) == pytest.approx(math.dist(a, centre), abs=0.03) for q in arc)
    assert bends == want


@pytest.mark.parametrize("key", sorted(_SHEET_BENDS))
def test_the_g2_pages_draw_from_the_rounded_bars(key):
    assert dg._g2_trace(key)["bars"] == dg._round_bends(getattr(g2, key))["bars"]


def _view(name, view, **over):
    t = TEMPLATE_REGISTRY[name]
    raw = t.input_defaults()
    raw.update(over)
    with contextlib.redirect_stdout(io.StringIO()):
        gal = diagram_gallery.render_gallery(name, diagram_gallery.add_diagram_annotations(raw))
    return next(v for v in gal if v["name"] == view)


_PAGES = [
    ("G2 Inlet", "Section C-C (D72B)", {}),
    ("G2 Inlet", "Section H-H (D72B)", {}),
    ("G2 Inlet", "Section C-C (D72B)", {"wall_height_ft": 4.0, "x_dim_ft": 7.0, "wall_thick_in": 11}),
    ("G2 Expanded Inlet", "Section G-G (D72B)", {}),
    ("G2 Expanded Inlet", "Section F-F (D72B)", {}),
    ("G2 Inlet Top", "Section C-C (D72B)", {}),
    ("G2 Inlet Top", "Section H-H (D72B)", {}),
    ("G2 Expanded Inlet Top", "Section G-G (D72B)", {}),
]


@pytest.mark.parametrize("name, view, over", _PAGES)
def test_rounding_the_bends_moves_no_tag_no_value_and_no_page_size(monkeypatch, name, view, over):
    from PIL import Image
    after = _view(name, view, **over)
    monkeypatch.setattr(dg, "_round_bends", lambda TR, **kw: TR)
    before = _view(name, view, **over)
    assert after["png"] != before["png"]                      # the bends are drawn differently ...
    assert Image.open(io.BytesIO(after["png"])).size == Image.open(io.BytesIO(before["png"])).size
    assert {k: (z["x"], z["y"], z.get("kind")) for k, z in after["zones"].items()} == \
           {k: (z["x"], z["y"], z.get("kind")) for k, z in before["zones"].items()}   # ... and nothing else moves
    assert [(h["field"], h["x"], h["y"]) for h in after["hotspots"]] == \
           [(h["field"], h["x"], h["y"]) for h in before["hotspots"]]


def test_section_h_h_changes_only_at_its_six_bends(monkeypatch):
    """Dane's page: every pixel that changes is at one of the six bends; the
    legs, tails, dots, concrete and dimensions are the same picture."""
    import numpy as np
    from PIL import Image
    name, view = "G2 Inlet Top", "Section H-H (D72B)"
    after = _view(name, view)
    monkeypatch.setattr(dg, "_round_bends", lambda TR, **kw: TR)
    before = _view(name, view)
    a = np.asarray(Image.open(io.BytesIO(after["png"])).convert("L")).astype(int)
    b = np.asarray(Image.open(io.BytesIO(before["png"])).convert("L")).astype(int)
    ys, xs = np.nonzero(np.abs(a - b) > 40)
    assert len(xs) > 0
    # sheet point -> pixel, from two tags whose sheet points are known (the page is a plain scale)
    z = after["zones"]
    (sx0, sy0), (sx1, sy1) = (378.11, 466.0), (416.58, 423.47)          # corner_outside, deck
    h, w = a.shape
    px = lambda x: (z["corner_outside"]["x"] + (x - sx0) * (z["deck"]["x"] - z["corner_outside"]["x"]) / (sx1 - sx0)) * (w - 1)
    py = lambda y: (z["corner_outside"]["y"] + (y - sy0) * (z["deck"]["y"] - z["corner_outside"]["y"]) / (sy1 - sy0)) * (h - 1)
    per_pt = abs(px(1.0) - px(0.0))
    bends = [((a_[0] + b_[0]) / 2, (a_[1] + b_[1]) / 2)
             for p in g2.G2HH["bars"] for a_, b_ in zip(_t(p), _t(p)[1:])
             if math.dist(a_, b_) < 3.2 and abs(a_[0] - b_[0]) > 1 and abs(a_[1] - b_[1]) > 1]
    assert len(bends) == 6
    reach = 2.6 * per_pt                                                # the bend's own box plus the stroke
    far = [(x, y) for x, y in zip(xs, ys)
           if min(math.hypot(x - px(bx), y - py(by)) for bx, by in bends) > reach]
    assert not far


# ── Every other sheet replay (owner, 2026-11-19: "do the rest") ─────────────
# Rounded on the PLACED bars at save time (_round_drawn_bends), so piecewise
# page stretches and point-count tests in the drawers see the trace as traced.

@pytest.mark.parametrize("name, view, over", [
    ("GOL Inlet", "Section C-C (D72A)", {}),
    ("OL Inlet", "Section B-B (D72A)", {}),
    ("GT2 Inlet", "Section C-C (D72D)", {}),
    ("G Inlet", "Section E-E (D72B)", {"inlet_type": "G6"}),
    ("Junction Structure", "Section C-C (D91A)", {}),
    ("Box Culvert Wingwall", "Section A-A (D84)", {"wingwall_type": "A"}),
])
def test_other_sheet_pages_round_their_bends_and_move_nothing(monkeypatch, name, view, over):
    from PIL import Image
    after = _view(name, view, **over)
    monkeypatch.setattr(dg, "_round_drawn_bends", lambda fig: None)
    before = _view(name, view, **over)
    assert after["png"] != before["png"]
    assert Image.open(io.BytesIO(after["png"])).size == Image.open(io.BytesIO(before["png"])).size
    assert {k: (z["x"], z["y"]) for k, z in after["zones"].items()} == \
           {k: (z["x"], z["y"]) for k, z in before["zones"].items()}
    assert [(h["field"], h["x"], h["y"]) for h in after["hotspots"]] == \
           [(h["field"], h["x"], h["y"]) for h in before["hotspots"]]


def test_app_drawn_pages_are_not_touched():
    import matplotlib.pyplot as plt
    fig, ax = dg._pl_setup(100, 100, "T")
    fig._cn_bend_k = None
    ax.plot([10, 2, 0, 0], [0, 0, 2, 10], color=dg._REBAR)
    dg._round_drawn_bends(fig)
    assert len(ax.lines[0].get_xydata()) == 4
    plt.close(fig)
