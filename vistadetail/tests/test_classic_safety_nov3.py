"""
Nov 3 engineering audit: bend-dimension gate (type 17) and the #14/#18
bend-diameter guard. Approved behaviour must not move.

Type 17 rule approved by the owner 2026-11-06: U form needs B, C and D
(no leg ordering); L form needs B and C with D blank and B <= C; a shape that
names neither form is flagged for review, never guessed.
"""
from __future__ import annotations

import pytest

from vistadetail.engine import hooks
from vistadetail.engine.bend_types import validate_bar_row_dims
from vistadetail.engine.calculator import _validate_bend_dims
from vistadetail.engine.schema import BarRow


class _Log:
    def warn(self, *a, **k):
        pass


def legs(**kw):
    base = {f"leg_{x}_in": None for x in "abcdefgokjr"}
    base.update({f"leg_{k}_in": v for k, v in kw.items()})
    return base


class TestType17Gate:
    """Type 17 (Dane 2026-10-23, owner-approved gate rule 2026-11-06).

    The form comes from the bar's shape: an L is two legs (B short, C long,
    D blank); a U is two tails and a body (B and D tails, C body). The legs
    are then checked against that form. A shape that names neither form is
    flagged for review; the gate never guesses the form from the legs.
    """

    # ── valid forms stay clean ───────────────────────────────────────────
    def test_valid_l_form_passes(self):
        # G Inlet 302: B 1'-0" short, C 7'-3" long, D blank
        assert validate_bar_row_dims("17", legs(b=12.0, c=87.0), shape="L") == []
        assert validate_bar_row_dims("17", legs(b=24.0, c=24.0), shape="L") == []   # equal legs

    def test_valid_u_form_passes_with_no_leg_ordering(self):
        assert validate_bar_row_dims("17", legs(b=12.0, c=30.0, d=12.0), shape="U") == []
        assert validate_bar_row_dims("17", legs(b=14.0, c=10.0, d=14.0), shape="U") == []   # short body ok

    # ── missing dimensions ───────────────────────────────────────────────
    @pytest.mark.parametrize("shape,kw,needle", [
        ("L", dict(c=40.0), "needs B"),
        ("L", dict(b=12.0), "needs C"),
        ("U", dict(c=30.0, d=12.0), "needs B"),
        ("U", dict(b=12.0, d=12.0), "needs C"),
        ("U", dict(b=12.0, c=30.0), "U form needs D"),
    ])
    def test_missing_dimension_is_flagged(self, shape, kw, needle):
        assert any(needle in w for w in validate_bar_row_dims("17", legs(**kw), shape=shape))

    def test_l_form_must_leave_d_blank(self):
        w = validate_bar_row_dims("17", legs(b=12.0, c=36.0, d=12.0), shape="L")
        assert any("L form must leave D blank" in x for x in w)

    # ── swapped legs ─────────────────────────────────────────────────────
    def test_swapped_l_legs_are_flagged(self):
        w = validate_bar_row_dims("17", legs(b=87.0, c=12.0), shape="L")
        assert any("exceeds C" in x for x in w)

    def test_u_form_is_never_read_as_a_swapped_l(self):
        # A U with D missing and a long first tail is a missing D, not a swapped L.
        w = validate_bar_row_dims("17", legs(b=36.0, c=12.0), shape="U")
        assert any("U form needs D" in x for x in w)
        assert not any("exceeds C" in x for x in w)

    # ── unknown form: flagged, never guessed ─────────────────────────────
    @pytest.mark.parametrize("shape", ["", "Str", "Hook", None])
    @pytest.mark.parametrize("kw", [dict(b=12.0, c=30.0, d=12.0), dict(b=12.0, c=30.0)])
    def test_unknown_form_is_flagged_not_guessed(self, shape, kw):
        w = validate_bar_row_dims("17", legs(**kw), shape=shape)
        assert any("form unknown" in x for x in w), w
        assert not any("U form" in x or "L form" in x for x in w)

    def test_letter_keyed_callers_are_read_too(self):
        assert validate_bar_row_dims("17", {"B": 12.0, "C": 87.0}, shape="L") == []
        assert any("exceeds C" in w for w in validate_bar_row_dims("17", {"B": 87.0, "C": 12.0}, shape="L"))
        assert any("needs B" in w for w in validate_bar_row_dims("17", {"C": 87.0}, shape="L"))
        assert any("U form needs D" in w for w in validate_bar_row_dims("17", {"B": 12.0, "C": 30.0}, shape="U"))

    def test_other_types_unchanged(self):
        # Approved shapes that do not fill every chart column stay clean.
        assert validate_bar_row_dims("11", legs(b=13.0, c=15.0, d=70.0)) == []   # headwall CB
        assert validate_bar_row_dims("8", legs(a=24.0, b=24.0)) == []            # junction right angle
        assert validate_bar_row_dims("1", legs(a=131.0, g=9.0)) == []            # RW e-bar
        assert validate_bar_row_dims("2", legs(a=10.0, b=30.0, g=10.0)) == []


