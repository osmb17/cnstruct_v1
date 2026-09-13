"""
G Inlet (Type G1) tests. Earlier families are untouched; their own hash
guards (test_g2_top) prove it.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import pytest

from experiments.draft.draft import g1_inlet as g1m
from experiments.draft.draft import render_g1 as rg
from experiments.draft.draft import style as S
from experiments.draft.render_g1 import CASES, bars_for, inputs
from experiments.draft.tests.test_g2_inlet import _crosses, _on_steel, _runs


def _g(lbl="default"):
    raw = inputs(CASES[lbl])
    bars = bars_for(raw)
    return raw, bars, g1m.build(bars, raw)


@pytest.fixture(scope="module")
def base():
    return _g()


# ── contract ────────────────────────────────────────────────────────────────

def test_engine_values_are_untouched_by_the_drawing():
    for lbl in CASES:
        _raw, bars, g = _g(lbl)
        by = {b.rule_mark: b for b in bars}
        for view in (g.aa_bars, g.plan_bars):
            for d in view:
                e = by[d.gid]
                assert (d.size, d.qty, d.length_in) == (e.size, e.qty, e.length_in), d.gid


def test_every_engine_bar_has_a_home_or_a_stated_reason():
    for lbl in CASES:
        _raw, bars, g = _g(lbl)
        shown = {b.gid for b in g.aa_bars} | {b.gid for b in g.plan_bars}
        for e in bars:
            m = e.rule_mark
            assert m in shown or (m in g.omitted_aa and m in g.omitted_plan), \
                f"{m} is neither drawn nor explained ({lbl})"


def test_geometry_comes_from_the_engine_rule(base):
    raw, _bars, g = base
    from vistadetail.engine.rules.g_type_inlet_rules import _STD_L_INT, _STD_W_INT
    assert g.T == raw["wall_thick_in"]
    assert g.H == raw["y_dim_ft"] * 12
    assert g.L == _STD_L_INT + 2 * g.T and g.W == _STD_W_INT + 2 * g.T
    from vistadetail.engine.hooks import bend_reduce
    tl = g.plan_bar("TL")
    assert tl.length_in == 2 * 12 + g.l_cl - bend_reduce("shape_2", "#4")
    assert g.aa_bar("BM1").length_in == g.w_cl


def test_only_h_and_t_move_the_drawing():
    """The interior is fixed: the small and default plans differ in nothing
    but the bar lengths (which do not change) and the verticals' length."""
    _r, _b, d = _g("default")
    _r, _b, s = _g("small")
    assert (d.L, d.W) == (s.L, s.W)
    for a, b in zip(d.plan_bars, s.plan_bars):
        assert (a.gid, a.lines, a.dots) == (b.gid, b.lines, b.dots)   # same steel positions
    assert d.plan_bar("VB").length_in != s.plan_bar("VB").length_in    # only the tag moves
    assert rg.render_aa(d) != rg.render_aa(s)


# ── output ──────────────────────────────────────────────────────────────────

def test_svg_is_deterministic(base):
    _raw, _bars, g = base
    assert rg.render_aa(g) == rg.render_aa(g)
    assert rg.render_plan(g) == rg.render_plan(g)


def test_fixed_sheet_and_stable_paper_sizes_across_cases():
    sizes, dots, fonts = set(), set(), set()
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for svg in (rg.render_aa(g), rg.render_plan(g)):
            r = ET.fromstring(svg)
            sizes.add((r.get("width"), r.get("height")))
            dots |= set(re.findall(r'class="bardot"[^/]*r="([0-9.]+)"', svg))
            fonts.add(tuple(sorted(set(re.findall(r"font-size: ([0-9.]+)px", svg)))))
    assert sizes == {(f"{S.SHEET_W:g}mm", f"{S.SHEET_H:g}mm")}
    assert len(dots) == 1 and len(fonts) == 1


def test_geometry_responds_to_inputs():
    _r, _b, d = _g("default")
    _r, _b, big = _g("large")
    _r, _b, s = _g("small")
    assert big.T > d.T and big.L > d.L and big.W > d.W
    assert s.H < d.H and s.zt < d.zt
    assert big.plan_bar("VB").qty > d.plan_bar("VB").qty


# ── steel ───────────────────────────────────────────────────────────────────

def _pts(b):
    return [(p[-2], p[-1]) for p in b.path] + list(b.dots)


def test_aa_steel_stays_inside_the_concrete():
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for b in g.aa_bars:
            for x, z in _pts(b):
                in_slab = -0.01 <= z <= g1m.SLAB_T + 0.01 and -0.01 <= x <= g.W + 0.01
                in_wall = z <= g.zt + 0.01 and (
                    -0.01 <= x <= g.T + 0.01 or g.W - g.T - 0.01 <= x <= g.W + 0.01)
                assert in_slab or in_wall, f"{b.gid} at ({x:.1f},{z:.1f}) in air ({lbl})"


