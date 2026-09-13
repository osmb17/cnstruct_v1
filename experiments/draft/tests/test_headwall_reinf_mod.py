"""
Reinforcement Modification tests, plus the FOUR-view consistency checks.

The section, elevation and A-A suites are untouched and still run.
"""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET

import pytest

from experiments.draft.draft import headwall_elevation as he
from experiments.draft.draft import headwall_reinf_mod as rmm
from experiments.draft.draft import headwall_section as hs
from experiments.draft.draft import headwall_section_aa as aam
from experiments.draft.draft import render_reinf_mod as rrm
from experiments.draft.draft import style as S
from experiments.draft.render import DEFAULTS, engine_bars

PIPE = dict(DEFAULTS, pipe_qty=1)
CASES = [
    {},
    {"pipe_dia_in": '42"', "wall_width_ft": 16.0, "wall_height_ft": 6.5},
    {"pipe_dia_in": '18"', "wall_width_ft": 6.0, "wall_height_ft": 4.0},
]


def _all(**over):
    raw = dict(PIPE, **over)
    bars = engine_bars(raw)
    sec = hs.build(bars, raw)
    el = he.build(bars, raw, sec)
    return raw, sec, el, aam.build(bars, raw, sec), rmm.build(bars, raw, el)


@pytest.fixture(scope="module")
def base():
    return _all()


# ── output ──────────────────────────────────────────────────────────────────

def test_svg_is_deterministic(base):
    _raw, _sec, _el, _aa, rm = base
    assert rrm.render(rm) == rrm.render(rm)


def test_sheet_is_the_fixed_size_for_every_case():
    sizes = set()
    for kw in CASES:
        r = ET.fromstring(rrm.render(_all(**kw)[4]))
        sizes.add((r.get("width"), r.get("height")))
    assert sizes == {(f"{S.SHEET_W:g}mm", f"{S.SHEET_H:g}mm")}


def test_paper_space_sizes_unchanged_across_cases():
    a = rrm.render(_all(**CASES[1])[4])
    b = rrm.render(_all(**CASES[2])[4])
    assert (set(re.findall(r"font-size: ([0-9.]+)px", a))
            == set(re.findall(r"font-size: ([0-9.]+)px", b)))
    assert (set(re.findall(r"stroke-width: ([0-9.]+)", a))
            == set(re.findall(r"stroke-width: ([0-9.]+)", b)))


def test_the_detail_needs_a_pipe():
    raw = dict(DEFAULTS, pipe_qty=0)
    bars = engine_bars(raw)
    sec = hs.build(bars, raw)
    with pytest.raises(ValueError):
        rmm.build(bars, raw, he.build(bars, raw, sec))


# ── opening shared with A-A ─────────────────────────────────────────────────

def test_opening_geometry_is_shared_with_section_aa():
    for kw in CASES:
        _raw, _sec, _el, aa, rm = _all(**kw)
        assert rm.pipe_dia == aa.pipe_dia
        assert rm.crown_z == pytest.approx(aa.crown_z)
        assert rm.invert_z == pytest.approx(aa.invert_z)


def test_the_aa_cut_passes_through_the_same_pipe_section_aa_renders():
    """The markers are not decoration: the cut line must sit on the centre of
    the opening A-A is a cut of."""
    for kw in CASES:
        _raw, _sec, el, aa, rm = _all(**kw)
        cx, cz = el.pipe_centres[0]
        assert rm.pipe_cx == pytest.approx(cx)
        assert rm.pipe_cz == pytest.approx(cz)
        assert cz == pytest.approx((aa.crown_z + aa.invert_z) / 2.0)
        svg = rrm.render(rm)
        assert 'id="aa-bubble-t"' in svg and 'id="aa-bubble-b"' in svg
        # both bubbles on the cut line, in paper space
        xs = {m for m in
              re.findall(r'id="aa-bubble-[tb]"[^/]*?cx="([\d.]+)"', svg)}
        assert len(xs) == 1, "the two A-A bubbles are not on one vertical line"


# ── the added reinforcement ─────────────────────────────────────────────────