class TestType17ProductionGate:
    """The same rule through calculator._validate_bend_dims (the path every
    generated and gold barlist takes): it reads the BarRow's own shape, only
    appends review text, and never changes a dimension or a quantity."""

    @staticmethod
    def _gate(shape, b=None, c=None, d=None):
        bar = BarRow(mark="X1", size="#5", qty=7, length_in=60.0, shape=shape, bend_type="17",
                     leg_b_in=b, leg_c_in=c, leg_d_in=d)
        before = (bar.qty, bar.length_in, bar.leg_b_in, bar.leg_c_in, bar.leg_d_in, bar.shape, bar.bend_type)
        _validate_bend_dims([bar], _Log())
        assert (bar.qty, bar.length_in, bar.leg_b_in, bar.leg_c_in, bar.leg_d_in, bar.shape,
                bar.bend_type) == before          # flag only: nothing moves
        return bar.review_flag

    def test_valid_l_and_u_forms_get_no_flag(self):
        assert self._gate("L", b=12.0, c=87.0) == ""
        assert self._gate("U", b=12.0, c=30.0, d=12.0) == ""
        assert self._gate("U", b=14.0, c=10.0, d=14.0) == ""

    def test_u_bar_missing_d_is_flagged(self):
        assert "U form needs D" in self._gate("U", b=12.0, c=30.0)

    def test_l_bar_missing_a_leg_is_flagged(self):
        assert "needs B" in self._gate("L", c=87.0)
        assert "needs C" in self._gate("L", b=12.0)

    def test_swapped_l_bar_is_flagged(self):
        assert "exceeds C" in self._gate("L", b=87.0, c=12.0)

    def test_l_bar_carrying_d_is_flagged(self):
        assert "L form must leave D blank" in self._gate("L", b=12.0, c=36.0, d=12.0)

    def test_type17_bar_whose_shape_names_no_form_is_flagged(self):
        assert "form unknown" in self._gate("Str", b=12.0, c=30.0, d=12.0)


class TestLargeBarBendDiameter:
    @pytest.mark.parametrize("size", ["#14", "#18"])
    def test_refused(self, size):
        with pytest.raises(ValueError):
            hooks.min_bend_diameter(size)

    @pytest.mark.parametrize("size", ["#14", "#18"])
    def test_refused_even_if_diameters_are_added(self, size, monkeypatch):
        # The old guard was incidental (no diameter entry). Adding one must
        # not let #14/#18 fall into the 8db branch.
        monkeypatch.setitem(hooks.BAR_DIAMETER_IN, "#14", 1.693)
        monkeypatch.setitem(hooks.BAR_DIAMETER_IN, "#18", 2.257)
        with pytest.raises(ValueError):
            hooks.min_bend_diameter(size)

    def test_verified_sizes_unchanged(self):
        assert hooks.min_bend_diameter("#4", is_stirrup=True) == pytest.approx(2.0)
        assert hooks.min_bend_diameter("#8") == pytest.approx(6.0)
        assert hooks.min_bend_diameter("#11") == pytest.approx(8 * 1.410)
