"""
Elevation tests, plus the cross-view checks.

The section tests are untouched and still run: experiments/draft/tests/
test_headwall_section.py. Nothing here relaxes them.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import pytest

from experiments.draft.draft import headwall_elevation as he
from experiments.draft.draft import headwall_section as hs
from experiments.draft.draft import render_elevation as rel
from experiments.draft.draft import render_section as rs
from experiments.draft.draft import style as S
from experiments.draft.render import DEFAULTS, engine_bars

CASES = [
    {},
    {"wall_width_ft": 24.0, "wall_height_ft": 6.9},
    {"wall_width_ft": 5.0, "wall_height_ft": 2.8, "loading_case": "D89B"},
]


def _both(**over):
    raw = dict(DEFAULTS, **over)
    bars = engine_bars(raw)
    sec = hs.build(bars, raw)
    return raw, sec, he.build(bars, raw, sec)


@pytest.fixture(scope="module")
def base():
    return _both()


# ── output ──────────────────────────────────────────────────────────────────

def test_svg_is_deterministic(base):
    _raw, _sec, el = base
    assert rel.render(el) == rel.render(el)


def test_sheet_is_the_fixed_size_for_every_wall():
    sizes = {(lambda r: (r.get("width"), r.get("height")))(
        ET.fromstring(rel.render(_both(**kw)[2]))) for kw in CASES}
    assert sizes == {(f"{S.SHEET_W:g}mm", f"{S.SHEET_H:g}mm")}


def test_annotation_graphics_do_not_scale_with_the_wall():
    a = rel.render(_both(**CASES[1])[2])
    b = rel.render(_both(**CASES[2])[2])

    def dots(svg):
        return {m for m in re.findall(r'class="bardot"[^/]*r="([0-9.]+)"', svg)}

    def fonts(svg):
        return set(re.findall(r"font-size: ([0-9.]+)px", svg))

    assert dots(a) == dots(b)
    assert fonts(a) == fonts(b)


def test_geometry_responds_to_width_and_height():
    _r1, _s1, small = _both(wall_width_ft=6.0, wall_height_ft=4.0)
    _r2, _s2, wide = _both(wall_width_ft=20.0, wall_height_ft=4.0)
    _r3, _s3, tall = _both(wall_width_ft=6.0, wall_height_ft=6.5)
    assert wide.L > small.L and wide.zt == small.zt
    assert tall.zt > small.zt and tall.L == small.L
    # ... and the steel follows, not just the outline.
    assert len(wide.bar("VW").lines) > len(small.bar("VW").lines)
    assert len(wide.bar("D1").dots) > len(small.bar("D1").dots)


# ── reinforcement ───────────────────────────────────────────────────────────

def test_visible_bar_anchors_land_on_a_drawn_bar(base):
    """Same rule the section holds to: a leader ends ON its steel."""
    _raw, _sec, el = base
    for b in el.bars:
        for name, (ax, az) in b.anchors.items():
            if b.kind == "dots":
                near = min((ax - x) ** 2 + (az - z) ** 2 for x, z in b.dots)
                assert near < 1e-6, f"{b.gid}.{name} is not on a dot"
            else:
                ok = any(min(x0, x1) - 0.01 <= ax <= max(x0, x1) + 0.01
                         and min(z0, z1) - 0.01 <= az <= max(z0, z1) + 0.01
                         for (x0, z0), (x1, z1) in b.lines)
                assert ok, f"{b.gid}.{name} is not on a drawn line"


def test_omitted_bars_get_no_mark_and_carry_a_reason(base):
    _raw, _sec, el = base
    svg = rel.render(el)
    for gid, why in el.omitted.items():
        assert el.bar(gid) is None
        assert f"leader-{gid}" not in svg
        assert f"bar-{gid}-" not in svg
        assert why, f"{gid} is dropped with no reason recorded"


def test_every_bar_stays_inside_the_concrete():
    for kw in CASES:
        _raw, sec, el = _both(**kw)
        for b in el.bars:
            pts = [p for ln in b.lines for p in ln] + list(b.dots)
            for x, z in pts:
                assert -0.01 <= x <= el.L + 0.01, f"{b.gid} off the end ({kw})"
                assert -0.01 <= z <= el.zt + 0.01, f"{b.gid} off the top ({kw})"


def test_drawing_convention_is_separate_from_engineering_quantity(base):
    """LW is abbreviated to three representative bars; the tag still carries the
    engine's real count."""
    _raw, _sec, el = base
    lw = el.bar("LW")
    drawn, actual = lw.drawn_of
    assert drawn < actual
    assert len(lw.lines) == drawn
    assert str(lw.qty) in lw.tag