def test_diagonals_are_tied_to_the_pipe_geometry():
    """Four bars, a diamond around the hoop, and it must move with D."""
    seen = set()
    for kw in CASES:
        _raw, _sec, _el, _aa, rm = _all(**kw)
        d = rm.bar("DIAG")
        assert d is not None and len(d.lines) == 4
        ph = rm.bar("PH")
        r_hoop = ph.circles[0][2]
        # every side is tangent to the hoop: its perpendicular distance from the
        # opening centre equals the hoop radius.
        for (x0, z0), (x1, z1) in d.lines:
            num = abs((z1 - z0) * rm.pipe_cx - (x1 - x0) * rm.pipe_cz
                      + x1 * z0 - z1 * x0)
            den = math.hypot(x1 - x0, z1 - z0)
            assert num / den == pytest.approx(r_hoop, abs=1e-6)
            # and each runs at 45 degrees
            assert abs(abs(x1 - x0) - abs(z1 - z0)) < 1e-6
        seen.add(round(max(math.hypot(x1 - x0, z1 - z0)
                           for (x0, z0), (x1, z1) in d.lines), 3))
    assert len(seen) == 3, "the diamond does not follow the pipe diameter"


def test_diagonal_quantity_is_per_face(base):
    _raw, _sec, _el, _aa, rm = base
    d = rm.bar("DIAG")
    assert d.qty == rmm.DIAG_PER_FACE * 2      # 4 each face
    assert "EA FACE" in d.tag


def test_ph_is_tied_to_the_pipe_and_matches_the_engine():
    for kw in CASES:
        raw, _sec, _el, _aa, rm = _all(**kw)
        ph_engine = next(b for b in engine_bars(raw)
                         if b.source_rule == "rule_hw_pipe_hoops")
        ph = rm.bar("PH")
        assert ph.size == ph_engine.size
        assert ph.qty == ph_engine.qty
        cx, cz, r = ph.circles[0]
        assert (cx, cz) == (rm.pipe_cx, rm.pipe_cz)
        assert r == pytest.approx(float(ph_engine.leg_o_in) / 2.0)
        assert r == pytest.approx((rm.pipe_dia + 6.0) / 2.0)


def test_bundles_match_the_a_a_interpretation():
    """A-A puts the crown/invert bundles just clear of the opening. This view
    must put its horizontal bundles at the same levels or the two describe the
    same steel differently."""
    for kw in CASES:
        _raw, _sec, _el, aa, rm = _all(**kw)
        aa_z = sorted({round(z, 4) for _x, z in aa.bar("BUN").dots})
        rm_h = sorted({round(z0, 4) for (x0, z0), (x1, z1) in rm.bar("BUN").lines
                       if abs(z1 - z0) < 1e-6})
        assert set(rm_h) == set(aa_z), f"bundle levels differ ({kw})"


def test_bundled_verticals_sit_on_the_wall_grid_each_side(base):
    _raw, _sec, el, _aa, rm = base
    vxs = {round(x, 4) for (x, _z0), (_x1, _z1) in el.bar("VW").lines}
    bun = rm.bar("BUN")
    verts = sorted({round(x0, 4) for (x0, z0), (x1, z1) in bun.lines
                    if abs(x1 - x0) < 1e-6})
    on_grid = [x for x in verts if x in vxs]
    assert len(on_grid) == 2, "one doubled vertical each side, on the VW grid"
    assert on_grid[0] < rm.pipe_cx < on_grid[1]


# ── the opening void ────────────────────────────────────────────────────────

def test_no_steel_is_drawn_through_the_opening():
    for kw in CASES:
        _raw, _sec, _el, _aa, rm = _all(**kw)
        r = rm.pipe_dia / 2.0
        for b in rm.bars:
            if b.gid == "PH":
                continue                       # the hoop rings the opening
            for (x0, z0), (x1, z1) in b.lines:
                for t in [i / 20.0 for i in range(21)]:
                    x, z = x0 + (x1 - x0) * t, z0 + (z1 - z0) * t
                    d = math.hypot(x - rm.pipe_cx, z - rm.pipe_cz)
                    assert d > r - 0.05, \
                        f"{b.gid} passes through the opening ({kw})"


