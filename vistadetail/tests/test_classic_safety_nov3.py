"""
Nov 3 engineering audit: bend-dimension gate (type 17) and the #14/#18
bend-diameter guard. Approved behaviour must not move.
"""
from __future__ import annotations

import pytest

from vistadetail.engine import hooks
from vistadetail.engine.bend_types import validate_bar_row_dims


def legs(**kw):
    base = {f"leg_{x}_in": None for x in "abcdefgokjr"}
    base.update({f"leg_{k}_in": v for k, v in kw.items()})
    return base


class TestType17Gate:
    def test_approved_l_form_passes_with_d_blank(self):
        # G Inlet 302: B 1'-0" short, C 7'-3" long, D blank
        assert validate_bar_row_dims("17", legs(b=12.0, c=87.0)) == []

    def test_equal_legs_pass(self):
        assert validate_bar_row_dims("17", legs(b=24.0, c=24.0)) == []

    def test_approved_u_form_passes_and_has_no_ordering(self):
        assert validate_bar_row_dims("17", legs(b=12.0, c=30.0, d=12.0)) == []
        assert validate_bar_row_dims("17", legs(b=14.0, c=10.0, d=14.0)) == []   # short body ok

    def test_d_is_never_required(self):
        assert not any("needs D" in w for w in validate_bar_row_dims("17", legs(b=6.0, c=40.0)))

    @pytest.mark.parametrize("kw,needle", [
        (dict(c=40.0), "needs B"),
        (dict(b=12.0), "needs C"),
        (dict(d=12.0), "needs B"),
        (dict(), "needs C"),
    ])
    def test_missing_b_or_c_is_flagged(self, kw, needle):
        assert any(needle in w for w in validate_bar_row_dims("17", legs(**kw)))

    def test_letter_keyed_callers_are_read_too(self):
        assert validate_bar_row_dims("17", {"B": 12.0, "C": 87.0}) == []
        assert any("exceeds C" in w for w in validate_bar_row_dims("17", {"B": 87.0, "C": 12.0}))
        assert any("needs B" in w for w in validate_bar_row_dims("17", {"C": 87.0}))

    def test_swapped_l_legs_are_flagged(self):
        w = validate_bar_row_dims("17", legs(b=87.0, c=12.0))
        assert any("exceeds C" in x for x in w)

    def test_other_types_unchanged(self):
        # Approved shapes that do not fill every chart column stay clean.
        assert validate_bar_row_dims("11", legs(b=13.0, c=15.0, d=70.0)) == []   # headwall CB
        assert validate_bar_row_dims("8", legs(a=24.0, b=24.0)) == []            # junction right angle
        assert validate_bar_row_dims("1", legs(a=131.0, g=9.0)) == []            # RW e-bar
        assert validate_bar_row_dims("2", legs(a=10.0, b=30.0, g=10.0)) == []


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
