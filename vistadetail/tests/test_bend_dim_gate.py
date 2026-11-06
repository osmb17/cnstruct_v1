"""
Tests for the deterministic bend-dimension gate.

Why these exist (2026-06-17):
The bend chart in bend_types.py maps each bend type to the EXACT dimension
columns it may carry. A dimension written to the wrong column (e.g. a G value
on a Type 11, which has no G leg) is a silent, high-cost shop error. The gate
(`validate_bar_row_dims` + `_validate_bend_dims`) turns that into a review flag
instead of shipping it.

These lock the gate's contract:
  - valid columns pass clean
  - an out-of-chart column is flagged (and the value is preserved, not dropped)
  - unknown/blank bend types are not flagged
  - shop designations match case-insensitively
  - existing review flags are preserved (reasons appended)

No API calls, no PDF rendering — pure deterministic, fast.
"""

from __future__ import annotations

import pytest

from vistadetail.engine.bend_types import validate_bar_row_dims
from vistadetail.engine.calculator import _validate_bend_dims
from vistadetail.engine.schema import BarRow


class _StubLog:
    """Minimal ReasoningLogger stand-in capturing warn() calls."""

    def __init__(self) -> None:
        self.warnings: list[str] = []

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


# ---------------------------------------------------------------------------
# validate_bar_row_dims — pure function
# ---------------------------------------------------------------------------

def test_valid_columns_pass_clean():
    # Type 2 (U-bar) valid dims: A, B, G.
    warnings = validate_bar_row_dims(
        "2", {"leg_a_in": 12.0, "leg_b_in": 8.0, "leg_g_in": 4.0}
    )
    assert warnings == []


def test_invalid_column_is_flagged():
    # Type 11 has NO G column — a G value is out of chart.
    warnings = validate_bar_row_dims("11", {"leg_g_in": 5.0})
    assert len(warnings) == 1
    assert "G" in warnings[0]
    assert "11" in warnings[0]


def test_type2_rejects_c_column():
    # Type 2 dims are A, B, G — C is not valid.
    warnings = validate_bar_row_dims(
        "2", {"leg_a_in": 12.0, "leg_c_in": 6.0}
    )
    assert len(warnings) == 1
    assert "C" in warnings[0]


def test_unknown_bend_type_not_flagged():
    # No chart entry → cannot validate columns → do not block.
    assert validate_bar_row_dims("999", {"leg_g_in": 5.0}) == []
    assert validate_bar_row_dims("", {"leg_g_in": 5.0}) == []


def test_shop_type_matches_case_insensitively():
    # "s1" should resolve to the S1 chart (A,B,C,D,G,H). O is not in S1.
    warnings = validate_bar_row_dims("s1", {"leg_o_in": 10.0})
    assert len(warnings) == 1
    assert "O" in warnings[0]
    # And a valid S1 column passes.
    assert validate_bar_row_dims("s1", {"leg_a_in": 3.0}) == []


def test_none_values_never_flagged():
    # Columns that are empty (None) are never flagged, even if invalid for type.
    warnings = validate_bar_row_dims(
        "11", {"leg_g_in": None, "leg_a_in": 12.0}
    )
    assert warnings == []


# ---------------------------------------------------------------------------
# _validate_bend_dims — BarRow gate behavior
# ---------------------------------------------------------------------------

def test_gate_flags_bad_row_and_preserves_value():
    # Type 11 with a G value — invalid column.
    bad = BarRow(mark="C1", size="#5", qty=4, length_in=100.0,
                 shape="L", bend_type="11", leg_g_in=5.0)
    log = _StubLog()
    _validate_bend_dims([bad], log)

    assert bad.review_flag, "row with invalid column should be flagged"
    assert "bend-dim mismatch" in bad.review_flag
    # The offending value is preserved, not silently dropped.
    assert bad.leg_g_in == 5.0
    assert len(log.warnings) == 1


