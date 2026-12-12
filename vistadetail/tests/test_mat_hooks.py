"""Hooked-mat REPRESENTATION (mat_hooks.py + Slab on Grade rows).

Representation only: these tests supply leg lengths explicitly. Nothing here
asserts what a hook length SHOULD be (no estimator hook rule is confirmed).
"""
from __future__ import annotations

import pytest

from vistadetail.engine import mat_hooks as mh
from vistadetail.engine.calculator import _merge_identical, generate_barlist
from vistadetail.engine.hooks import bend_reduce
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow
from vistadetail.engine.templates import TEMPLATE_REGISTRY


def _rows(**kw):
    t = next(t for t in TEMPLATE_REGISTRY.values() if t.name == "Slab on Grade")
    base = {"slab_length_ft": 13, "slab_width_ft": 5, "slab_thickness_in": 4, "bar_size": "#4",
            "spacing_in": 16, "cover_in": 3.0, "structure_family": "slab_on_grade"}
    base.update(kw)
    return [b for b in generate_barlist(t, base, ReasoningLogger(None)) if b.source_rule != "rule_sog_edge_bars"]


def test_straight_mat_unchanged():
    rows = _rows()
    assert [(b.shape, b.length_in, b.leg_a_in, b.leg_g_in) for b in rows] == [("Str", 150, None, None),
                                                                             ("Str", 54, None, None)]


def test_hooked_both_ends_with_drawing_leg():
    rows = _rows(mat_ends=mh.END_BOTH, mat_hook_leg_in=4, hook_leg_provenance=mh.PROV_DRAWING)
    g1 = rows[0]
    assert (g1.shape, g1.bend_type, g1.leg_a_in, g1.leg_b_in, g1.leg_g_in) == ("U", "2", 4, 150, 4)
    assert g1.length_in == 150 + 2 * 4 - bend_reduce("shape_2", "#4")   # cut = A + B + G - deduction
    assert g1.qty == 4 and not g1.review_flag


def test_hooked_one_end_is_L():
    g1 = _rows(mat_ends=mh.END_ONE, mat_hook_leg_in=10, hook_leg_provenance=mh.PROV_DRAWING)[0]
    assert (g1.shape, g1.bend_type, g1.leg_b_in, g1.leg_c_in, g1.leg_g_in) == ("L", "17", 10, 150, None)  # type 17 (owner 2026-12-08): B = short leg, C = long leg
    assert g1.length_in == 150 + 10 - bend_reduce("shape_1", "#4")


def test_no_default_hook_length():
    """Drawn as hooked but not dimensioned: shape kept, legs blank, main only, flagged."""
    g1 = _rows(mat_ends=mh.END_BOTH)[0]
    assert (g1.shape, g1.leg_a_in, g1.leg_g_in, g1.length_in) == ("U", None, None, 150)
    assert "hook leg is unresolved" in g1.review_flag


@pytest.mark.parametrize("prov,flagged", [(mh.PROV_DRAWING, False), (mh.PROV_APPROVED_RULE, False),
                                          (mh.PROV_REVIEW, True), (mh.PROV_NOT_SUPPLIED, True)])
def test_leg_provenance(prov, flagged):
    g1 = _rows(mat_ends=mh.END_BOTH, mat_hook_leg_in=10, hook_leg_provenance=prov)[0]
    assert bool(g1.review_flag) is flagged
    expected = mh.PROV_REVIEW if prov == mh.PROV_NOT_SUPPLIED else prov   # a bare number is REVIEW
    assert f"({expected})" in g1.notes


def test_top_hooked_bottom_straight_stay_separate():
    """Equipment-floor case: top mat hooked, bottom mat straight -> separate rows."""
    rows = _rows(mats="double", mat_ends=mh.END_BOTH, mat_hook_leg_in=10, hook_leg_provenance=mh.PROV_REVIEW,
                 bottom_mat_ends=mh.END_STRAIGHT)
    g1 = [b for b in rows if b.source_rule == "rule_sog_long_bars"]
    assert sorted((b.shape, b.qty) for b in g1) == [("Str", 4), ("U", 4)]
    assert {("top mat" in b.notes, "bottom mat" in b.notes) for b in g1} == {(True, False), (False, True)}


def test_identical_mats_merge_into_one_row():
    rows = _rows(mats="double", mat_ends=mh.END_BOTH, mat_hook_leg_in=16, hook_leg_provenance=mh.PROV_REVIEW)
    g1 = [b for b in rows if b.source_rule == "rule_sog_long_bars"]
    assert len(g1) == 1 and g1[0].qty == 8 and "T&B" in g1[0].notes


def test_different_leg_dims_are_not_merged():
    rows = _rows(mats="double", mat_ends=mh.END_BOTH, mat_hook_leg_in=10, hook_leg_provenance=mh.PROV_REVIEW,
                 bottom_mat_hook_leg_in=4)
    g1 = [b for b in rows if b.source_rule == "rule_sog_long_bars"]
    assert sorted(b.leg_a_in for b in g1) == [4, 10]


