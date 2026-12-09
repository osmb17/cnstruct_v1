"""
G2 Inlet Top tests, plus the guard that the shared plan renderer left base G2
byte-identical. The 101 earlier tests are untouched.
"""
from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET

import pytest

from experiments.draft.draft import g2_inlet as g2m
from experiments.draft.draft import g2_top as g2t
from experiments.draft.draft import render_g2 as rg
from experiments.draft.draft import render_g2_top as rgt
from experiments.draft.draft import style as S
from experiments.draft import render_g2 as base_cli
from experiments.draft.render_g2_top import CASES, bars_for, inputs

# Captured before any Top work began (scratchpad g2_baseline.txt).
# Re-pinned 2026-12-08: G2 V1 and V2 now take the 90-degree bend deduction
# (owner decision). Checked: putting the deduction back reproduces the old hashes,
# so the cut-length label is the only change in the drawing.
BASE_G2_HASHES = {
    "default": ("cc737f55c8bc4910", "a1333267801bef29"),
    "large":   ("194fb6203a19f563", "aedea198a3af5006"),
    "small":   ("2af456a221fce078", "50d79de3ccbc8cf7"),
}
BASE_G2_FINGERPRINTS = {"default": "455184dd2e75", "large": "f0bc4ed5f3d0",
                        "small": "ed9683a6eae8"}


def _g(lbl="default"):
    raw = inputs(CASES[lbl])
    bars = bars_for(raw)
    return raw, bars, g2t.build(bars, raw)


@pytest.fixture(scope="module")
def base():
    return _g()


# ── base G2 must not have moved ─────────────────────────────────────────────

def test_base_g2_output_is_byte_identical_after_sharing_the_plan_renderer():
    for lbl, (cc_h, plan_h) in BASE_G2_HASHES.items():
        raw = base_cli.inputs(base_cli.CASES[lbl])
        bars = base_cli.bars_for(raw)
        g = g2m.build(bars, raw)
        assert hashlib.sha256(rg.render_cc(g).encode()).hexdigest()[:16] == cc_h, lbl
        assert hashlib.sha256(rg.render_plan(g).encode()).hexdigest()[:16] == plan_h, lbl
        fp = hashlib.sha1("|".join(f"{b.rule_mark}:{b.size}:{b.qty}:{b.length_in}:{b.shape}"
                                   for b in bars).encode()).hexdigest()[:12]
        assert fp == BASE_G2_FINGERPRINTS[lbl], lbl


# ── contract ────────────────────────────────────────────────────────────────

def test_engine_values_are_untouched(base):
    _raw, bars, g = base
    by = {b.rule_mark: b for b in bars}
    for view in (g.cc_bars, g.plan_bars):
        for d in view:
            e = by[d.gid]
            assert (d.size, d.qty, d.length_in) == (e.size, e.qty, e.length_in), d.gid


def test_every_engine_bar_is_drawn_or_explained():
    for lbl in CASES:
        _raw, bars, g = _g(lbl)
        shown = {b.gid for b in g.cc_bars} | {b.gid for b in g.plan_bars}
        for e in bars:
            m = e.rule_mark
            assert m in shown or (m in g.omitted_cc and m in g.omitted_plan), \
                f"{m} neither drawn nor explained ({lbl})"


def test_geometry_comes_from_the_top_rule(base):
    raw, _bars, g = base
    assert g.X == raw["x_dim_ft"] * 12 and g.Y == raw["y_dim_ft"] * 12
    assert g.H == raw["wall_height_ft"] * 12
    assert g.gut_dim == pytest.approx(g.x_in + g.T - (g.grate_ded + 5.0))
    assert g.deck_z0 == g.H - g2t.DECK_T


# ── output ──────────────────────────────────────────────────────────────────

def test_svg_is_deterministic(base):
    _raw, _bars, g = base
    assert rgt.render_hh(g) == rgt.render_hh(g)
    assert rgt.render_top_plan(g) == rgt.render_top_plan(g)