def test_gate_leaves_valid_rows_untouched():
    good = BarRow(mark="U1", size="#4", qty=10, length_in=80.0,
                  shape="U", bend_type="2",
                  leg_a_in=12.0, leg_b_in=8.0, leg_g_in=4.0)
    log = _StubLog()
    _validate_bend_dims([good], log)

    assert good.review_flag == ""
    assert log.warnings == []


def test_gate_preserves_existing_review_flag():
    bad = BarRow(mark="C1", size="#5", qty=4, length_in=100.0,
                 shape="L", bend_type="11", leg_g_in=5.0,
                 review_flag="manual: verify spacing")
    _validate_bend_dims([bad], _StubLog())

    assert bad.review_flag.startswith("manual: verify spacing")
    assert "bend-dim mismatch" in bad.review_flag


def test_gate_skips_bars_without_bend_type():
    # Straight bars carry no bend type — never flagged.
    straight = BarRow(mark="", size="#5", qty=6, length_in=240.0,
                      shape="Str", bend_type="", leg_g_in=5.0)
    log = _StubLog()
    _validate_bend_dims([straight], log)

    assert straight.review_flag == ""
    assert log.warnings == []


# ── Type 17 required letters (Dane 2026-10-23: L = B short / C long, D blank;
#    U = B/D tails, C body) ─────────────────────────────────────────────────

from vistadetail.engine.bend_types import type17_missing_letters  # noqa: E402


def test_type17_l_bar_with_blank_d_is_clean():
    assert type17_missing_letters("L", {"leg_b_in": 12.0, "leg_c_in": 87.0, "leg_d_in": None}) == []


def test_type17_u_bar_missing_d_is_flagged():
    w = type17_missing_letters("U", {"leg_b_in": 12.0, "leg_c_in": 30.0, "leg_d_in": None})
    assert w and "D" in w[0]


def test_type17_u_bar_complete_is_clean():
    assert type17_missing_letters("U", {"leg_b_in": 12.0, "leg_c_in": 30.0, "leg_d_in": 12.0}) == []


def test_type17_l_bar_missing_long_leg_is_flagged():
    w = type17_missing_letters("L", {"leg_b_in": 12.0})
    assert w and "C" in w[0]


@pytest.mark.parametrize("shape", ["", None, "Str", "Hook", "C"])
def test_type17_unknown_shape_is_flagged_for_review(shape):
    # Owner 2026-11-06: a shape that names neither form is flagged, never guessed.
    w = type17_missing_letters(shape, {"leg_b_in": 12.0, "leg_c_in": 30.0})
    assert w and w[0].startswith("bend type 17 form unknown")
    assert len(w) == 1          # B and C present; D is not judged without a form


def test_gate_flags_malformed_u17_but_not_l17():
    from vistadetail.engine.calculator import _validate_bend_dims
    from vistadetail.engine.reasoning_logger import ReasoningLogger
    from vistadetail.engine.schema import BarRow
    u = BarRow(mark="U1", size="#5", qty=2, length_in=54.0, shape="U", bend_type="17",
               leg_b_in=12.0, leg_c_in=30.0)
    l = BarRow(mark="L1", size="#5", qty=2, length_in=99.0, shape="L", bend_type="17",
               leg_b_in=12.0, leg_c_in=87.0)
    _validate_bend_dims([u, l], ReasoningLogger(sheet=None))
    assert "missing required col D" in (u.review_flag or "")
    assert not l.review_flag


# ── consolidated from PR #10 (2026-11-06): the two checks #9 lacked ──────────

def test_type17_reads_letter_keyed_legs():
    # Callers that key legs by letter ("B") must not be told their legs are absent.
    assert type17_missing_letters("U", {"B": 12.0, "C": 30.0, "D": 12.0}) == []
    w = type17_missing_letters("U", {"B": 12.0, "C": 30.0})
    assert w and "D" in w[0]


