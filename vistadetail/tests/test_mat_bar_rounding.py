"""VISTA_MAT_BAR_WHOLE_INCH_UP scope (estimator_policy.py).

Eligible: the fabrication length of a slab/pad MAT bar on the mat-bar path
(straight cut length, or main segment B of a hooked mat bar), for every
structure type that uses that path. Ineligible: hook legs, edge / corner bars
and their returns, and Flat Slab (kept out for now). Rounding is the last
step; counts use the exact dimensions.

Evidence: VistaProgram/benchmark/rules/estimator_rules.json#CUT_LENGTH_ROUND_UP_INCH.
"""
from __future__ import annotations

import pytest

from vistadetail.engine import edge_bars as eb
from vistadetail.engine import estimator_policy as P
from vistadetail.engine import mat_hooks as mh
from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY


def _t(name):
    return next(t for t in TEMPLATE_REGISTRY.values() if t.name == name)


def _rows(template="Slab on Grade", **kw):
    base = {"slab_thickness_in": 6, "bar_size": "#4", "mats": "single", "cover_in": 3.0,
            "spacing_in": 12}
    base.update(kw)
    return generate_barlist(_t(template), base, ReasoningLogger(None))


def _by_rule(rows, rule):
    return [r for r in rows if r.source_rule == rule]


# ── Eligible: straight mat bars, every structure type on the mat-bar path ──
@pytest.mark.parametrize("fam", [P.FAMILY_SOG, P.FAMILY_ATT_HOOKED_PAD, P.FAMILY_EQUIPMENT_DOUBLE_MAT,
                                 "other_pad_or_slab", "unclassified"])
def test_straight_mat_bar_rounds_up_for_every_family(fam):
    # 31'-7 1/2" long -> raw 31'-1 1/2" main -> 31'-2"
    rows = _rows(slab_length_ft=31.625, slab_width_ft=250 / 12, structure_family=fam)
    long_ = _by_rule(rows, "rule_sog_long_bars")[0]
    assert long_.length_in == 374
    assert "raw 31'-1 1/2\"" in long_.notes


def test_equipment_floor_raw_24_2_quarter_fabricates_24_3():
    """The benchmark row: raw 24'-2 1/4" is shipped 24'-3" (bottom mat, straight)."""
    rows = _rows(slab_length_ft=43 + 1 / 12, slab_width_ft=24 + 8.25 / 12, slab_thickness_in=12,
                 spacing_in=10, mats="double", structure_family="other_pad_or_slab",
                 mat_ends=mh.END_BOTH, bottom_mat_ends=mh.END_STRAIGHT, hooked_edge_depth_in=16)
    short = _by_rule(rows, "rule_sog_short_bars")
    straight = [r for r in short if r.shape == "Str"]
    assert [r.length_in for r in straight] == [291]
    assert "raw 24'-2 1/4\"" in straight[0].notes


def test_whole_inch_raw_length_is_unchanged_and_carries_no_rounding_note():
    rows = _rows(slab_length_ft=10.5, slab_width_ft=8.0, structure_family=P.FAMILY_SOG)  # 120" raw
    long_ = _by_rule(rows, "rule_sog_long_bars")[0]
    assert long_.length_in == 120
    assert "raw" not in long_.notes


def test_counts_use_exact_dimensions_not_the_rounded_length():
    """Rounding is the last step: the count comes from the exact perpendicular span."""
    exact = _rows(slab_length_ft=31.625, slab_width_ft=250 / 12, spacing_in=18,
                  structure_family=P.FAMILY_SOG)
    assert _by_rule(exact, "rule_sog_short_bars")[0].qty == 22


# ── Eligible main segment, ineligible hook legs ────────────────────────────
def test_hooked_mat_bar_rounds_main_segment_only():
    # 8'-6 1/2" pad, 3" cover -> raw main 8'-0 1/2" -> B = 8'-1"; depth 16 1/2" -> leg 10 1/2" stays
    rows = _rows(slab_length_ft=8 + 6.5 / 12, slab_width_ft=6.5, slab_thickness_in=8,
                 structure_family=P.FAMILY_ATT_HOOKED_PAD, mat_ends=mh.END_BOTH, hooked_edge_depth_in=16.5)
    u = _by_rule(rows, "rule_sog_long_bars")[0]
    assert u.shape == "U"
    assert u.leg_b_in == 97
    assert u.leg_a_in == 10.5 and u.leg_g_in == 10.5


def test_double_mat_top_hooked_bottom_straight_both_rounded():
    rows = _rows(slab_length_ft=43 + 1 / 12, slab_width_ft=24 + 8.25 / 12, slab_thickness_in=12,
                 spacing_in=10, mats="double", structure_family="other_pad_or_slab",
                 mat_ends=mh.END_BOTH, bottom_mat_ends=mh.END_STRAIGHT, hooked_edge_depth_in=16)
    short = _by_rule(rows, "rule_sog_short_bars")
    assert sorted(r.shape for r in short) == ["Str", "U"]
    assert {(r.leg_b_in if r.shape == "U" else r.length_in) for r in short} == {291}


# ── Ineligible ─────────────────────────────────────────────────────────────
def test_edge_bars_keep_their_raw_length():
    rows = _rows(slab_length_ft=31.625, slab_width_ft=250 / 12, structure_family=P.FAMILY_SOG,
                 has_edge_beam="yes", edge_bar_size="#4", edge_bars_per_side=2)
    edge = _by_rule(rows, "rule_sog_edge_bars")
    assert sorted(r.length_in for r in edge) == [244, 373.5]      # 20'-4" and raw 31'-1 1/2"


def test_edge_returns_and_corner_l_are_not_rounded():
    req = eb.make_requirement("#4", 2, 373.5, 244.0, continuity=eb.CONT_REQUIRED,
                              return_in=24.5, return_provenance=eb.RET_DRAWING)
    corner = [pc for pc in eb.fabricate(req, eb.FORM_CORNER_L) if pc.role == "corner"][0]
    assert corner.leg_a_in == 24.5
    u_runs = eb.fabricate(req, eb.FORM_U)
    assert {pc.leg_b_in for pc in u_runs} == {373.5, 244.0}
    assert {pc.leg_a_in for pc in u_runs} == {24.5}


def test_flat_slab_is_excluded_for_now():
    rows = _rows("Flat Slab", slab_length_ft=10 + 2.5 / 12, slab_width_ft=3.5, bar_size="#5")
    lengths = sorted(r.length_in for r in rows)
    assert any(abs(x - round(x)) > 1e-6 for x in lengths), lengths
    assert all("fabrication length rounded up" not in (r.notes or "") for r in rows)


def test_rule_registry_scope():
    rule = P.RULES["VISTA_MAT_BAR_WHOLE_INCH_UP"]
    assert P.MAT_BAR_LENGTH_RULE is rule
    assert "vistadetail/tests/test_mat_bar_rounding.py" in rule.tests
    for excluded in ("hook legs", "edge", "standees", "stirrups/ties", "cage bars", "headwalls"):
        assert excluded in rule.does
