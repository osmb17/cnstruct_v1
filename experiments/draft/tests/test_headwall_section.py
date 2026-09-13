"""
A few focused correctness tests. Not a regression suite yet: these pin the
claims the drawing makes, so a later change cannot quietly break them.

    python3 -m pytest experiments/draft/tests -q
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import pytest

from experiments.draft.draft import headwall_section as hs
from experiments.draft.draft import render_section as rs
from experiments.draft.draft import style as S
from experiments.draft.draft import svg as svgmod
from experiments.draft.render import DEFAULTS, engine_bars

SVG = "{http://www.w3.org/2000/svg}"


def _section(**over):
    raw = dict(DEFAULTS, **over)
    return raw, hs.build(engine_bars(raw), raw)


@pytest.fixture(scope="module")
def base():
    return _section()


# ── geometry ────────────────────────────────────────────────────────────────

def test_outline_matches_the_d89_table(base):
    raw, sec = base
    assert (sec.W, sec.F, sec.T, sec.C) == (64.0, 12.0, 10.0, 16.0)


def test_h1_is_design_h_plus_the_one_foot_extension(base):
    """Standard Plan D89A, sheet page 270 of the 2025 book.

    H1 and DESIGN "H" both bottom out on the TOP OF FOOTING; H1 runs on up to
    the top of wall, 1'-0" Min above the design line. F is separate, below. So
    the physical wall above the footing is H1, not H.
    """
    raw, sec = base
    H = float(raw["wall_height_ft"]) * 12.0
    assert sec.h1 == H + 12.0
    assert sec.design_z == sec.F + H
    assert sec.zt == sec.F + sec.h1
    assert sec.zt - sec.design_z == 12.0          # the freeboard, drawn


def test_the_wall_height_is_confirmed_by_the_engines_own_bar_lengths():
    """The independent check, and the reason this is a defect and not a taste
    call: the schedule only balances against a wall H1 tall.

        VW      = H+F+7 is exactly (F+H1) - 3" btm cover - 2" top cover
        CB body = ceil((H+9)/2)*2 is exactly (F+H1) - 2" cover - F
    """
    import math
    for kw in ({}, {"wall_height_ft": 4.0}, {"wall_height_ft": 6.5},
               {"wall_height_ft": 3.5, "loading_case": "D89B"}):
        raw, sec = _section(**kw)
        H = float(raw["wall_height_ft"]) * 12.0
        vw = sec.bar("VW")
        assert vw.length_in == pytest.approx(
            sec.zt - hs.COV_FTG_BOT - hs.COV_STEM), f"VW vs pour height ({kw})"
        body = math.ceil((H + 9) / 2) * 2
        assert abs(body - ((sec.zt - hs.COV_STEM) - sec.F)) <= 1.0, \
            f"CB body vs stem height ({kw})"


def test_vw_is_a_straight_bar(base):
    """The '+7' is the extra height, not a hook. Two earlier passes invented
    one, at opposite ends; the plan draws the stem verticals plain."""
    _raw, sec = base
    vw = sec.bar("VW")
    assert len(vw.path) == 2
    assert vw.path[0][1] == vw.path[1][1]         # one x: perfectly vertical
    assert vw.path[1][2] - vw.path[0][2] == pytest.approx(vw.length_in)


@pytest.mark.parametrize("kw", [
    {},
    {"wall_width_ft": 24.0, "wall_height_ft": 6.9},
    {"wall_width_ft": 5.0, "wall_height_ft": 2.8, "loading_case": "D89B"},
    {"wall_height_ft": 3.5, "loading_case": "D89B"},
])
def test_every_bar_lies_inside_the_concrete(kw):
    """The check rebar3d.check_geometry makes in 3D, made here in the cut.

    Parametrised on purpose: the narrow D89B footing is where a scheduled bar
    first fails to fit, and the default case alone never sees it.
    """
    _raw, sec = _section(**kw)

    def inside(x, z):
        if -0.01 <= z <= sec.F + 0.01:
            return -0.01 <= x <= sec.W + 0.01
        return sec.C - 0.01 <= x <= sec.C + sec.T + 0.01 and z <= sec.zt + 0.01

    for b in sec.bars:
        pts = [(p[-2], p[-1]) for p in b.path] + list(b.dots)
        for x, z in pts:
            assert inside(x, z), \
                f"{b.gid} at ({x:.2f}, {z:.2f}) is outside the pour ({kw})"


def test_a_bar_that_cannot_fit_is_clipped_and_reported():
    """Silently drawing steel outside the concrete is the worst failure mode."""
    _raw, narrow = _section(wall_width_ft=5.0, wall_height_ft=2.8,
                            loading_case="D89B")
    assert narrow.st_overrun > 0
    assert any(n.startswith("ST:") for n in narrow.open_conventions())
    _raw2, normal = _section()
    assert normal.st_overrun == 0
    assert not any(n.startswith("ST:") for n in normal.open_conventions())


def test_cb_carries_a_true_r9_bend_and_its_scheduled_leg(base):
    _raw, sec = base
    cb = sec.bar("CB")
    arcs = [p for p in cb.path if p[0] == "A"]
    assert len(arcs) == 1 and arcs[0][1] == 9.0
    body_x = cb.path[0][1]
    leg_end_x = cb.path[-1][1]
    assert leg_end_x - body_x == pytest.approx(-15.0)  # C = 1'-3", per the rule


def test_cb_climbs_the_earth_face_and_its_leg_runs_to_the_toe(base):
    """Direction, not just length. Mirrored, the bar hooks under its own wall
    instead of anchoring back into the footing, which is the point of the bend.
    Corrected against the D89A junction detail (Waldo)."""
    _raw, sec = base
    cb = sec.bar("CB")
    body_x, top_z = cb.path[0][1], cb.path[0][2]
    leg_end_x, leg_z = cb.path[-1][1], cb.path[-1][2]

    # Body hugs the EARTH face (the heel side of the stem), not the exposed one.
    assert body_x > sec.C + sec.T / 2.0
    assert body_x == pytest.approx(sec.C + sec.T - 2.0 - 0.25)
    assert top_z > sec.F                       # it climbs the stem
    # Leg runs the other way, toward the toe, and stays in the pour.
    assert leg_end_x < body_x
    assert leg_end_x >= 2.0
    assert leg_z < sec.F                       # ... along the bottom mat
    # The arc turns that way too: sweep 1, ending R to the LEFT of the body.
    arc = next(p for p in cb.path if p[0] == "A")
    assert arc[2] == 1
    assert arc[3] == pytest.approx(body_x - 9.0)


def test_bars_running_through_the_cut_are_dots_not_paths(base):
    """LI, LW and TW run along the wall, so a section shows their ends."""
    _raw, sec = base
    assert {b.gid for b in sec.bars if b.kind == "dots"} == {"LI", "LW", "TW"}
    assert {b.gid for b in sec.bars if b.kind == "path"} == {
        "CB", "VW", "WS", "TF", "D1", "ST"}


def test_tw_is_one_bar_on_the_exposed_face_and_a_pair_on_the_earth_face(base):
    _raw, sec = base
    tw = sec.bar("TW")
    xs = sorted(x for x, _z in tw.dots)
    assert len(tw.dots) == tw.qty == 3
    assert xs[0] < xs[1] == xs[2]


# ── anchors ─────────────────────────────────────────────────────────────────

def test_every_tag_resolves_to_an_anchor_on_its_own_bar(base):
    _raw, sec = base
    for gid, anchor, _zone, _bias in rs.TAGS:
        b = sec.bar(gid)
        assert b is not None, f"{gid} has no bar in this section"
        assert anchor in b.anchors, f"{gid}.{anchor} is not an anchor of {gid}"


def test_an_anchor_sits_on_the_steel_it_names(base):
    """A leader must land on the bar, not near it."""
    _raw, sec = base
    for b in sec.bars:
        for name, (ax, az) in b.anchors.items():
            if b.kind == "dots":
                near = min((ax - x) ** 2 + (az - z) ** 2 for x, z in b.dots)
                assert near < 1e-6, f"{b.gid}.{name} is not on a bar dot"
            else:
                xs = [p[-2] for p in b.path]
                zs = [p[-1] for p in b.path]
                assert min(xs) - 0.01 <= ax <= max(xs) + 0.01
                assert min(zs) - 0.01 <= az <= max(zs) + 0.01


def test_anchors_move_when_the_wall_grows():
    """The point of naming the anchor: it tracks geometry, it is not a pixel."""
    _r1, small = _section(wall_height_ft=4.0)
    _r2, tall = _section(wall_height_ft=6.5)
    assert tall.bar("CB").anchors["body_mid"][1] > \
        small.bar("CB").anchors["body_mid"][1]
    assert tall.bar("TW").anchors["pair_top"][1] > \
        small.bar("TW").anchors["pair_top"][1]


# ── output ──────────────────────────────────────────────────────────────────

def test_svg_is_deterministic(base):
    _raw, sec = base
    assert rs.render(sec) == rs.render(sec)


def test_svg_parses_and_carries_ids_for_every_bar(base):
    _raw, sec = base
    root = ET.fromstring(rs.render(sec))
    ids = {el.get("id") for el in root.iter() if el.get("id")}
    for b in sec.bars:
        if b.kind == "path":
            assert f"bar-{b.gid}" in ids
        else:
            assert f"bar-{b.gid}-0" in ids
        assert f"leader-{b.gid}" in ids or b.gid not in \
            {g for g, _a, _s in rs.TAGS}


def test_viewbox_matches_the_declared_millimetre_size(base):
    _raw, sec = base
    root = ET.fromstring(rs.render(sec))
    w = float(root.get("width").rstrip("mm"))
    h = float(root.get("height").rstrip("mm"))
    vb = [float(v) for v in root.get("viewBox").split()]
    assert vb == [0.0, 0.0, pytest.approx(w), pytest.approx(h)]


def _dot_radii(svg):
    return {m for m in re.findall(r'class="bardot"[^/]*r="([0-9.]+)"', svg)}


def _font_sizes(svg):
    return set(re.findall(r"font-size: ([0-9.]+)px", svg))


def _outline(svg):
    return re.search(r'id="concrete-outline"[^>]*d="([^"]+)"', svg).group(1)


def test_annotation_graphics_do_not_scale_with_the_structure():
    """The rule this renderer exists to enforce.

    A 5'-0" headwall and a 24'-0" one are drawn at different scales, so the
    concrete changes shape on paper. The dots, text and arrowheads must not.
    """
    _r1, small = _section(wall_width_ft=5.0, wall_height_ft=2.8,
                          loading_case="D89B")
    _r2, big = _section(wall_width_ft=24.0, wall_height_ft=6.9)
    a, b = rs.render(small), rs.render(big)

    assert _dot_radii(a) == _dot_radii(b) and len(_dot_radii(a)) == 1
    assert _font_sizes(a) == _font_sizes(b)
    assert _outline(a) != _outline(b)          # ... the concrete genuinely differs


def test_the_sheet_is_the_same_size_for_every_structure():
    """Iteration 2's headline: a fixed sheet, so the set reads as a set."""
    svgs = [rs.render(_section(**kw)[1]) for kw in (
        {},
        {"wall_width_ft": 24.0, "wall_height_ft": 6.9},
        {"wall_width_ft": 5.0, "wall_height_ft": 2.8, "loading_case": "D89B"},
    )]
    sizes = {(ET.fromstring(s).get("width"), ET.fromstring(s).get("height"))
             for s in svgs}
    assert sizes == {(f"{S.SHEET_W:g}mm", f"{S.SHEET_H:g}mm")}
    # The title block and border are in the same place on all of them.
    frames = {re.search(r'class="border" x="[^"]*" y="[^"]*" '
                        r'width="([^"]*)" height="([^"]*)"', s).groups()
              for s in svgs}
    assert len(frames) == 1


