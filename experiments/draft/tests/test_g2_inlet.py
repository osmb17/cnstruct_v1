"""
G2 Inlet representative-pass tests. The 84 headwall tests are untouched.
"""
from __future__ import annotations

import io
import contextlib
import re
import xml.etree.ElementTree as ET

import pytest

from experiments.draft.draft import g2_inlet as g2m
from experiments.draft.draft import render_g2 as rg
from experiments.draft.draft import style as S
from experiments.draft.render_g2 import CASES, bars_for, inputs


def _g(lbl="default"):
    raw = inputs(CASES[lbl])
    bars = bars_for(raw)
    return raw, bars, g2m.build(bars, raw)


@pytest.fixture(scope="module")
def base():
    return _g()


# ── contract ────────────────────────────────────────────────────────────────

def test_engine_values_are_untouched_by_the_drawing(base):
    """The barlist that goes in is the barlist that is drawn. Nothing is
    recomputed, rounded or 'fixed' on the way to the sheet."""
    _raw, bars, g = base
    by = {b.rule_mark: b for b in bars}
    for view in (g.cc_bars, g.plan_bars):
        for d in view:
            e = by[d.gid]
            assert (d.size, d.qty, d.length_in) == (e.size, e.qty, e.length_in), d.gid


def test_every_engine_bar_has_a_home_or_a_stated_reason(base):
    _raw, bars, g = base
    shown = {b.gid for b in g.cc_bars} | {b.gid for b in g.plan_bars}
    for e in bars:
        m = e.rule_mark
        assert m in shown or (m in g.omitted_cc and m in g.omitted_plan), \
            f"{m} is neither drawn nor explained"


def test_geometry_comes_from_the_engine_rule(base):
    raw, _bars, g = base
    from vistadetail.engine.rules.inlet_wall_rules import _MIN_INTERIOR_Y_IN
    assert g.X == raw["x_dim_ft"] * 12
    assert g.T == raw["wall_thick_in"]
    assert g.x_in == g.X - 2 * g.T
    assert g.y_in == _MIN_INTERIOR_Y_IN          # 36", not the plan's 35 3/8"
    assert g.Y == g.y_in + 2 * g.T


# ── output ──────────────────────────────────────────────────────────────────

def test_svg_is_deterministic(base):
    _raw, _bars, g = base
    assert rg.render_cc(g) == rg.render_cc(g)
    assert rg.render_plan(g) == rg.render_plan(g)


def test_fixed_sheet_and_stable_paper_sizes_across_cases():
    sizes, dots, fonts = set(), set(), set()
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for svg in (rg.render_cc(g), rg.render_plan(g)):
            r = ET.fromstring(svg)
            sizes.add((r.get("width"), r.get("height")))
            dots |= {m for m in re.findall(r'class="bardot"[^/]*r="([0-9.]+)"', svg)}
            fonts.add(tuple(sorted(set(re.findall(r"font-size: ([0-9.]+)px", svg)))))
    assert sizes == {(f"{S.SHEET_W:g}mm", f"{S.SHEET_H:g}mm")}
    assert len(dots) == 1
    assert len(fonts) == 1


def test_geometry_responds_to_inputs():
    _r1, _b1, small = _g("small")
    _r2, _b2, large = _g("large")
    assert large.X > small.X and large.H > small.H and large.T > small.T
    assert len(large.cc_bar("H3").dots) > len(small.cc_bar("H1").dots)
    assert large.cc_bar("BM1").qty > small.cc_bar("BM1").qty


# ── steel ───────────────────────────────────────────────────────────────────

def test_cc_bars_stay_inside_the_concrete():
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for b in g.cc_bars:
            pts = [(p[-2], p[-1]) for p in b.path] + list(b.dots)
            for x, z in pts:
                in_slab = -0.01 <= z <= g2m.SLAB_T + 0.01 and -0.01 <= x <= g.X + 0.01
                in_wall = (z <= g.zt + 0.01) and (
                    -0.01 <= x <= g.T + 0.01 or g.X - g.T - 0.01 <= x <= g.X + 0.01)
                assert in_slab or in_wall, f"{b.gid} at ({x:.1f},{z:.1f}) is in air ({lbl})"


def test_nothing_is_drawn_in_the_interior_void():
    """Section C-C: the space between the walls above the slab is air."""
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for b in g.cc_bars:
            for x, z in [(p[-2], p[-1]) for p in b.path] + list(b.dots):
                if z > g2m.SLAB_T + 0.01:
                    assert not (g.T + 0.01 < x < g.X - g.T - 0.01), \
                        f"{b.gid} inside the box ({lbl})"


