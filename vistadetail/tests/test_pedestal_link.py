"""pedestal -> supporting footing: vertical geometry only (pedestal_link.py +
Rectangular Cage). Geometry plumbing, not an estimator rule: the derived run
feeds the existing long-bar / hook / bend path; tie section, ears and rack
braces are untouched."""
from __future__ import annotations

import pytest

from vistadetail.engine import pedestal_link as pl
from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.hooks import bend_reduce
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY

CAGE = {"section_width_in": 10, "section_depth_in": 10, "cage_length_ft": 2.0, "long_bar_size": "#4",
        "long_count": 4, "tie_bar_size": "#3", "tie_spacing_in": 12, "has_confinement_zone": 0,
        "long_hook_in": 8}
DIRECT_ONLY = dict(supporting_footing=pl.LINK_FOOTING, pedestal_top_above_grade_in=8,
                   footing_bottom_below_grade_in=24, footing_bottom_cover_in=3, pedestal_link_source="DRAWING")
BOTH_CHAINS = dict(DIRECT_ONLY, footing_top_below_grade_in=6, footing_thickness_in=12)


def _rows(**kw):
    t = next(t for t in TEMPLATE_REGISTRY.values() if t.name == "Rectangular Cage")
    return {b.source_rule: b for b in generate_barlist(t, {**CAGE, **kw}, ReasoningLogger(None))}


def _ref(**kw):
    base = dict(link=pl.LINK_FOOTING, top_above_grade_in=8, footing_bottom_below_grade_in=24,
                footing_bottom_cover_in=3, source=pl.SRC_DRAWING)
    base.update(kw)
    return pl.make_refs(**base)


# 1-3 derivation
def test_linked_pedestal_derives_vertical_geometry():
    vr = pl.derive_vertical_run(_ref())
    assert vr.resolved and vr.overall_in == 32 and vr.run_in == 26


def test_overall_is_top_above_grade_plus_bottom_below_grade():
    assert pl.derive_vertical_run(_ref(top_above_grade_in=14, footing_bottom_below_grade_in=30)).overall_in == 44


def test_run_subtracts_top_and_bottom_cover():
    vr = pl.derive_vertical_run(_ref(top_cover_in=2, footing_bottom_cover_in=4))
    assert vr.run_in == 32 - 2 - 4


# 4-5 existing hook + bend path
def test_hook_preserved_and_existing_bend_deduction_reused():
    r = _rows(**DIRECT_ONLY)["rule_rect_cage_longs"]
    assert (r.shape, r.bend_type, r.leg_b_in, r.leg_c_in) == ("L", "17", 8.0, 26.0)  # type 17 (owner 2026-12-08): B = short leg, C = long leg
    assert r.length_in == 26 + 8 - bend_reduce("shape_1", "#4")
    assert r.review_flag == ""


# 6-7 ties: count from the linked run, section untouched
def test_tie_count_uses_linked_run():
    assert _rows(**DIRECT_ONLY)["rule_rect_cage_ties"].qty == 3       # floor(26/12) + 1


def test_tie_section_not_changed_by_link():
    a, b = _rows()["rule_rect_cage_ties"], _rows(**DIRECT_ONLY)["rule_rect_cage_ties"]
    assert (a.leg_a_in, a.leg_b_in, a.length_in) == (b.leg_a_in, b.leg_b_in, b.length_in) == (4.0, 4.0, 24.0)


# 8 braces untouched
def test_rack_braces_not_changed_by_link():
    a, b = _rows()["rule_rect_cage_braces"], _rows(**DIRECT_ONLY)["rule_rect_cage_braces"]
    assert (a.qty, a.length_in, a.leg_b_in) == (b.qty, b.length_in, b.leg_b_in)


# 9 standalone identical
@pytest.mark.parametrize("extra", [{}, {"long_hook_in": 0}, {"cage_length_ft": 63 / 12, "long_count": 12,
                                                            "long_bar_size": "#6", "section_width_in": 30,
                                                            "section_depth_in": 30, "long_hook_in": 0}])
def test_standalone_cage_identical_with_link_none(extra):
    base = {k: (v.length_in, v.qty, v.shape, v.leg_a_in, v.leg_b_in, v.notes, v.review_flag)
            for k, v in _rows(**extra).items()}
    same = {k: (v.length_in, v.qty, v.shape, v.leg_a_in, v.leg_b_in, v.notes, v.review_flag)
            for k, v in _rows(**extra, supporting_footing=pl.LINK_NONE, pedestal_top_above_grade_in=8,
                              footing_bottom_below_grade_in=24).items()}
    assert base == same


# 10 conflicting chains
def test_conflicting_chains_without_selection_require_review():
    vr = pl.derive_vertical_run(_ref(footing_top_below_grade_in=6, footing_thickness_in=12))
    assert not vr.resolved and "disagree" in vr.conflict and any("select" in i for i in vr.issues)
    rows = _rows(**BOTH_CHAINS)
    assert rows["rule_rect_cage_longs"].length_in == 0 and "disagree" in rows["rule_rect_cage_longs"].review_flag
    assert "rule_rect_cage_ties" not in rows


def test_selected_chain_is_used_and_conflict_still_flagged():
    r = _rows(**BOTH_CHAINS, footing_bottom_basis=pl.BASIS_DIRECT)["rule_rect_cage_longs"]
    assert r.leg_c_in == 26 and "disagree" in r.review_flag and "indirect" in r.notes
    r2 = _rows(**BOTH_CHAINS, footing_bottom_basis=pl.BASIS_INDIRECT)["rule_rect_cage_longs"]
    assert r2.leg_c_in == 8 + 18 - 3 - 3


def test_agreeing_chains_are_not_a_conflict():
    vr = pl.derive_vertical_run(_ref(footing_bottom_below_grade_in=18, footing_top_below_grade_in=6,
                                     footing_thickness_in=12))
    assert vr.resolved and vr.conflict == "" and vr.run_in == 8 + 18 - 6


# 11 missing geometry is never fabricated
@pytest.mark.parametrize("missing", ["footing_bottom_below_grade_in", "pedestal_top_above_grade_in"])
def test_missing_geometry_not_fabricated(missing):
    rows = _rows(**{**DIRECT_ONLY, missing: 0})
    r = rows["rule_rect_cage_longs"]
    assert r.length_in == 0 and "not given" in r.review_flag
    assert "rule_rect_cage_ties" not in rows


def test_missing_bottom_cover_uses_existing_end_clear_labelled_as_assumption():
    vr = pl.derive_vertical_run(_ref(footing_bottom_cover_in=0))
    assert vr.run_in == 26 and "ENGINE_ASSUMPTION" in vr.explain()


# 12 provenance chain
def test_evidence_chain_survives_derivation():
    r = _rows(**DIRECT_ONLY)["rule_rect_cage_longs"]
    for part in ("pedestal top 0'-8\" above grade (DRAWING)", "footing bottom 2'-0\" below grade, direct (DRAWING)",
                 "(DERIVED)", "footing bottom cover 0'-3\" (DRAWING)", "top cover 0'-3\" (ENGINE_ASSUMPTION"):
        assert part in r.notes, part


def test_review_required_source_keeps_rows_flagged():
    r = _rows(**{**DIRECT_ONLY, "pedestal_link_source": "REVIEW_REQUIRED"})["rule_rect_cage_longs"]
    assert "REVIEW_REQUIRED" in r.review_flag and r.leg_c_in == 26
