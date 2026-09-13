"""
Section A-A tests, plus the three-view consistency checks.

The section and elevation suites are untouched and still run.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import pytest

from experiments.draft.draft import headwall_elevation as he
from experiments.draft.draft import headwall_section as hs
from experiments.draft.draft import headwall_section_aa as aam
from experiments.draft.draft import render_section_aa as raa
from experiments.draft.draft import style as S
from experiments.draft.render import DEFAULTS, engine_bars

PIPE = dict(DEFAULTS, pipe_qty=1)

# default / large pipe / small wall + small pipe. All valid engine inputs.
CASES = [
    {},
    {"pipe_dia_in": '42"', "wall_width_ft": 14.0, "wall_height_ft": 6.5},
    {"pipe_dia_in": '18"', "wall_width_ft": 6.0, "wall_height_ft": 4.0},
]


def _views(**over):
    raw = dict(PIPE, **over)
    bars = engine_bars(raw)
    sec = hs.build(bars, raw)
    return raw, sec, he.build(bars, raw, sec), aam.build(bars, raw, sec)


@pytest.fixture(scope="module")
def base():
    return _views()


# ── output ──────────────────────────────────────────────────────────────────

def test_svg_is_deterministic(base):
    _raw, _sec, _el, aa = base
    assert raa.render(aa) == raa.render(aa)


def test_sheet_is_the_fixed_size_for_every_case():
    sizes = set()
    for kw in CASES:
        r = ET.fromstring(raa.render(_views(**kw)[3]))
        sizes.add((r.get("width"), r.get("height")))
    assert sizes == {(f"{S.SHEET_W:g}mm", f"{S.SHEET_H:g}mm")}


def test_paper_space_sizes_are_unchanged_across_cases():
    a = raa.render(_views(**CASES[1])[3])
    b = raa.render(_views(**CASES[2])[3])

    def dots(s):
        return {m for m in re.findall(r'class="bardot"[^/]*r="([0-9.]+)"', s)}

    assert dots(a) == dots(b)
    assert (set(re.findall(r"font-size: ([0-9.]+)px", a))
            == set(re.findall(r"font-size: ([0-9.]+)px", b)))


def test_a_a_requires_a_pipe():
    raw = dict(DEFAULTS, pipe_qty=0)
    bars = engine_bars(raw)
    with pytest.raises(ValueError):
        aam.build(bars, raw, hs.build(bars, raw))


# ── the opening ─────────────────────────────────────────────────────────────

def test_opening_is_parametric_and_undistorted():
    """It follows the pipe OD, and it stays as tall as the pipe is wide."""
    seen = set()
    for kw in CASES:
        raw, _sec, _el, aa = _views(**kw)
        dia = float(str(raw["pipe_dia_in"]).replace('"', ""))
        assert aa.pipe_dia == dia
        assert aa.crown_z - aa.invert_z == pytest.approx(dia)
        seen.add(dia)
    assert len(seen) == 3, "the three cases must use three different pipes"


def test_opening_is_placed_from_the_plan_rule_not_a_constant():
    """Crown 2'-0" below the ground line per Note 8, clamped so the invert keeps
    2" over the footing. Never a fixed screen position."""
    for kw in CASES:
        _raw, sec, _el, aa = _views(**kw)
        assert aa.invert_z >= sec.F + aam.PIPE_CLR_ABOVE_FOOTING - 1e-6
        assert aa.crown_z <= sec.design_z - 1e-6
        if not aa.fit_note:
            assert aa.crown_z == pytest.approx(
                sec.design_z - aam.PIPE_COVER_BELOW_GROUND)


def test_the_opening_hole_is_in_the_wall_not_the_footing(base):
    _raw, sec, _el, aa = base
    assert aa.invert_z > sec.F
    assert aa.crown_z < sec.zt


# ── reinforcement ───────────────────────────────────────────────────────────

def test_no_bar_is_drawn_through_the_opening():
    """The whole point of this cut. Nothing is allowed inside the void."""
    for kw in CASES:
        _raw, sec, _el, aa = _views(**kw)
        for b in aa.bars:
            pts = [(s[-2], s[-1]) for s in b.path] + list(b.dots)
            for x, z in pts:
                inside_z = aa.invert_z + 0.01 < z < aa.crown_z - 0.01
                inside_x = sec.C - 0.01 <= x <= sec.C + sec.T + 0.01
                assert not (inside_z and inside_x), \
                    f"{b.gid} at ({x:.2f}, {z:.2f}) is inside the opening ({kw})"


def test_clipping_preserves_the_c_bars_bend():
    """The clip must not move the pen: the R=9" arc has to still start where the
    body ends, or the bend swings out through the footing."""
    _raw, sec, _el, aa = _views()
    cb = aa.bar("CB")
    arc_i = next(i for i, s in enumerate(cb.path) if s[0] == "A")
    before = cb.path[arc_i - 1]
    assert before[0] == "L"
    assert before[2] == pytest.approx(3.25 + 9.0)     # z_leg + R, as in section
    assert cb.path[arc_i][2] == 1                     # sweep, still leftward


