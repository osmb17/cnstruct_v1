"""Family-scoped estimator count rules (estimator_policy.py): each confirmed rule
reproduces its evidence, and no family can inherit another family's rule.

Evidence: VistaProgram/benchmark/rules/count_evidence.json.
"""
from __future__ import annotations

import pytest

from vistadetail.engine import estimator_policy as P
from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY

SOG, ATT, EQ = P.FAMILY_SOG, P.FAMILY_ATT_HOOKED_PAD, P.FAMILY_EQUIPMENT_DOUBLE_MAT
CONFIRMED_COUNT_RULES = {"SOG_SPACING_COUNT", "ATT_HOOKED_PAD_SPACING_COUNT", "EQUIPMENT_DOUBLE_MAT_SPACING_COUNT"}


def _bars(**kw):
    t = next(t for t in TEMPLATE_REGISTRY.values() if t.name == "Slab on Grade")
    base = {"slab_thickness_in": 8, "bar_size": "#4", "spacing_in": 12, "cover_in": 3.0, "mats": "single"}
    base.update(kw)
    return {b.source_rule: b for b in generate_barlist(t, base, ReasoningLogger(None))}


# ── ATT_HOOKED_PAD_SPACING_COUNT: all four estimator rows ──────────────────
@pytest.mark.parametrize("dim,spacing,est", [(78, 12, 7), (102, 12, 9), (48, 12, 5), (102, 12, 9)])
def test_att_hooked_pad_rows(dim, spacing, est):
    r = P.mat_count(ATT, dim, spacing, 3.0)
    assert (r.qty, r.rule_id, r.review_note) == (est, "ATT_HOOKED_PAD_SPACING_COUNT", "")


def test_att_exact_multiple_48_at_12_is_five():
    assert P.att_hooked_pad_spacing_count(48, 12).qty == 5


def test_att_pads_through_template():
    a = _bars(slab_length_ft=8.5, slab_width_ft=6.5, structure_family=ATT)
    b = _bars(slab_length_ft=8.5, slab_width_ft=4.0, structure_family=ATT)
    assert (a["rule_sog_long_bars"].qty, a["rule_sog_short_bars"].qty) == (7, 9)
    assert (b["rule_sog_long_bars"].qty, b["rule_sog_short_bars"].qty) == (5, 9)
    assert a["rule_sog_long_bars"].length_in == 96        # 8'-0": no SOG rounding rule on AT&T


# ── EQUIPMENT_DOUBLE_MAT_SPACING_COUNT: the 16 estimator rows ───────────────
EQUIPMENT_ROWS = [  # (D in, S in, estimator bars per mat)
    (72, 12, 6), (120, 12, 10),            # swbd pg1 (exact multiples of S)
    (88, 12, 7), (92, 12, 8),              # swbd2a
    (88, 12, 7), (116, 12, 10),            # swbd3a
    (72, 12, 6), (144, 12, 12),            # swbd4a
    (84, 12, 7), (144, 12, 12),            # swbd5a
    (96, 12, 8), (144, 12, 12),            # swbd6a
    (48, 12, 4), (52, 12, 4),              # Saturn transformer pad (52" rejects floor+1 = 5)
    (360, 12, 30), (144, 12, 12),          # Saturn AHU-3
]


@pytest.mark.parametrize("dim,spacing,est", EQUIPMENT_ROWS)
def test_equipment_double_mat_rows(dim, spacing, est):
    r = P.mat_count(EQ, dim, spacing, 3.0)
    assert (r.qty, r.rule_id) == (est, "EQUIPMENT_DOUBLE_MAT_SPACING_COUNT")


def test_equipment_52_rejects_floor_plus_one():
    assert P.mat_count(EQ, 52, 12, 3.0).qty == 4
    assert P.mat_count(SOG, 52, 12, 3.0).qty == 5


def test_equipment_whole_cover_reduced_span_is_flagged():
    r = P.equipment_double_mat_spacing_count(78, 12, 3.0)      # (78-6)/12 = 6 exactly: no example yet
    assert r.qty == 6 and "no estimator example" in r.review_note


def test_swbd2a_through_template_double_mat():
    b = _bars(slab_length_ft=7 + 8 / 12, slab_width_ft=7 + 4 / 12, slab_thickness_in=22, bar_size="#5",
              mats="double", structure_family=EQ)
    assert (b["rule_sog_long_bars"].qty, b["rule_sog_short_bars"].qty) == (14, 16)   # 7 and 8 per mat, T&B