def test_one_horizontal_dot_column_per_wall_as_d72b_draws_it(base):
    _raw, _bars, g = base
    for gid in ("H1", "H3"):
        xs = {round(x, 3) for x, _z in g.cc_bar(gid).dots}
        assert len(xs) == 2
        assert min(xs) < g.T and max(xs) > g.X - g.T


def test_top_zone_horizontals_are_at_four_inches(base):
    _raw, _bars, g = base
    zs = sorted({z for _x, z in g.cc_bar("H1").dots}, reverse=True)
    for a, b in zip(zs, zs[1:]):
        assert a - b == pytest.approx(4.0)
    assert zs[0] == pytest.approx(g.zt - g2m.COV)


def test_verticals_are_on_opposite_walls_and_tail_into_the_slab(base):
    _raw, _bars, g = base
    v1, v2 = g.cc_bar("V1"), g.cc_bar("V2")
    assert v1.path[1][1] < g.T and v2.path[1][1] > g.X - g.T
    for v in (v1, v2):
        assert v.path[0][2] < g2m.SLAB_T          # tail in the slab
        assert v.path[0][1] != v.path[1][1]        # tail is horizontal


# ── marks ───────────────────────────────────────────────────────────────────

def _on_steel(b, ax, az):
    if b.dots:
        return min((ax - x) ** 2 + (az - z) ** 2 for x, z in b.dots) < 1e-6
    segs = b.lines or [((b.path[i - 1][-2], b.path[i - 1][-1]), (s[-2], s[-1]))
                       for i, s in enumerate(b.path) if i and s[0] == "L"]
    return any(min(x0, x1) - 0.01 <= ax <= max(x0, x1) + 0.01
               and min(z0, z1) - 0.01 <= az <= max(z0, z1) + 0.01
               for (x0, z0), (x1, z1) in segs)


def test_marks_land_on_actual_steel():
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for b in g.cc_bars + g.plan_bars:
            for name, (ax, az) in b.anchors.items():
                assert _on_steel(b, ax, az), f"{b.gid}.{name} off steel ({lbl})"


def test_every_tag_targets_an_existing_anchor(base):
    _raw, _bars, g = base
    for tags, bars in ((rg.CC_TAGS, g.cc_bars), (rg.PLAN_TAGS, g.plan_bars)):
        have = {b.gid: b for b in bars}
        for gid, anchor, _zone, _bias in tags:
            if gid in have:
                assert anchor in have[gid].anchors, f"{gid}.{anchor}"


def test_omitted_bars_get_no_mark(base):
    _raw, _bars, g = base
    cc, plan = rg.render_cc(g), rg.render_plan(g)
    for gid in g.omitted_cc:
        assert f"leader-{gid}" not in cc
    for gid in g.omitted_plan:
        assert f"leader-{gid}" not in plan


def _runs(svg):
    out = {}
    for gid, d in re.findall(r'id="leader-([^"]+)" class="leader" d="([^"]+)"', svg):
        pts = [tuple(float(v) for v in p.split())
               for p in re.findall(r"[ML] ([\d.-]+ [\d.-]+)", d)]
        out[gid] = (pts[1], pts[2])
    return out


def _crosses(a, b):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return (side(*a, b[0]) * side(*a, b[1]) < 0) and (side(*b, a[0]) * side(*b, a[1]) < 0)


def test_no_leader_crossings_in_any_case():
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for svg in (rg.render_cc(g), rg.render_plan(g)):
            runs = _runs(svg)
            gids = sorted(runs)
            for i, a in enumerate(gids):
                for b in gids[i + 1:]:
                    assert not _crosses(runs[a], runs[b]), f"{a}/{b} ({lbl})"


def test_nothing_falls_outside_the_sheet():
    """Tags and dimensions stay inside the border in every case."""
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for svg in (rg.render_cc(g), rg.render_plan(g)):
            for x, y in re.findall(r'<text[^>]* x="([\d.-]+)" y="([\d.-]+)"', svg):
                assert 0 <= float(x) <= S.SHEET_W and 0 <= float(y) <= S.SHEET_H


# ── the audit's engineering findings, pinned so they stay visible ───────────

def test_engine_gaps_are_reported_not_absorbed():
    _r, _b, g = _g("default")
    txt = " ".join(g.open_conventions())
    assert "no slab thickness" in txt
    assert "H3:" in txt and "states no positions" in txt
    assert "V2:" in txt
    _r, _b, small = _g("small")
    assert any("L1 is negative" in f for f in small.flags)