def test_merge_identical_keeps_shape_and_leg_differences():
    base = dict(mark="G1", size="#4", qty=4, length_in=150, source_rule="rule_sog_long_bars", notes="@16oc EW")
    straight = BarRow(**base)
    hook10 = BarRow(**{**base, "shape": "U", "bend_type": "2", "leg_a_in": 10, "leg_b_in": 150, "leg_g_in": 10})
    hook4 = BarRow(**{**base, "shape": "U", "bend_type": "2", "leg_a_in": 4, "leg_b_in": 150, "leg_g_in": 4})
    merged = _merge_identical([straight, hook10, hook4, BarRow(**base)])
    assert [(b.shape, b.leg_a_in, b.qty) for b in merged] == [("Str", None, 8), ("U", 10, 4), ("U", 4, 4)]


def test_straight_bottom_is_not_given_top_leg():
    ends = mh.make_ends(mh.END_STRAIGHT, 10, mh.PROV_DRAWING)
    assert (ends.leg_in, ends.n_hooks) == (None, 0)


def test_3d_hooked_mat_stays_inside_slab():
    """3D draws the main segment (B), not the cut length, for bent mat bars."""
    from web.rebar3d import build_geometry, check_geometry
    t = next(t for t in TEMPLATE_REGISTRY.values() if t.name == "Slab on Grade")
    p = {"slab_length_ft": 13, "slab_width_ft": 5, "slab_thickness_in": 10, "bar_size": "#4", "spacing_in": 16,
         "cover_in": 3.0, "structure_family": "slab_on_grade", "mat_ends": mh.END_BOTH, "mat_hook_leg_in": 4,
         "hook_leg_provenance": mh.PROV_DRAWING}
    bars = generate_barlist(t, p, ReasoningLogger(None))
    full = {f.name: p.get(f.name, f.default) for f in t.inputs}
    assert check_geometry(build_geometry("Slab on Grade", bars, full), bars) == []


# ── MAT_HOOK_LEG_FROM_EDGE_DEPTH (confirmed 2026-09-24) ────────────────────
from vistadetail.engine import estimator_policy as P


@pytest.mark.parametrize("job,depth,leg", [("switchboard pads", 22, 16), ("equipment floor", 16, 10),
                                           ("1/S3", 16, 10), ("AT&T", 18, 12), ("GMZ", 10, 4)])
def test_hook_leg_rule_evidence(job, depth, leg):
    assert P.mat_hook_leg_from_edge_depth(depth) == (leg, "")


def test_hook_leg_from_depth_through_template_with_provenance():
    g1 = _rows(mat_ends=mh.END_BOTH, hooked_edge_depth_in=10)[0]
    assert (g1.shape, g1.leg_a_in, g1.leg_b_in, g1.leg_g_in) == ("U", 4, 150, 4)
    assert g1.length_in == 150 + 8 - bend_reduce("shape_2", "#4")
    assert not g1.review_flag                                     # drawing depth + Vista rule
    assert "edge depth (DRAWING)" in g1.notes and "Vista rule" in g1.notes


def test_rule_ignores_drawn_clears():
    """Switchboard section draws 2\" top / 3\" bottom clear; the rule stays depth - 6."""
    g1 = _rows(mats="double", slab_thickness_in=22, cover_in=3.0, mat_ends=mh.END_BOTH, hooked_edge_depth_in=22)[0]
    assert (g1.bend_type, g1.leg_b_in, g1.leg_d_in) == ("17", 16, 16)   # 1'-4" legs: type 17


@pytest.mark.parametrize("depth", [6, 5.5, 3])
def test_no_nonsense_leg_when_depth_too_small(depth):
    g1 = _rows(mat_ends=mh.END_BOTH, hooked_edge_depth_in=depth)[0]
    assert g1.leg_a_in is None and g1.shape == "U" and g1.length_in == 150
    assert "leaves no hook leg" in g1.review_flag


def test_estimated_depth_keeps_review():
    g1 = _rows(mat_ends=mh.END_BOTH, hooked_edge_depth_in=10, hooked_edge_depth_source=mh.DEPTH_ESTIMATED)[0]
    assert g1.leg_a_in == 4 and "estimated, verify" in g1.review_flag


def test_manual_override_wins_and_is_noted():
    g1 = _rows(mat_ends=mh.END_BOTH, hooked_edge_depth_in=10, mat_hook_leg_in=6,
               hook_leg_provenance=mh.PROV_DRAWING)[0]
    assert g1.leg_a_in == 6 and not g1.review_flag
    assert "manual hook-leg override" in g1.notes and "would give 0'-4\"" in g1.notes


def test_straight_ignores_depth():
    g1 = _rows(hooked_edge_depth_in=10)[0]
    assert (g1.shape, g1.leg_a_in, g1.length_in) == ("Str", None, 150)