def test_type17_l_bar_short_leg_longer_than_long_leg_is_flagged():
    # Dane 2026-10-23: on an L-shaped 17, B is the short leg and C the long leg.
    w = type17_missing_letters("L", {"leg_b_in": 87.0, "leg_c_in": 12.0, "leg_d_in": None})
    assert w and "exceeds" in w[0]


def test_type17_u_bar_has_no_leg_ordering():
    # A U body may be shorter than its tails; no ordering rule is confirmed.
    assert type17_missing_letters("U", {"leg_b_in": 30.0, "leg_c_in": 12.0, "leg_d_in": 30.0}) == []


def test_type17_unknown_shape_form_is_never_inferred_from_d():
    # D filled or blank, the form stays unknown and B / C are still required.
    for legs in ({"B": 12.0, "C": 30.0, "D": 12.0}, {"B": 12.0, "C": 30.0}):
        w = type17_missing_letters("", legs)
        assert w[0].startswith("bend type 17 form unknown")
        assert not any("L-bar" in x or "U-bar" in x for x in w)
    w = type17_missing_letters("Str", {"B": 87.0})
    assert w[0].startswith("bend type 17 form unknown") and "missing required col C" in w[1]


# ── ported from 859e533 (PR #10 reference, 2026-11-06) ──────────────────────
# Owner convention 2026-11-06: L form = B and C, D blank, B <= C.

def test_type17_l_bar_must_leave_d_blank():
    w = type17_missing_letters("L", {"leg_b_in": 12.0, "leg_c_in": 36.0, "leg_d_in": 12.0})
    assert w and any("D blank" in x for x in w)


def test_type17_u_bar_missing_d_is_never_read_as_a_swapped_l():
    w = type17_missing_letters("U", {"leg_b_in": 36.0, "leg_c_in": 12.0, "leg_d_in": None})
    assert w and "D" in w[0] and not any("exceeds" in x for x in w)


@pytest.mark.parametrize("shape,legs,needle", [
    ("L", dict(leg_b_in=12.0, leg_c_in=87.0), None),
    ("U", dict(leg_b_in=12.0, leg_c_in=30.0, leg_d_in=12.0), None),
    ("U", dict(leg_b_in=14.0, leg_c_in=10.0, leg_d_in=14.0), None),       # short body is valid
    ("U", dict(leg_b_in=12.0, leg_c_in=30.0), "missing required col D"),
    ("L", dict(leg_c_in=87.0), "missing required col B"),
    ("L", dict(leg_b_in=87.0, leg_c_in=12.0), "exceeds"),
    ("L", dict(leg_b_in=12.0, leg_c_in=36.0, leg_d_in=12.0), "D blank"),
    ("", dict(leg_b_in=12.0, leg_c_in=30.0, leg_d_in=12.0), "bend type 17 form unknown"),
    ("Str", dict(leg_b_in=12.0, leg_c_in=87.0), "bend type 17 form unknown"),
])
def test_type17_production_gate_flags_only_and_moves_nothing(shape, legs, needle):
    from vistadetail.engine.calculator import _validate_bend_dims
    from vistadetail.engine.reasoning_logger import ReasoningLogger
    from vistadetail.engine.schema import BarRow
    bar = BarRow(mark="X1", size="#5", qty=7, length_in=60.0, shape=shape, bend_type="17", **legs)
    before = (bar.qty, bar.length_in, bar.shape, bar.bend_type, bar.leg_b_in, bar.leg_c_in, bar.leg_d_in)
    _validate_bend_dims([bar], ReasoningLogger(sheet=None))
    assert (bar.qty, bar.length_in, bar.shape, bar.bend_type,
            bar.leg_b_in, bar.leg_c_in, bar.leg_d_in) == before      # flag only
    if needle is None:
        assert not bar.review_flag
    else:
        assert needle in (bar.review_flag or "")
