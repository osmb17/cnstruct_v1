"""Confirmed Vista estimator policies (estimator_policy.py) and their scope.

Evidence lives in VistaProgram/benchmark/rules/estimator_rules.json.
"""
from __future__ import annotations

import pytest

from vistadetail.engine import estimator_policy as P
from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY


def _t(name):
    return next(t for t in TEMPLATE_REGISTRY.values() if t.name == name)


def _sog(**kw):
    base = {"slab_thickness_in": 6, "bar_size": "#4", "mats": "single", "cover_in": 3.0,
            "structure_family": "slab_on_grade"}
    base.update(kw)
    t = _t("Slab on Grade")
    return {b.source_rule: b for b in generate_barlist(t, base, ReasoningLogger(None))}


# ── SOG_SPACING_COUNT ───────────────────────────────────────────────────────
def test_first_verified_slab_20x31():
    bars = _sog(slab_length_ft=31.625, slab_width_ft=250 / 12, spacing_in=18)
    assert bars["rule_sog_short_bars"].qty == 22        # 20'-4" bars across 31'-7 1/2"
    assert bars["rule_sog_long_bars"].qty == 14         # 31'-2" bars across 20'-10"


def test_second_verified_slab_25x22():
    bars = _sog(slab_length_ft=309.75 / 12, slab_width_ft=273.5 / 12, spacing_in=18)
    assert bars["rule_sog_long_bars"].qty == 16
    assert bars["rule_sog_short_bars"].qty == 18


def test_non_exact_spacing_is_floor_plus_one():
    r = P.slab_on_grade_spacing_count(100, 12)          # 8.33
    assert (r.qty, r.review_note) == (9, "")


def test_exact_multiple_is_policy_defined_and_flagged_unverified():
    """floor+1 defines the exact-multiple result (120/12 -> 11), but no verified
    SOG estimator example is an exact multiple, so the row carries a review note."""
    r = P.slab_on_grade_spacing_count(120, 12)
    assert r.qty == 11
    assert "not yet verified" in r.review_note
    bars = _sog(slab_length_ft=10, slab_width_ft=10, spacing_in=12)
    assert bars["rule_sog_long_bars"].review_flag


# ── VISTA_WHOLE_INCH_UP ─────────────────────────────────────────────────────
@pytest.mark.parametrize("exact,fab", [(373.5, 374), (303.75, 304), (267.5, 268), (244.0, 244),
                                       (244.0000001, 244), (100.01, 101)])
def test_whole_inch_round_up(exact, fab):
    assert P.vista_fabrication_length(exact) == fab


def test_verified_slab_lengths():
    bars = _sog(slab_length_ft=31.625, slab_width_ft=250 / 12, spacing_in=18)
    assert bars["rule_sog_long_bars"].length_in == 374      # 31'-2"
    assert bars["rule_sog_short_bars"].length_in == 244     # 20'-4"
    assert "raw 31'-1 1/2\"" in bars["rule_sog_long_bars"].notes


# ── Scope: other families keep existing behaviour ───────────────────────────
@pytest.mark.parametrize("fam", ["unclassified", "other_pad_or_slab"])
def test_non_sog_family_keeps_legacy_floor_count(fam):
    bars = _sog(slab_length_ft=31.625, slab_width_ft=250 / 12, spacing_in=18, structure_family=fam)
    assert bars["rule_sog_short_bars"].qty == 21
    assert bars["rule_sog_long_bars"].qty == 13
    assert bars["rule_sog_long_bars"].length_in == 374  # mat-bar rounding follows bar role, not family
    # the missing classification changes the count, so it is visible, not silent
    assert "Known structure types would give" in bars["rule_sog_long_bars"].review_flag


def test_gmz_lapc_slab_independent_regression():
    """Third slab (GMZ LAPC Parking Lot 07, 13'-0" x 5'-0", #4@16): held out when
    SOG_SPACING_COUNT was confirmed; the unchanged rule gives the estimator's 4 and 10."""
    bars = _sog(slab_length_ft=13, slab_width_ft=5, slab_thickness_in=4, spacing_in=16)
    assert bars["rule_sog_long_bars"].qty == 4          # 12-6 bars across 5'-0"
    assert bars["rule_sog_short_bars"].qty == 10        # 4-6 bars across 13'-0"
    assert (bars["rule_sog_long_bars"].length_in, bars["rule_sog_short_bars"].length_in) == (150, 54)
    assert not bars["rule_sog_long_bars"].review_flag   # 60/16 and 156/16 are not exact multiples


def test_edge_bars_untouched():
    """Edge bars are not covered by a confirmed rule: count and length stay as before."""
    t = _t("Slab on Grade")
    rows = generate_barlist(t, {"slab_length_ft": 8.5, "slab_width_ft": 49.5 / 12, "slab_thickness_in": 6,
                                "bar_size": "#4", "spacing_in": 12, "cover_in": 3.0, "has_edge_beam": "yes"},
                            ReasoningLogger(None))
    edge = [b for b in rows if b.source_rule == "rule_sog_edge_bars"]
    assert sorted((b.qty, b.length_in) for b in edge) == [(4, 43.5), (4, 96.0)]
    # companion-bar trust: template-default edge bars are kept but flagged
    assert all("not tied to drawing" in b.review_flag for b in edge)


def test_edge_bars_from_drawing_are_not_flagged():
    t = _t("Slab on Grade")
    rows = generate_barlist(t, {"slab_length_ft": 13, "slab_width_ft": 5, "slab_thickness_in": 4, "bar_size": "#4",
                                "spacing_in": 16, "cover_in": 3.0, "has_edge_beam": "yes",
                                "edge_bar_evidence": "drawing", "structure_family": "slab_on_grade"},
                            ReasoningLogger(None))
    edge = [b for b in rows if b.source_rule == "rule_sog_edge_bars"]
    assert sorted((b.qty, b.length_in) for b in edge) == [(4, 54.0), (4, 150.0)]
    assert not any(b.review_flag for b in edge)


def test_flat_slab_unchanged():
    t = _t("Flat Slab")
    rows = generate_barlist(t, {"slab_length_ft": 10 + 2 / 12, "slab_width_ft": 3.5, "bar_size": "#5",
                                "spacing_in": 12, "cover_in": 3.0}, ReasoningLogger(None))
    assert sorted(b.qty for b in rows) == [3, 10]


def test_rules_carry_provenance():
    for r in P.RULES.values():
        assert r.status in ("CONFIRMED", "FAMILY_CONFIRMED")
        assert r.family and r.evidence and r.benchmark_ref and r.tests and r.formula and r.provenance
        assert r.introduced