def test_depth_rule_applies_to_both_mats_when_bottom_hooked():
    rows = _rows(mats="double", slab_thickness_in=22, mat_ends=mh.END_BOTH, hooked_edge_depth_in=22)
    g1 = [b for b in rows if b.source_rule == "rule_sog_long_bars"]
    assert len(g1) == 1 and g1[0].qty == 8 and g1[0].leg_b_in == 16          # T&B identical (type 17 B)


# ── explicit minimum count (drawing constraint, not a rule) ────────────────
@pytest.mark.parametrize("calc,minimum,out", [(2, 3, 3), (5, 3, 5), (2, 0, 2), (2, None, 2)])
def test_apply_explicit_minimum(calc, minimum, out):
    assert P.apply_explicit_minimum(calc, minimum)[0] == out


def test_flat_slab_minimum_each_way_aghs_pad():
    t = next(t for t in TEMPLATE_REGISTRY.values() if t.name == "Flat Slab")
    base = {"slab_length_ft": 2, "slab_width_ft": 2, "bar_size": "#4", "spacing_in": 12, "cover_in": 3.0}
    before = generate_barlist(t, base, ReasoningLogger(None))
    after = generate_barlist(t, {**base, "min_bars_each_way": 3}, ReasoningLogger(None))
    assert sorted(b.qty for b in before) == [2, 2]
    assert sorted(b.qty for b in after) == [3, 3]
    assert all("minimum 3 bars per drawing" in b.notes for b in after)


def test_minimum_never_lowers_a_count():
    rows = _rows(min_bars_each_way=3)
    assert sorted(b.qty for b in rows) == [4, 10]


# ── pedestal / cage hook: drawing value, NOT the mat rule ──────────────────
def test_rect_cage_long_hook_from_drawing():
    t = next(t for t in TEMPLATE_REGISTRY.values() if t.name == "Rectangular Cage")
    base = {"section_width_in": 10, "section_depth_in": 10, "cage_length_ft": 28 / 12, "long_bar_size": "#4",
            "long_count": 4, "tie_bar_size": "#3", "tie_spacing_in": 12}
    straight = next(b for b in generate_barlist(t, base, ReasoningLogger(None)) if b.source_rule == "rule_rect_cage_longs")
    hooked = next(b for b in generate_barlist(t, {**base, "long_hook_in": 8}, ReasoningLogger(None))
                  if b.source_rule == "rule_rect_cage_longs")
    assert (straight.shape, straight.length_in) == ("Str", 22)
    assert (hooked.shape, hooked.bend_type, hooked.leg_b_in, hooked.leg_c_in) == ("L", "17", 8, 22)  # type 17 (owner 2026-12-08): B = short leg, C = long leg
    assert hooked.length_in == 22 + 8 - bend_reduce("shape_1", "#4")
    assert "Vista rule" not in hooked.notes                               # not MAT_HOOK_LEG_FROM_EDGE_DEPTH


# ── 3D uses the engine's bend dimensions ───────────────────────────────────
def test_3d_draws_engine_legs():
    from web.rebar3d import build_geometry, check_geometry
    t = next(t for t in TEMPLATE_REGISTRY.values() if t.name == "Slab on Grade")
    p = {"slab_length_ft": 13, "slab_width_ft": 5, "slab_thickness_in": 4, "bar_size": "#4", "spacing_in": 16,
         "cover_in": 3.0, "structure_family": "slab_on_grade", "mat_ends": mh.END_BOTH, "hooked_edge_depth_in": 10}
    bars = generate_barlist(t, p, ReasoningLogger(None))
    full = {f.name: p.get(f.name, f.default) for f in t.inputs}
    geo = build_geometry("Slab on Grade", bars, full)
    assert check_geometry(geo, bars) == []
    pl = geo.groups[0].polylines[0]
    b = bars[0]
    assert len(pl) == 4                                            # leg, main, leg
    assert abs((pl[1][2] - pl[0][2]) - b.leg_a_in) < 1e-9          # A from the engine
    assert abs((pl[2][0] - pl[1][0]) - b.leg_b_in) < 1e-9          # B from the engine
    assert abs((pl[2][2] - pl[3][2]) - b.leg_g_in) < 1e-9          # G from the engine


def test_3d_unresolved_leg_draws_main_only():
    from web.rebar3d import build_geometry
    t = next(t for t in TEMPLATE_REGISTRY.values() if t.name == "Slab on Grade")
    p = {"slab_length_ft": 13, "slab_width_ft": 5, "slab_thickness_in": 4, "bar_size": "#4", "spacing_in": 16,
         "cover_in": 3.0, "structure_family": "slab_on_grade", "mat_ends": mh.END_BOTH}
    bars = generate_barlist(t, p, ReasoningLogger(None))
    geo = build_geometry("Slab on Grade", bars, {f.name: p.get(f.name, f.default) for f in t.inputs})
    assert len(geo.groups[0].polylines[0]) == 2 and bars[0].review_flag