def test_fixed_sheet_and_stable_paper_sizes():
    sizes, dots, fonts = set(), set(), set()
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for svg in (rgt.render_hh(g), rgt.render_top_plan(g)):
            r = ET.fromstring(svg)
            sizes.add((r.get("width"), r.get("height")))
            dots |= {m for m in re.findall(r'class="bardot"[^/]*r="([0-9.]+)"', svg)}
            fonts.add(tuple(sorted(set(re.findall(r"font-size: ([0-9.]+)px", svg)))))
    assert sizes == {(f"{S.SHEET_W:g}mm", f"{S.SHEET_H:g}mm")}
    assert len(dots) == 1 and len(fonts) == 1


def test_deck_and_box_respond_to_inputs():
    _r1, _b1, small = _g("small")
    _r2, _b2, large = _g("large")
    assert large.H > small.H and large.X > small.X and large.T > small.T
    assert large.deck_z0 > small.deck_z0
    assert large.deck_x1 > small.deck_x1
    assert len(large.cc_bar("H3").dots) > 0 and small.cc_bar("H3") is None


# ── steel in concrete ───────────────────────────────────────────────────────

def _inside(g, x, z):
    T, X, H = g.T, g.X, g.H
    if z < -0.01 or z > H + 0.01:
        return False
    if -0.01 <= x <= T + 0.01 or X - T - 0.01 <= x <= X + 0.01:
        return True                                   # a wall
    return g.deck_z0 - 0.01 <= z <= H + 0.01 and x <= g.deck_x1 + 0.01   # the deck


def test_all_steel_stays_inside_modelled_concrete():
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for b in g.cc_bars:
            for x, z in [(p[-2], p[-1]) for p in b.path] + list(b.dots):
                assert _inside(g, x, z), f"{b.gid} at ({x:.1f},{z:.1f}) is in air ({lbl})"


def test_nothing_reaches_below_the_joint():
    """The existing box is not this template's concrete."""
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for b in g.cc_bars:
            for _x, z in [(p[-2], p[-1]) for p in b.path] + list(b.dots):
                assert z >= -0.01, f"{b.gid} drawn into the existing box ({lbl})"


def test_nothing_in_the_interior_void():
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for b in g.cc_bars:
            for x, z in [(p[-2], p[-1]) for p in b.path] + list(b.dots):
                in_void = (g.T + 0.01 < x < g.X - g.T - 0.01) and (z < g.deck_z0 - 0.01)
                assert not in_void, f"{b.gid} in the box interior ({lbl})"


def test_hoop_is_in_the_deck_with_the_engines_legs(base):
    _raw, bars, g = base
    hp = g.cc_bar("HP1")
    e = next(b for b in bars if b.rule_mark == "HP1")
    xs = [p[-2] for p in hp.path]
    zs = [p[-1] for p in hp.path]
    assert max(xs) - min(xs) == pytest.approx(float(e.leg_b_in))
    assert min(zs) >= g.deck_z0 and max(zs) <= g.H


def test_verticals_stop_at_the_top_cover_and_the_overrun_is_reported(base):
    _raw, _bars, g = base
    for gid in ("V1", "V2"):
        v = g.cc_bar(gid)
        assert v.path[0][2] == 0.0 and v.path[-1][2] == g.H - g2m.COV
        assert any(f.startswith(f"{gid}:") and "overrun" in f for f in g.flags)


def test_ra1_conflict_with_d72b_is_recorded(base):
    _raw, _bars, g = base
    assert any(f.startswith("RA1:") and "1.5 L1" in f for f in g.flags)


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


def test_omitted_bars_get_no_mark(base):
    _raw, _bars, g = base
    hh, plan = rgt.render_hh(g), rgt.render_top_plan(g)
    for gid in g.omitted_cc:
        assert f"leader-{gid}" not in hh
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
        for svg in (rgt.render_hh(g), rgt.render_top_plan(g)):
            runs = _runs(svg)
            gids = sorted(runs)
            for i, a in enumerate(gids):
                for b in gids[i + 1:]:
                    assert not _crosses(runs[a], runs[b]), f"{a}/{b} ({lbl})"


def test_nothing_falls_outside_the_sheet():
    for lbl in CASES:
        _r, _b, g = _g(lbl)
        for svg in (rgt.render_hh(g), rgt.render_top_plan(g)):
            for x, y in re.findall(r'<text[^>]* x="([\d.-]+)" y="([\d.-]+)"', svg):
                assert 0 <= float(x) <= S.SHEET_W and 0 <= float(y) <= S.SHEET_H