def test_nothing_is_drawn_in_the_interior_void():
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for b in g.aa_bars:
            for x, z in _pts(b):
                if z > g1m.SLAB_T + 0.01:
                    assert not (g.T + 0.01 < x < g.W - g.T - 0.01), f"{b.gid} in the box ({lbl})"


def test_plan_steel_stays_in_the_walls():
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        T, L, W = g.T, g.L, g.W

        def in_wall(x, y):
            inside = T - 0.01 < x < L - T + 0.01 and T - 0.01 < y < W - T + 0.01
            return (0 <= x <= L and 0 <= y <= W) and not inside
        for b in g.plan_bars:
            pts = list(b.dots) + [p for seg in b.lines for p in seg]
            for x, y in pts:
                assert in_wall(x, y), f"{b.gid} at ({x:.1f},{y:.1f}) off the wall ({lbl})"


def test_verticals_stop_at_the_cover_and_the_overrun_is_reported():
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        vb = g.aa_bar("VB")
        tops = [p[2] for p in vb.path if p[0] == "L"][1::2]
        assert all(t == pytest.approx(g.zt - g1m.COV) for t in tops), lbl
        assert any(f.startswith("VB: leg a = H + 3") for f in g.flags), lbl


def test_vertical_feet_turn_inward_in_the_slab(base):
    _raw, _bars, g = base
    vb = g.aa_bar("VB")
    moves = [p for p in vb.path if p[0] == "M"]
    assert moves[0][1] > g.T / 2 and moves[1][1] < g.W - g.T / 2        # inward
    assert all(m[2] < g1m.SLAB_T for m in moves)                        # in the slab


def test_top_zone_horizontals_are_at_six_inches_and_the_rest_is_flagged(base):
    _raw, _bars, g = base
    zs = sorted({z for _x, z in g.aa_bar("TL").dots}, reverse=True)
    assert len(zs) == 4
    for a, b in zip(zs, zs[1:]):
        assert a - b == pytest.approx(g1m.WALL_SP)
    hl = g.aa_bar("HL")
    assert hl is not None and len(hl.dots) == hl.qty
    assert max(z for _x, z in hl.dots) < min(zs)
    assert any(f.startswith("HL: the engine gives 11") for f in g.flags)


def test_short_box_has_no_room_below_the_top_zone_and_says_so():
    _r, _b, s = _g("small")
    assert s.aa_bar("HL") is None
    assert "HL" in s.omitted_aa and "HW" in s.omitted_plan
    assert any(f.startswith("HL/HW: the engine emits 2") for f in s.flags)


def test_horizontals_touch_the_vertical_on_the_exterior_side(base):
    _raw, _bars, g = base
    xl = {round(x, 4) for x, _z in g.aa_bar("TL").dots if x < g.W / 2}
    assert xl == {round(g.T / 2 - (0.375 + 0.5) / 2, 4)}


def test_thick_wall_shows_the_scheduled_legs_off_centre():
    _r, _b, big = _g("large")
    assert any(f.startswith("TL/TW: the engine's U-bar mid") for f in big.flags)
    _r, _b, d = _g("default")
    assert not any(f.startswith("TL/TW:") for f in d.flags)   # coincident at T=6


# ── marks ───────────────────────────────────────────────────────────────────

def test_marks_land_on_actual_steel():
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for b in g.aa_bars + g.plan_bars:
            for name, (ax, az) in b.anchors.items():
                assert _on_steel(b, ax, az), f"{b.gid}.{name} off steel ({lbl})"


def test_every_tag_targets_an_existing_anchor(base):
    _raw, _bars, g = base
    for tags, bars in ((rg.AA_TAGS, g.aa_bars), (rg.PLAN_TAGS, g.plan_bars)):
        have = {b.gid: b for b in bars}
        for gid, anchor, _zone, _bias in tags:
            if gid in have:
                assert anchor in have[gid].anchors, f"{gid}.{anchor}"


def test_omitted_bars_get_no_mark():
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        aa, plan = rg.render_aa(g), rg.render_plan(g)
        for gid in g.omitted_aa:
            assert f"leader-{gid}" not in aa, (gid, lbl)
        for gid in g.omitted_plan:
            assert f"leader-{gid}" not in plan, (gid, lbl)


def test_no_leader_crossings_in_any_case():
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for svg in (rg.render_aa(g), rg.render_plan(g)):
            runs = _runs(svg)
            gids = sorted(runs)
            for i, a in enumerate(gids):
                for b in gids[i + 1:]:
                    assert not _crosses(runs[a], runs[b]), f"{a}/{b} ({lbl})"


def test_nothing_falls_outside_the_sheet():
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for svg in (rg.render_aa(g), rg.render_plan(g)):
            for x, y in re.findall(r'<text[^>]* x="([\d.-]+)" y="([\d.-]+)"', svg):
                assert S.BORDER <= float(x) <= S.SHEET_W - S.BORDER, (x, lbl)
                assert S.BORDER <= float(y) <= S.SHEET_H - S.BORDER, (y, lbl)