def test_the_drawing_is_centred_in_the_region_not_stretched():
    _raw, sec = _section()
    v = svgmod.View(0, 0, sec.W, sec.zt)
    assert v.left - S.REGION_X == pytest.approx(
        S.REGION_X + S.REGION_W - v.right)
    assert v.top - S.REGION_Y == pytest.approx(
        S.REGION_Y + S.REGION_H - v.bottom)
    # Same scale both ways: no distortion to fill the region.
    assert v.draw_w / (sec.W) == pytest.approx(v.draw_h / sec.zt)


def _leader_runs(svg):
    """The angled run of each leader: ((knee_x, knee_y), (tip_x, tip_y))."""
    runs = {}
    for gid, d in re.findall(r'id="leader-([^"]+)" class="leader" d="([^"]+)"',
                             svg):
        pts = [tuple(float(v) for v in p.split())
               for p in re.findall(r"[ML] ([\d.-]+ [\d.-]+)", d)]
        runs[gid] = (pts[1], pts[2])
    return runs


def _crosses(a, b):
    def side(p, q, r):
        return ((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]))
    d1, d2 = side(*a, b[0]), side(*a, b[1])
    d3, d4 = side(*b, a[0]), side(*b, a[1])
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def test_no_two_leaders_cross():
    """Leaders that cross are the single loudest 'machine drew this' signal."""
    for kw in ({}, {"wall_width_ft": 24.0, "wall_height_ft": 6.9},
               {"wall_width_ft": 5.0, "wall_height_ft": 2.8,
                "loading_case": "D89B"}):
        runs = _leader_runs(rs.render(_section(**kw)[1]))
        gids = sorted(runs)
        for i, g in enumerate(gids):
            for h in gids[i + 1:]:
                assert not _crosses(runs[g], runs[h]), \
                    f"{g} and {h} cross ({kw})"


def test_every_leader_has_a_real_angle():
    """A dead-horizontal leader was iteration 1's most mechanical tell."""
    runs = _leader_runs(rs.render(_section()[1]))
    for gid, ((kx, ky), (tx, ty)) in runs.items():
        assert abs(ty - ky) > 1.0, f"{gid} leader is flat"


def test_a_hidden_bar_loses_its_mark_too():
    """Otherwise the ST leader points at steel that is not on the drawing."""
    _raw, sec = _section()
    off = rs.render(sec, show_st=False)
    assert "bar-ST" not in off and "leader-ST" not in off
    assert "leader-ST" in rs.render(sec, show_st=True)


def test_scale_is_snapped_to_a_real_engineering_scale():
    from experiments.draft.draft import style as S
    labels = {lab for _d, lab in S.SCALES}
    for kw in ({}, {"wall_height_ft": 6.9}, {"wall_height_ft": 2.8,
                                             "loading_case": "D89B"}):
        _raw, sec = _section(**kw)
        svg = rs.render(sec)
        found = re.search(r"SCALE ([^<•]+)", svg).group(1).strip()
        assert found in labels
