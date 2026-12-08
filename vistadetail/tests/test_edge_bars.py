"""Edge / perimeter reinforcement: design intent vs fabricated pieces (edge_bars.py).

Representation only. The form and the return length are SUPPLIED; nothing here
asserts which form an estimator would choose, and there is no 48 x db default.
"""
from __future__ import annotations

import pytest

from vistadetail.engine import edge_bars as eb
from vistadetail.engine.calculator import _merge_identical, generate_barlist
from vistadetail.engine.hooks import bend_reduce
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY


def _edge(**kw):
    t = next(t for t in TEMPLATE_REGISTRY.values() if t.name == "Slab on Grade")
    base = {"slab_length_ft": 8.5, "slab_width_ft": 49 / 12, "slab_thickness_in": 6, "bar_size": "#4",
            "spacing_in": 12, "cover_in": 3.0, "structure_family": "other_pad_or_slab", "has_edge_beam": "yes",
            "edge_bar_size": "#4", "edge_bar_evidence": "drawing"}
    base.update(kw)
    return [b for b in generate_barlist(t, base, ReasoningLogger(None)) if b.source_rule == "rule_sog_edge_bars"]


def test_existing_straight_behaviour_unchanged():
    rows = _edge(edge_bars_per_side=2)
    assert sorted((b.qty, b.length_in, b.shape) for b in rows) == [(4, 43.0, "Str"), (4, 96.0, "Str")]
    assert {b.notes for b in rows} == {"Thickened edge, long sides", "Thickened edge, short sides"}
    assert not any(b.review_flag for b in rows)


def test_gmz_straight_control():
    rows = _edge(slab_length_ft=13, slab_width_ft=5, edge_bars_per_side=2, edge_corner_continuity="not required")
    assert sorted((b.qty, b.length_in, b.shape) for b in rows) == [(4, 54.0, "Str"), (4, 150.0, "Str")]
    assert not any(b.review_flag for b in rows)


def test_u_per_side_1s3():
    rows = _edge(edge_bars_per_side=1, edge_corner_continuity="required", edge_fab_form=eb.FORM_U,
                 edge_return_in=24, edge_return_provenance=eb.RET_DRAWING)
    u = sorted(rows, key=lambda b: -b.leg_c_in)
    # 2'-0" returns: type 17 (Dane 10-23), B/D = returns, C = run.
    assert [(b.qty, b.shape, b.bend_type, b.leg_b_in, b.leg_c_in, b.leg_d_in) for b in u] == \
        [(2, "U", "17", 24, 96, 24), (2, "U", "17", 24, 43, 24)]
    assert u[0].length_in == 96 + 48 - bend_reduce("shape_2", "#4")
    assert not any(b.review_flag for b in rows)


def test_lapped_l_pair_att():
    rows = _edge(slab_width_ft=6.5, edge_bars_per_side=2, edge_corner_continuity="required",
                 edge_fab_form=eb.FORM_LAPPED_L, edge_return_in=24, edge_return_provenance=eb.RET_ESTIMATOR_OVERRIDE)
    assert sorted((b.qty, b.shape, b.leg_b_in, b.leg_c_in) for b in rows) == [(4, "L", 24, 72), (4, "L", 24, 96)]  # type 17 (owner 2026-12-08): B = short leg, C = long leg
    assert all(b.leg_g_in is None and b.bend_type == "17" for b in rows)
    assert all("lapped L pair" in b.notes for b in rows)


def test_straight_plus_corner_l_cambria():
    rows = _edge(slab_length_ft=7 + 2 / 12, slab_width_ft=6 + 11 / 12, bar_size="#5", edge_bar_size="#5",
                 edge_bars_per_side=2, edge_corner_continuity="required", edge_fab_form=eb.FORM_CORNER_L,
                 edge_return_in=30, edge_return_provenance=eb.RET_ESTIMATOR_OVERRIDE)
    runs = sorted((b.qty, b.length_in) for b in rows if b.rule_mark == "G3")
    corner = [b for b in rows if b.rule_mark == "G4"]
    assert runs == [(4, 77.0), (4, 80.0)]                                   # 6-5 and 6-8 straight runs
    assert [(b.qty, b.shape, b.bend_type, b.leg_b_in, b.leg_c_in) for b in corner] == [(8, "L", "17", 30, 30)]   # 2'-6" x 2'-6", type 17
    assert corner[0].length_in == 60 - bend_reduce("shape_1", "#5")


def test_return_provenance_flags():
    review = _edge(edge_bars_per_side=1, edge_corner_continuity="required", edge_fab_form=eb.FORM_U,
                   edge_return_in=24, edge_return_provenance=eb.RET_REVIEW_REQUIRED)
    assert all("not from the drawing or a Vista rule" in b.review_flag for b in review)
    bare = _edge(edge_bars_per_side=1, edge_corner_continuity="required", edge_fab_form=eb.FORM_U, edge_return_in=24)
    assert all("REVIEW_REQUIRED" in b.review_flag for b in bare)            # number with no source


def test_return_not_supplied_keeps_shape_blank_legs():
    rows = _edge(edge_bars_per_side=1, edge_corner_continuity="required", edge_fab_form=eb.FORM_U)
    assert all(b.shape == "U" and b.leg_a_in is None for b in rows)
    assert all("return / lap length not supplied" in b.review_flag for b in rows)


def test_unresolved_form_keeps_runs_and_invents_no_corner_pieces():
    rows = _edge(edge_bars_per_side=2, edge_corner_continuity="required", edge_fab_form=eb.FORM_UNRESOLVED)
    assert sorted((b.qty, b.length_in, b.shape) for b in rows) == [(4, 43.0, "Str"), (4, 96.0, "Str")]
    assert all("form not known" in b.review_flag for b in rows)
    assert not any(b.rule_mark == "G4" for b in rows)


def test_no_automatic_form_default():
    """Continuity required but no form chosen (default 'straight'): flagged, not auto-converted."""
    rows = _edge(edge_bars_per_side=2, edge_corner_continuity="required", edge_return_in=24,
                 edge_return_provenance=eb.RET_DRAWING)
    assert all(b.shape == "Str" for b in rows)
    assert all("form not known" in b.review_flag for b in rows)
    for fam in ("att_hooked_pad", "other_pad_or_slab", "slab_on_grade"):   # no family picks a form
        assert all(b.shape == "Str" for b in _edge(structure_family=fam, edge_corner_continuity="required"))


def test_distinct_shapes_do_not_dedup():
    straight = _edge(edge_bars_per_side=2)
    u = _edge(edge_bars_per_side=2, edge_corner_continuity="required", edge_fab_form=eb.FORM_U,
              edge_return_in=24, edge_return_provenance=eb.RET_DRAWING)
    merged = _merge_identical(straight + u)
    assert len(merged) == 4 and sorted(b.shape for b in merged) == ["Str", "Str", "U", "U"]


def test_design_intent_survives_in_notes():
    rows = _edge(edge_bars_per_side=1, edge_corner_continuity="required", edge_fab_form=eb.FORM_U,
                 edge_return_in=24, edge_return_provenance=eb.RET_DRAWING)
    assert all("continuous edge: 1/side #4, corner continuity required; return 2'-0\" (DRAWING)" in b.notes
               for b in rows)


def test_requirement_rejects_unknown_values():
    with pytest.raises(ValueError):
        eb.make_requirement("#4", 2, 100, 50, continuity="maybe")
    with pytest.raises(ValueError):
        eb.fabricate(eb.make_requirement("#4", 2, 100, 50), "spiral")
