"""Explicit standee representation (standees.py + Slab on Grade rule_sog_standees).

Representation only: CNSTRUCT reproduces a standee row when the estimator
supplies it, and never adds, counts or sizes standees on its own
(STANDEE_SUPPORT_STEEL is pending). Evidence and hypotheses:
VistaProgram/benchmark/FINDINGS_STANDEES.md.
"""
from __future__ import annotations

import pytest

from vistadetail.engine import standees as sd
from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.hooks import bend_reduce
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY

SWBD = dict(slab_length_ft=7 + 8 / 12, slab_width_ft=7 + 4 / 12, slab_thickness_in=22, bar_size="#5",
            spacing_in=12, mats="double", cover_in=3, structure_family="equipment_double_mat_pad",
            mat_ends="hook both ends", hooked_edge_depth_in=22)
SWBD_ST = dict(standee_qty=5, standee_bar_size="#5", standee_top_in=5, standee_leg_in=14.5, standee_foot_in=18)
EQF_ST = dict(standee_qty=77, standee_bar_size="#4", standee_top_in=5, standee_leg_in=9, standee_foot_in=18)


def _rows(**kw):
    t = next(t for t in TEMPLATE_REGISTRY.values() if t.name == "Slab on Grade")
    return generate_barlist(t, kw, ReasoningLogger(None))


def _st(rows):
    return [r for r in rows if r.source_rule == "rule_sog_standees"]


# ── the object ──────────────────────────────────────────────────────────────
def test_shape_is_type27_with_symmetric_legs():
    r = sd.standee_rows(sd.make_spec("#5", 5, 5, 14.5, 18))[0]
    assert (r.shape, r.bend_type) == ("S", "27")
    assert (r.leg_b_in, r.leg_c_in, r.leg_d_in, r.leg_e_in, r.leg_f_in) == (18, 14.5, 5, 14.5, 18)
    assert r.leg_a_in is None and r.leg_g_in is None


@pytest.mark.parametrize("size,top,leg,foot", [("#5", 5, 14.5, 18), ("#4", 5, 9, 18), ("#4", 5, 12, 12)])
def test_stock_uses_existing_four_bend_deduction(size, top, leg, foot):
    r = sd.standee_rows(sd.make_spec(size, 3, top, leg, foot))[0]
    assert r.length_in == 2 * foot + 2 * leg + top - bend_reduce("shape_4", size)


def test_quantity_and_size_are_passed_through():
    r = sd.standee_rows(sd.make_spec("#4", 77, 5, 9, 18))[0]
    assert (r.size, r.qty) == ("#4", 77)


def test_zero_quantity_emits_nothing():
    assert sd.standee_rows(sd.make_spec("#4", 0, 5, 9, 18)) == []


def test_missing_dimension_is_never_defaulted():
    r = sd.standee_rows(sd.make_spec("#4", 10, top_in=5, leg_in=0, foot_in=18))[0]
    assert r.leg_c_in is None and r.leg_e_in is None
    assert r.length_in == 0
    assert "leg not supplied" in r.review_flag


def test_estimator_override_is_trusted_and_unflagged():
    r = sd.standee_rows(sd.make_spec("#5", 5, 5, 14.5, 18))[0]
    assert r.review_flag == ""
    assert "leg=ESTIMATOR_OVERRIDE" in r.notes


def test_review_required_value_keeps_the_row_flagged():
    spec = sd.make_spec("#5", 5, 5, 14.5, 18, {"leg": sd.SRC_REVIEW_REQUIRED})
    r = sd.standee_rows(spec)[0]
    assert "leg is REVIEW_REQUIRED" in r.review_flag
    assert "leg=REVIEW_REQUIRED" in r.notes


def test_unknown_source_raises():
    with pytest.raises(ValueError):
        sd.make_spec("#4", 1, 5, 9, 18, {"top": "GUESS"})


# ── Slab on Grade: explicit only ────────────────────────────────────────────
def test_no_automatic_standees_on_any_family():
    for fam in ("slab_on_grade", "att_hooked_pad", "equipment_double_mat_pad", "other_pad_or_slab",
                "unclassified"):
        assert _st(_rows(**{**SWBD, "structure_family": fam})) == []


def test_quantity_without_size_generates_nothing():
    assert _st(_rows(**SWBD, standee_qty=5)) == []


def test_supplied_swbd_standee_row():
    st = _st(_rows(**SWBD, **SWBD_ST))
    assert len(st) == 1
    r = st[0]
    assert (r.size, r.qty, r.shape, r.bend_type) == ("#5", 5, "S", "27")
    assert (r.leg_d_in, r.leg_c_in, r.leg_b_in) == (5, 14.5, 18)
    assert r.review_flag == ""


def test_supplied_equipment_floor_standee_row():
    base = dict(slab_length_ft=43 + 1 / 12, slab_width_ft=24 + 8.25 / 12, slab_thickness_in=12, bar_size="#4",
                spacing_in=10, mats="double", cover_in=3, structure_family="other_pad_or_slab",
                mat_ends="hook both ends", bottom_mat_ends="straight", hooked_edge_depth_in=16)
    r = _st(_rows(**base, **EQF_ST))[0]
    assert (r.size, r.qty, r.leg_d_in, r.leg_c_in, r.leg_b_in) == ("#4", 77, 5, 9, 18)


def test_leg_source_override_flags_only_the_height():
    r = _st(_rows(**SWBD, **SWBD_ST, standee_leg_source=sd.SRC_REVIEW_REQUIRED))[0]
    assert "leg is REVIEW_REQUIRED" in r.review_flag
    assert "qty=ESTIMATOR_OVERRIDE" in r.notes


def test_existing_slab_rows_unchanged_by_standees():
    without = [(r.source_rule, r.mark, r.size, r.qty, r.length_in, r.shape) for r in _rows(**SWBD)]
    with_st = [(r.source_rule, r.mark, r.size, r.qty, r.length_in, r.shape)
               for r in _rows(**SWBD, **SWBD_ST) if r.source_rule != "rule_sog_standees"]
    assert without == with_st


def test_standee_not_merged_with_other_rows():
    """Same size as the mats: the merge key (shape, bend type, legs) keeps it separate."""
    rows = _rows(**SWBD, **SWBD_ST)
    assert len([r for r in rows if r.size == "#5"]) == 3
    assert len(_st(rows)) == 1
