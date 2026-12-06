"""Bend types against Dane's 2026-12-06 "North Star" note.

Dane asked for cnstruct to start from the bending chart: which bend each
structure takes. Two changes, neither of which moves a cut length:

* Junction pipe-opening and manhole hoops are plain lapped rings (O, K) and
  print T3, as the cage, headwall PH and OL hoops already do. The Rng shape
  default printed 10, which his 2026-05-19 chart calls a D-shape hoop.
* Bends his note leaves open (retaining wall verticals: "Type 11 or a one-leg
  17, depending on the design") keep what they print and get a review reason.
"""
from __future__ import annotations

import contextlib
import io

from vistadetail.engine.bend_types import NORTH_STAR_BEND_REVIEW, north_star_bend_review
from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow
from vistadetail.engine.templates import TEMPLATE_REGISTRY


def _run(name: str, **overrides) -> list[BarRow]:
    t = TEMPLATE_REGISTRY[name]
    params = {f.name: f.default for f in t.inputs if f.default is not None}
    params.update(overrides)
    with contextlib.redirect_stdout(io.StringIO()):
        return generate_barlist(t, params, ReasoningLogger(sheet=None), call_ai=False)


def _by_rule_mark(rows, rule, mark):
    return [r for r in rows if r.source_rule == rule and (r.rule_mark or r.mark) == mark]


def test_junction_hoops_are_t3_rings():
    rows = _run("Junction Structure", side_pipe_dia_in="18")
    hoops = [r for r in rows if r.source_rule == "rule_junc_hoops" and r.shape == "Rng"]
    assert {r.rule_mark for r in hoops} >= {"JD1H", "JD2H", "JMH", "JPH"}
    for r in hoops:
        assert r.bend_type == "T3"
        assert r.leg_o_in and r.leg_k_in
        assert "T3" not in (r.review_flag or "")   # O and K fit the T3 chart


def test_equal_pipe_hoop_is_t3():
    rows = _run("Junction Structure", d1_in="36", d2_in="36")
    (jdph,) = [r for r in rows if (r.rule_mark or r.mark) == "JDPH"]
    assert jdph.bend_type == "T3"


def test_rw_case1_c_bar_keeps_type13_and_is_flagged():
    rows = _run("Retaining Wall Type 1")
    (cw1,) = _by_rule_mark(rows, "rule_ct_rw_sheet_wall", "CW1")
    assert cw1.bend_type == "13"
    assert "Type 11 or a one-leg 17" in cw1.review_flag
    (front,) = _by_rule_mark(rows, "rule_ct_rw_sheet_wall", "CW1F")
    assert "Dane 12-06" not in (front.review_flag or "")   # straight per his B3-1A sheets


def test_rw_case2_open_bends_flagged_not_changed():
    rows = _run("Retaining Wall Type 1", wall_case="case_2")
    for rule, mark in [("rule_ct_rw_stem_vert", "CW1"), ("rule_ct_rw_stem_vert", "CW1S"),
                       ("rule_ct_rw_toe_heel", "CW4"), ("rule_ct_rw_toe_heel", "CW4T"),
                       ("rule_ct_rw_toe_heel", "D")]:
        (r,) = _by_rule_mark(rows, rule, mark)
        assert r.shape == "Str" and not r.bend_type
        assert NORTH_STAR_BEND_REVIEW[(rule, mark)] in r.review_flag


def test_wingwall_back_face_c_bar_flagged():
    rows = _run("Box Culvert Wingwall")
    (wv2,) = _by_rule_mark(rows, "rule_ww_abc_verticals", "WV2")
    assert wv2.bend_type == "13" and "Type 11 or a one-leg 17" in wv2.review_flag
    (wv1,) = _by_rule_mark(rows, "rule_ww_abc_verticals", "WV1")
    assert "Dane 12-06" not in (wv1.review_flag or "")


def test_box_culvert_field_bent_b_bar_type8_flagged_shop_bent_not():
    field = _run("Box Culvert", b_bar_roof_tail="Straight (field bent)")
    (b1,) = [r for r in field if r.source_rule == "rule_bc_b_bars"]
    assert b1.bend_type == "8" and "never type 8" in b1.review_flag
    shop = _run("Box Culvert")
    (b1s,) = [r for r in shop if r.source_rule == "rule_bc_b_bars"]
    assert "never type 8" not in (b1s.review_flag or "")


def test_review_is_flag_only_and_idempotent():
    b = BarRow(mark="CW1", size="#5", qty=3, length_in=143.0, shape="Str",
               source_rule="rule_ct_rw_stem_vert")
    assert north_star_bend_review(b)
    assert (b.bend_type, b.length_in, b.qty, b.shape) == ("", 143.0, 3, "Str") or \
        (b.bend_type, b.length_in, b.qty, b.shape) == (None, 143.0, 3, "Str")
    rows = _run("Retaining Wall Type 1", wall_case="case_2")
    (cw1,) = _by_rule_mark(rows, "rule_ct_rw_stem_vert", "CW1")
    assert cw1.review_flag.count("Dane 12-06") == 1