def test_additional_opening_bars_appear_and_are_bundled(base):
    """Note 4 / "#4 BARS BUNDLED": four positions, both faces, crown and invert."""
    _raw, sec, _el, aa = base
    bun = aa.bar("BUN")
    assert bun is not None
    assert len(bun.dots) == 8                         # 4 positions x 2 bars
    xs = sorted({round(x, 3) for x, _z in bun.dots})
    assert len(xs) == 2, "bundles sit at both faces"
    for x in xs:
        zs = [z for xx, z in bun.dots if round(xx, 3) == x]
        assert len(zs) == 4
        assert min(zs) < aa.invert_z and max(zs) > aa.crown_z
    assert "BUNDLED" in bun.tag


def test_bundles_sit_clear_of_the_void(base):
    _raw, _sec, _el, aa = base
    for _x, z in aa.bar("BUN").dots:
        assert not (aa.invert_z < z < aa.crown_z)


def test_every_clash_is_reported_not_silently_resolved(base):
    _raw, _sec, _el, aa = base
    assert aa.clashes, "bars do cross this opening; the report must say so"
    txt = " ".join(aa.open_conventions())
    for gid in ("CB", "VW"):
        assert any(c.startswith(f"{gid}:") for c in aa.clashes)
    assert "not an engine output" in txt        # the pipe position admission


def test_omitted_bars_get_no_mark(base):
    _raw, _sec, _el, aa = base
    svg = raa.render(aa)
    for gid, why in aa.omitted.items():
        assert aa.bar(gid) is None
        assert f"leader-{gid}" not in svg
        assert why


# ── anchors and leaders ─────────────────────────────────────────────────────

def test_visible_bar_anchors_land_on_actual_bars(base):
    _raw, _sec, _el, aa = base
    for b in aa.bars:
        for name, (ax, az) in b.anchors.items():
            if b.kind == "dots":
                near = min((ax - x) ** 2 + (az - z) ** 2 for x, z in b.dots)
                assert near < 1e-6, f"{b.gid}.{name} is not on a dot"
            else:
                xs = [s[-2] for s in b.path]
                zs = [s[-1] for s in b.path]
                assert min(xs) - 0.01 <= ax <= max(xs) + 0.01
                assert min(zs) - 0.01 <= az <= max(zs) + 0.01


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
        runs = _runs(raa.render(_views(**kw)[3]))
        gids = sorted(runs)
        for i, g in enumerate(gids):
            for h in gids[i + 1:]:
                assert not _crosses(runs[g], runs[h]), f"{g}/{h} cross ({kw})"


# ── dimensions ──────────────────────────────────────────────────────────────

def test_dimensions_come_from_engineering_values(base):
    from vistadetail.engine.schema import fmt_inches
    _raw, sec, _el, aa = base
    svg = raa.render(aa)
    assert f'D = {fmt_inches(aa.pipe_dia)}' in svg
    assert f'H1 = {fmt_inches(sec.h1)}' in svg
    assert f'DESIGN H = {fmt_inches(sec.H_in)}' in svg
    assert "NOTE 8" in svg


# ── three-view consistency ──────────────────────────────────────────────────

def test_all_three_views_share_one_geometry_object(base):
    _raw, sec, el, aa = base
    assert el.sec is sec and aa.sec is sec
    assert (el.F, el.zt, el.h1, el.design_z) == (aa.F, aa.zt, aa.h1, aa.design_z)


def test_all_three_views_agree_on_the_structure():
    for kw in CASES:
        raw, sec, el, aa = _views(**kw)
        row = sec.row
        assert aa.T == sec.T == float(row["T"])
        assert aa.W == sec.W == float(row["W"])
        assert aa.F == el.F == float(row["F"])
        assert aa.zt == sec.zt == el.zt
        assert aa.h1 == sec.h1 == el.h1
        assert aa.design_z == sec.design_z == el.design_z


def test_all_three_views_agree_on_every_shared_bar():
    for kw in CASES:
        _raw, sec, el, aa = _views(**kw)
        for view, other in ((aa, sec), (aa, el)):
            shared = {b.gid for b in view.bars} & {b.gid for b in other.bars}
            assert shared
            for gid in sorted(shared):
                a, b = view.bar(gid), other.bar(gid)
                assert (a.size, a.qty, a.length_in) == (b.size, b.qty, b.length_in), \
                    f"{gid} differs ({kw})"


def test_the_pipe_is_the_same_pipe_in_the_elevation_and_in_a_a():
    """Both views place the crown off the design line per Note 8."""
    for kw in CASES:
        _raw, sec, el, aa = _views(**kw)
        assert el.pipe_dia == aa.pipe_dia
        for _x, zc in getattr(el, "pipe_centres", []):
            assert zc + aa.pipe_dia / 2.0 == pytest.approx(aa.crown_z), \
                f"elevation and A-A disagree on the crown ({kw})"


def test_the_earth_face_and_c_bar_orientation_hold_in_a_a():
    """The regression that mattered twice: CB climbs the EARTH face and its leg
    runs toward the toe. Clipping must not mirror it."""
    _raw, sec, _el, aa = _views()
    cb = aa.bar("CB")
    body_x = cb.path[0][1]
    assert body_x > sec.C + sec.T / 2.0
    leg_end_x = cb.path[-1][1]
    assert leg_end_x < body_x
    assert next(s for s in cb.path if s[0] == "A")[2] == 1