# ── leaders ─────────────────────────────────────────────────────────────────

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


def test_no_two_leaders_cross():
    for kw in CASES:
        runs = _runs(rel.render(_both(**kw)[2]))
        gids = sorted(runs)
        for i, g in enumerate(gids):
            for h in gids[i + 1:]:
                assert not _crosses(runs[g], runs[h]), f"{g}/{h} cross ({kw})"


def test_no_leader_is_flat():
    for gid, ((kx, ky), (tx, ty)) in _runs(rel.render(_both()[2])).items():
        assert abs(ty - ky) > 1.0, f"{gid} leader is flat"


# ── dimensions ──────────────────────────────────────────────────────────────

def test_dimensions_read_engineering_values_not_drawn_lengths(base):
    raw, sec, el = base
    svg = rel.render(el)
    from vistadetail.engine.schema import fmt_inches
    assert f"L = {fmt_inches(el.L)}" in svg
    assert f"DESIGN H = {fmt_inches(sec.H_in)}" in svg
    assert f"H1 = {fmt_inches(sec.h1)}" in svg
    assert f"F = {rs._fi(sec.F)}" in svg


def test_h1_is_pinned_to_the_reference_interpretation():
    """D89A: H1 runs TOP OF FOOTING to TOP OF WALL and equals DESIGN H + 1'-0".
    F is dimensioned separately and is NOT part of H1."""
    for kw in CASES:
        raw, sec, el = _both(**kw)
        H = float(raw["wall_height_ft"]) * 12.0
        assert sec.h1 == H + 12.0
        assert el.zt - sec.F == sec.h1
        assert sec.h1 != sec.F + H or sec.F == 12.0   # the coincidence, named
        svg = rel.render(el)
        assert "H1 =" in svg and "DESIGN H =" in svg


def test_the_f_equals_twelve_coincidence_does_not_hide_the_definition():
    """At F = 1'-0" the two candidate definitions agree numerically. At any
    other F they must not, and H1 must follow the reference one."""
    _raw, sec, _el = _both(wall_height_ft=6.5)     # F = 1'-2" row
    assert sec.F != 12.0
    assert sec.h1 == sec.H_in + 12.0               # reference definition
    assert sec.h1 != sec.F + sec.H_in              # the other one, now visibly


# ── cross-view ──────────────────────────────────────────────────────────────

def test_section_and_elevation_share_one_geometry(base):
    """Not a framework, just the shared facts. The elevation holds the Section
    object rather than a copy, so these are identity checks by construction."""
    _raw, sec, el = base
    assert el.sec is sec
    assert (el.F, el.zt, el.h1, el.design_z) == \
        (sec.F, sec.zt, sec.h1, sec.design_z)


def test_the_two_views_agree_on_every_shared_bar():
    """Mark, size, quantity and length must match across the views. They come
    from one barlist, and this is what keeps a future edit from forking them."""
    for kw in CASES:
        _raw, sec, el = _both(**kw)
        shared = {b.gid for b in el.bars} & {b.gid for b in sec.bars}
        assert shared, "the two views share no marks at all"
        for gid in sorted(shared):
            a, b = sec.bar(gid), el.bar(gid)
            assert (a.size, a.qty, a.length_in) == (b.size, b.qty, b.length_in), \
                f"{gid} differs between views ({kw})"


def test_the_two_views_agree_on_wall_thickness_and_footing():
    for kw in CASES:
        raw, sec, el = _both(**kw)
        row = sec.row
        assert sec.T == float(row["T"])
        assert sec.W == float(row["W"])
        assert el.F == float(row["F"])
        # The elevation's wall spans the same z range the section's stem does.
        assert el.zt == sec.zt and el.design_z == sec.design_z


def test_the_c_bar_stays_on_the_earth_face_and_is_not_redrawn_in_elevation():
    """Identity, not just presence: CB is a section bar, and the elevation says
    why it is not repeated rather than quietly dropping it."""
    _raw, sec, el = _both()
    cb = sec.bar("CB")
    assert cb.path[0][1] > sec.C + sec.T / 2.0        # earth face
    assert el.bar("CB") is None
    assert "CB" in el.omitted and "VW" in el.omitted["CB"]