def test_interrupted_bars_are_reported(base):
    _raw, _sec, _el, _aa, rm = base
    assert any(c.startswith("VW:") or c.startswith("LW:") for c in rm.clashes)
    txt = " ".join(rm.open_conventions())
    assert "PRODUCES NO SUCH BAR" in txt          # the missing diagonal mark
    assert "schematic" in txt                     # the weep hole admission


# ── marks ───────────────────────────────────────────────────────────────────

def test_marks_land_on_actual_steel(base):
    _raw, _sec, _el, _aa, rm = base
    for b in rm.bars:
        for name, (ax, az) in b.anchors.items():
            if b.circles:
                cx, cz, r = b.circles[0]
                assert math.hypot(ax - cx, az - cz) == pytest.approx(r, abs=1e-6)
                continue
            ok = any(min(x0, x1) - 0.01 <= ax <= max(x0, x1) + 0.01
                     and min(z0, z1) - 0.01 <= az <= max(z0, z1) + 0.01
                     for (x0, z0), (x1, z1) in b.lines)
            assert ok, f"{b.gid}.{name} is not on drawn steel"


def test_omitted_bars_get_no_mark(base):
    _raw, _sec, _el, _aa, rm = base
    svg = rrm.render(rm)
    for gid, why in rm.omitted.items():
        assert rm.bar(gid) is None
        assert f"leader-{gid}" not in svg
        assert why


def _runs(svg):
    out = {}
    for gid, d in re.findall(r'id="leader-([^"]+)" class="leader" d="([^"]+)"',
                             svg):
        pts = [tuple(float(v) for v in p.split())
               for p in re.findall(r"[ML] ([\d.-]+ [\d.-]+)", d)]
        out[gid] = (pts[1], pts[2])
    return out


def _crosses(a, b):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    d1, d2 = side(*a, b[0]), side(*a, b[1])
    d3, d4 = side(*b, a[0]), side(*b, a[1])
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def test_no_leader_crossings():
    for kw in CASES:
        runs = _runs(rrm.render(_all(**kw)[4]))
        gids = sorted(runs)
        for i, g in enumerate(gids):
            for h in gids[i + 1:]:
                assert not _crosses(runs[g], runs[h]), f"{g}/{h} cross ({kw})"


# ── four-view consistency ───────────────────────────────────────────────────

def test_four_views_share_one_structure():
    for kw in CASES:
        _raw, sec, el, aa, rm = _all(**kw)
        assert el.sec is sec and aa.sec is sec and rm.sec is sec
        assert rm.elev is el
        for v in (el, aa, rm):
            assert v.F == sec.F and v.zt == sec.zt
        assert aa.T == sec.T
        assert aa.h1 == sec.h1 == el.h1
        assert aa.design_z == sec.design_z == el.design_z == rm.sec.design_z


def test_four_views_agree_on_the_pipe():
    for kw in CASES:
        _raw, _sec, el, aa, rm = _all(**kw)
        assert el.pipe_dia == aa.pipe_dia == rm.pipe_dia
        assert aa.crown_z == pytest.approx(rm.crown_z)
        assert aa.invert_z == pytest.approx(rm.invert_z)


def test_four_views_agree_on_every_shared_bar():
    for kw in CASES:
        _raw, sec, el, aa, rm = _all(**kw)
        for other in (sec, el, aa):
            shared = {b.gid for b in rm.bars} & {b.gid for b in other.bars}
            for gid in sorted(shared):
                a, b = rm.bar(gid), other.bar(gid)
                assert (a.size, a.qty, a.length_in) == \
                    (b.size, b.qty, b.length_in), f"{gid} differs ({kw})"


def test_the_earth_face_and_c_bar_orientation_still_hold():
    _raw, sec, _el, aa, _rm = _all()
    for view in (sec, aa):
        cb = view.bar("CB")
        assert cb.path[0][1] > sec.C + sec.T / 2.0        # earth face
        assert cb.path[-1][1] < cb.path[0][1]             # leg toward the toe
        assert next(s for s in cb.path if s[0] == "A")[2] == 1
