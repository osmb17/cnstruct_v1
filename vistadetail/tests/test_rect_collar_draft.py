"""
Tests for the DRAFT Rectangular Concrete Collar template.

Lock the draft's contract, not final accuracy (conventions pending Dane,
docs/collar_catch_basin_dane_questions.md CC-1…CC-5):

  - transverse sets = ceil((L − 2·end clear) / s) + 1
  - U-bar body W − 2c, tails H − 2c, rounded DOWN to the whole inch
  - cut length = sum of out-to-out legs; full-tail U relabels to type 17
  - inner-face layer is optional and drives the inner longitudinal ring
  - every emitted row is review-flagged
  - the legacy "Concrete Pipe Collar" v2.0 is untouched

Geometry here is synthetic. Real-job comparisons live outside the repo
(private benchmark), because the drawings and barlists are customer data.
"""

from __future__ import annotations

import pytest

from vistadetail.engine.rules.rect_collar_rules import (
    RectCollarSpec, _ring_points, solve_rect_collar,
)

NAME = "Rectangular Concrete Collar (Draft)"


class _Log:
    def __getattr__(self, _n):
        return lambda *a, **k: None


def _run(**over):
    from vistadetail.engine.calculator import generate_barlist
    from vistadetail.engine.templates import TEMPLATE_REGISTRY

    t = TEMPLATE_REGISTRY[NAME]
    params = {f.name: f.default for f in t.inputs}
    params.update(over)
    return generate_barlist(t, params, _Log(), call_ai=False)


def _by_rule(bars):
    return {b.rule_mark: b for b in bars}


@pytest.mark.parametrize("L, s, ce, expected", [
    (22.25, 9.0, 3.0, 3),    # 16.25" clear → 2 spaces of 8.125"
    (72.0, 6.0, 3.0, 12),    # 66" clear divides exactly → 11 spaces
    (48.0, 12.0, 2.0, 5),    # 44" clear → 4 spaces of 11"
    (30.0, 12.0, 3.0, 3),    # 24" clear, exact multiple → 2 spaces, no extra
])
def test_transverse_set_count_is_ceil_plus_one(L, s, ce, expected):
    sol = solve_rect_collar(RectCollarSpec(48.0, 48.0, L, spacing_in=s, end_cover_in=ce))
    assert sol.n_pos == expected
    assert len(sol.z_positions) == expected
    gaps = [b - a for a, b in zip(sol.z_positions, sol.z_positions[1:])]
    assert all(g <= s + 1e-9 for g in gaps)
    assert sol.z_positions[0] == pytest.approx(ce)
    assert sol.z_positions[-1] == pytest.approx(L - ce)


def test_u_bar_legs_round_down_and_cut_length_sums_legs():
    # W 4'-6 3/4", H 5'-1 1/2", 3" cover → body 48.75 → 48, tails 55.5 → 55
    bars = _run(collar_width_ft=54.75 / 12, collar_height_ft=61.5 / 12)
    u = _by_rule(bars)["CU"]
    assert u.shape == "U"
    assert u.bend_type == "17"                       # tails ≥ 1'-0" → Dane type 17
    assert (u.leg_b_in, u.leg_c_in, u.leg_d_in) == (55.0, 48.0, 55.0)
    assert u.length_in == 55.0 + 48.0 + 55.0
    assert u.qty == 2 * 3                            # 3 sets (L 2'-0", @9") × T&B


def test_inner_layer_rows_and_ring():
    bars = _by_rule(_run())
    assert bars["CV"].length_in == bars["CU"].leg_b_in      # same clear height
    assert bars["CH"].length_in == bars["CU"].leg_c_in      # same clear width
    assert bars["CV"].qty == bars["CH"].qty == 6

    no_inner = _by_rule(_run(inner_layer="No"))
    assert "CV" not in no_inner and "CH" not in no_inner
    assert no_inner["CL"].qty < bars["CL"].qty


def test_ring_points_share_corners_and_respect_spacing():
    pts = _ring_points(0.0, 0.0, 36.0, 18.0, 9.0)
    # 36/9 → 5 per long face, 18/9 → 3 per short face, corners shared
    assert len(pts) == 2 * 5 + 2 * 3 - 4
    assert len(set(pts)) == len(pts)


def test_longitudinal_length_uses_end_clear():
    bars = _by_rule(_run(collar_length_ft=3.0, end_cover_in=2.0))
    assert bars["CL"].length_in == 36.0 - 4.0


def test_end_bars_add_sets_without_new_positions():
    base = _by_rule(_run())
    extra = _by_rule(_run(end_bars_per_end=1))
    assert extra["CU"].qty == base["CU"].qty + 2 * 2   # one set each end × T&B
    assert extra["CV"].qty == base["CV"].qty + 2 * 2


def test_every_row_is_review_flagged():
    for b in _run():
        assert b.review_flag.startswith("DRAFT rect collar"), b


def test_pipe_too_big_warns():
    sol = solve_rect_collar(RectCollarSpec(48.0, 48.0, 24.0, pipe_od_in=36.0))
    assert any("min" in w for w in sol.warnings)


def test_legacy_collar_template_unchanged():
    from vistadetail.engine.calculator import generate_barlist
    from vistadetail.engine.templates import TEMPLATE_REGISTRY

    t = TEMPLATE_REGISTRY["Concrete Pipe Collar"]
    assert t.version == "2.0"
    bars = generate_barlist(t, {f.name: f.default for f in t.inputs}, _Log(), call_ai=False)
    assert sorted((b.qty, b.size) for b in bars) == [(5, "#4"), (6, "#4")]


def test_review_sheet_renders_png():
    pytest.importorskip("matplotlib")
    from web.collar_sheet import render_rect_collar_sheet
    from vistadetail.engine.templates import TEMPLATE_REGISTRY

    t = TEMPLATE_REGISTRY[NAME]
    png = render_rect_collar_sheet({f.name: f.default for f in t.inputs}, dpi=40)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_separate_longitudinal_spacing():
    same = _by_rule(_run())
    wider = _by_rule(_run(long_spacing_in=18.0))
    assert wider["CL"].qty < same["CL"].qty
    assert wider["CU"].qty == same["CU"].qty           # transverse sets unchanged
    assert "@18oc" in wider["CL"].notes
