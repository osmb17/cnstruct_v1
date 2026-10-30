"""Bend-type convention (Dane, 2026-10-23): L-bars and long-tail U-bars -> 17."""
from __future__ import annotations

import pytest

from vistadetail.engine.bend_convention import (
    STRADDLE_REASON, apply_bend_type_convention, convert_bar, geometric_legs,
)
from vistadetail.engine.bend_types import validate_bar_row_dims
from vistadetail.engine.schema import BarRow


def _u(tail_a, body, tail_g, **kw):
    return BarRow(mark="U", size="#4", qty=8, length_in=52.0, shape="U",
                  bend_type="2", leg_a_in=tail_a, leg_b_in=body, leg_g_in=tail_g, **kw)


def _l(long_leg, foot):
    return BarRow(mark="V", size="#3", qty=26, length_in=98.25, shape="L",
                  bend_type="1", leg_a_in=long_leg, leg_b_in=foot)


def _legs(b):
    return {L: getattr(b, f"leg_{L.lower()}_in") for L in "ABCDG"}


def test_l_bar_becomes_17_with_c_long_b_foot_d_blank():
    b = _l(87.0, 12.0)                       # G Inlet mark 302: 7'-3" + 1'-0"
    assert convert_bar(b) == "L17"
    assert b.bend_type == "17"
    assert _legs(b) == {"A": None, "B": 12.0, "C": 87.0, "D": None, "G": None}
    assert b.length_in == 98.25 and b.qty == 26


@pytest.mark.parametrize("tail", [12.0, 12.0 - 1e-9, 16.0, 24.0])
def test_u_tails_one_foot_or_more_become_17(tail):
    b = _u(tail, 30.0, tail)
    assert convert_bar(b) == "U17"
    assert b.bend_type == "17"
    assert _legs(b) == {"A": None, "B": tail, "C": 30.0, "D": tail, "G": None}
    assert b.length_in == 52.0


@pytest.mark.parametrize("tail", [6.0, 8.0, 11.75])
def test_u_tails_under_one_foot_stay_type_2(tail):
    b = _u(tail, 30.0, tail)
    assert convert_bar(b) == ""
    assert b.bend_type == "2"
    assert _legs(b) == {"A": tail, "B": 30.0, "C": None, "D": None, "G": tail}


def test_straddling_tails_stay_type_2_and_are_flagged():
    b = _u(8.0, 30.0, 14.0, review_flag="existing")
    assert convert_bar(b) == "STRADDLE"
    assert b.bend_type == "2"
    assert b.review_flag == f"existing | {STRADDLE_REASON}"
    convert_bar(b)                            # idempotent flag
    assert b.review_flag.count(STRADDLE_REASON) == 1


def test_other_shapes_and_types_untouched():
    rows = [
        BarRow(mark="C", size="#5", qty=1, length_in=100, shape="C", bend_type="1",
               leg_a_in=6, leg_b_in=80, leg_g_in=6),
        BarRow(mark="H", size="#4", qty=1, length_in=50, shape="L", bend_type="8",
               leg_a_in=12, leg_b_in=40),
        BarRow(mark="S", size="#4", qty=1, length_in=50, shape="Str"),
        _u(12.0, 30.0, None),                 # no G: not a plain type-2 U
    ]
    before = [(_legs(r), r.bend_type) for r in rows]
    assert apply_bend_type_convention(rows) == {"L17": 0, "U17": 0, "STRADDLE": 0}
    assert [(_legs(r), r.bend_type) for r in rows] == before


def test_converted_rows_pass_the_bend_chart_gate():
    for b in (_l(87.0, 12.0), _u(12.0, 30.0, 12.0)):
        convert_bar(b)
        populated = {f"leg_{L.lower()}_in": v for L, v in _legs(b).items()}
        assert validate_bar_row_dims(b.bend_type, populated) == []


def test_geometric_legs_round_trips():
    for make in (lambda: _l(87.0, 12.0), lambda: _u(12.0, 30.0, 12.0)):
        orig = make()
        conv = make()
        convert_bar(conv)
        back = geometric_legs(conv)
        assert back is not conv
        assert (back.bend_type, _legs(back)) == (orig.bend_type, _legs(orig))
        assert conv.bend_type == "17"         # original row not mutated
    plain = _u(8.0, 30.0, 8.0)
    assert geometric_legs(plain) is plain