# ── Isolation ───────────────────────────────────────────────────────────────
def test_sog_does_not_receive_equipment_policy():
    r = P.mat_count(SOG, 273.5, 18, 3.0)
    assert (r.qty, r.rule_id) == (16, "SOG_SPACING_COUNT")          # equipment would give 15


def test_equipment_does_not_receive_sog_policy():
    r = P.mat_count(EQ, 273.5, 18, 3.0)
    assert (r.qty, r.rule_id) == (15, "EQUIPMENT_DOUBLE_MAT_SPACING_COUNT")
    b = _bars(slab_length_ft=309.75 / 12, slab_width_ft=273.5 / 12, spacing_in=18, structure_family=EQ)
    assert b["rule_sog_long_bars"].length_in == 304                # mat-bar whole-inch rounding follows bar role


def test_att_does_not_receive_equipment_policy():
    assert P.mat_count(ATT, 48, 12, 3.0).qty == 5                   # equipment would give 4


def test_1s3_pad_receives_no_confirmed_family_policy():
    """1/S3 (8'-6" x 4'-1", #4@12): estimator 6 / 10, extra-bar rule pending.
    It keeps the legacy count (4 / 8), carries a review note, and is never
    rescued by the AT&T or slab-on-grade floor+1 rules (which would give 5 / 9)."""
    b = _bars(slab_length_ft=8.5, slab_width_ft=49 / 12, slab_thickness_in=6, has_edge_beam="yes",
              structure_family=P.FAMILY_PAD_PENDING)
    long_, short = b["rule_sog_long_bars"], b["rule_sog_short_bars"]
    assert (long_.qty, short.qty) == (4, 8)
    assert "no confirmed bar-count rule" in long_.review_flag
    for fam in (P.FAMILY_PAD_PENDING, P.FAMILY_UNCLASSIFIED, P.FAMILY_OTHER_PENDING):
        assert P.mat_count(fam, 49, 12, 3.0).rule_id not in CONFIRMED_COUNT_RULES


def test_unclassified_is_default_and_inherits_nothing():
    b = _bars(slab_length_ft=20, slab_width_ft=10)                  # no structure_family given
    assert b["rule_sog_long_bars"].qty == 10                        # legacy floor(120/12)
    assert "structure type not set" in b["rule_sog_long_bars"].review_flag


def test_family_note_only_where_family_changes_output():
    """Unclassified mat rows are flagged (every confirmed count rule differs from
    legacy floor there); rows the family does not affect, like edge bars, get no
    family note."""
    t = next(t for t in TEMPLATE_REGISTRY.values() if t.name == "Slab on Grade")
    rows = generate_barlist(t, {"slab_length_ft": 13, "slab_width_ft": 5, "slab_thickness_in": 4, "bar_size": "#4",
                                "spacing_in": 16, "cover_in": 3.0, "has_edge_beam": "yes",
                                "edge_bar_evidence": "drawing"}, ReasoningLogger(None))
    for b in rows:
        if b.source_rule == "rule_sog_edge_bars":
            assert not b.review_flag
        else:
            assert "structure type not set" in b.review_flag


@pytest.mark.parametrize("junk", [None, "", "Slab on Grade", "pad (count rule pending)", "switchboard"])
def test_unknown_family_values_resolve_to_unclassified(junk):
    assert P.resolve_family(junk) == P.FAMILY_UNCLASSIFIED


def test_template_rejects_unknown_family_value():
    with pytest.raises(Exception):
        _bars(slab_length_ft=20, slab_width_ft=10, structure_family="switchboard")


def test_same_formula_rules_stay_separate():
    assert P.COUNT_RULE_BY_FAMILY[SOG] is not P.COUNT_RULE_BY_FAMILY[ATT]
    assert P.SOG_SPACING_COUNT.formula == P.ATT_HOOKED_PAD_SPACING_COUNT.formula
    assert P.SOG_SPACING_COUNT.evidence != P.ATT_HOOKED_PAD_SPACING_COUNT.evidence


def test_rounding_rule_follows_mat_bar_role():
    assert P.MAT_BAR_LENGTH_RULE is P.VISTA_MAT_BAR_WHOLE_INCH_UP
    assert not hasattr(P, "LENGTH_RULE_BY_FAMILY")


def test_flat_slab_unchanged():
    t = next(t for t in TEMPLATE_REGISTRY.values() if t.name == "Flat Slab")
    rows = generate_barlist(t, {"slab_length_ft": 10 + 2 / 12, "slab_width_ft": 3.5, "bar_size": "#5",
                                "spacing_in": 12, "cover_in": 3.0}, ReasoningLogger(None))
    assert sorted(b.qty for b in rows) == [3, 10]
