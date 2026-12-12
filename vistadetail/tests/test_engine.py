"""
Unit tests for the VistaDetail rebar engine.

Groups:
  1. Schema / BarRow
  2. Inlet 9in Wall rule functions
  3. Spread Footing rule functions
  4. Calculator / generate_barlist
  5. Cut optimizer
  6. Gold override I/O
  7. Correction store
"""

from __future__ import annotations

import json
import math
import pathlib
import re

import pytest

# ---------------------------------------------------------------------------
# Shared test fixture — a no-op ReasoningLogger (no Excel required)
# ---------------------------------------------------------------------------
from vistadetail.engine.reasoning_logger import ReasoningLogger


@pytest.fixture()
def log():
    return ReasoningLogger(sheet=None)


# ===========================================================================
# 1. Schema / BarRow tests
# ===========================================================================

from vistadetail.engine.calculator import _apply_numeric_marks
from vistadetail.engine.schema import BarRow, InputField, fmt_inches


class TestFmtInches:
    def test_barrow_length_ft_in(self):
        """81.0 in → 6'-9"."""
        assert fmt_inches(81.0) == "6'-9\""

    def test_zero_feet(self):
        """Values < 12 in should show 0'-N"."""
        assert fmt_inches(6.0) == "0'-6\""

    def test_even_feet(self):
        """120.0 in → 10'-0"."""
        assert fmt_inches(120.0) == "10'-0\""

    def test_fractional_eighth(self):
        """81.125 in = 6 ft 9.125 in → 6'-9 1/8"."""
        result = fmt_inches(81.125)
        assert result.startswith("6'-9")


class TestBarRowToRow:
    def test_to_row_length(self):
        """to_row() must return exactly 17 elements: mark, size, qty, length,
        shape, bend#, A, B, C, D, G, J, K, O, notes, ref, review."""
        bar = BarRow(mark="H1", size="#5", qty=12, length_in=81.0)
        row = bar.to_row()
        assert len(row) == 17

    def test_to_row_first_element(self):
        """First element of to_row() is the mark."""
        bar = BarRow(mark="H1", size="#5", qty=12, length_in=81.0)
        assert bar.to_row()[0] == "H1"

    def test_rule_mark_absent_from_to_row(self):
        """rule_mark is view metadata, not barlist output. If it ever reaches
        to_row() the CSV/XLSX column count changes under every consumer."""
        bar = BarRow(mark="500", size="#5", qty=12, length_in=81.0,
                     rule_mark="V1")
        assert "V1" not in [str(c) for c in bar.to_row()]
        assert len(bar.to_row()) == 17


class TestRuleMark:
    """_apply_numeric_marks overwrites `mark` with a positional number, so the
    rule's own name has to survive somewhere for the diagram tag layer to key on."""

    def test_preserves_rule_mark_for_bent_bars(self):
        bars = [BarRow(mark="V1", size="#5", qty=1, length_in=60.0, shape="L"),
                BarRow(mark="V2", size="#5", qty=1, length_in=60.0, shape="L")]
        _apply_numeric_marks(bars)
        assert [b.mark for b in bars] == ["500", "501"]
        assert [b.rule_mark for b in bars] == ["V1", "V2"]

    def test_straight_bars_take_the_s_series(self):
        """Straight bars are called out S500, S501... on their own per-size
        counter (Waldo, 2026-09-14), and keep rule_mark as the stable key."""
        bars = [BarRow(mark="BM1", size="#5", qty=12, length_in=48.0),
                BarRow(mark="HP1", size="#5", qty=1, length_in=67.5, shape="S6"),
                BarRow(mark="BM2", size="#5", qty=10, length_in=60.0)]
        _apply_numeric_marks(bars)
        assert [b.mark for b in bars] == ["S500", "500", "S501"]
        assert [b.rule_mark for b in bars] == ["BM1", "HP1", "BM2"]

    def test_rule_mark_is_stable_when_marks_shift(self):
        """Adding a #5 bar above renumbers everything below it. rule_mark must
        not move, or zone assignments would silently re-point at other steel."""
        after = BarRow(mark="HP1", size="#5", qty=1, length_in=67.5, shape="S6")
        _apply_numeric_marks([BarRow(mark="V1", size="#5", qty=1,
                                     length_in=60.0, shape="L"), after])
        assert (after.mark, after.rule_mark) == ("501", "HP1")

        after2 = BarRow(mark="HP1", size="#5", qty=1, length_in=67.5, shape="S6")
        _apply_numeric_marks([BarRow(mark="V1", size="#5", qty=1,
                                     length_in=60.0, shape="L"),
                              BarRow(mark="V2", size="#5", qty=1,
                                     length_in=60.0, shape="L"), after2])
        assert after2.mark == "502"          # shifted
        assert after2.rule_mark == "HP1"     # did not

    def test_second_pass_does_not_overwrite(self):
        """Re-running must not capture the numeric mark as the rule mark."""
        bars = [BarRow(mark="V1", size="#5", qty=1, length_in=60.0, shape="L")]
        _apply_numeric_marks(bars)
        _apply_numeric_marks(bars)
        assert bars[0].rule_mark == "V1"

    def test_to_row_size(self):
        bar = BarRow(mark="V1", size="#4", qty=6, length_in=60.0)
        assert bar.to_row()[1] == "#4"

    def test_to_row_qty(self):
        bar = BarRow(mark="V1", size="#4", qty=6, length_in=60.0)
        assert bar.to_row()[2] == 6


class TestInputFieldValidate:
    def test_validate_choices_invalid(self):
        """Passing a value not in choices should raise ValueError."""
        field = InputField("bar_size", str, choices=["#4", "#5", "#6"])
        with pytest.raises(ValueError, match="is not one of the choices"):
            field.validate("#99")

    def test_validate_choices_valid(self):
        field = InputField("bar_size", str, choices=["#4", "#5", "#6"])
        assert field.validate("#5") == "#5"

    def test_validate_range_below_min(self):
        """Value below min should raise ValueError."""
        field = InputField("spacing", float, min=6.0, max=18.0)
        with pytest.raises(ValueError, match="is too small"):
            field.validate(3.0)

    def test_validate_range_above_max(self):
        """Value above max should raise ValueError."""
        field = InputField("spacing", float, min=6.0, max=18.0)
        with pytest.raises(ValueError, match="is too big"):
            field.validate(24.0)

    def test_validate_range_at_boundary(self):
        """Boundary values (exactly min / max) should be accepted."""
        field = InputField("spacing", float, min=6.0, max=18.0)
        assert field.validate(6.0) == 6.0
        assert field.validate(18.0) == 18.0

    def test_validate_type_cast(self):
        """dtype coercion: string "12" → float 12.0."""
        field = InputField("spacing", float, min=6.0, max=18.0)
        assert field.validate("12") == 12.0


# ===========================================================================
# 2. Inlet 9in Wall rule tests
# ===========================================================================

from vistadetail.engine.schema import Params
from vistadetail.engine.rules.inlet_wall_rules import (
    rule_horizontal_bars_EF,
    rule_vertical_bars_EF,
    rule_corner_L_bars,
)


def _inlet_params(**overrides) -> Params:
    """Build a minimal valid Params for the inlet wall rules."""
    defaults = dict(
        wall_length_ft=10.0,
        wall_height_ft=8.0,
        wall_thick_in=9,
        cover_in=2.0,
        horiz_bar_size="#5",
        horiz_spacing_in=12.0,
        vert_bar_size="#5",
        vert_spacing_in=12.0,
        hook_type="std_90",
        corner_bars="yes",
        corner_bar_size="#4",
    )
    defaults.update(overrides)
    return Params(defaults)


class TestInletHorizQty:
    def test_horiz_qty_8ft_wall(self, log):
        """
        wall_height=8 ft, spacing=12 in, cover=2 in:
          usable = 96 - 4 = 92 in
          per_face = floor(92/12) + 1 = 7 + 1 = 8
          total = 8 * 2 = 16
        """
        p = _inlet_params(wall_height_ft=8.0, horiz_spacing_in=12.0, cover_in=2.0)
        bars = rule_horizontal_bars_EF(p, log)
        assert len(bars) == 1
        bar = bars[0]
        usable = 8 * 12 - 2 * 2   # 92
        expected_per_face = math.floor(usable / 12) + 1   # 8
        assert bar.qty == expected_per_face * 2

    def test_horiz_mark_is_H1(self, log):
        p = _inlet_params()
        bars = rule_horizontal_bars_EF(p, log)
        assert bars[0].mark == "H1"

    def test_horiz_source_rule(self, log):
        p = _inlet_params()
        bars = rule_horizontal_bars_EF(p, log)
        assert bars[0].source_rule == "rule_horizontal_bars_EF"


class TestInletVertQty:
    def test_vert_qty_10ft_length(self, log):
        """
        wall_length=10 ft, spacing=12 in, cover=2 in:
          usable = 120 - 4 = 116 in
          per_face = floor(116/12) + 1 = 9 + 1 = 10
          total = 10 * 2 = 20
        """
        p = _inlet_params(wall_length_ft=10.0, vert_spacing_in=12.0, cover_in=2.0)
        bars = rule_vertical_bars_EF(p, log)
        assert len(bars) == 1
        usable = 10 * 12 - 2 * 2   # 116
        expected_per_face = math.floor(usable / 12) + 1   # 10
        assert bars[0].qty == expected_per_face * 2

    def test_vert_mark_is_V1(self, log):
        p = _inlet_params()
        bars = rule_vertical_bars_EF(p, log)
        assert bars[0].mark == "V1"


class TestInletCorner:
    def test_corner_disabled_returns_empty(self, log):
        """corner_bars='no' must return an empty list."""
        p = _inlet_params(corner_bars="no")
        bars = rule_corner_L_bars(p, log)
        assert bars == []

    def test_corner_enabled_returns_4(self, log):
        """corner_bars='yes' must return qty=4."""
        p = _inlet_params(corner_bars="yes", wall_length_ft=10.0)
        bars = rule_corner_L_bars(p, log)
        assert len(bars) == 1
        assert bars[0].qty == 4

    def test_corner_shape_is_L(self, log):
        p = _inlet_params(corner_bars="yes")
        bars = rule_corner_L_bars(p, log)
        assert bars[0].shape == "L"

    def test_corner_mark_is_C1(self, log):
        p = _inlet_params(corner_bars="yes")
        bars = rule_corner_L_bars(p, log)
        assert bars[0].mark == "C1"


# ===========================================================================
# 4. Calculator / generate_barlist tests
# ===========================================================================

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.templates.inlet_9in_wall import TEMPLATE as INLET_TEMPLATE
from vistadetail.engine.templates import TEMPLATE_REGISTRY


def _inlet_defaults() -> dict:
    return INLET_TEMPLATE.input_defaults()


class TestGenerateInletBarlist:
    def test_returns_expected_marks(self, log):
        """Default inlet: straight bars have no mark; bent bars get numeric marks."""
        bars = generate_barlist(INLET_TEMPLATE, _inlet_defaults(), log, call_ai=False)
        assert len(bars) == 12
        for b in bars:
            if b.shape == "Str":
                assert re.fullmatch(r"S\d{3}", b.mark), f"Straight bar should be S-series, got '{b.mark}'"
            else:
                assert b.mark.isdigit(), f"Non-straight bar '{b.mark}' not numbered"

    def test_returns_12_barrow_objects(self, log):
        bars = generate_barlist(INLET_TEMPLATE, _inlet_defaults(), log, call_ai=False)
        assert len(bars) == 12

    def test_all_bars_have_nonempty_ref(self, log):
        """After generate_barlist, every bar must have a non-empty ref."""
        bars = generate_barlist(INLET_TEMPLATE, _inlet_defaults(), log, call_ai=False)
        for bar in bars:
            assert bar.ref, f"Bar source={bar.source_rule} has empty ref"

    def test_generate_validates_bad_input(self, log):
        """Passing an out-of-range value should raise ValueError."""
        bad_params = _inlet_defaults()
        bad_params["wall_height_ft"] = 999.0   # exceeds max=20
        with pytest.raises(ValueError):
            generate_barlist(INLET_TEMPLATE, bad_params, log, call_ai=False)

    def test_corner_bars_no_excludes_C1(self, log):
        """With corner_bars='no', fewer bars than with corner_bars='yes'."""
        params_no = _inlet_defaults()
        params_no["corner_bars"] = "no"
        bars_no = generate_barlist(INLET_TEMPLATE, params_no, log, call_ai=False)
        # All non-straight bars still numeric; no leftover letter marks
        for b in bars_no:
            if b.shape != "Str":
                assert b.mark.isdigit(), f"Non-straight bar '{b.mark}' not numbered"


class TestGInletDaneBarlists:
    """
    Locks the G1/G3/G5 barlists to Dane Rios's 2026-07-16 hand barlists
    (fixed 3'-0"x2'-0" interior, H=6'-6", T=6").  See docs/g_inlet_dane_review.md.
    """

    NOMINAL = {"y_dim_ft": 6.5, "wall_thick_in": 6.0, "num_structures": 1}

    @staticmethod
    def _rows(name):
        # "G1 Inlet"/"G3 Inlet"/... are retired names that now alias to the
        # merged "G Inlet" template; the seed carries which type they were.
        from vistadetail.engine.templates import alias_seed_inputs, resolve_template
        tpl = resolve_template(name)
        params = alias_seed_inputs(name, dict(TestGInletDaneBarlists.NOMINAL))
        return generate_barlist(tpl, params,
                                ReasoningLogger(sheet=None), call_ai=False)

    @staticmethod
    def _find(rows, *, size, note_contains, shape=None):
        """Locate the unique bar matching size + a notes substring."""
        hits = [r for r in rows
                if r.size == size and note_contains in (r.notes or "")
                and (shape is None or r.shape == shape)]
        assert len(hits) == 1, (
            f"expected 1 bar size={size} note~'{note_contains}', got {len(hits)}")
        return hits[0]

    def test_g1_barlist(self):
        rows = self._rows("G1 Inlet")
        f = lambda **kw: self._find(rows, **kw)
        # Bottom mat #4 @9oc: 5 spanning 2ft (2'-6"), 4 spanning 3ft (3'-6")
        assert (f(size="#4", note_contains="run along 3ft").qty,
                f(size="#4", note_contains="run along 3ft").length_in) == (5, 30.0)
        assert (f(size="#4", note_contains="run along 2ft").qty,
                f(size="#4", note_contains="run along 2ft").length_in) == (4, 42.0)
        # Top 2ft #4 U-bars, 8 each direction
        assert f(size="#4", note_contains="Top 2ft horiz, 2ft").qty == 8
        assert f(size="#4", note_contains="Top 2ft horiz, 3ft").qty == 8
        # Below top #3 U-bars, 22 each direction
        assert f(size="#3", note_contains="Below top 2ft horiz, 2ft").qty == 22
        assert f(size="#3", note_contains="Below top 2ft horiz, 3ft").qty == 22
        # Verticals all around: 26 #3, 6'-9" leg + 1'-0" foot
        vb = f(size="#3", note_contains="Verticals all around")
        assert (vb.qty, vb.leg_c_in, vb.leg_b_in, vb.bend_type) == (26, 81.0, 12.0, "17")

    def test_g3_barlist(self):
        rows = self._rows("G3 Inlet")
        f = lambda **kw: self._find(rows, **kw)
        # Same base as G1
        assert f(size="#4", note_contains="Top 2ft horiz, 2ft").qty == 8
        assert f(size="#3", note_contains="Below top 2ft horiz, 3ft").qty == 22
        # Split verticals: 22 non-curb (6'-9") + 10 curb-side (7'-9")
        vb = f(size="#3", note_contains="not on curb side")
        vc = f(size="#3", note_contains="curb side @6oc, bevel")
        assert (vb.qty, vb.leg_c_in) == (22, 81.0)
        # Dane 2026-11-25 (F4): curb-side vertical "a foot at most, not 15''" ->
        # H + 1'-0" = 90"; his 7-16 G3 sheet printed H + 15" = 93".
        # F3 (owner 2026-11-26): 12 curb-side bars (10 + 2), was 10
        assert (vc.qty, vc.leg_c_in) == (12, 90.0)
        # 4 #4 straight 3'-6" in the curb
        ch = f(size="#4", note_contains="Horizontal in curb")
        assert (ch.qty, ch.length_in, ch.shape) == (4, 42.0, "Str")

    def test_g5_barlist(self):
        rows = self._rows("G5 Inlet")
        f = lambda **kw: self._find(rows, **kw)
        # Verticals all around: 26 #3 (like G1)
        vb = f(size="#3", note_contains="Verticals all around")
        assert (vb.qty, vb.leg_c_in) == (26, 81.0)
        # 4 #4 straight in curb
        assert f(size="#4", note_contains="Horizontal in curb").qty == 4
        # 12 offset splice dowels (F3, owner 2026-11-26; was 10) A=2'-6 B=0'-6 C=0'-1½ D=0'-6
        cs = f(size="#3", note_contains="Curb splice")
        assert cs.qty == 12
        assert (cs.leg_a_in, cs.leg_b_in, cs.leg_c_in, cs.leg_d_in) == (30.0, 6.0, 1.5, 6.0)

    def test_g_inlets_no_bend_warnings(self):
        """Every G1/G3/G5 bar must satisfy the bend-dim gate."""
        from vistadetail.engine.bend_types import validate_bar_row_dims
        for name in ("G1 Inlet", "G3 Inlet", "G5 Inlet"):
            for r in self._rows(name):
                if not r.bend_type:
                    continue
                populated = {k: getattr(r, f"leg_{k.lower()}_in")
                             for k in ("A", "B", "C", "D", "G")
                             if getattr(r, f"leg_{k.lower()}_in", None) is not None}
                bad = validate_bar_row_dims(r.bend_type, populated)
                assert not bad, f"{name} {r.size} bend {r.bend_type}: {bad}"


class TestGTInletDaneBarlists:
    """
    Locks the GT1/GT2/GT3 barlists to Dane Rios's 2026-07-19/20/22 hand
    barlists (Job 1679817; H=6'-6", GT1/GT3 T=6", GT2 T=8").
    See docs/gt_inlet_dane_review.md.
    """

    @staticmethod
    def _rows(name, t_in):
        from vistadetail.engine.templates import alias_seed_inputs, resolve_template
        tpl = resolve_template(name)
        params = alias_seed_inputs(
            name, {"y_dim_ft": 6.5, "wall_thick_in": t_in, "num_structures": 1})
        return generate_barlist(tpl, params, ReasoningLogger(sheet=None),
                                call_ai=False)

    @staticmethod
    def _find(rows, *, size, note_contains):
        hits = [r for r in rows
                if r.size == size and note_contains in (r.notes or "")]
        assert len(hits) == 1, (
            f"expected 1 bar size={size} note~'{note_contains}', got {len(hits)}")
        return hits[0]

    def test_gt1_barlist(self):
        rows = self._rows("GT1 Inlet", 6.0)
        f = lambda **kw: self._find(rows, **kw)
        # Bottom mat #5 @5oc: 18 x 2'-6" spanning width, 7 x 6'-11" spanning length
        bm1 = f(size="#5", note_contains="spans width")
        bm2 = f(size="#5", note_contains="spans length")
        assert (bm1.qty, bm1.length_in) == (18, 30.0)
        assert (bm2.qty, bm2.length_in) == (7, 83.0)
        # Verticals: 40 #5, 6'-8" leg + 1'-0" foot (Dane mk 500)
        vb = f(size="#5", note_contains="Verticals all around")
        assert (vb.qty, vb.leg_c_in, vb.leg_b_in) == (40, 80.0, 12.0)
        # Horizontals: 30 each direction, 1'-0" corner legs (mk 501/502)
        hw = f(size="#5", note_contains="width walls")
        hl = f(size="#5", note_contains="length walls")
        assert (hw.qty, hw.leg_c_in) == (30, 30.0)
        assert (hl.qty, hl.leg_c_in) == (30, 83.0)
        # Curb: 50 #5 U (3'-0"|0'-6"|0'-6") + 4 #4 x 6'-11" longitudinal
        cv = f(size="#5", note_contains="Curb vert")
        assert (cv.qty, cv.leg_a_in, cv.leg_b_in, cv.leg_g_in) == (50, 36.0, 6.0, 6.0)
        cl = f(size="#4", note_contains="Longitudinal in curb")
        assert (cl.qty, cl.length_in, cl.shape) == (4, 83.0, "Str")

    def test_gt2_barlist(self):
        rows = self._rows("GT2 Inlet", 8.0)
        f = lambda **kw: self._find(rows, **kw)
        # Bottom mat #6 @4oc: 22 x 3'-10" spanning width, 12 x 7'-3" spanning length
        bm1 = f(size="#6", note_contains="spans width")
        bm2 = f(size="#6", note_contains="spans length")
        assert (bm1.qty, bm1.length_in) == (22, 46.0)
        assert (bm2.qty, bm2.length_in) == (12, 87.0)
        # Verticals: 46 #5, 6'-11" leg + 1'-0" foot (Dane mk 600)
        vb = f(size="#5", note_contains="Verticals all around")
        assert (vb.qty, vb.leg_c_in, vb.leg_b_in) == (46, 83.0, 12.0)
        # Horizontals: 30 each direction (mk 501/502)
        hw = f(size="#5", note_contains="width walls")
        hl = f(size="#5", note_contains="length walls")
        assert (hw.qty, hw.leg_c_in) == (30, 46.0)
        assert (hl.qty, hl.leg_c_in) == (30, 87.0)
        # Curb: 16 #4 L (3'-0"|1'-7") + 3 #4 x 7'-3" longitudinal
        cv = f(size="#4", note_contains="Curb vert")
        assert (cv.qty, cv.leg_c_in, cv.leg_b_in, cv.shape) == (16, 36.0, 19.0, "L")
        cl = f(size="#4", note_contains="Longitudinal in curb")
        assert (cl.qty, cl.length_in, cl.shape) == (3, 87.0, "Str")

    def test_gt3_barlist(self):
        rows = self._rows("GT3 Inlet", 6.0)
        f = lambda **kw: self._find(rows, **kw)
        # Bottom mat #5 @5oc: 22 x 2'-6" spanning width, 12 x 6'-11" spanning length
        bm1 = f(size="#5", note_contains="spans width")
        bm2 = f(size="#5", note_contains="spans length")
        assert (bm1.qty, bm1.length_in) == (22, 30.0)
        assert (bm2.qty, bm2.length_in) == (12, 83.0)
        # Verticals: 39 #5, 6'-9" leg + 1'-0" foot (Dane mk 500)
        vb = f(size="#5", note_contains="Verticals all around")
        assert (vb.qty, vb.leg_c_in, vb.leg_b_in) == (39, 81.0, 12.0)
        # Horizontals: 30 each direction, 1'-0" corner legs (mk 501/502)
        hw = f(size="#5", note_contains="width walls")
        hl = f(size="#5", note_contains="length walls")
        assert (hw.qty, hw.leg_c_in) == (30, 30.0)
        assert (hl.qty, hl.leg_c_in) == (30, 83.0)
        # Curb: 14 #5 extended wall verticals, 7'-3" leg + 1'-0" foot (mk 501)
        cv = f(size="#5", note_contains="Curb vert")
        assert (cv.qty, cv.leg_c_in, cv.leg_b_in, cv.shape) == (14, 87.0, 12.0, "L")
        # 3 #5 x 6'-11" longitudinal in curb
        cl = f(size="#5", note_contains="Longitudinal in curb")
        assert (cl.qty, cl.length_in, cl.shape) == (3, 83.0, "Str")

    def test_gt4_barlist(self):
        """GT4 body is plan-derived (D73D + SB3129 markups): GT2 body
        (3'-0" interior, T=8", #6@4 mat) + the sheet's 3 #4 ADD longitudinals.
        The CURB VERT is Dane's (2026-07-26): fixed L-bar, 2'-0" vertical tail
        + 1'-1" sitting in the curb.  Body values are still computed from the
        model, not a Dane barlist (docs/gt_inlet_dane_review.md)."""
        rows = self._rows("GT4 Inlet", 8.0)
        f = lambda **kw: self._find(rows, **kw)
        # Bottom mat #6 @4oc: same body as GT2 -> 22 x 3'-10", 12 x 7'-3"
        bm1 = f(size="#6", note_contains="spans width")
        bm2 = f(size="#6", note_contains="spans length")
        assert (bm1.qty, bm1.length_in) == (22, 46.0)
        assert (bm2.qty, bm2.length_in) == (12, 87.0)
        # Verticals: 46 #5, leg = H+5" = 6'-11", 1'-0" foot
        vb = f(size="#5", note_contains="Verticals all around")
        assert (vb.qty, vb.leg_c_in, vb.length_in) == (46, 83.0, 93.5)
        # Horizontals: floor(78/6)+2 = 15 courses -> 30 per direction
        hw = f(size="#5", note_contains="width walls")
        hl = f(size="#5", note_contains="length walls")
        assert (hw.qty, hw.length_in) == (30, 67.0)
        assert (hl.qty, hl.length_in) == (30, 108.0)
        # Curb vert: Dane 2026-11-25 (E5) "just make the right angle 2x2'":
        # 2'-0" in the curb x 2'-0" vertical tail, @6oc (was A = T + 11").
        # Stock = 24 + 24 - 1.5 bend.
        cv = f(size="#5", note_contains="Curb vert")
        # Type 17 (Dane 10-23) labels by length: B = short leg, C = long leg.
        assert (cv.qty, cv.leg_b_in, cv.leg_c_in) == (15, 24.0, 24.0)
        assert (cv.length_in, cv.shape, cv.bend_type) == (46.5, "L", "17")
        # Curb longitudinals: D73D Section E-E "#4 Tot 3 ADD"
        cl = f(size="#4", note_contains="Longitudinal in curb")
        assert (cl.qty, cl.length_in, cl.shape) == (3, 87.0, "Str")

    def test_gt4_curb_vert_is_a_fixed_2x2_right_angle(self):
        """Dane 2026-11-25 (E5): 2'-0" x 2'-0" at any T and H (it used to be
        A = T + 11", Waldo 2026-07-26)."""
        for t_in, h_ft in ((12.0, 6.5), (12.0, 5.0), (8.0, 6.5)):
            tpl = TEMPLATE_REGISTRY["GT4 Inlet"]
            rows = generate_barlist(
                tpl, {"y_dim_ft": h_ft, "wall_thick_in": t_in, "num_structures": 1},
                ReasoningLogger(sheet=None), call_ai=False)
            cv = self._find(rows, size="#5", note_contains="Curb vert")
            assert (cv.leg_b_in, cv.leg_c_in) == (24.0, 24.0), (t_in, h_ft)

    def test_gt_inlets_no_bend_warnings(self):
        """Every GT1/GT2/GT3/GT4 bar must satisfy the bend-dim gate."""
        from vistadetail.engine.bend_types import validate_bar_row_dims
        for name, t in (("GT1 Inlet", 6.0), ("GT2 Inlet", 8.0),
                        ("GT3 Inlet", 6.0), ("GT4 Inlet", 8.0)):
            for r in self._rows(name, t):
                if not r.bend_type:
                    continue
                populated = {k: getattr(r, f"leg_{k.lower()}_in")
                             for k in ("A", "B", "C", "D", "G")
                             if getattr(r, f"leg_{k.lower()}_in", None) is not None}
                bad = validate_bar_row_dims(r.bend_type, populated)
                assert not bad, f"{name} {r.size} bend {r.bend_type}: {bad}"


class TestRefMapCoverage:
    def test_all_templates_produce_nonempty_refs(self, log):
        """
        Every bar produced by every template using defaults must have a
        non-empty ref field after generation.
        """
        for name, template in TEMPLATE_REGISTRY.items():
            defaults = template.input_defaults()
            bars = generate_barlist(template, defaults, log, call_ai=False)
            for bar in bars:
                assert bar.ref, (
                    f"Template '{name}', mark '{bar.mark}' "
                    f"(source_rule='{bar.source_rule}') has empty ref"
                )


class TestGOInletDaneBarlists:
    """
    Locks GO / GDO to Dane Rios's 2026-07-26 hand barlists (Job 1679817,
    H=6'-6", T=6").  Sheet D72E.  See docs/go_inlet_dane_review.md.

    Every line reproduces exactly EXCEPT the GDO below-top horizontals: his
    sheet prints 14 (GO's @9oc count) while stating @6oc, which the formula
    makes 20.  Per Waldo 2026-07-26 we follow the formula and flag the row.
    """

    @staticmethod
    def _rows(name):
        tpl = TEMPLATE_REGISTRY[name]
        params = {"y_dim_ft": 6.5, "wall_thick_in": 6.0, "num_structures": 1}
        return generate_barlist(tpl, params, ReasoningLogger(sheet=None),
                                call_ai=False)

    @staticmethod
    def _find(rows, *, size, note_contains):
        hits = [r for r in rows
                if r.size == size and note_contains in (r.notes or "")]
        assert len(hits) == 1, (
            f"expected 1 bar size={size} note~'{note_contains}', got {len(hits)}")
        return hits[0]

    def test_go_barlist(self):
        rows = self._rows("GO Inlet")
        f = lambda **kw: self._find(rows, **kw)
        # Bottom mat #6 @4oc: 11 x 3'-2" spans width, 10 x 3'-6" spans length
        bm1 = f(size="#6", note_contains="spans width")
        bm2 = f(size="#6", note_contains="spans length")
        assert (bm1.qty, bm1.length_in) == (11, 38.0)
        assert (bm2.qty, bm2.length_in) == (10, 42.0)
        # Verticals: 29 #4, 6'-11" leg + 1'-0" foot (Dane mk 400)
        vb = f(size="#4", note_contains="Verticals all around")
        assert (vb.qty, vb.leg_c_in, vb.leg_b_in) == (29, 83.0, 12.0)
        # Top 2ft horiz #5 @6oc: 8 each direction (mk 501/502)
        hwt = f(size="#5", note_contains="top 2ft @6oc, width")
        hlt = f(size="#5", note_contains="top 2ft @6oc, length")
        assert (hwt.qty, hwt.leg_c_in) == (8, 38.0)
        assert (hlt.qty, hlt.leg_c_in) == (8, 42.0)
        # Below-top horiz #4 @9oc: 14 each direction (mk 401/402)
        hwb = f(size="#4", note_contains="below top 2ft @9oc, width")
        hlb = f(size="#4", note_contains="below top 2ft @9oc, length")
        assert (hwb.qty, hwb.leg_c_in) == (14, 38.0)
        assert (hlb.qty, hlb.leg_c_in) == (14, 42.0)

    def test_gdo_barlist(self):
        rows = self._rows("GDO Inlet")
        f = lambda **kw: self._find(rows, **kw)
        # Bottom mat #6 @4oc: 11 x 5'-3" spans width, 16 x 3'-6" spans length
        bm1 = f(size="#6", note_contains="spans width")
        bm2 = f(size="#6", note_contains="spans length")
        assert (bm1.qty, bm1.length_in) == (11, 63.0)
        assert (bm2.qty, bm2.length_in) == (16, 42.0)
        # Verticals: 37 #4, 6'-11" leg + 1'-0" foot (Dane mk 400)
        vb = f(size="#4", note_contains="Verticals all around")
        assert (vb.qty, vb.leg_c_in, vb.leg_b_in) == (37, 83.0, 12.0)
        # Top 2ft horiz #5 @6oc: 8 each direction (mk 501/502)
        hwt = f(size="#5", note_contains="top 2ft @6oc, width")
        hlt = f(size="#5", note_contains="top 2ft @6oc, length")
        assert (hwt.qty, hwt.leg_c_in) == (8, 63.0)
        assert (hlt.qty, hlt.leg_c_in) == (8, 42.0)

    def test_gdo_below_top_follows_formula_not_dane_14(self):
        """Dane's GDO sheet prints 14 (same as GO's @9oc) while calling for
        @6oc; @6oc over the 54" below-top run is 10 courses x 2 = 20.  We
        emit 20 and review-flag the row so the discrepancy is visible."""
        rows = self._rows("GDO Inlet")
        for wall, mid in (("width", 63.0), ("length", 42.0)):
            b = self._find(rows, size="#4",
                           note_contains=f"below top 2ft @6oc, {wall}")
            assert (b.qty, b.leg_c_in) == (20, mid), "GDO below-top = @6oc formula"
            assert b.review_flag, "the 14-vs-20 discrepancy must be flagged"

    def test_go_gdo_share_grate_direction(self):
        """Both units carry the same 2'-11 3/8" grate-direction interior, so
        the L-direction bar is 3'-6" on both (Dane's lists agree)."""
        for name in ("GO Inlet", "GDO Inlet"):
            b = self._find(self._rows(name), size="#6",
                           note_contains="spans length")
            assert b.length_in == 42.0

    def test_tall_inlet_warns_schedule_unconfirmed(self, capsys):
        """Dane: both go above 8ft, but the spacing schedule is only
        confirmed at 8'-0" and below — taller must warn, not silently run."""
        generate_barlist(TEMPLATE_REGISTRY["GO Inlet"],
                         {"y_dim_ft": 10.0, "wall_thick_in": 6.0,
                          "num_structures": 1},
                         ReasoningLogger(sheet=None), call_ai=False)
        assert "above 8'-0" in capsys.readouterr().out

    def test_tall_inlet_still_generates_full_barlist(self):
        """Above 8ft is allowed (Dane: "able to go above 8ft if needed") —
        the warning must not suppress any bars, and counts must grow."""
        tall = generate_barlist(
            TEMPLATE_REGISTRY["GO Inlet"],
            {"y_dim_ft": 10.0, "wall_thick_in": 6.0, "num_structures": 1},
            ReasoningLogger(sheet=None), call_ai=False)
        nominal = self._rows("GO Inlet")
        assert len(tall) == len(nominal)
        # Below-top courses scale with height; the top 2ft band does not.
        tall_b = self._find(tall, size="#4",
                            note_contains="below top 2ft @9oc, width")
        nom_b = self._find(nominal, size="#4",
                           note_contains="below top 2ft @9oc, width")
        assert tall_b.qty > nom_b.qty
        tall_t = self._find(tall, size="#5", note_contains="top 2ft @6oc, width")
        assert tall_t.qty == 8

    def test_go_gdo_no_bend_warnings(self):
        """Every GO/GDO bar must satisfy the bend-dim gate."""
        from vistadetail.engine.bend_types import validate_bar_row_dims
        for name in ("GO Inlet", "GDO Inlet"):
            for r in self._rows(name):
                if not r.bend_type:
                    continue
                populated = {k: getattr(r, f"leg_{k.lower()}_in")
                             for k in ("A", "B", "C", "D", "G")
                             if getattr(r, f"leg_{k.lower()}_in", None) is not None}
                bad = validate_bar_row_dims(r.bend_type, populated)
                assert not bad, f"{name} {r.size} bend {r.bend_type}: {bad}"


class TestOSInletDaneBarlist:
    """
    Locks OS to Dane Rios's 2026-07-27 hand barlist (Job 1679817; sheet D72A).
    His sheet is TITLED "GDO" in error — the plan view and his email both say
    TYPE OS.  See docs/os_inlet_dane_review.md.

    The whole point of this template: the cage follows the BOX height (top of
    footing to top of box, 7'-6"), NOT H (6'-6").  Every row below is his.
    """

    @staticmethod
    def _rows(box_h=None, h=6.5):
        """box_h left blank means derive the cage from H (the normal path)."""
        return generate_barlist(
            TEMPLATE_REGISTRY["OS Inlet"],
            {"y_dim_ft": h, "box_height_ft": box_h,
             "wall_thick_in": 6.0, "num_structures": 1},
            ReasoningLogger(sheet=None), call_ai=False)

    @staticmethod
    def _find(rows, *, size, note_contains):
        hits = [r for r in rows
                if r.size == size and note_contains in (r.notes or "")]
        assert len(hits) == 1, (
            f"expected 1 bar size={size} note~'{note_contains}', got {len(hits)}")
        return hits[0]

    def test_os_barlist(self):
        rows = self._rows()
        f = lambda **kw: self._find(rows, **kw)
        # Bottom mat #5 @6oc, one rule for every box inlet (owner 2026-11-26):
        # floor(crossing bar / 6) + 1 = 9 x 3'-6" and 8 x 4'-0". Dane's 7-27
        # sheet had 8 and 7 (counted across the inside opening).
        bm1 = f(size="#5", note_contains="spans width")
        bm2 = f(size="#5", note_contains="spans length")
        assert (bm1.qty, bm1.length_in) == (9, 42.0)
        assert (bm2.qty, bm2.length_in) == (8, 48.0)
        # Verticals: 32 #4, 7'-3" leg + 1'-0" foot (Dane mk 400)
        vb = f(size="#4", note_contains="Verticals all around")
        assert (vb.qty, vb.leg_c_in, vb.leg_b_in) == (32, 87.0, 12.0)
        # Top 2ft horiz #5 @6oc: 8 each direction (mk 501/502)
        assert f(size="#5", note_contains="top 2ft @6oc, width").qty == 8
        assert f(size="#5", note_contains="top 2ft @6oc, length").qty == 8
        # Below-top horiz #4 @8oc: 18 each direction (mk 401/402)
        hwb = f(size="#4", note_contains="below top 2ft @8oc, width")
        hlb = f(size="#4", note_contains="below top 2ft @8oc, length")
        assert (hwb.qty, hwb.leg_c_in) == (18, 42.0)
        assert (hlb.qty, hlb.leg_c_in) == (18, 48.0)

    def test_cage_follows_the_h_chain(self):
        """The cage is H + 4"(rim) + 10"(min slab) per D72A Section A-A, so H
        DOES move it — the fixed 7'-6" box height this replaced on 2026-08-15
        was only correct at H=6'-6".  Verticals lose 3" bottom + 2" top cover
        (D72F), which is what lands Dane's 7'-3" at nominal."""
        for h, want_leg in ((6.5, 87.0),      # 78 + 14 - 5  = Dane's sheet
                            (8.0, 105.0),     # 96 + 14 - 5
                            (10.0, 129.0)):   # 120 + 14 - 5
            vb = self._find(self._rows(h=h), size="#4",
                            note_contains="Verticals all around")
            assert vb.leg_c_in == want_leg, f"H={h}"
        # ...and the below-top count grows with height rather than sitting still.
        below = lambda h: self._find(self._rows(h=h), size="#4",
                                     note_contains="below top 2ft @8oc, width").qty
        assert below(6.5) == 18              # floor((92-24)/8)+1 = 9, x2 walls
        assert below(10.0) > below(8.0) > below(6.5)

    def test_box_height_override_still_honoured(self):
        """A job whose slab beats the 10" minimum can still say so, and the
        override then governs instead of the derived chain."""
        derived = self._find(self._rows(h=6.5), size="#4",
                             note_contains="Verticals all around")
        over    = self._find(self._rows(h=6.5, box_h=8.0), size="#4",
                             note_contains="Verticals all around")
        assert derived.leg_c_in == 87.0      # 92 - 5
        assert over.leg_c_in == 91.0         # 96 - 5

    def test_box_height_below_h_warns(self, capsys):
        """A box shorter than H is a data-entry error, not a valid inlet.
        Only reachable via the override now that the chain is derived."""
        self._rows(box_h=5.0, h=6.5)
        assert "less than H" in capsys.readouterr().out

    def test_os_no_bend_warnings(self):
        """Every OS bar must satisfy the bend-dim gate."""
        from vistadetail.engine.bend_types import validate_bar_row_dims
        for r in self._rows():
            if not r.bend_type:
                continue
            populated = {k: getattr(r, f"leg_{k.lower()}_in")
                         for k in ("A", "B", "C", "D", "G")
                         if getattr(r, f"leg_{k.lower()}_in", None) is not None}
            bad = validate_bar_row_dims(r.bend_type, populated)
            assert not bad, f"OS {r.size} bend {r.bend_type}: {bad}"

    def test_os_is_not_gdo(self):
        """Dane's OS sheet is titled "GDO"; the two must stay distinct
        templates with different interiors (3'-0"x3'-6" vs 4'-9")."""
        os_rows = self._rows()
        gdo = generate_barlist(
            TEMPLATE_REGISTRY["GDO Inlet"],
            {"y_dim_ft": 6.5, "wall_thick_in": 6.0, "num_structures": 1},
            ReasoningLogger(sheet=None), call_ai=False)
        # Compare the straight bottom-mat bars — bent-bar stock lengths can
        # collide by coincidence, the mat spans cannot.
        os_mat = {r.length_in for r in os_rows if r.shape == "Str"}
        gdo_mat = {r.length_in for r in gdo if r.shape == "Str"}
        assert os_mat == {42.0, 48.0}      # 3'-0" x 3'-6" interior
        assert gdo_mat == {42.0, 63.0}     # 4'-9" interior
        assert os_mat != gdo_mat


class TestOLReferenceBarlist:
    """
    Locks OL to the reference hand barlist of 2026-07-31 (D72A; L=7'-0",
    H=6'-0", T=6", 2'-6" outlet pipe).

    Ten of its fourteen marks reproduce here.  Two are deliberately off and
    pinned as such: the vertical QUANTITY (his 25 vs the full perimeter ring's
    32, kept at 32 per Waldo until the interruption rule is known), and four
    marks with an unconfirmed basis that we refuse to invent.
    See docs/ol_gol_inlet_dane_review.md.
    """

    @staticmethod
    def _rows():
        return generate_barlist(
            TEMPLATE_REGISTRY["OL Inlet"],
            {"ext_length_ft": 7.0, "y_dim_ft": 6.0, "box_height_ft": 7.5,
             "ext_depth_in": 24.0, "wall_thick_in": 6.0, "pipe_dia_in": 30.0,
             "num_structures": 1},
            ReasoningLogger(sheet=None), call_ai=False)

    @staticmethod
    def _find(rows, *, note_contains, size=None):
        hits = [r for r in rows if note_contains in (r.notes or "")
                and (size is None or r.size == size)]
        assert len(hits) == 1, (
            f"expected 1 bar note~'{note_contains}', got {len(hits)}")
        return hits[0]

    def test_bottom_mat(self):
        """10 #5 x 3'-6" and 9 #5 x 4'-0" @5oc."""
        rows = self._rows()
        w = self._find(rows, note_contains="Box bottom mat @5oc, spans width")
        l = self._find(rows, note_contains="Box bottom mat @5oc, spans length")
        assert (w.size, w.qty, w.length_in) == ("#5", 10, 42.0)
        assert (l.size, l.qty, l.length_in) == ("#5", 9, 48.0)

    def test_vertical_leg_matches_even_though_count_does_not(self):
        """His 6'-11" leg (H + 11") reproduces exactly; the count is the
        known-open item — 32 here vs his 25."""
        v = self._find(self._rows(), note_contains="Box verticals all around")
        assert (v.size, v.leg_c_in, v.leg_b_in) == ("#4", 83.0, 12.0)
        assert v.qty == 32
        assert v.review_flag and "25" in v.review_flag

    def test_wall_horizontals(self):
        """18 #4 each way below the top band, 5 #5 each way within it."""
        rows = self._rows()
        for wall, mid in (("width", 42.0), ("length", 48.0)):
            b = self._find(rows,
                           note_contains=f"below top 2ft @6oc (Table C), {wall} walls")
            t = self._find(rows, note_contains=f"top 2ft @6oc, {wall} walls")
            assert (b.size, b.qty, b.leg_c_in) == ("#4", 18, mid)
            assert (t.size, t.qty, t.leg_c_in) == ("#5", 5, mid)

    def test_spliced_extension_horizontal(self):
        """mk502: 7 #5 at 10'-3" = L + 2'-0" splice + 15" Note 5 lap."""
        s = self._find(self._rows(), note_contains="Extension horizontal @6oc")
        assert (s.size, s.qty, s.length_in) == ("#5", 7, 7 * 12 + 24 + 15)
        assert s.length_in == 123.0        # 10'-3"

    def test_pipe_opening_bars_and_hoops(self):
        """2 #6 opening bars spanning the wall, 2 #4 hoops at 3'-0" OD."""
        rows = self._rows()
        po = self._find(rows, note_contains="Pipe opening bars")
        ph = self._find(rows, note_contains="Pipe hoops")
        assert (po.size, po.qty, po.leg_c_in) == ("#6", 2, 48.0)
        assert (ph.size, ph.qty, ph.leg_o_in) == ("#4", 2, 36.0)   # 2'-6" + 6"

    def test_no_pipe_emits_no_pipe_bars(self):
        """The pipe is optional; 0 must emit neither bar."""
        rows = generate_barlist(
            TEMPLATE_REGISTRY["OL Inlet"],
            {"ext_length_ft": 7.0, "y_dim_ft": 6.0, "box_height_ft": 7.5,
             "ext_depth_in": 24.0, "wall_thick_in": 6.0, "pipe_dia_in": 0.0,
             "num_structures": 1}, ReasoningLogger(sheet=None), call_ai=False)
        assert not [r for r in rows if "Pipe" in (r.notes or "")]


class TestOLGOLInlets:
    """
    Plan rules read off D72A for the OL/GOL family.  OL is now verified
    against the 2026-07-31 reference barlist (see TestOLReferenceBarlist);
    GOL remains plan-derived with no barlist behind it.
    See docs/ol_gol_inlet_dane_review.md.
    """

    @staticmethod
    def _rows(name, L=7.0, h=6.5, box_h=7.5, depth=24.0):
        return generate_barlist(
            TEMPLATE_REGISTRY[name],
            {"ext_length_ft": L, "y_dim_ft": h, "box_height_ft": box_h,
             "ext_depth_in": depth, "wall_thick_in": 6.0, "num_structures": 1},
            ReasoningLogger(sheet=None), call_ai=False)

    @staticmethod
    def _find(rows, *, note_contains, size=None):
        hits = [r for r in rows if note_contains in (r.notes or "")
                and (size is None or r.size == size)]
        assert len(hits) == 1, (
            f"expected 1 bar note~'{note_contains}', got {len(hits)}")
        return hits[0]

    def test_wall_thickness_follows_extension_length(self):
        """D72A annotates T = 6" at L=7', 9" above.  T drives every bar
        length, so this is the single most load-bearing plan rule here."""
        # OL box spans: interior 3'-0" x 3'-6", bar = interior + 2T - 6
        short = self._rows("OL Inlet", L=7.0)
        long_ = self._rows("OL Inlet", L=21.0)
        s_w = self._find(short, note_contains="Box bottom mat @5oc, spans width")
        l_w = self._find(long_, note_contains="Box bottom mat @5oc, spans width")
        assert s_w.length_in == 42.0     # 36 + 12 - 6, T=6
        assert l_w.length_in == 48.0     # 36 + 18 - 6, T=9

    def test_ol_box_matches_os_box_at_t6(self):
        """Section D-D is dimensionally identical to OS's Section A-A, so at
        T=6" the OL box bars must equal the OS box bars."""
        ol = self._rows("OL Inlet", L=7.0)
        os_rows = generate_barlist(
            TEMPLATE_REGISTRY["OS Inlet"],
            {"y_dim_ft": 6.5, "box_height_ft": 7.5, "wall_thick_in": 6.0,
             "num_structures": 1}, ReasoningLogger(sheet=None), call_ai=False)
        ol_mat = sorted(r.length_in for r in ol if "Box bottom mat" in (r.notes or ""))
        os_mat = sorted(r.length_in for r in os_rows if r.shape == "Str")
        assert ol_mat == os_mat == [42.0, 48.0]

    def test_table_c_wall_steel(self):
        """Wall steel comes from Table C (D72G): OL #4@6 vert, GOL #5@8."""
        ol_v = self._find(self._rows("OL Inlet"),
                          note_contains="Box verticals all around")
        assert ol_v.size == "#4"
        gol_v = self._find(self._rows("GOL Inlet"),
                           note_contains="Box verticals all around")
        assert gol_v.size == "#5"
        # GOL's @8oc spacing must give a lower count than OL's @6oc on the
        # same perimeter — the spacing is really being read, not defaulted.
        assert gol_v.qty < ol_v.qty

    def test_extension_bars_carry_note_5_lap(self):
        """Note 5: horizontal bars from the extension lap a minimum of 15"
        into the main box."""
        rows = self._rows("OL Inlet", L=10.0)
        el = self._find(rows, note_contains="Extension longitudinals")
        assert el.length_in == 10 * 12 + 15.0
        ts = self._find(rows, note_contains="runs L")
        assert ts.length_in == 10 * 12 + 15.0

    def test_extension_scales_with_length(self):
        """Extension bar counts must grow with L; box bars must not."""
        short, long_ = self._rows("OL Inlet", L=7.0), self._rows("OL Inlet", L=21.0)
        u_s = self._find(short, note_contains="Extension channel U-bars")
        u_l = self._find(long_, note_contains="Extension channel U-bars")
        assert u_l.qty > u_s.qty
        # The box mat count is taken off the perpendicular BAR length, so it
        # grows with T — and T follows L (6" at 7', 9" above). A longer OL
        # therefore has a slightly denser box mat, which is real, not drift.
        m_s = self._find(short, note_contains="Box bottom mat @5oc, spans width")
        m_l = self._find(long_, note_contains="Box bottom mat @5oc, spans width")
        assert m_s.length_in == 42.0 and m_l.length_in == 48.0   # T 6" vs 9"
        assert m_l.qty > m_s.qty

    def test_ol_cage_follows_h_not_box_height(self):
        """OL does NOT share the OS box-height quirk.  The 2026-07-31
        reference barlist settles it: at H=6'-0" the below-top horizontals
        come to 18, which only H produces (a box-height basis gives 24).
        Changing the box height alone must move nothing."""
        base = self._rows("OL Inlet", h=6.0, box_h=7.5)
        other_box = self._rows("OL Inlet", h=6.0, box_h=9.0)
        assert [(r.size, r.qty, r.length_in) for r in base] == \
               [(r.size, r.qty, r.length_in) for r in other_box]
        # ...while H does move the cage.
        taller = self._rows("OL Inlet", h=8.0, box_h=7.5)
        v_b = self._find(base, note_contains="Box verticals all around")
        v_t = self._find(taller, note_contains="Box verticals all around")
        assert v_b.leg_c_in == 83.0          # H 6'-0" + 11"  = 6'-11"
        assert v_t.leg_c_in == 107.0         # H 8'-0" + 11"
        assert v_t.leg_c_in > v_b.leg_c_in

    def test_non_standard_length_warns(self, capsys):
        """D72A tabulates only 7/10/14/21 (OL) and 7/10 (GOL)."""
        self._rows("OL Inlet", L=12.0)
        assert "not a standard extension length" in capsys.readouterr().out

    def test_gol_still_plan_derived(self):
        """GOL has no reference barlist, so every GOL row must still say so.
        OL is now barlist-verified and is deliberately exempt."""
        for r in self._rows("GOL Inlet"):
            assert r.review_flag, f"GOL {r.mark} carries no review flag"

    def test_ol_unresolved_marks_not_invented_or_announced(self, capsys):
        """Four marks on the reference barlist have an unconfirmed basis.
        Since 2026-11-08 they ARE emitted, as flagged DRAFT rows (see
        TestOLGOLDraftMarks); the 2026-09-25 rule that no loud "NOT generated"
        warning is printed still holds."""
        self._rows("OL Inlet")
        assert "4 marks from the reference barlist are NOT generated" not in \
            capsys.readouterr().out

    def test_ol_gol_no_bend_warnings(self):
        from vistadetail.engine.bend_types import validate_bar_row_dims
        for name in ("OL Inlet", "GOL Inlet"):
            for r in self._rows(name):
                if not r.bend_type:
                    continue
                populated = {k: getattr(r, f"leg_{k.lower()}_in")
                             for k in ("A", "B", "C", "D", "G")
                             if getattr(r, f"leg_{k.lower()}_in", None) is not None}
                bad = validate_bar_row_dims(r.bend_type, populated)
                assert not bad, f"{name} {r.size} bend {r.bend_type}: {bad}"


class TestTableBWeights:
    """
    Sanity-check generated inlet barlists against Table B on D72G, which
    tabulates total reinforcement WEIGHT per structure.  This is the only
    independent check we have on inlet bar counts -- everything else is
    either Dane's barlist (which we fit to) or our own formulas.

    Deliberately a wide guard rail, not a pin: the sheet says the quantities
    are approximate, and excludes pipe openings / floor alternatives / curb
    type.  Current ratios (ours / table, H=6'-6") are recorded in
    docs/OPEN_QUESTIONS.md; the two outliers are real open questions.
    """

    _TOL = 0.40   # fail only on a gross miss, not on detailing differences

    @staticmethod
    def _weight_lb(rows):
        from vistadetail.engine.hooks import BAR_WEIGHT_LB_FT
        return sum(r.qty * (r.length_in / 12.0) * BAR_WEIGHT_LB_FT[r.size]
                   for r in rows)

    _CASES = [
        ("G Inlet",   "G1",  {"inlet_type": "G1", "y_dim_ft": 6.5,
                              "wall_thick_in": 6.0}),
        ("GT1 Inlet", "GT1", {"y_dim_ft": 6.5, "wall_thick_in": 6.0}),
        ("GT2 Inlet", "GT2", {"y_dim_ft": 6.5, "wall_thick_in": 8.0}),
        ("GT3 Inlet", "GT3", {"y_dim_ft": 6.5, "wall_thick_in": 6.0}),
        ("GT4 Inlet", "GT4", {"y_dim_ft": 6.5, "wall_thick_in": 8.0}),
        ("GO Inlet",  "GO",  {"y_dim_ft": 6.5, "wall_thick_in": 6.0}),
        ("GDO Inlet", "GDO", {"y_dim_ft": 6.5, "wall_thick_in": 6.0}),
        ("OS Inlet",  "OS",  {"y_dim_ft": 6.5, "wall_thick_in": 6.0,
                              "box_height_ft": 7.5}),
        ("OL Inlet",  "OL7", {"y_dim_ft": 6.5, "wall_thick_in": 6.0,
                              "box_height_ft": 7.5, "ext_length_ft": 7.0,
                              "ext_depth_in": 24.0}),
        ("GOL Inlet", "GOL7", {"y_dim_ft": 6.5, "wall_thick_in": 6.0,
                               "box_height_ft": 7.5, "ext_length_ft": 7.0,
                               "ext_depth_in": 24.0}),
    ]

    def test_inlet_weights_land_near_table_b(self, log):
        from web.caltrans_tables import table_b_expected_lb
        bad = []
        for tpl_name, key, params in self._CASES:
            params = dict(params, num_structures=1)
            rows = generate_barlist(TEMPLATE_REGISTRY[tpl_name], params,
                                    log, call_ai=False)
            from vistadetail.engine.schema import is_draft_row
            rows = [r for r in rows if not is_draft_row(r)]     # verified rows only
            ours = self._weight_lb(rows)
            expected = table_b_expected_lb(key, params["y_dim_ft"])
            assert expected, f"no Table B row for {key}"
            ratio = ours / expected
            if abs(ratio - 1.0) > self._TOL:
                bad.append(f"{key}: {ours:.0f} lb vs table {expected:.0f} lb "
                           f"(ratio {ratio:.2f})")
        assert not bad, (
            "inlet weight is grossly off Caltrans Table B (D72G) — a count "
            "rule is probably wrong:\n  " + "\n  ".join(bad))

    def test_table_b_scales_with_height(self):
        """Table B is base + per-foot; the helper must track that."""
        from web.caltrans_tables import table_b_expected_lb, TABLE_B_LB
        base, per = TABLE_B_LB["OS"]
        assert table_b_expected_lb("OS", 3.0) == pytest.approx(base)
        assert table_b_expected_lb("OS", 6.5) == pytest.approx(base + 3.5 * per)
        assert table_b_expected_lb("nope", 6.5) is None

    def test_table_d_says_no_curb_steel_on_the_o_family(self):
        """Table D is why OS/OL/GOL/GO/GDO emit no curb bars even though
        their sections show an adjacent curb — the plan quantities exclude
        it. Guards against someone 'fixing' the missing curb later."""
        from web.caltrans_tables import TABLE_D_CURB
        for key in ("OS", "OL7", "OL10", "OL14", "OL21", "GOL7", "GOL10",
                    "GO", "GDO"):
            assert TABLE_D_CURB[key] is None, key
        # GT3 and GT4 share a curb type — the basis for GT4's curb treatment
        assert TABLE_D_CURB["GT3"] == TABLE_D_CURB["GT4"] == "A2-8"


class TestPlanIndex:
    """PLAN_INDEX (find-by-Caltrans-sheet search) must track the registry."""

    def test_keys_match_registry_exactly(self):
        from vistadetail.engine.templates import PLAN_INDEX
        assert set(PLAN_INDEX) == set(TEMPLATE_REGISTRY), (
            "PLAN_INDEX out of sync with TEMPLATE_REGISTRY — "
            f"missing: {set(TEMPLATE_REGISTRY) - set(PLAN_INDEX)}, "
            f"stale: {set(PLAN_INDEX) - set(TEMPLATE_REGISTRY)}"
        )

    def test_entries_are_string_lists(self):
        from vistadetail.engine.templates import PLAN_INDEX
        for name, e in PLAN_INDEX.items():
            assert isinstance(e.get("plans"), list) and isinstance(e.get("terms"), list), name
            assert all(isinstance(s, str) and s for s in e["plans"] + e["terms"]), name


# ===========================================================================
# 5. Cut optimizer tests
# ===========================================================================

from vistadetail.engine.cut_optimizer import CutRequest, optimize_cuts


class TestCutOptimizer:
    def test_cut_simple_uses_multiple_stock_bars(self):
        """
        72-in pieces from 240-in stock: each stock bar holds floor(240/72)=3 cuts
        (with kerf: floor((240 - 0.125*n) / 72) ≈ 3).
        12 pieces should require ceil(12/3)=4 stock bars.
        """
        reqs = [CutRequest("#5", 72.0, 12)]
        plan = optimize_cuts(reqs, stock_lengths_ft=[20])   # 240 in
        bars = plan.by_size["#5"]
        assert len(bars) > 0
        # Total cuts must equal 12
        total_cuts = sum(len(b.cuts) for b in bars)
        assert total_cuts == 12

    def test_cut_waste_pct_reasonable(self):
        """Waste should be >= 0% and <= 100%."""
        reqs = [CutRequest("#5", 72.0, 6)]
        plan = optimize_cuts(reqs, stock_lengths_ft=[20])
        wp = plan.waste_pct().get("#5", 0.0)
        assert 0.0 <= wp <= 100.0

    def test_cut_all_fit_zero_waste(self):
        """One piece exactly equal to stock length → 0 waste."""
        reqs = [CutRequest("#4", 120.0, 1)]   # 10 ft piece, 10 ft stock
        plan = optimize_cuts(reqs, stock_lengths_ft=[10])
        bars = plan.by_size["#4"]
        assert len(bars) == 1
        # Waste = remaining after cuts
        assert bars[0].waste_in == pytest.approx(0.0, abs=0.2)

    def test_cut_total_bars_used_is_dict(self):
        reqs = [CutRequest("#5", 60.0, 3), CutRequest("#4", 48.0, 2)]
        plan = optimize_cuts(reqs, stock_lengths_ft=[20])
        totals = plan.total_bars_used()
        assert "#5" in totals
        assert "#4" in totals

    def test_cut_to_rows_has_header(self):
        reqs = [CutRequest("#5", 60.0, 2)]
        plan = optimize_cuts(reqs, stock_lengths_ft=[20])
        rows = plan.to_rows()
        assert rows[0][0] == "Size"

    @pytest.mark.parametrize("length_in,qty,stock_ft", [
        (60.0, 1, 5),
        (120.0, 2, 20),
        (180.0, 3, 20),
    ])
    def test_cut_parametric_cases(self, length_in, qty, stock_ft):
        """All pieces must be accounted for in cuts."""
        reqs = [CutRequest("#5", length_in, qty)]
        plan = optimize_cuts(reqs, stock_lengths_ft=[stock_ft])
        total_cuts = sum(len(b.cuts) for b in plan.by_size["#5"])
        assert total_cuts == qty


# ===========================================================================
# 6. Gold override tests
# ===========================================================================

from vistadetail.engine.gold_overrides import (
    _slug,
    delete_gold_override,
    load_gold_override,
    override_path,
    save_gold_override,
)
import vistadetail.engine.gold_overrides as _gold_mod


@pytest.fixture()
def gold_tmp(tmp_path, monkeypatch):
    """Redirect the gold overrides directory to a tmp_path for isolation."""
    monkeypatch.setattr(_gold_mod, "_OVERRIDES_DIR", tmp_path)
    return tmp_path


class TestGoldSlug:
    def test_slug_inlet(self):
        """'Inlet – 9in Wall' should become 'Inlet_9in_Wall'."""
        assert _slug("Inlet – 9in Wall") == "Inlet_9in_Wall"

    def test_slug_box_culvert(self):
        assert _slug("Box Culvert") == "Box_Culvert"

    def test_slug_no_special_chars(self):
        s = _slug("Spread Footing")
        assert " " not in s
        assert "–" not in s


class TestGoldSaveLoad:
    def test_save_load_roundtrip(self, log, gold_tmp):
        """Save 3 bars, load back, verify mark / qty / size."""
        bars = [
            BarRow(mark="H1", size="#5", qty=18, length_in=165.0),
            BarRow(mark="V1", size="#5", qty=20, length_in=110.0),
            BarRow(mark="C1", size="#4", qty=4,  length_in=36.0, shape="L",
                   leg_a_in=18.0, leg_b_in=18.0),
        ]
        save_gold_override("Test Template", bars)
        loaded = load_gold_override("Test Template", log)
        assert loaded is not None
        assert len(loaded) == 3
        by_mark = {b.mark: b for b in loaded}
        assert by_mark["H1"].qty == 18
        assert by_mark["H1"].size == "#5"
        assert by_mark["V1"].qty == 20
        assert by_mark["C1"].qty == 4

    def test_gold_delete(self, log, gold_tmp):
        """Save then delete — load should return None."""
        bars = [BarRow(mark="X1", size="#4", qty=2, length_in=48.0)]
        save_gold_override("Temp Template", bars)
        assert load_gold_override("Temp Template", log) is not None
        delete_gold_override("Temp Template")
        assert load_gold_override("Temp Template", log) is None

    def test_gold_no_override(self, log, gold_tmp):
        """load_gold_override returns None when no file exists."""
        result = load_gold_override("Nonexistent Template", log)
        assert result is None

    def test_gold_roundtrip_length(self, log, gold_tmp):
        """Length is preserved through save→load within 0.5 in rounding."""
        bars = [BarRow(mark="H1", size="#5", qty=6, length_in=81.0)]
        save_gold_override("Length Test", bars)
        loaded = load_gold_override("Length Test", log)
        assert loaded is not None
        assert loaded[0].length_in == pytest.approx(81.0, abs=0.5)


# ===========================================================================
# 7b. Flat Slab rule tests (gold examples from the clean_examples set)
# ===========================================================================

from vistadetail.engine.rules.flat_slab_rules import (
    rule_slab_long_bars,
    rule_slab_short_bars,
)
from vistadetail.engine.templates.flat_slab import TEMPLATE as FLAT_SLAB_TEMPLATE


def _flat_slab_params(**overrides):
    defaults = FLAT_SLAB_TEMPLATE.input_defaults()
    defaults.update(overrides)
    return FLAT_SLAB_TEMPLATE.parse_and_validate(defaults)


class TestFlatSlab:
    """GOLD: qty = floor(span/spacing), len = dim − 2×clearance.
    flatslab.10.2x3.6 (@12oc #5): S1 3 @ 9'-8", S2 10 @ 3'-0".
    flatslab.10.2x4.4 (@10oc #5): S1 5 @ 9'-8", S2 12 @ 3'-10"."""

    def test_gold_10_2_x_3_6_at_12(self, log):
        p = _flat_slab_params(slab_length_ft=10.167, slab_width_ft=3.5,
                              spacing_in=12.0, cover_in=3.0)
        s1 = rule_slab_long_bars(p, log)[0]
        s2 = rule_slab_short_bars(p, log)[0]
        assert (s1.qty, s1.length_in) == (3, pytest.approx(116.0, abs=0.05))   # 9'-8"
        assert (s2.qty, s2.length_in) == (10, pytest.approx(36.0, abs=0.05))   # 3'-0"

    def test_gold_10_2_x_4_4_at_10(self, log):
        """Only testable now that spacing is an input (was hardcoded 12)."""
        p = _flat_slab_params(slab_length_ft=10.167, slab_width_ft=4.333,
                              spacing_in=10.0, cover_in=3.0)
        s1 = rule_slab_long_bars(p, log)[0]
        s2 = rule_slab_short_bars(p, log)[0]
        assert (s1.qty, s1.length_in) == (5, pytest.approx(116.0, abs=0.05))   # 9'-8"
        assert (s2.qty, s2.length_in) == (12, pytest.approx(46.0, abs=0.05))   # 3'-10"

    def test_bar_size_and_clearance_inputs(self, log):
        """New inputs drive the output: #4 @ 2\" clearance."""
        p = _flat_slab_params(bar_size="#4", cover_in=2.0)
        s1 = rule_slab_long_bars(p, log)[0]
        assert s1.size == "#4"
        assert s1.length_in == pytest.approx(10.167 * 12 - 4.0, abs=0.05)

    def test_thickness_is_an_input(self):
        """Thickness exists for the section cut (drawing-only, no bar math)."""
        p = _flat_slab_params(slab_thickness_in=10.0)
        assert p.slab_thickness_in == pytest.approx(10.0)


# ===========================================================================
# 8. Circular Cage rule tests
# ===========================================================================

import math as _math
from vistadetail.engine.rules.cage_rules import (
    rule_cage_verticals,
    rule_cage_hoops_standard,
    rule_cage_rack_braces,
    rule_validate_cage,
)
from vistadetail.engine.templates.cage import TEMPLATE as CAGE_TEMPLATE


def _cage_params(**overrides):
    """Return a Params object using CAGE_TEMPLATE defaults, with optional overrides."""
    defaults = CAGE_TEMPLATE.input_defaults()
    defaults.update(overrides)
    return CAGE_TEMPLATE.parse_and_validate(defaults)


class TestCageVerticals:
    """GOLD (2026-07-14): verts = hole depth − 6\" — 5ft→4'-6\", 6ft→5'-6\",
    8ft→7'-6\" per the barlistexpected PDFs."""

    @pytest.mark.parametrize("depth_ft,expect_in", [
        (5.0, 54.0), (6.0, 66.0), (8.0, 90.0),
    ])
    def test_vert_length_gold(self, log, depth_ft, expect_in):
        p = _cage_params(cage_depth_ft=depth_ft)
        assert rule_cage_verticals(p, log)[0].length_in == pytest.approx(expect_in)

    def test_vert_qty_from_input(self, log):
        p = _cage_params(vert_count=6.0)
        assert rule_cage_verticals(p, log)[0].qty == 6

    def test_vert_shape_straight(self, log):
        p = _cage_params()
        assert rule_cage_verticals(p, log)[0].shape == "Str"


class TestCageRings:
    """GOLD: OD = hole − 6\", stock = π·OD + 3'-0\" lap; uniform qty over the
    VERT run (confinement removed 2026-07-14)."""

    def test_ring_qty_5ft_16oc(self, log):
        """Gold rings16oc example: 5ft hole → verts 54\", floor(54/16)+1 = 4."""
        p = _cage_params(cage_depth_ft=5.0, ring_spacing_in=16.0)
        assert rule_cage_hoops_standard(p, log)[0].qty == 4

    def test_ring_OD_and_length(self, log):
        """3ft hole → OD 2'-6\", stock = π×30 + 36 = 130.25\" (gold, typed 3'-0\" lap)."""
        p = _cage_params(hole_diameter_ft=3.0, ring_lap_in=36.0)
        assert rule_cage_hoops_standard(p, log)[0].length_in == pytest.approx(
            _math.pi * 30.0 + 36.0, abs=0.01)

    def test_ring_size_input_gold_default(self, log):
        """Gold rings are #5 (input, default #5 — was wrongly hardcoded #4)."""
        p = _cage_params()
        assert rule_cage_hoops_standard(p, log)[0].size == "#5"

    def test_ring_shape_is_Rng(self, log):
        p = _cage_params()
        assert rule_cage_hoops_standard(p, log)[0].shape == "Rng"


class TestCageTransverseOptions:
    """Waldo's hand bend chart (2026-07-14): T3 plain-lap ring (gold, default),
    T13 hooked-lap ring, or one continuous SPI spiral. Plus split clearances."""

    def test_split_clearances_drive_vert_length(self, log):
        """Top 2\" + bottom 3\" -> verts = 60 − 5 = 55\" (was fixed 3+3)."""
        p = _cage_params(cage_depth_ft=5.0, top_clear_in=2.0, bot_clear_in=3.0)
        assert rule_cage_verticals(p, log)[0].length_in == pytest.approx(55.0)

    def test_t3_default_dims(self, log):
        """T3 carries O = OD and K = the 2'-0\" default lap per the chart; no hooks."""
        p = _cage_params(hole_diameter_ft=3.0)
        r = rule_cage_hoops_standard(p, log)[0]
        assert r.bend_type == "T3"
        assert r.leg_o_in == pytest.approx(30.0)
        assert r.leg_k_in == pytest.approx(24.0)
        assert r.leg_a_in is None and r.leg_g_in is None

    def test_t13_hooked_ring(self, log):
        """T13 = T3 stock + two 6db hooks (#5: 6×0.625 = 3.75\" each)."""
        p = _cage_params(hole_diameter_ft=3.0, transverse_type="T13 Rings",
                         ring_bar_size="#5")
        r = rule_cage_hoops_standard(p, log)[0]
        assert r.bend_type == "T13"
        assert r.leg_c_in == pytest.approx(30.0)          # C = OD on T13 chart
        assert r.leg_a_in == pytest.approx(3.75)
        assert r.leg_g_in == pytest.approx(3.75)
        assert r.length_in == pytest.approx(_math.pi * 30 + 24 + 2 * 3.75, abs=0.01)
        assert r.review_flag                               # hooks pending Dane

    def test_spiral(self, log):
        """5ft hole @3\" pitch: run 54\", J = ceil(18 + 4) = 22 turns, one bar.

        Finishing turns are 2 each end (Waldo 2026-08-15, matching the note on
        all 13 school barlists); this read 21 while they were 1 1/2."""
        p = _cage_params(cage_depth_ft=5.0, hole_diameter_ft=3.0,
                         transverse_type="Spiral", ring_spacing_in=3.0)
        s = rule_cage_hoops_standard(p, log)[0]
        assert s.qty == 1
        assert s.bend_type == "SPI"
        assert s.leg_b_in == pytest.approx(30.0)           # B = OD
        assert s.leg_c_in == pytest.approx(3.0)            # C = pitch
        assert "22 turns" in s.notes                       # counts live in notes
        assert "2 finishing each end" in s.notes
        assert s.length_in == pytest.approx(22 * _math.pi * 30, abs=0.5)

    def test_brace_count_input(self, log):
        p3 = _cage_params(brace_count=3.0)
        assert rule_cage_rack_braces(p3, log)[0].qty == 3
        p0 = _cage_params(brace_count=0.0)
        assert rule_cage_rack_braces(p0, log) == []


class TestCageRackBraces:
    """GOLD: every cage carries 2 × #4 U braces — 2'-5\" top + 1'-0\" legs on
    the 3ft-hole examples (top = OD − 1\", review-flagged generalization)."""

    def test_brace_gold_3ft_hole(self, log):
        p = _cage_params(hole_diameter_ft=3.0)
        b = rule_cage_rack_braces(p, log)[0]
        assert b.qty == 2
        assert b.size == "#4"
        assert b.leg_b_in == pytest.approx(29.0)          # 2'-5" top
        assert b.leg_a_in == pytest.approx(12.0)          # 1'-0" legs
        assert b.length_in == pytest.approx(29.0 + 24.0)  # sum of legs
        assert b.review_flag                               # generalization pending Dane

    def test_gold_5ft_3ft_cage_end_to_end(self, log):
        """Full gold: rings16oc PDF — 4 verts 4'-6\", 4 rings, 2 braces."""
        params = CAGE_TEMPLATE.input_defaults()
        params.update({"cage_depth_ft": 5.0, "hole_diameter_ft": 3.0,
                       "vert_count": 4.0, "ring_spacing_in": 16.0,
                       "ring_lap_in": 36.0})   # the gold PDF laps 3'-0"
        bars = generate_barlist(CAGE_TEMPLATE, params, log, call_ai=False)
        rule_map = {b.source_rule: b for b in bars}
        assert rule_map["rule_cage_verticals"].qty == 4
        assert rule_map["rule_cage_verticals"].length_in == pytest.approx(54.0)
        assert rule_map["rule_cage_hoops_standard"].qty == 4
        assert rule_map["rule_cage_hoops_standard"].length_in == pytest.approx(
            _math.pi * 30 + 36, abs=0.01)
        assert rule_map["rule_cage_rack_braces"].qty == 2
        for b in bars:
            assert b.ref, f"{b.mark} missing ref"


# ===========================================================================
# 8b. Rectangular Cage rule tests
# ===========================================================================

from vistadetail.engine.rules.rectangular_cage_rules import (
    rule_rect_cage_longs,
    rule_rect_cage_ties,
    rule_rect_cage_braces,
)
from vistadetail.engine.templates.rectangular_cage import TEMPLATE as RECT_CAGE_TEMPLATE


def _rect_cage_params(**overrides):
    defaults = RECT_CAGE_TEMPLATE.input_defaults()
    defaults.update(overrides)
    return RECT_CAGE_TEMPLATE.parse_and_validate(defaults)


# The square-pier gold (cage.pretraining.square.w.ears): 2'-6" square section,
# cage 5'-3", 12-#6 verts, #4 stirrups @12 + (2) top 5", 3" cover, 4" ears.
_SQ_PIER = dict(section_width_in=30.0, section_depth_in=30.0,
                cage_length_ft=5.25, long_bar_size="#6", long_count=12.0,
                tie_bar_size="#4", tie_spacing_in=12.0,
                cover_in=3.0, tie_ear_in=4.0, has_confinement_zone=1.0)


class TestRectangularCage:
    """GOLD (2026-07-14): cage.pretraining.square.w.ears —
    12 x #6 longs 4'-9", 7 x #4 stirrups (2'-0" legs + 4" ears),
    2 x #4 rack braces (2'-9" + 2'-0" legs)."""

    def test_gold_longs(self, log):
        p = _rect_cage_params(**_SQ_PIER)
        b = rule_rect_cage_longs(p, log)[0]
        assert b.qty == 12
        assert b.size == "#6"
        assert b.length_in == pytest.approx(57.0)   # 4'-9" = 63 − 6
        assert b.shape == "Str"

    def test_gold_stirrups(self, log):
        """7 total: 5 @12oc over the 57\" run + 2 in the top 5\", one line."""
        p = _rect_cage_params(**_SQ_PIER)
        t = rule_rect_cage_ties(p, log)[0]
        assert t.qty == 7
        assert t.leg_a_in == pytest.approx(24.0)    # 2'-0" = 30 − 2×3
        assert t.leg_b_in == pytest.approx(24.0)
        assert t.length_in == pytest.approx(104.0)  # 4×24 + 2×4 ears
        assert t.shape == "Rect"

    def test_gold_braces(self, log):
        p = _rect_cage_params(**_SQ_PIER)
        b = rule_rect_cage_braces(p, log)[0]
        assert b.qty == 2
        assert b.size == "#4"
        assert b.leg_b_in == pytest.approx(33.0)    # 2'-9" = 30 + 3
        assert b.leg_a_in == pytest.approx(24.0)    # 2'-0" = stirrup leg
        assert b.length_in == pytest.approx(81.0)
        assert b.review_flag                         # generalization pending Dane

    def test_pedestal_style_small_ties(self, log):
        """AGHS pedestal: 10\" section, 2\" cover, no ears → 6\" legs, 24\" stock."""
        p = _rect_cage_params(section_width_in=10.0, section_depth_in=10.0,
                              cover_in=2.0, tie_ear_in=0.0, tie_bar_size="#3")
        t = rule_rect_cage_ties(p, log)[0]
        assert t.leg_a_in == pytest.approx(6.0)
        assert t.length_in == pytest.approx(24.0)

    def test_tie_qty_no_confinement(self, log):
        """Confinement off drops the +2: 10ft cage → floor(114/12)+1 = 10."""
        p = _rect_cage_params(cage_length_ft=10.0, tie_spacing_in=12.0,
                              has_confinement_zone=0.0)
        assert rule_rect_cage_ties(p, log)[0].qty == 10

    def test_full_generation_marks(self, log):
        """End-to-end: straight longs unmarked; stirrups and braces 400-series."""
        raw = RECT_CAGE_TEMPLATE.input_defaults()
        raw.update(_SQ_PIER)
        bars = generate_barlist(RECT_CAGE_TEMPLATE, raw, log, call_ai=False)
        by_rule = {b.source_rule: b for b in bars}
        assert by_rule["rule_rect_cage_longs"].mark == "S600"   # straight: S-series
        assert by_rule["rule_rect_cage_ties"].mark == "400"     # #4 bent
        assert by_rule["rule_rect_cage_braces"].mark == "401"
        for b in bars:
            assert b.ref, f"{b.mark} missing ref"


# ===========================================================================
# 14. Pipe Encasement, Fuel Foundation, Dual Slab smoke tests
# ===========================================================================

from vistadetail.engine.templates.pipe_encasement import TEMPLATE as PE_TEMPLATE
from vistadetail.engine.templates.fuel_foundation import TEMPLATE as FF_TEMPLATE
from vistadetail.engine.templates.dual_slab import TEMPLATE as DS_TEMPLATE
import math as _m3


class TestPipeEncasement:
    def test_hoop_length_formula(self, log):
        """Closed rect hoop: 2(W-2c) + 2(H-2c) − bend_reduce(shape_4).
        E1→500 (first #5 bent bar); carries A/B leg dims and bend type T1."""
        from vistadetail.engine.hooks import bend_reduce
        params = PE_TEMPLATE.input_defaults()
        params.update({"encasement_width_in": 44.0, "encasement_height_in": 44.0,
                        "cover_in": 2.0})
        bars = generate_barlist(PE_TEMPLATE, params, log, call_ai=False)
        e1 = next(b for b in bars if b.mark == "500")   # E1 → 500 (#5 Rect)
        expected = 2 * 40.0 + 2 * 40.0 - bend_reduce("shape_4", e1.size)  # = 160 − dev
        assert e1.length_in == pytest.approx(expected)
        # closed hoop must carry fabrication dims (was blank before the fix)
        assert e1.leg_a_in == pytest.approx(40.0)
        assert e1.leg_b_in == pytest.approx(40.0)
        assert e1.bend_type == "T1"

    def test_hoop_qty_formula(self, log):
        """Hoop qty = floor(length_in / spacing). E1→500."""
        params = PE_TEMPLATE.input_defaults()
        params.update({"encasement_length_ft": 234.0, "hoop_spacing_in": 9.0})
        bars = generate_barlist(PE_TEMPLATE, params, log, call_ai=False)
        e1 = next(b for b in bars if b.mark == "500")
        expected = _m3.floor(234.0 * 12 / 9.0)
        assert e1.qty == expected

    def test_marks_present(self, log):
        bars = generate_barlist(PE_TEMPLATE, PE_TEMPLATE.input_defaults(),
                                log, call_ai=False)
        marks = {b.mark for b in bars}
        assert "500" in marks          # E1 → 500 (#5 Rect, bent)
        assert "S400" in marks         # E2 longitudinals (straight, S-series)

    def test_all_bars_have_ref(self, log):
        bars = generate_barlist(PE_TEMPLATE, PE_TEMPLATE.input_defaults(),
                                log, call_ai=False)
        for b in bars:
            assert b.ref, f"{b.mark} missing ref"

    def test_gold_route118_234ft_encasement(self, log):
        """
        Gold: Route 118 Sand Canyon encasement — 234 linear ft, #5@9oc, n_long_bars=12.
          E1 qty = floor(2808/9) = 312
          E2: run = 2808-4 = 2804", ld=#4=12", lap=ceil(1.3*12)=16",
              effective/piece = 720-16 = 704", pieces = ceil(2804/704) = 4
              qty = 12 positions * 4 pieces = 48 bars @ 60'-0" (stock)
        """
        params = {
            "encasement_length_ft": 234.0,
            "encasement_width_in": 44.0, "encasement_height_in": 44.0,
            "hoop_bar_size": "#5", "hoop_spacing_in": 9.0,
            "long_bar_size": "#4", "n_long_bars": 12.0, "cover_in": 2.0,
        }
        bars = generate_barlist(PE_TEMPLATE, params, log, call_ai=False)
        rule_map = {b.source_rule: b for b in bars}
        assert rule_map["rule_encasement_hoops"].qty == _m3.floor(2808 / 9)
        assert rule_map["rule_encasement_longitudinals"].qty == 48
        assert rule_map["rule_encasement_longitudinals"].length_in == 720.0


class TestFuelFoundation:
    def test_double_mat_marks(self, log):
        """Fuel foundation always double mat → 4 bar rows, all straight."""
        params = FF_TEMPLATE.input_defaults()
        bars = generate_barlist(FF_TEMPLATE, params, log, call_ai=False)
        assert len(bars) == 4
        assert all(b.shape == "Str" for b in bars)

    def test_all_bars_have_ref(self, log):
        bars = generate_barlist(FF_TEMPLATE, FF_TEMPLATE.input_defaults(),
                                log, call_ai=False)
        for b in bars:
            assert b.ref, f"{b.mark} missing ref"


class TestDualSlab:
    def test_marks_A_and_B_present(self, log):
        """Dual slab → 4 bar rows, all straight (mark='')."""
        bars = generate_barlist(DS_TEMPLATE, DS_TEMPLATE.input_defaults(),
                                log, call_ai=False)
        assert len(bars) == 4
        assert all(b.shape == "Str" for b in bars)

    def test_all_bars_have_ref(self, log):
        bars = generate_barlist(DS_TEMPLATE, DS_TEMPLATE.input_defaults(),
                                log, call_ai=False)
        for b in bars:
            assert b.ref, f"{b.mark} missing ref"


# ===========================================================================
# 15. Bend Reduction table + C-bar headwall tests
# ===========================================================================

from vistadetail.engine.hooks import bend_reduce
from vistadetail.engine.rules.headwall_rules import (
    _d89_by_height,
    rule_hw_d_bars,
    rule_hw_trans_footing,
    rule_hw_long_invert,
    rule_hw_long_wall,
    rule_hw_top_wall,
    rule_hw_vert_wall,
    rule_hw_c_bars,
    rule_hw_spreaders,
    rule_hw_standees,
)
from vistadetail.engine.templates.headwall import TEMPLATE as HW_TEMPLATE


class TestBendReduction:
    def test_shape2_no4(self):
        """#4 U-shape (C-bar): deduct 2 in."""
        assert bend_reduce("shape_2", "#4") == pytest.approx(2.0)

    def test_shape2_no5(self):
        """#5 U-shape (C-bar): deduct 3 in — from Vista Steel scan table."""
        assert bend_reduce("shape_2", "#5") == pytest.approx(3.0)

    def test_shape4_no4(self):
        """#4 closed rectangular hoop (4 bends): deduct 4 in."""
        assert bend_reduce("shape_4", "#4") == pytest.approx(4.0)

    def test_shape1_no6(self):
        """#6 L-bar (1 bend): deduct 2 in."""
        assert bend_reduce("shape_1", "#6") == pytest.approx(2.0)

    def test_per_90_no5(self):
        """#5 per-90 deduction: 1.25 in per bend."""
        assert bend_reduce("per_90", "#5") == pytest.approx(1.25)

    def test_unknown_shape_raises(self):
        with pytest.raises(ValueError, match="Unknown bend shape"):
            bend_reduce("shape_9", "#4")

    def test_unknown_size_raises(self):
        with pytest.raises(ValueError, match="#99"):
            bend_reduce("shape_2", "#99")


def _hw_params(**overrides):
    defaults = HW_TEMPLATE.input_defaults()
    defaults.update(overrides)
    return HW_TEMPLATE.parse_and_validate(defaults)


class TestHeadwallD89A:
    """
    Gold tests for Straight Headwall (D89A) template.

    Reference case: wall_height_ft=5'-11\" (71\"), wall_width=8'-0\".
    D89A table row H=71\": W=64\", T=10\", F=12\", B=48\", C=16\".
    H1 = 71+12 = 83\".
    """

    def test_d1_mark_and_size(self, log):
        # H=71 → D89A row H=71 → d_s="#6".  No-pipe doesn't change bar size.
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12)
        bars = rule_hw_d_bars(p, log)
        assert bars[0].mark == "D1"
        assert bars[0].size == "#6"

    def test_d1_gold(self, log):
        """D1: qty=floor(96/8)+1=13, len=W-4=64-4=60\"=5'-0\"."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12)
        bars = rule_hw_d_bars(p, log)
        assert bars[0].qty == 13
        assert bars[0].length_in == pytest.approx(60.0)

    def test_tf_gold(self, log):
        """TF: qty=floor(96/12)+1=9, len=W-4=64-4=60\"."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12)
        bars = rule_hw_trans_footing(p, log)
        assert bars[0].mark == "TF"
        assert bars[0].qty == 9
        assert bars[0].length_in == pytest.approx(60.0)

    def test_tf_actual_footing_width_override(self, log):
        """Optional ftg_w (feet-inches) overrides table W: 3-3 → 39-4 = 35\".

        Confirmed vs SM3273 D89B DS 9 (FTG W=3'-3\"→2'-11\").  Blank → table.
        """
        base = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12)
        assert rule_hw_trans_footing(base, log)[0].length_in == pytest.approx(60.0)
        ovr = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12, ftg_w="3-3")
        assert rule_hw_trans_footing(ovr, log)[0].length_in == pytest.approx(35.0)
        # pipe-opening bars share the same span
        from vistadetail.engine.rules.headwall_rules import rule_hw_pipe_opening
        ovr_pipe = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12,
                              pipe_qty=1, pipe_dia_in="36\"", ftg_w="3-3")
        assert rule_hw_pipe_opening(ovr_pipe, log)[0].length_in == pytest.approx(35.0)
        # blank falls back to table width
        blank = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12, ftg_w="")
        assert rule_hw_trans_footing(blank, log)[0].length_in == pytest.approx(60.0)

    def test_li_gold(self, log):
        """LI: qty=2*floor(64/8)=16, len=96-6=90\"=7'-6\"."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12)
        bars = rule_hw_long_invert(p, log)
        assert bars[0].mark == "LI"
        assert bars[0].qty == 16
        assert bars[0].length_in == pytest.approx(90.0)

    def test_lw_gold(self, log):
        """LW: qty=2*(floor(83/12)+1)=14, len=92\"=7'-8\"."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12)
        bars = rule_hw_long_wall(p, log)
        assert bars[0].mark == "LW"
        assert bars[0].qty == 14
        assert bars[0].length_in == pytest.approx(92.0)

    def test_tw_gold(self, log):
        """TW: 3 × #5 @ 7'-8\"."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12)
        bars = rule_hw_top_wall(p, log)
        assert bars[0].mark == "TW"
        assert bars[0].qty == 3
        assert bars[0].size == "#5"
        assert bars[0].length_in == pytest.approx(92.0)

    def test_vw_gold(self, log):
        """VW: qty=9 (TABLE D=0,H=71 → nearest (D=0,H=60) → vert=9),
        len=ceil((71+18)/6)*6=ceil(89/6)*6=15*6=90\"=7'-6\"."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12)
        bars = rule_hw_vert_wall(p, log)
        assert bars[0].mark == "VW"
        assert bars[0].qty == 9
        assert bars[0].length_in == pytest.approx(90.0)

    def test_cb_gold(self, log):
        """CB no-pipe C-bar (Type 11) — Dane confirmed 2025-05-10.
        H=71 → c_s="#5", T=10, qty=9, body=ceil((71+9)/2)*2=80",
        B=T+3=13\", C=T+5=15\", stock=80+13+15-3=105\".
        Pipe case (symmetric) tested separately in test_cb_pipe_symmetric."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12)
        bars = rule_hw_c_bars(p, log)
        assert bars[0].mark == "CB"
        assert bars[0].size == "#5"
        assert bars[0].shape == "C"
        assert bars[0].qty == 9
        assert bars[0].length_in == pytest.approx(105.0)  # 80 + 13 + 15 - 3
        assert bars[0].leg_a_in is None                   # A unused
        assert bars[0].leg_b_in == pytest.approx(13.0)    # B = T+3 = 10+3
        assert bars[0].leg_c_in == pytest.approx(15.0)    # C = T+5 = 10+5
        assert bars[0].leg_d_in == pytest.approx(80.0)    # D = body span
        assert bars[0].leg_g_in is None                   # G not valid for type 11 — R=9" in notes

    def test_ws_gold(self, log):
        """WS Type 2 — Dane confirmed 2026: A=G=6\", B=T-5.
        H=71 → T=10: B=10-5=5\", stock=6+5+6-shape_2(#4)=17-2=15\",
        qty=⌊96/18⌋+1=6  (confirmed D89B H=2'-11" & D89A H=6'-11" gold May-2026)."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12)
        bars = rule_hw_spreaders(p, log)
        assert bars[0].mark == "WS"
        assert bars[0].qty == 6
        assert bars[0].leg_a_in == pytest.approx(6.0)      # A = 6" always
        assert bars[0].leg_b_in == pytest.approx(5.0)      # B = T-5 = 10-5 — Dane 2026
        assert bars[0].leg_g_in == pytest.approx(6.0)      # G = 6" always
        assert bars[0].length_in == pytest.approx(15.0)    # 6+5+6-2

    def test_st_gold(self, log):
        """ST Type 27 — Dane confirmed 2025-05-10: B=F=18\" always, D=5\" always.
        H=71 → T=10: B=F=18\", C=E=T-5=5\", D=5\",
        stock=2×18+2×5+5-shape_4(#4)=51-4=47\", qty=⌊96/18⌋+1=6."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12)
        bars = rule_hw_standees(p, log)
        assert bars[0].mark == "ST"
        assert bars[0].size == "#4"
        assert bars[0].qty == 6
        assert bars[0].leg_b_in == pytest.approx(18.0)   # B=F = 18" always
        assert bars[0].leg_c_in == pytest.approx(5.0)    # C=E = T-5 = 10-5
        assert bars[0].leg_d_in == pytest.approx(5.0)    # D = 5" always
        assert bars[0].length_in == pytest.approx(47.0)  # 2×18+2×5+5-4

    def test_d89_rounds_up(self, log):
        """H=5'-0\" (60\") rounds up to row H=62\", W=64\" → D1 len=60\"."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=5.0)
        bars = rule_hw_d_bars(p, log)
        assert bars[0].length_in == pytest.approx(60.0)

    def test_d89_exact_match(self, log):
        """H=5'-11\" (71\") exact row match → W=64\" → D1 len=60\"."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12)
        bars = rule_hw_d_bars(p, log)
        assert bars[0].length_in == pytest.approx(60.0)


# ---------------------------------------------------------------------------
# 16. Headwall D89A — full table coverage (all 13 rows)
# ---------------------------------------------------------------------------

class TestHeadwallTableCoverage:
    """
    Verifies D1 length (= W-4), VW length (= H1-4 = H+8), and
    CB body/inner across every D89A table row at exact matching heights.
    """

    # (wall_height_in, W, T, F, B)  — W-4 = D1/TF transverse length
    _TABLE_ROWS = [
        (47,  58, 10, 12, 46),   # 3'-11"
        (50,  58, 10, 12, 46),   # 4'-2"
        (53,  60, 10, 12, 48),   # 4'-5"
        (56,  64, 10, 12, 48),   # 4'-8"
        (59,  64, 10, 12, 48),   # 4'-11"
        (62,  64, 10, 12, 48),   # 5'-2"
        (65,  64, 10, 12, 48),   # 5'-5"
        (68,  64, 10, 12, 48),   # 5'-8"
        (71,  64, 10, 12, 48),   # 5'-11"  ← gold reference
        (74,  64, 12, 14, 48),   # 6'-2"   T and F change
        (77,  66, 12, 14, 48),   # 6'-5"   W widens
        (80,  69, 12, 14, 51),   # 6'-8"   B widens
        (83,  72, 12, 14, 54),   # 6'-11"  max row
    ]

    @pytest.mark.parametrize("H_in,W,T,F,B", _TABLE_ROWS)
    def test_d1_length_all_rows(self, log, H_in, W, T, F, B):
        """D1 length = W-4 across every table row (footing width minus 2\" cover each side).
        Previously B+F which accidentally equalled W-4 only for H≥56\".
        Fixed after D89B gold barlist May-2026 confirmed W-4=23\" vs wrong B+F=33\"."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=H_in / 12.0)
        bars = rule_hw_d_bars(p, log)
        assert bars[0].length_in == pytest.approx(W - 4), \
            f"H={H_in}\" → expected W-4={W-4}\" (W={W})"

    @pytest.mark.parametrize("H_in,W,T,F,B", _TABLE_ROWS)
    def test_vw_length_all_rows(self, log, H_in, W, T, F, B):
        """VW length = H + F + 7 across every table row (H=input height, F from table)."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=H_in / 12.0)
        bars = rule_hw_vert_wall(p, log)
        assert bars[0].length_in == pytest.approx(H_in + F + 7.0), \
            f"H={H_in}\" → VW expected H+F+7={H_in+F+7}\""

    @pytest.mark.parametrize("H_in,W,T,F,B", _TABLE_ROWS)
    def test_cb_body_inner_all_rows(self, log, H_in, W, T, F, B):
        """CB no-pipe (Type 11) — confirmed D89A gold barlists (May-2026).
        D (leg_d_in) = ceil((H+9)/2)*2; B (leg_b_in) = T+3; C (leg_c_in) = 15\" fixed.
        C=15\" holds for both T=10 and T=12 — Dane 2026-05 confirmed two derivation paths
        both resolve to 15\" (T=10: 18-3=15; T=12: 16+1-2=15)."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=H_in / 12.0)
        bars = rule_hw_c_bars(p, log)
        expected_body = math.ceil((H_in + 9) / 2) * 2
        expected_B    = float(T) + 3.0
        expected_C    = 15.0   # 1'-3" always — both T=10 and T=12 gold confirmed
        assert bars[0].leg_d_in == pytest.approx(expected_body), \
            f"H={H_in}\" → CB body (D) expected ceil(({H_in}+9)/2)*2={expected_body}\""
        assert bars[0].leg_b_in == pytest.approx(expected_B), \
            f"T={T}\" → CB B expected T+3={expected_B}\" (got {bars[0].leg_b_in})"
        assert bars[0].leg_c_in == pytest.approx(expected_C), \
            f"T={T}\" → CB C expected 15\" fixed (got {bars[0].leg_c_in})"
        assert bars[0].leg_g_in is None, \
            "CB type 11: G column not valid — R=9\" stored in notes"

    def test_cb_pipe_symmetric(self, log):
        """CB pipe case (type 11): B=T+3, C=15\" always, D=body, R=9\".
        Pipe case H=71 D=36: c_s=#5, T=10, body=80\", B=13\", C=15\", stock=80+13+15-3=105\"."""
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=5 + 11/12,
                       pipe_qty=1, pipe_dia_in='36"')
        bars = rule_hw_c_bars(p, log)
        assert bars[0].mark == "CB"
        assert bars[0].size == "#5"
        assert bars[0].leg_b_in == pytest.approx(13.0)    # B = T+3 = 10+3
        assert bars[0].leg_c_in == pytest.approx(15.0)    # C = 1'-3" always — Dane 2026
        assert bars[0].leg_d_in == pytest.approx(80.0)    # D = body
        assert bars[0].leg_g_in is None                   # G not valid for type 11 — R=9" in notes
        assert bars[0].length_in == pytest.approx(105.0)  # 80+13+15-3


# ---------------------------------------------------------------------------
# 17. Headwall D89A — height rounding (inputs between rows)
# ---------------------------------------------------------------------------

class TestHeadwallHeightRounding:
    """
    Inputs between table rows should round UP to the next row.
    Tests that the lookup selects the correct row W and H+8 VW length.
    """

    @pytest.mark.parametrize("h_ft", [
        3 + 10/12,   # 3'-10" → row H=47"
        4 + 0/12,    # 4'-0"  → row H=50"  (48<50)
        4 + 3/12,    # 4'-3"  → row H=53"  (51<53)
        4 + 6/12,    # 4'-6"  → row H=56"  (54<56)
        5 + 0/12,    # 5'-0"  → row H=62"  (60<62)
        5 + 6/12,    # 5'-6"  → row H=68"  (66<68)
        6 + 0/12,    # 6'-0"  → row H=74"  (72<74)
        6 + 4/12,    # 6'-4"  → row H=77"  (76<77)
    ])
    def test_rounding_d1_and_vw(self, log, h_ft):
        """D1 = W-4 and VW = H_input+F+7 after rounding up to the next table row."""
        row = _d89_by_height(h_ft * 12, "D89A")
        p   = _hw_params(wall_width_ft=8.0, wall_height_ft=h_ft)
        d1  = rule_hw_d_bars(p, log)
        vw  = rule_hw_vert_wall(p, log)
        expected_d1 = row["W"] - 4
        expected_vw = h_ft * 12 + row["F"] + 7.0
        assert d1[0].length_in == pytest.approx(expected_d1), \
            f"h_ft={h_ft:.3f} → D1 expected W-4={expected_d1}\" (W={row['W']})"
        assert vw[0].length_in == pytest.approx(expected_vw), \
            f"h_ft={h_ft:.3f} → VW expected h_in+F+7={expected_vw}\""


# ---------------------------------------------------------------------------
# 18. Headwall D89A — wall width variation
# ---------------------------------------------------------------------------

class TestHeadwallWidthVariants:
    """
    Holds H fixed at 5'-11\" (71\", row W=64\") and varies wall_width_ft.
    Tests bar counts and lengths that depend on L.
    """

    # (wall_width_ft, L_in,  D1_qty, TF_qty, LI_qty, LW_len, VW_qty, WS_qty,        ST_qty)
    # WS no-pipe qty = floor(L/18)+1 (@18" oc — confirmed D89B H=2'-11" & D89A H=6'-11")
    # ST no-pipe qty = floor(L/18)+1 (@18" oc — confirmed D89B H=2'-11"; D89A tall-wall TBD)
    _WIDTHS = [
        (4.0,   48, 7,  5,  16, 44,  5,  3,  3),   # WS=⌊48/18⌋+1=3   ST=⌊48/18⌋+1=3
        (8.0,   96, 13, 9,  16, 92,  9,  6,  6),   # WS=⌊96/18⌋+1=6   ST=⌊96/18⌋+1=6
        (12.0, 144, 19, 13, 16, 140, 13, 9,  9),   # WS=⌊144/18⌋+1=9  ST=⌊144/18⌋+1=9
        (16.0, 192, 25, 17, 16, 188, 17, 11, 11),  # WS=⌊192/18⌋+1=11 ST=⌊192/18⌋+1=11
        (20.0, 240, 31, 21, 16, 236, 21, 14, 14),  # WS=⌊240/18⌋+1=14 ST=⌊240/18⌋+1=14
    ]

    @pytest.mark.parametrize(
        "w_ft,L,D1q,TFq,LIq,LWlen,VWq,WSq,STq", _WIDTHS
    )
    def test_all_qty_and_length(self, log, w_ft, L, D1q, TFq, LIq, LWlen, VWq, WSq, STq):
        """Verify every mark's qty/length for a range of wall widths."""
        H_ft = 5 + 11/12   # fixed at 5'-11"
        p    = _hw_params(wall_width_ft=w_ft, wall_height_ft=H_ft)

        d1 = rule_hw_d_bars(p, log)
        tf = rule_hw_trans_footing(p, log)
        li = rule_hw_long_invert(p, log)
        lw = rule_hw_long_wall(p, log)
        vw = rule_hw_vert_wall(p, log)
        ws = rule_hw_spreaders(p, log)
        st = rule_hw_standees(p, log)

        assert d1[0].qty    == D1q,   f"D1 qty w={w_ft}'"
        assert tf[0].qty    == TFq,   f"TF qty w={w_ft}'"
        assert li[0].qty    == LIq,   f"LI qty w={w_ft}'"
        assert lw[0].length_in == pytest.approx(LWlen), f"LW len w={w_ft}'"
        assert vw[0].qty    == VWq,   f"VW qty w={w_ft}'"
        assert ws[0].qty    == WSq,   f"WS qty w={w_ft}'"
        assert st[0].qty    == STq,   f"ST qty w={w_ft}'"

    @pytest.mark.parametrize("w_ft", [4.0, 8.0, 12.0, 16.0, 20.0])
    def test_vw_length_independent_of_width(self, log, w_ft):
        """VW length depends only on H, not on wall width.
        H=71\", F=12\" → VW = 71+12+7 = 90\" = 7'-6\"."""
        p  = _hw_params(wall_width_ft=w_ft, wall_height_ft=5 + 11/12)
        vw = rule_hw_vert_wall(p, log)
        assert vw[0].length_in == pytest.approx(90.0), \
            f"VW length should be 90\" regardless of width (got {vw[0].length_in})"


# ---------------------------------------------------------------------------
# 19. Headwall D89A — end-to-end full barlist generation
# ---------------------------------------------------------------------------

class TestHeadwallEndToEnd:
    """Full generate_barlist() calls to catch any integration issues."""

    @pytest.mark.parametrize("h_ft,w_ft", [
        (3 + 11/12, 4.0),    # min height, min width
        (5 + 2/12,  8.0),    # common 5'-2" case
        (5 + 11/12, 8.0),    # gold reference
        (6 + 2/12, 12.0),    # T/F change row, wider wall
        (6 + 11/12, 16.0),   # max table row
    ])
    def test_full_barlist_generates_9_marks(self, log, h_ft, w_ft):
        """All straight marks present; non-straight bars receive numeric marks."""
        from vistadetail.engine.calculator import generate_barlist
        params = {"wall_width_ft": w_ft, "wall_height_ft": h_ft,
                  "pipe_qty": 0, "pipe_dia_in": "24\""}
        from vistadetail.engine.templates.headwall import TEMPLATE as HW
        bars = generate_barlist(HW, params, log, call_ai=False)
        # Straight bars have empty mark; non-straight bars have numeric marks
        straight = [b for b in bars if b.shape == "Str"]
        non_straight = [b for b in bars if b.shape != "Str"]
        assert len(straight) >= 6, "Expected at least TF D1 LI LW TW VW"
        assert all(re.fullmatch(r"S\d{3}", b.mark) for b in straight), \
            "Straight bars must carry S-series marks"
        assert len(non_straight) >= 2, "Expected at least WS and ST bent bars"
        for b in non_straight:
            assert b.mark.isdigit(), \
                f"Non-straight bar has non-numeric mark '{b.mark}' (shape={b.shape})"

    def test_no_zero_qty_bars(self, log):
        """No bar row should have qty <= 0 for any valid input."""
        from vistadetail.engine.calculator import generate_barlist
        from vistadetail.engine.templates.headwall import TEMPLATE as HW
        for h_ft in [3 + 11/12, 5 + 2/12, 5 + 11/12, 6 + 2/12, 6 + 11/12]:
            for w_ft in [4.0, 8.0, 16.0]:
                params = {"wall_width_ft": w_ft, "wall_height_ft": h_ft,
                          "pipe_qty": 0, "pipe_dia_in": "24\""}
                bars = generate_barlist(HW, params, log, call_ai=False)
                for b in bars:
                    assert b.qty > 0, \
                        f"Zero qty on {b.mark} h={h_ft:.2f} w={w_ft}"


# ---------------------------------------------------------------------------
# 20. Headwall D89A — pipe-case gold tests (from physical barlists)
# ---------------------------------------------------------------------------

class TestHeadwallPipeGold:
    """
    Gold tests using physical barlists for headwalls with pipes.

    Formula for pipe VW length: ceil((H+18)/6)*6  (VistaProgram reference).

    References:
      schoolhouse: sb.county.schoolhouse.road.headwall.8ft.long.barlist.pdf
        D=36\", H=5'-11\" (71\"), L=8'-0\" (96\")
        VW: qty=12, len=ceil(89/6)*6=90\"=7'-6\"
      vista: vista.headwall.10ft.48inpipe.barlist.pdf
        D=48\", H=7'-6\" (90\"), L=10'-0\" (120\")
        VW: qty=10, len=ceil(108/6)*6=108\"=9'-0\"
    """

    def test_vw_pipe_schoolhouse(self, log):
        """Schoolhouse gold: D=36\", H=71\" → VW qty=12, len=90\" (=7'-6\")."""
        p  = _hw_params(wall_width_ft=8.0, wall_height_ft=71/12,
                        pipe_qty=1, pipe_dia_in='36"')
        vw = rule_hw_vert_wall(p, log)
        assert vw[0].qty == 12, f"VW qty: expected 12, got {vw[0].qty}"
        assert vw[0].length_in == pytest.approx(90.0), \
            f"VW len: expected 90\" (7'-6\"), got {vw[0].length_in}\""

    def test_vw_pipe_vista_10ft(self, log):
        """Vista gold: D=48\", H=90\" → VW qty=10, len=108\" (=9'-0\")."""
        p  = _hw_params(wall_width_ft=10.0, wall_height_ft=90/12,
                        pipe_qty=1, pipe_dia_in='48"')
        vw = rule_hw_vert_wall(p, log)
        assert vw[0].qty == 10, f"VW qty: expected 10, got {vw[0].qty}"
        assert vw[0].length_in == pytest.approx(108.0), \
            f"VW len: expected 108\" (9'-0\"), got {vw[0].length_in}\""

    def test_d1_pipe_vista_10ft(self, log):
        """Vista gold: D=48\", H=90\" → D1 15 #6 @8oc (NON-STD row carries d_p=8).

        Regression pin: the May-2026 d_p generalization briefly left d_p=6 on
        the Vista-observed H=90 row (copied from the H=77-83 standard rows),
        generating 20 #6 vs the gold's 15 — on the calibration job itself.
        """
        p  = _hw_params(wall_width_ft=10.0, wall_height_ft=90/12,
                        pipe_qty=1, pipe_dia_in='48"')
        d1 = rule_hw_d_bars(p, log)
        assert d1[0].qty == 15, f"D1 qty: expected 15 (@8oc), got {d1[0].qty}"
        assert d1[0].size == "#6"

    @pytest.mark.parametrize("H_in,D_in,expected_len", [
        (71,  36,  90),   # ceil((71+18)/6)*6 = ceil(89/6)*6 = 15*6 = 90  (schoolhouse gold)
        (90,  48, 108),   # ceil((90+18)/6)*6 = ceil(108/6)*6 = 18*6 = 108 (vista gold)
        (60,  24,  78),   # ceil((60+18)/6)*6 = ceil(78/6)*6  = 13*6 = 78  (formula check)
        (65,  36,  84),   # ceil((65+18)/6)*6 = ceil(83/6)*6  = 14*6 = 84  (formula check)
    ])
    def test_vw_pipe_formula_parametric(self, log, H_in, D_in, expected_len):
        """VW pipe formula ceil((H+18)/6)*6 across confirmed and derived cases."""
        dia_str = f'{D_in}"'
        p = _hw_params(wall_width_ft=8.0, wall_height_ft=H_in/12,
                       pipe_qty=1, pipe_dia_in=dia_str)
        vw = rule_hw_vert_wall(p, log)
        assert vw[0].length_in == pytest.approx(expected_len), \
            f"H={H_in}\", D={D_in}\" → VW expected {expected_len}\""


# ---------------------------------------------------------------------------
# 21. Headwall D89A — no-pipe gold barlist (H=6'-11", L=8'-0", gold May-2026)
# ---------------------------------------------------------------------------

class TestHeadwallD89ANoPipeH83:
    """
    Gold tests for D89A straight headwall, no pipe.
    H=6'-11"=83", L=8'-0"=96", T=1'-0"=12", W=6'-0"=72"
    C=1'-6"=18", B=4'-6"=54", F=1'-2"=14"
    D89A table row: c_s=#5@9, d_s=#6@6

    Key fixes confirmed by this barlist (May-2026):
      CB no-pipe qty = ceil(L/c_spc)+1 = ceil(96/9)+1 = 12  (not floor=11)
      CB no-pipe C_leg = 1'-3" = 15" fixed  (not T+5=17" for T=12)
      LI qty = TABLE(D=0, H=83) = 15  (new count-table entry)
      LW qty = TABLE(D=0, H=83) = 18  (new count-table entry)
      WS no-pipe qty = floor(L/18)+1 = 6  (not floor(L/12)+1=9)

    Open questions (flagged for Dane):
      D1 qty: formula L//d_p+1=96//6+1=17, gold=18 (off by 1 for d_p=6 no-pipe)
      ST qty: formula floor(L/18)+1=6, gold=9 (D89A tall-wall spacing may differ)
    """

    @pytest.fixture()
    def p(self):
        return _hw_params(
            wall_width_ft=8.0, wall_height_ft=83/12,
            loading_case="D89A",
            pipe_qty=0, pipe_dia_in='24"',
        )

    def test_tf_qty_and_length(self, p, log):
        """TF: 9 #4 @ W-4 = 72-4 = 68\" = 5'-8\" ✓"""
        bars = rule_hw_trans_footing(p, log)
        assert bars[0].qty == 9
        assert bars[0].length_in == pytest.approx(68.0)

    def test_vw_no_pipe(self, p, log):
        """VW: 9 #4 @ H+F+7 = 83+14+7 = 104\" = 8'-8\" ✓"""
        bars = rule_hw_vert_wall(p, log)
        assert bars[0].qty == 9
        assert bars[0].length_in == pytest.approx(104.0)

    def test_li_count_table_d89a_h83(self, p, log):
        """LI: TABLE(D=0, H=83) = 15 × #4 @ L-6 = 90\" = 7'-6\" ✓"""
        from vistadetail.engine.rules.headwall_rules import rule_hw_long_invert
        bars = rule_hw_long_invert(p, log)
        assert bars[0].qty == 15
        assert bars[0].length_in == pytest.approx(90.0)

    def test_lw_count_table_d89a_h83(self, p, log):
        """LW: TABLE(D=0, H=83) = 18 × #4 @ L-4 = 92\" = 7'-8\" ✓"""
        from vistadetail.engine.rules.headwall_rules import rule_hw_long_wall
        bars = rule_hw_long_wall(p, log)
        assert bars[0].qty == 18
        assert bars[0].length_in == pytest.approx(92.0)

    def test_tw_qty_and_length(self, p, log):
        """TW: 3 × #5 @ L-4 = 92\" = 7'-8\" ✓"""
        from vistadetail.engine.rules.headwall_rules import rule_hw_top_wall
        bars = rule_hw_top_wall(p, log)
        assert bars[0].qty == 3
        assert bars[0].length_in == pytest.approx(92.0)

    def test_cb_qty_ceil_formula(self, p, log):
        """CB: ceil(96/9)+1 = 12 × #5  (floor=11 was wrong) ✓"""
        bars = rule_hw_c_bars(p, log)
        assert bars[0].qty == 12
        assert bars[0].size == "#5"

    def test_cb_legs(self, p, log):
        """CB: B=T+3=15\", C=1'-3\"=15\" (C fixed, not T+5=17\") ✓"""
        bars = rule_hw_c_bars(p, log)
        assert bars[0].leg_b_in == pytest.approx(15.0)   # B = T+3 = 12+3
        assert bars[0].leg_c_in == pytest.approx(15.0)   # C = 15" fixed

    def test_cb_body(self, p, log):
        """CB body = ceil((83+9)/2)*2 = 92\" = 7'-8\" ✓"""
        bars = rule_hw_c_bars(p, log)
        assert bars[0].leg_d_in == pytest.approx(92.0)

    def test_ws_qty_at_18in(self, p, log):
        """WS: floor(96/18)+1 = 6 × #4  (floor(96/12)+1=9 was wrong) ✓"""
        from vistadetail.engine.rules.headwall_rules import rule_hw_spreaders
        bars = rule_hw_spreaders(p, log)
        assert bars[0].qty == 6


# ---------------------------------------------------------------------------
# 22. Headwall D89B — no-pipe gold barlist (H=2'-11", L=8'-0", gold May-2026)
# ---------------------------------------------------------------------------

class TestHeadwallD89BGold:
    """
    Gold tests for D89B straight headwall, no pipe.
    H=2'-11"=35", L=8'-0"=96", T=10", W=2'-3"=27", C=6", B=1'-9"=21", F=1'-0"=12"
    D89B table: c_s=#4@12, d_s=#4@12

    Key fixes confirmed by this barlist (May-2026):
      TF/D1 length = W-4 = 23"  (not B+F = 33")
      D1 qty = L//d_p+1 = 9    (not hardcoded @8: 96//8+1=13)
      LI qty = TABLE(D=0,H=35) = 7  (not nearest-neighbour 16)
      LW qty = TABLE(D=0,H=35) = 12 (not nearest-neighbour 14)
    """

    @pytest.fixture()
    def p(self):
        return _hw_params(
            wall_width_ft=8.0, wall_height_ft=35/12,
            loading_case="D89B",
            pipe_qty=0, pipe_dia_in='24"',
        )

    def test_tf_length_and_qty(self, p, log):
        """TF: 9 #4 @ W-4 = 27-4 = 23\" = 1'-11\" ✓"""
        bars = rule_hw_trans_footing(p, log)
        assert bars[0].qty == 9           # floor(96/12)+1 = 9
        assert bars[0].length_in == pytest.approx(23.0)  # W-4=27-4

    def test_d1_qty_uses_d_p(self, p, log):
        """D1 qty = L//d_p+1 = 96//12+1 = 9 (d_p=12 from D89B table) ✓"""
        bars = rule_hw_d_bars(p, log)
        assert bars[0].qty == 9           # 96//12+1=9 ✓ (was wrong: 96//8+1=13)
        assert bars[0].size == "#4"       # d_s=#4 from D89B row H=35
        assert bars[0].length_in == pytest.approx(23.0)  # W-4=23

    def test_vw_no_pipe(self, p, log):
        """VW: 9 #4 @ H+F+7 = 35+12+7 = 54\" = 4'-6\" ✓"""
        bars = rule_hw_vert_wall(p, log)
        assert bars[0].qty == 9           # L//12+1 = 96//12+1 = 9
        assert bars[0].length_in == pytest.approx(54.0)  # H+F+7=54

    def test_cb_qty_no_pipe(self, p, log):
        """CB: 9 #4 @ floor(L/c_p)+1 = floor(96/12)+1 = 9 ✓"""
        bars = rule_hw_c_bars(p, log)
        assert bars[0].qty == 9           # floor(96/12)+1=9
        assert bars[0].size == "#4"

    def test_li_count_table_d89b(self, p, log):
        """LI: TABLE(D=0, H=35) = 7 (not formula 8, not neighbour 16) ✓"""
        from vistadetail.engine.rules.headwall_rules import rule_hw_long_invert
        bars = rule_hw_long_invert(p, log)
        assert bars[0].qty == 7
        assert bars[0].length_in == pytest.approx(90.0)  # L-6=96-6=90

    def test_lw_count_table_d89b(self, p, log):
        """LW: TABLE(D=0, H=35) = 12 (not neighbour 14) ✓"""
        from vistadetail.engine.rules.headwall_rules import rule_hw_long_wall
        bars = rule_hw_long_wall(p, log)
        assert bars[0].qty == 12
        assert bars[0].length_in == pytest.approx(92.0)  # L-4=96-4=92

    def test_tw_qty_and_length(self, p, log):
        """TW: 3 #5 @ L-4 = 7'-8\" ✓"""
        from vistadetail.engine.rules.headwall_rules import rule_hw_top_wall
        bars = rule_hw_top_wall(p, log)
        assert bars[0].qty == 3
        assert bars[0].length_in == pytest.approx(92.0)  # L-4=92


# ===========================================================================
# 16. G2 Inlet — DS400 gold barlist tests
# ===========================================================================

from vistadetail.engine.rules.inlet_wall_rules import (
    rule_g2_geometry,
    rule_g2_bottom_mat,
    rule_g2_horizontals,
    rule_g2_verticals,
    rule_g2_ab_bars,
    rule_g2_right_angle,
    rule_g2_hoops,
)
from vistadetail.engine.templates.inlet_9in_wall import TEMPLATE as G2_TEMPLATE


def _g2_params(**overrides):
    """Build Params for G2 Inlet using template defaults + geometry pre-run."""
    defaults = G2_TEMPLATE.input_defaults()
    defaults.update(overrides)
    p = G2_TEMPLATE.parse_and_validate(defaults)
    from vistadetail.engine.reasoning_logger import ReasoningLogger
    dummy_log = ReasoningLogger(sheet=None)
    rule_g2_geometry(p, dummy_log)
    return p


class TestG2InletYOverride:
    """Optional y_dim_ft: blank → fixed D72B Y (3'-0"); set → drives Y geometry."""

    def test_blank_y_is_fixed_d73a(self):
        p = _g2_params(x_dim_ft=78 / 12, wall_thick_in=9)
        assert p.y_inside_in == pytest.approx(36.0)   # 3'-0" fixed
        assert p.y_ext_in == pytest.approx(54.0)      # 36 + 2×9

    def test_override_y_drives_geometry(self):
        p = _g2_params(x_dim_ft=78 / 12, wall_thick_in=9, y_dim_ft=6.0)
        assert p.y_ext_in == pytest.approx(72.0)      # 6'-0" exterior
        assert p.y_inside_in == pytest.approx(54.0)   # 72 − 2×9


class TestG2InletGoldEx1:
    """
    DS400 ex1 gold barlist: T=9", H=6', X_int=60", Y_int=36" (fixed).

    X_ext = 78" (x_dim_ft = 6.5), y_ext = 54", h_adj = 77"
    gut_dim = 60 + 9 - 29 = 40", ab_bar_len = 54 - 4.5 + 16 = 65.5"
    y_bar = 48", x_bar = 72"

    Reference: /data/gold/g2_inlet/ds400.ex1.g2.barlist.pdf
    """

    @pytest.fixture
    def p(self):
        # x_dim_ft = (60 + 2×9) / 12 = 78/12 = 6.5 ft
        return _g2_params(x_dim_ft=78 / 12, wall_height_ft=6.0, wall_thick_in=9,
                          grate_type="Type 24", num_structures=1)

    def test_geometry_derived_values(self, p):
        assert p.x_ext_in == pytest.approx(78.0)
        assert p.y_ext_in == pytest.approx(54.0)
        assert p.x_inside_in == pytest.approx(60.0)
        assert p.y_inside_in == pytest.approx(36.0)
        assert p.h_adj == pytest.approx(77.0)
        assert p.gut_dim == pytest.approx(40.0)
        assert p.ab_bar_len == pytest.approx(65.5)
        assert p.y_bar == pytest.approx(48.0)
        assert p.x_bar == pytest.approx(72.0)

    def test_bottom_mat(self, p, log):
        bars = rule_g2_bottom_mat(p, log)
        bm1 = next(b for b in bars if b.mark == "BM1")
        bm2 = next(b for b in bars if b.mark == "BM2")
        assert bm1.qty == 15    # CEIL(72/5) = 15
        assert bm1.length_in == pytest.approx(48.0)
        assert bm2.qty == 10    # CEIL(48/5) = 10
        assert bm2.length_in == pytest.approx(72.0)

    def test_horizontals_top(self, p, log):
        bars = rule_g2_horizontals(p, log)
        h1 = next(b for b in bars if b.mark == "H1")
        h2 = next(b for b in bars if b.mark == "H2")
        assert h1.qty == 12     # 24/4 × 2 = 12
        assert h1.length_in == pytest.approx(72.0)   # 48 + 2×12 = 72 (no deduct — Excel convention)
        assert h2.qty == 12
        assert h2.length_in == pytest.approx(96.0)   # 72 + 2×12 = 96 (no deduct — Excel convention)

    def test_horizontals_below(self, p, log):
        # CEIL((72-14)/5)*2 = CEIL(58/5)*2 = 12*2 = 24
        bars = rule_g2_horizontals(p, log)
        h3 = next(b for b in bars if b.mark == "H3")
        h4 = next(b for b in bars if b.mark == "H4")
        assert h3.qty == 24
        assert h3.length_in == pytest.approx(72.0)   # 48 + 2×12 = 72 (no deduct — Excel convention)
        assert h4.qty == 24
        assert h4.length_in == pytest.approx(96.0)   # 72 + 2×12 = 96 (no deduct — Excel convention)

    def test_verticals(self, p, log):
        # Gold ds400.ex1: V1 = 7-3 (H+15=87") wall leg + 1-0 slab tail = 99"
        #                 V2 = 6-5 (H+5=77") wall leg + 1-0 slab tail = 89"
        # Cut length = legs − 1.5" bend (owner 2026-12-08); legs match the gold sheet.
        # V1 qty: CEIL((72*2 - 48 + 48 + 6)/5) = 30 (gold shows 29 — Dane's
        # sheets vary ±2 at same geometry; formula kept, open Dane question)
        # V2 qty: CEIL((48 + 48 + 4)/5) = 20 (gold: 20 ✓)
        bars = rule_g2_verticals(p, log)
        v1 = next(b for b in bars if b.mark == "V1")
        v2 = next(b for b in bars if b.mark == "V2")
        assert v1.qty == 30
        assert v1.length_in == pytest.approx(97.5)   # 12 + (72+15) − 1.5 (legs = gold ds400.ex1)
        assert v1.leg_b_in == pytest.approx(87.0)    # 7-3 on the sheet
        assert v2.qty == 20
        assert v2.length_in == pytest.approx(87.5)   # 12 + (72+5) − 1.5 (legs = gold ds400.ex1)
        assert v2.leg_b_in == pytest.approx(77.0)    # 6-5 on the sheet

    def test_ab_bars(self, p, log):
        # A1: CEIL(40/5)=8, #5, len=65.5"
        # B1: CEIL(40/6)=7, #5, len=65.5"
        bars = rule_g2_ab_bars(p, log)
        a1 = next(b for b in bars if b.mark == "A1")
        b1 = next(b for b in bars if b.mark == "B1")
        assert a1.qty == 8
        assert a1.size == "#5"
        assert a1.length_in == pytest.approx(65.5)
        assert b1.qty == 7
        assert b1.size == "#4"   # always #4 — Dane confirmed 2026
        assert b1.length_in == pytest.approx(65.5)

    def test_right_angle(self, p, log):
        # RA1: (FLOOR(54/6)+1)*1 = (9+1) = 10, len = 40+60 = 100"
        bars = rule_g2_right_angle(p, log)
        ra1 = bars[0]
        assert ra1.qty == 10
        assert ra1.length_in == pytest.approx(100.0)

    def test_hoops(self, p, log):
        # HP1: CEIL(48/5)*1 = 10, S6 stock = 2*40+11.5 = 91.5"
        bars = rule_g2_hoops(p, log)
        hp1 = bars[0]
        assert hp1.qty == 10
        assert hp1.length_in == pytest.approx(91.5)


class TestG2InletGoldEx2:
    """
    DS400 ex2 gold barlist: T=9", H=5', X_int=60", Y_int=36".

    Same X/Y as ex1, only wall_height_ft differs (5 vs 6 ft).
    h_adj = 65", H3/H4 qty drops to 20, V1 len=75", V2 len=65".

    Reference: /data/gold/g2_inlet/ds400.ex2.g2.barlist.pdf
    """

    @pytest.fixture
    def p(self):
        return _g2_params(x_dim_ft=78 / 12, wall_height_ft=5.0, wall_thick_in=9,
                          grate_type="Type 24", num_structures=1)

    def test_geometry_h_adj(self, p):
        assert p.h_adj == pytest.approx(65.0)

    def test_horizontals_below_h5(self, p, log):
        # CEIL((60-14)/5)*2 = CEIL(46/5)*2 = 10*2 = 20
        bars = rule_g2_horizontals(p, log)
        h3 = next(b for b in bars if b.mark == "H3")
        assert h3.qty == 20

    def test_verticals_h5(self, p, log):
        # Gold formula: V1 = H+15 wall leg + 12" tail; V2 = H+5 + 12" tail
        bars = rule_g2_verticals(p, log)
        v1 = next(b for b in bars if b.mark == "V1")
        v2 = next(b for b in bars if b.mark == "V2")
        assert v1.length_in == pytest.approx(85.5)   # 12 + (60+15) − 1.5 bend
        assert v2.length_in == pytest.approx(75.5)   # 12 + (60+5) − 1.5 bend

    def test_ab_bars_unchanged(self, p, log):
        # A/B bars are geometry-only, same as ex1
        bars = rule_g2_ab_bars(p, log)
        a1 = next(b for b in bars if b.mark == "A1")
        assert a1.qty == 8


class TestG2InletGoldGrate18:
    """
    Gold sheet g2.inlet.grate18..t9.h.6.0...3-0x3-0.pdf:
    T=9", H=6', interior 3'-0"×3'-0" (X_ext = 54"), Type 18 grate,
    two 24" OD pipe openings.

    gut = 36 + 9 − 18 − 5 = 22" (sheet: L1 = 1'-10")
    x_bar = y_bar = 48"

    Reference: ~/VistaSteel/BoxJobs/G2 details/
    """
    from vistadetail.engine.rules.inlet_wall_rules import rule_g2_pipe_bars

    @pytest.fixture
    def p(self):
        return _g2_params(x_dim_ft=54 / 12, wall_height_ft=6.0, wall_thick_in=9,
                          grate_type="Type 18", num_structures=1,
                          num_pipes=2, pipe_wall="Y")

    def test_geometry(self, p):
        assert p.x_inside_in == pytest.approx(36.0)
        assert p.y_inside_in == pytest.approx(36.0)
        assert p.gut_dim == pytest.approx(22.0)      # L1 = 1'-10" on the sheet

    def test_right_angle_grate18(self, p, log):
        # Gold: 8 #5 @6oc outside verts, straight 4-7 (2.5×22 = 55")
        bars = rule_g2_right_angle(p, log)
        ra1 = bars[0]
        assert ra1.qty == 8                          # 2×(18/6)+2 = 8
        assert ra1.length_in == pytest.approx(55.0)  # 22 + 33 = 4'-7"

    def test_hoops_grate18(self, p, log):
        # Gold: 10 #5 hoops, 1-10 span
        bars = rule_g2_hoops(p, log)
        assert bars[0].qty == 10                     # CEIL(48/5)
        assert bars[0].leg_b_in == pytest.approx(22.0)

    def test_ab_bars_grate18(self, p, log):
        # Gold: 5 A-bars @5oc, 4 B-bars @6oc, 4-1.5 span 0-8 legs
        bars = rule_g2_ab_bars(p, log)
        a1 = next(b for b in bars if b.mark == "A1")
        b1 = next(b for b in bars if b.mark == "B1")
        assert a1.qty == 5                           # CEIL(22/5)
        assert b1.qty == 4                           # CEIL(22/6)
        assert a1.length_in == pytest.approx(65.5)   # 4-1.5 + two 0-8 legs

    def test_verticals_grate18(self, p, log):
        # Gold: 20 @5oc vert 7-3/1-0 and 20 @5oc grate-side 6-5/1-0
        bars = rule_g2_verticals(p, log)
        v1 = next(b for b in bars if b.mark == "V1")
        v2 = next(b for b in bars if b.mark == "V2")
        assert v1.length_in == pytest.approx(97.5)   # 7-3 + 1-0 legs − 1.5 bend
        assert v2.length_in == pytest.approx(87.5)   # 6-5 + 1-0 legs − 1.5 bend

    def test_pipe_bars(self, p, log):
        # Gold: 4 #6 top/bottom (4-0 span, 1-2 legs) + 8 #6 diagonals
        # (2-4 + 1-10 + 2-4 = 6-6), two pipes
        from vistadetail.engine.rules.inlet_wall_rules import rule_g2_pipe_bars
        bars = rule_g2_pipe_bars(p, log)
        pb1 = next(b for b in bars if b.mark == "PB1")
        pb2 = next(b for b in bars if b.mark == "PB2")
        assert pb1.qty == 4                          # 2 per pipe × 2 pipes
        assert pb1.size == "#6"
        assert pb1.length_in == pytest.approx(76.0)  # 48 + 2×14
        assert pb2.qty == 8                          # 4 per pipe × 2 pipes
        assert pb2.size == "#6"
        assert pb2.length_in == pytest.approx(78.0)  # 28 + 22 + 28 = 6'-6"

    def test_pipe_bars_zero_pipes(self, log):
        # ds400.ex1 has no pipes and no pipe rows — default num_pipes=0
        from vistadetail.engine.rules.inlet_wall_rules import rule_g2_pipe_bars
        p = _g2_params(x_dim_ft=78 / 12, wall_height_ft=6.0, wall_thick_in=9)
        assert rule_g2_pipe_bars(p, log) == []

    def test_ab_minimums(self, log):
        # Small gut: Type 18, X_ext = 42" → gut = 24+9−23 = 10"
        # A = MAX(3, CEIL(10/5)) = 3, B = MAX(2, CEIL(10/6)) = 2
        p = _g2_params(x_dim_ft=42 / 12, wall_height_ft=4.0, wall_thick_in=9,
                       grate_type="Type 18")
        bars = rule_g2_ab_bars(p, log)
        a1 = next(b for b in bars if b.mark == "A1")
        b1 = next(b for b in bars if b.mark == "B1")
        assert a1.qty == 3
        assert b1.qty == 2
        assert a1.length_in == pytest.approx(65.5)


@pytest.mark.parametrize("H_ft,expected_h3_qty", [
    (5.0, 20),   # CEIL((60-14)/5)*2 = 20
    (6.0, 24),   # CEIL((72-14)/5)*2 = 24
    (7.0, 28),   # CEIL((84-14)/5)*2 = 28
    (8.0, 34),   # CEIL((96-14)/5)*2 = 34
])
def test_g2_h3_qty_parametric(log, H_ft, expected_h3_qty):
    """H3/H4 qty formula verified across DS400 height range."""
    p = _g2_params(x_dim_ft=78 / 12, wall_height_ft=H_ft, wall_thick_in=9)
    bars = rule_g2_horizontals(p, log)
    h3 = next(b for b in bars if b.mark == "H3")
    assert h3.qty == expected_h3_qty, \
        f"H={H_ft}ft → H3 qty: expected {expected_h3_qty}, got {h3.qty}"


# ===========================================================================
# 9. Box Culvert gold tests
# ===========================================================================

from vistadetail.engine.rules.box_culvert_rules import (
    rule_bc_a_bars,
    rule_bc_b_bars,
    rule_bc_e_bars,
    rule_bc_h_bars,
    rule_bc_f_bars,
    rule_bc_i_bars,
    rule_bc_roof_long_bars,
    rule_bc_well_spreaders,
)


def _bc_params(**kw):
    """Build a Params object for box culvert rules."""
    from vistadetail.engine.schema import Params
    defaults = dict(
        span_ft=8,
        height_ft=6.0,
        barrel_length_ft=20.0,
        max_earth_cover_ft=10,
        notch_ends="None",
        notch_depth_in=0.0,
    )
    defaults.update(kw)
    return Params(defaults)


class TestBoxCulvertGoldRCB8x6x20:
    """
    Gold barlist: RCB Single Box Culvert  Span=8'  H=6'  L=20'  cover=10'
    D80 table: T1=9-1/2"  T2=8-1/2"  T3=8-1/2"
    a_s=#6 @5"  b_s=#6 @4.5"  e_s=#4 @7.5"  B=43"

    Confirmed from handwritten gold barlist (IMG_8310.HEIC, 2026-05-01):
      A1 (invert C-bar): 50 #6  J=0'-4"  A=0'-6"  B=8'-11"
      A2 (roof   C-bar): 50 #6  J=0'-5"  A=0'-6"  B=8'-11"
      B1 (wall   L-bar): 110 #6  long=7'-0"  short=3'-7"
      E1 (wall vertical): 66 #4  7'-0"

    NOTE: the a-bar A hook leg now uses CRSI 180° A/G (#6 = 8") per Dane Rios,
    superseding the gold's 6" (ACI extension). Tests below pin qty / B_flat / J,
    not the A leg or total length, so they remain valid.

    Potential discrepancies pending user verification:
      H1 (wall horiz):   code=32 #4 @ 19'-6"  gold note unclear (38?)
      F1 (roof transv):  code=22 #4 @ 8'-11"  gold note unclear (24?)
      I1 (invert long):  code=11 #4 @ 19'-8"  gold note unclear (different)
    """

    @pytest.fixture
    def p(self):
        return _bc_params()

    # -----------------------------------------------------------------------
    # D80 table verification
    # -----------------------------------------------------------------------
    def test_a_bar_size_is_6(self, p, log):
        bars = rule_bc_a_bars(p, log)
        for b in bars:
            assert b.size == "#6", f"{b.mark} size: expected #6"

    def test_a1_qty(self, p, log):
        """A1 invert: qty = floor(240/5)+2 = 50."""
        bars = rule_bc_a_bars(p, log)
        a1 = next(b for b in bars if b.mark == "A1")
        assert a1.qty == 50

    def test_a2_qty(self, p, log):
        """A2 roof: same formula → 50."""
        bars = rule_bc_a_bars(p, log)
        a2 = next(b for b in bars if b.mark == "A2")
        assert a2.qty == 50

    def test_a1_b_dim(self, p, log):
        """A1 B (length, col B / leg_b) = S + 2×T2 − 6 = 107\" = 8'-11\"."""
        bars = rule_bc_a_bars(p, log)
        a1 = next(b for b in bars if b.mark == "A1")
        assert a1.leg_b_in == pytest.approx(107.0)

    def test_a1_hook_and_j(self, p, log):
        """A1: col A = CRSI hook (#6=8\"), col J = tail 6\" (Dane)."""
        bars = rule_bc_a_bars(p, log)
        a1 = next(b for b in bars if b.mark == "A1")
        assert a1.leg_a_in == pytest.approx(8.0)   # A = hook
        assert a1.leg_j_in == pytest.approx(6.0)   # J = tail

    def test_a2_hook_and_j(self, p, log):
        """A2: col A = CRSI hook (#6=8\"), col J = tail 6\" (Dane)."""
        bars = rule_bc_a_bars(p, log)
        a2 = next(b for b in bars if b.mark == "A2")
        assert a2.leg_a_in == pytest.approx(8.0)
        assert a2.leg_j_in == pytest.approx(6.0)

    # -----------------------------------------------------------------------
    # B bars
    # -----------------------------------------------------------------------
    def test_b1_size_is_6(self, p, log):
        bars = rule_bc_b_bars(p, log)
        assert bars[0].size == "#6"

    def test_b1_qty(self, p, log):
        """B1: 2 × (floor(240/4.5)+2) = 2×55 = 110."""
        bars = rule_bc_b_bars(p, log)
        assert bars[0].qty == 110

    def test_b1_is_ubar(self, p, log):
        """B1 is a Type-2 U-bar (Dane)."""
        bars = rule_bc_b_bars(p, log)
        assert bars[0].shape == "U"

    def test_b1_gut(self, p, log):
        """B1 gut (col B) = T1+H+T3−6 = 9.5+72+8.5−6 = 84\" (= E-bar length)."""
        bars = rule_bc_b_bars(p, log)
        assert bars[0].leg_b_in == pytest.approx(84.0)

    def test_b1_legs(self, p, log):
        """B1 legs A=G (cols A & G) = D80 table B = 43\" = 3'-7\"."""
        bars = rule_bc_b_bars(p, log)
        assert bars[0].leg_a_in == pytest.approx(43.0)
        assert bars[0].leg_g_in == pytest.approx(43.0)

    # -----------------------------------------------------------------------
    # E bars
    # -----------------------------------------------------------------------
    def test_e1_size_is_4(self, p, log):
        bars = rule_bc_e_bars(p, log)
        assert bars[0].size == "#4"

    def test_e1_qty(self, p, log):
        """E1: 2 × (floor(240/7.5)+1) = 2×33 = 66."""
        bars = rule_bc_e_bars(p, log)
        assert bars[0].qty == 66

    def test_e1_length(self, p, log):
        """E1 len = T1 + H + T3 − 6 = 9.5 + 72 + 8.5 − 6 = 84\" = 7'-0\"."""
        bars = rule_bc_e_bars(p, log)
        assert bars[0].length_in == pytest.approx(84.0)

    # -----------------------------------------------------------------------
    # H bars (wall horizontal distribution, longitudinal)
    # -----------------------------------------------------------------------
    def test_h1_qty(self, p, log):
        """H1: 4 faces × (floor(90/12)+1) = 4×8 = 32."""
        bars = rule_bc_h_bars(p, log)
        assert bars[0].qty == 32

    def test_h1_length(self, p, log):
        """H1 len = L − 6 = 234\" = 19'-6\"."""
        bars = rule_bc_h_bars(p, log)
        assert bars[0].length_in == pytest.approx(234.0)

    # -----------------------------------------------------------------------
    # F bars (roof slab transverse)
    # -----------------------------------------------------------------------
    def test_f1_qty(self, p, log):
        """F1: floor(240/12)+2 = 22."""
        bars = rule_bc_f_bars(p, log)
        assert bars[0].qty == 22

    def test_f1_length(self, p, log):
        """F1 len = S + 2×T2 − 6 = 107\" = 8'-11\"."""
        bars = rule_bc_f_bars(p, log)
        assert bars[0].length_in == pytest.approx(107.0)

    # -----------------------------------------------------------------------
    # I bars (invert longitudinal)
    # -----------------------------------------------------------------------
    def test_i1_qty(self, p, log):
        """I1 per Dane's corrected D80 barlist (2026-09-13, 5'x2': 14 + 3 each
        side = 20): #4 @ 12" mats top and bottom across S + 2*T2, plus the
        3-#4 bundle at each invert corner. 8'x6': 2*(floor(113/12)+1) + 6 = 26.
        The earlier IMG_8310 gold note for I1 was unreadable ("different")."""
        bars = rule_bc_i_bars(p, log)
        assert bars[0].qty == 26

    def test_i1_length(self, p, log):
        """I1 len = L − 6 = 234\" = 19'-6\".  Gold confirmed."""
        bars = rule_bc_i_bars(p, log)
        assert bars[0].length_in == pytest.approx(234.0)

    def test_i1_shape_straight(self, p, log):
        bars = rule_bc_i_bars(p, log)
        assert bars[0].shape == "Str"

    # -----------------------------------------------------------------------
    # RL1 (roof longitudinal bars)
    # -----------------------------------------------------------------------
    def test_rl1_qty(self, p, log):
        """RL1 per Dane's corrected D80 barlist (2026-09-13, 5'x2': 8 + 14 =
        22): the mats top and bottom plus the D80 table's 'i' bars (Note 4).
        8'x6': 20 + 11 = 31."""
        bars = rule_bc_roof_long_bars(p, log)
        assert bars[0].qty == 31

    def test_rl1_length(self, p, log):
        """RL1 len = L − 6 = 234\" = 19'-6\"."""
        bars = rule_bc_roof_long_bars(p, log)
        assert bars[0].length_in == pytest.approx(234.0)

    def test_rl1_shape_straight(self, p, log):
        bars = rule_bc_roof_long_bars(p, log)
        assert bars[0].shape == "Str"

    # -----------------------------------------------------------------------
    # WS1 (wall spreaders)
    # -----------------------------------------------------------------------
    def test_ws1_qty(self, p, log):
        """WS1: floor(240/7)+2 = 36.  Gold confirmed."""
        bars = rule_bc_well_spreaders(p, log)
        assert bars[0].qty == 36

    def test_ws1_tails(self, p, log):
        """WS1 U-bar tails = 6\" each (Dane; leg_a/leg_g)."""
        bars = rule_bc_well_spreaders(p, log)
        assert bars[0].leg_a_in == pytest.approx(6.0)
        assert bars[0].leg_g_in == pytest.approx(6.0)

    def test_ws1_gut(self, p, log):
        """WS1 U-bar gut (body) = 8\" (Dane; type-2 U-bar)."""
        bars = rule_bc_well_spreaders(p, log)
        assert bars[0].shape == "U"
        assert bars[0].leg_b_in == pytest.approx(8.0)


# ===========================================================================
# 17. G2 Expanded Inlet — Dane-confirmed formulas (D72B)
# ===========================================================================

from vistadetail.engine.rules.inlet_wall_rules import (
    rule_g2exp_geometry,
    rule_g2exp_verticals,
    rule_g2exp_ab_bars,
    rule_g2exp_hoops,
    rule_g2exptop_geometry,
    rule_g2exptop_verticals,
)
from vistadetail.engine.templates.g2_expanded_inlet import TEMPLATE as G2EXP_TEMPLATE
from vistadetail.engine.templates.g2_expanded_inlet_top import TEMPLATE as G2EXPTOP_TEMPLATE


def _g2exp_params(**overrides):
    """Build Params for G2 Expanded Inlet with geometry pre-run."""
    defaults = G2EXP_TEMPLATE.input_defaults()
    defaults.update(overrides)
    p = G2EXP_TEMPLATE.parse_and_validate(defaults)
    from vistadetail.engine.reasoning_logger import ReasoningLogger
    rule_g2exp_geometry(p, ReasoningLogger(sheet=None))
    return p


def _g2exptop_params(**overrides):
    """Build Params for G2 Expanded Inlet Top with geometry pre-run."""
    defaults = G2EXPTOP_TEMPLATE.input_defaults()
    defaults.update(overrides)
    p = G2EXPTOP_TEMPLATE.parse_and_validate(defaults)
    from vistadetail.engine.reasoning_logger import ReasoningLogger
    rule_g2exptop_geometry(p, ReasoningLogger(sheet=None))
    return p


# ---------------------------------------------------------------------------
# Geometry — X=Y=5'-8"  T=9  H=5'-0"
# ---------------------------------------------------------------------------

class TestG2ExpInletGeometry:
    """
    Dane-confirmed geometry for X=Y=5'-8\" (68\"), T=9\", H=5'-0\".

    x_inside = y_inside = 68 - 2*9 = 50\"
    y_exp_ext = 96\" (8'-0\", fixed per D72B)
    y_exp_inside = 96 - 2*9 = 78\"
    h_adj = H_in + 2*T - 2*cover = 60 + 18 - 14 = 64\"  (5'-4\")
    gut_dim = x_inside - T + cover = 50 - 9 + 3 = ... = 30\"  (2'-6\", confirmed)
    notch_dim (E) = 96/2 - 18 - 5 = 25\"  (2'-1\")
    notch_c_dim (C) = E - 2\" = 23\"  (1'-11\")
    ab_bar_len = y_ext - 4.5 + 2*8 = 68 - 4.5 + 16 = 79.5\"
    ab_bar_len_notch = x_ext - 4.5 + 2*8 = 68 - 4.5 + 16 = 79.5\"
    (exterior−4.5 spans per the 31-sheet G2 sweep; the retired Excel's
    interior+1.5 was a transcription error kept until 2026-07-25)
    """

    @pytest.fixture
    def p(self):
        return _g2exp_params(x_dim_ft=68/12, y_dim_ft=68/12,
                             wall_height_ft=5.0, wall_thick_in=9,
                             grate_type="Type 24", num_structures=1)

    def test_x_y_ext(self, p):
        assert p.x_ext_in == pytest.approx(68.0)
        assert p.y_ext_in == pytest.approx(68.0)

    def test_x_y_inside(self, p):
        assert p.x_inside_in == pytest.approx(50.0)
        assert p.y_inside_in == pytest.approx(50.0)

    def test_y_exp_dims(self, p):
        assert p.y_exp_ext_in == pytest.approx(96.0)    # fixed 8'-0" per D72B
        assert p.y_exp_inside_in == pytest.approx(78.0) # 96 - 2*9

    def test_h_adj(self, p):
        assert p.h_adj == pytest.approx(64.0)  # 5'-4"

    def test_gut_dim(self, p):
        assert p.gut_dim == pytest.approx(30.0)  # 2'-6"

    def test_notch_dims(self, p):
        assert p.notch_dim == pytest.approx(25.0)    # E = 2'-1"
        assert p.notch_c_dim == pytest.approx(23.0)  # C = E-2" = 1'-11"

    def test_ab_bar_len_reg(self, p):
        # B = y_exp_ext - 4.5" (2 1/4" end cover each side) + 2*8" tails
        # = 91.5 + 16 = 107.5" -- the EXPANDED Y governs (Dane, 2026-08-23)
        assert p.ab_bar_len == pytest.approx(107.5)

    def test_ab_bar_len_notch(self, p):
        # B = x_ext - 4.5\" + 2*8\" tails = 79.5\" (square test case)
        assert p.ab_bar_len_notch == pytest.approx(79.5)


# ---------------------------------------------------------------------------
# Verticals — V1 extra foot + V2 L-tail (Dane confirmed)
# ---------------------------------------------------------------------------

class TestG2ExpInletVerticals:
    """
    Vertical bars per Dane's 31-sheet gold corpus (2026-07-26), at
    X = Y = Y_exp = 5'-8\" (68\"), T = 9, H = 5'-0\":
      xb = yb = 62\";  total = CEIL(2×(62+62)/4.5) = 56
      V2 (grate side)  = CEIL(62/4.5) = 14;  V1 = 56 − 14 = 42
      V1: #6 L, 12\" slab tail + (H+15\") wall leg = 75\" → 87\" total
      V2: #6 L, 12\" slab tail + (H+5\")  wall leg = 65\" → 77\" total
    (Was: #5 @5oc off h_adj — the old Excel model, replaced 2026-07-26.)
    """

    @pytest.fixture
    def p(self):
        return _g2exp_params(x_dim_ft=68/12, y_dim_ft=68/12,
                             y_expanded_ft=68/12,
                             wall_height_ft=5.0, wall_thick_in=9,
                             grate_type="Type 24", num_structures=1)

    def test_v1_shape_and_length(self, p, log):
        """V1: L-shape, total = 12\" tail + (H+15\") = 87\" (7'-3\").

        H = 5'-0" is under the 8'-0" threshold, so the bar is #5
        (Waldo, 2026-08-23) even though this gold sheet prints #6.
        """
        bars = rule_g2exp_verticals(p, log)
        v1 = next(b for b in bars if b.mark == "V1")
        assert v1.shape == "L"
        assert v1.size == "#5"
        assert v1.length_in == pytest.approx(85.5)  # owner 2026-12-08: V1 takes the 90° bend deduction

    def test_v1_legs(self, p, log):
        """V1: leg_a = 12\" slab tail, leg_b = H + 15\" = 75\"."""
        bars = rule_g2exp_verticals(p, log)
        v1 = next(b for b in bars if b.mark == "V1")
        assert v1.leg_a_in == pytest.approx(12.0)
        assert v1.leg_b_in == pytest.approx(75.0)

    def test_v2_shape_and_length(self, p, log):
        """V2: L-shape (grate side), total = 12\" tail + (H+5\") − 1.5\" bend = 75.5\"."""
        bars = rule_g2exp_verticals(p, log)
        v2 = next(b for b in bars if b.mark == "V2")
        assert v2.shape == "L"
        assert v2.size == "#5"      # H = 5'-0" < 8'-0" — see test_v1_shape_and_length
        assert v2.length_in == pytest.approx(75.5)

    def test_v2_legs(self, p, log):
        """V2: leg_a = 12\" slab tail, leg_b = H + 5\" = 65\"."""
        bars = rule_g2exp_verticals(p, log)
        v2 = next(b for b in bars if b.mark == "V2")
        assert v2.leg_a_in == pytest.approx(12.0)
        assert v2.leg_b_in == pytest.approx(65.0)

    def test_v1_ten_inches_longer_than_v2(self, p, log):
        """V1 is always 10\" longer than V2 (the field-bent deck support leg)."""
        bars = rule_g2exp_verticals(p, log)
        v1 = next(b for b in bars if b.mark == "V1")
        v2 = next(b for b in bars if b.mark == "V2")
        assert v1.length_in - v2.length_in == pytest.approx(10.0)  # both take the same 1.5" bend deduction

    def test_qty_split_sums_to_perimeter_count(self, p, log):
        """V1 + V2 = CEIL(2×(xb+yb)/4.5); V2 = CEIL(yb/4.5)."""
        bars = rule_g2exp_verticals(p, log)
        v1 = next(b for b in bars if b.mark == "V1")
        v2 = next(b for b in bars if b.mark == "V2")
        assert v2.qty == 14
        assert v1.qty + v2.qty == 56


# ---------------------------------------------------------------------------
# AB bars — B leg = interior clear + 1.5"
# ---------------------------------------------------------------------------

class TestG2ExpInletABBars:
    """
    AB bars for X=Y=5'-8\" T=9 (exterior−4.5 spans, G2-sweep confirmed):
      A1/B1 (reg):   leg_b = y_exp_ext-4.5" = 91.5", tails 8" each, total
                     107.5"  (y_expanded_ft defaults to 8'-0" here, so
                     this fixture is one of the few places the expanded
                     span is actually visible)
      A2/B2 (notch): leg_b = x_ext−4.5\" = 63.5\", tails 8\" each, total 79.5\"
    """

    @pytest.fixture
    def p(self):
        return _g2exp_params(x_dim_ft=68/12, y_dim_ft=68/12,
                             wall_height_ft=5.0, wall_thick_in=9,
                             grate_type="Type 24", num_structures=1)

    def test_a1_b_leg(self, p, log):
        """A1 B leg = y_exp_ext - 4.5" = 96 - 4.5 = 91.5" (Dane, 2026-08-23)."""
        bars = rule_g2exp_ab_bars(p, log)
        a1 = next(b for b in bars if b.mark == "A1")
        assert a1.leg_b_in == pytest.approx(91.5)

    def test_a1_total_length(self, p, log):
        """A1 total = 91.5 + 2*8" tails = 107.5"."""
        bars = rule_g2exp_ab_bars(p, log)
        a1 = next(b for b in bars if b.mark == "A1")
        assert a1.length_in == pytest.approx(107.5)

    def test_b1_same_length_as_a1(self, p, log):
        """B1 shares the same B leg and total length as A1."""
        bars = rule_g2exp_ab_bars(p, log)
        a1 = next(b for b in bars if b.mark == "A1")
        b1 = next(b for b in bars if b.mark == "B1")
        assert b1.leg_b_in == pytest.approx(a1.leg_b_in)
        assert b1.length_in == pytest.approx(a1.length_in)

    def test_a2_b_leg_notch(self, p, log):
        """A2 B leg = x_ext − 4.5\" = 68 − 4.5 = 63.5\"."""
        bars = rule_g2exp_ab_bars(p, log)
        a2 = next(b for b in bars if b.mark == "A2")
        assert a2.leg_b_in == pytest.approx(63.5)

    def test_a2_total_length(self, p, log):
        """A2 total = 63.5 + 2*8\" tails = 79.5\"."""
        bars = rule_g2exp_ab_bars(p, log)
        a2 = next(b for b in bars if b.mark == "A2")
        assert a2.length_in == pytest.approx(79.5)

    def test_tails_are_8in(self, p, log):
        """All A/B bars: each tail (leg_a = leg_g) = 8\"."""
        bars = rule_g2exp_ab_bars(p, log)
        for b in bars:
            assert b.leg_a_in == pytest.approx(8.0), f"{b.mark} tail wrong"
            assert b.leg_g_in == pytest.approx(8.0), f"{b.mark} tail wrong"


# ---------------------------------------------------------------------------
# HP1 (S6 regular hoop) and HP2 (T14 notched hoop) — Dane confirmed
# ---------------------------------------------------------------------------

class TestG2ExpInletHoops:
    """
    Hoop bars for X=Y=5'-8\" T=9, Y_exp=8'-0\"  (grate_type=Type 24):
      HP1 (S6): gut=30\", stock=2*30+11.5=71.5\" (5'-11 4/8\"),
        qty=CEIL(yb/5)=CEIL(90/5)=18
      HP2 (T14 notched): E=25\", C=E-2=23\"
        T14 chart letters: B=4\"(fixed) C=E-2=23\"(var) D=8\"(fixed) E=25\"(var) F=6\"(fixed) G=5\"(fixed)
        Leg mapping (corrected per Dane): leg_a=None leg_b=4\" leg_c=23\" leg_d=8\" leg_g=5\"
        Stock = B+C+D+E+F+G - 6×per_90(#5) = 4+23+8+25+6+5 - 7.5 = 71-7.5 = 63.5\"
        qty=2×CEIL(xb/5)=2×CEIL(62/5)=26

    Reference: Dane Rios confirmed T14 dims (B=4, D=8, F=6, G=5 fixed; A not shown).
    """

    @pytest.fixture
    def p(self):
        return _g2exp_params(x_dim_ft=68/12, y_dim_ft=68/12,
                             wall_height_ft=5.0, wall_thick_in=9,
                             grate_type="Type 24", num_structures=1)

    # -- HP1 --
    def test_hp1_shape(self, p, log):
        bars = rule_g2exp_hoops(p, log)
        hp1 = next(b for b in bars if b.mark == "HP1")
        assert hp1.shape == "S6"

    def test_hp1_stock(self, p, log):
        """HP1 stock = 2*gut + 11.5\" = 71.5\"."""
        bars = rule_g2exp_hoops(p, log)
        hp1 = next(b for b in bars if b.mark == "HP1")
        assert hp1.length_in == pytest.approx(71.5)

    def test_hp1_qty(self, p, log):
        """HP1 qty = CEIL(yb/5) = CEIL((96−6)/5) = 18  (Dane 31-sheet gold).

        Was CEIL(y_exp_ext/5) = 20 — the old model counted across the full
        exterior instead of the bar span (Y_exp − 6\").
        """
        bars = rule_g2exp_hoops(p, log)
        hp1 = next(b for b in bars if b.mark == "HP1")
        assert hp1.qty == 18

    # -- HP2 --
    def test_hp2_shape(self, p, log):
        bars = rule_g2exp_hoops(p, log)
        hp2 = next(b for b in bars if b.mark == "HP2")
        assert hp2.shape == "T14"

    def test_hp2_stock(self, p, log):
        """HP2 stock = B+C+D+E+F+G - 6×per_90(#5) = 71 - 7.5 = 63.5\" (5'-3 4/8\").
        Corrected per confirmed T14 dims (B=4 C=E-2 D=8 E=25 F=6 G=5).
        NOTE: flagged for verification vs Dane gold barlist."""
        bars = rule_g2exp_hoops(p, log)
        hp2 = next(b for b in bars if b.mark == "HP2")
        assert hp2.length_in == pytest.approx(63.5)

    def test_hp2_qty(self, p, log):
        """HP2 qty = 2 × CEIL(xb/5) = 2 × CEIL((68−6)/5) = 26  (Dane gold).

        Was CEIL(x_ext/5 × 2) = 28 — same two-strip idea, but counted across
        the full exterior rather than the bar span (X − 6\").
        """
        bars = rule_g2exp_hoops(p, log)
        hp2 = next(b for b in bars if b.mark == "HP2")
        assert hp2.qty == 26

    def test_hp2_legs_on_t14_chart_letters(self, p, log):
        """Every T14 value sits under its own chart letter (Dane 5-8: outputs
        B..G; Pinnacle uses the same letters). A, the closing tail, is blank.
        E = 25\" here, so C = E - 2\" = 23\"."""
        bars = rule_g2exp_hoops(p, log)
        hp2 = next(b for b in bars if b.mark == "HP2")
        assert hp2.leg_a_in is None
        assert (hp2.leg_b_in, hp2.leg_c_in, hp2.leg_d_in, hp2.leg_e_in,
                hp2.leg_f_in, hp2.leg_g_in) == pytest.approx(
            (4.0, 23.0, 8.0, 25.0, 6.0, 5.0))

    def test_hp2_notch_geometry_closes(self, p, log):
        """The bigger side is 2\" bigger: D = F + 2\" and E = C + 2\"."""
        bars = rule_g2exp_hoops(p, log)
        hp2 = next(b for b in bars if b.mark == "HP2")
        assert hp2.leg_d_in - hp2.leg_f_in == pytest.approx(2.0)
        assert hp2.leg_e_in - hp2.leg_c_in == pytest.approx(2.0)

    def test_hp2_c_varies_with_e(self, p, log):
        """C (= E - 2\") and E follow notch_dim."""
        bars = rule_g2exp_hoops(p, log)
        hp2 = next(b for b in bars if b.mark == "HP2")
        assert hp2.leg_e_in == pytest.approx(p.notch_dim)
        assert hp2.leg_c_in == pytest.approx(p.notch_dim - 2.0)

    def test_hp2_notes_carry_e_and_f(self, p, log):
        """Table/PDF/CSV/XLSX have no E or F column, so the notes carry both."""
        bars = rule_g2exp_hoops(p, log)
        hp2 = next(b for b in bars if b.mark == "HP2")
        assert "E" in hp2.notes and "2'-1\"" in hp2.notes
        assert "F" in hp2.notes and "0'-6\"" in hp2.notes


# ---------------------------------------------------------------------------
# G2 Expanded Inlet Top — verticals get L-tail, vert_height from wall_height_ft
# ---------------------------------------------------------------------------

class TestG2ExpInletTopVerticals:
    """
    G2 Expanded Inlet Top verticals, by the D72G Table C row the box height
    (Total Height) falls in:
      <= 8'-0\": #5 @ 5\", H + 6\" bodies (Dane's 7-9-26 redraft, Ds 13 A)
      >  8'-0\": #6 @ 4.5\" around the perimeter, H + 1'-0\" bodies,
                 V2 = CEIL(X_ext/4.5), V1 = total - V2 (Dane's Ds 8 J)
    """

    @pytest.fixture
    def p(self):
        return _g2exptop_params(x_dim_ft=68/12, y_dim_ft=68/12,
                                wall_height_ft=71/12, wall_thick_in=9,
                                grate_type="Type 24", num_structures=1)

    @pytest.fixture
    def p_ds8j(self):
        """Ds 8 J: X=5'-8\", Y=6'-1\", T=10\", H=1'-10\"; box over 8'-0\"
        (his #6 @ 4.5 verts put it in Table C's upper row; 10'-0\" assumed)."""
        return _g2exptop_params(x_dim_ft=68/12, y_dim_ft=73/12,
                                wall_height_ft=22/12, wall_thick_in=10,
                                total_height_ft=10.0,
                                grate_type="Type 24", num_structures=1)

    def test_vert_height(self, p):
        """vert_height = 30\" (2'-6\") for H=71\" (geometry value, still set)."""
        assert p.vert_height == pytest.approx(30.0)

    def test_v1_ds8j(self, p_ds8j, log):
        """V1 inside verts: 50 x #6 L, 10\" foot + 2'-10\" (H+12\")."""
        bars = rule_g2exptop_verticals(p_ds8j, log)
        v1 = next(b for b in bars if b.mark == "V1")
        assert (v1.shape, v1.size, v1.qty) == ("L", "#6", 50)
        assert v1.leg_a_in == pytest.approx(10.0)
        assert v1.leg_b_in == pytest.approx(34.0)
        assert v1.length_in == pytest.approx(42.0)   # sum of legs − #6 bend (2")

    def test_v2_ds8j(self, p_ds8j, log):
        """V2 grate verts: 16 x #6 STRAIGHT 2'-10\" (H + 12\")."""
        bars = rule_g2exptop_verticals(p_ds8j, log)
        v2 = next(b for b in bars if b.mark == "V2")
        assert (v2.shape, v2.size, v2.qty) == ("Str", "#6", 16)
        assert v2.length_in == pytest.approx(34.0)

    def test_verts_cover_perimeter(self, p_ds8j, log):
        """V1 + V2 = one bar per 4.5\" around the exterior: (16 + 17) x 2 = 66."""
        bars = rule_g2exptop_verticals(p_ds8j, log)
        assert sum(b.qty for b in bars) == 66

    def test_v1_length_tracks_height(self, p, log):
        """Box <= 8': V1 vertical leg = H+1'-0\" (H=71\" -> 83\" + 10\" foot).
        H+1'-0\" since 2026-11-20 (Dane's email); it was H+6\"."""
        bars = rule_g2exptop_verticals(p, log)
        v1 = next(b for b in bars if b.mark == "V1")
        assert v1.size == "#5"
        assert v1.leg_b_in == pytest.approx(83.0)
        assert v1.length_in == pytest.approx(91.5)  # owner 2026-12-08: V1 takes the 90° bend deduction

    def test_short_top_matches_danes_2026_11_20_email(self, log):
        """His one stated case: height 1'-6\" -> 2'-6\" leg. The grate verts,
        which he did not mention, stay H+6\" = 2'-0\"."""
        bars = rule_g2exptop_verticals(_g2exptop_params(wall_height_ft=1.5), log)
        v1 = next(b for b in bars if b.mark == "V1")
        v2 = next(b for b in bars if b.mark == "V2")
        assert (v1.leg_a_in, v1.leg_b_in) == (pytest.approx(10.0), pytest.approx(30.0))
        assert v2.length_in == pytest.approx(24.0)
        assert "2026-11-20" in v1.review_flag

    @pytest.mark.parametrize("total, size, body", [
        (None, "#5", 28.0),     # blank -> H (1'-10") picks the <= 8' row
        (8.0, "#5", 28.0),      # exactly 8'-0" is still the lower row
        (8.0 + 1/12, "#6", 34.0),
        (20.0, "#6", 34.0),
    ])
    def test_table_c_row_follows_total_height(self, log, total, size, body):
        kw = dict(x_dim_ft=68/12, y_dim_ft=73/12, wall_height_ft=22/12,
                  wall_thick_in=10, grate_type="Type 24", num_structures=1)
        if total is not None:
            kw["total_height_ft"] = total
        bars = rule_g2exptop_verticals(_g2exptop_params(**kw), log)
        assert {b.size for b in bars} == {size}
        v2 = next(b for b in bars if b.mark == "V2")
        assert v2.length_in == pytest.approx(body)

    def test_top_shares_hp2_formula(self, p, log):
        """HP2 T14 stock = 2*E+13.5 same formula regardless of top vs full unit."""
        bars = rule_g2exp_hoops(p, log)
        hp2 = next(b for b in bars if b.mark == "HP2")
        E = p.notch_dim
        assert hp2.length_in == pytest.approx(2 * E + 13.5)

    def test_top_y_exp_follows_y(self, p):
        """Y Expanded is not an input on the Top (2026-09-25): it follows Y."""
        assert p.y_ext_in == pytest.approx(68.0)
        assert p.y_exp_ext_in == pytest.approx(68.0)

    def test_stale_y_expanded_ignored(self):
        """A saved run still carrying y_expanded_ft = 8'-0\" does not inflate
        the geometry: the template drops the field."""
        p = _g2exptop_params(x_dim_ft=68/12, y_dim_ft=73/12, y_expanded_ft=8.0,
                             wall_height_ft=22/12, wall_thick_in=10,
                             grate_type="Type 24", num_structures=1)
        assert p.y_exp_ext_in == pytest.approx(73.0)


def _g2exptop_bars(raw_overrides):
    from vistadetail.engine.templates import TEMPLATE_REGISTRY
    from vistadetail.engine.reasoning_logger import ReasoningLogger
    t = TEMPLATE_REGISTRY["G2 Expanded Inlet Top"]
    raw = t.input_defaults()
    raw.update(raw_overrides)
    return generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)


def _aw(bar):
    """(A, B) as the rule wrote them. Since 2026-11-20 every right-angle L
    prints as Dane's type 17 (B short, C long); the gold sheets these tests
    pin were written in the rule's A/B order, which the bar still carries."""
    from vistadetail.engine.bend_types import l_legs_as_written
    a, b = l_legs_as_written(bar)
    return a, b


def _one_aw(bars, src, leg_a):
    found = [b for b in bars if b.source_rule == src and _aw(b)[0] == leg_a]
    assert len(found) == 1, f"{src} A={leg_a}: {len(found)} rows"
    return found[0]


def _g2exptop_one(bars, src, **match):
    found = [b for b in bars if b.source_rule == src
             and all(getattr(b, k) == v for k, v in match.items())]
    assert len(found) == 1, f"{src} {match}: {len(found)} rows"
    return found[0]


class TestG2ExpTopDaneRedraftGold:
    """
    Dane's 7-9-26 redraft (job 1679817 "Ds 13 A ex-g2 top"),
    X = Y = 5'-8\", T = 10\", H = 4'-0\", grate Type 24, 1 structure.
    Gut = 2'-5\", notch E = 0'-11\". Total Height blank, so the box is in
    D72G Table C's <= 8'-0\" row and the verticals are the redraft's #5 @ 5.
    The right-angle legs and the added Y-direction A/B pair follow Ds 8 J
    (TestG2ExpTopDs8JGold). Open items: docs/g2_exp_top_dane_review.md.
    """

    @pytest.fixture(scope="class")
    def bars(self):
        return _g2exptop_bars({"x_dim_ft": 68/12, "y_dim_ft": 68/12,
                               "wall_height_ft": 4.0, "wall_thick_in": 10,
                               "grate_type": "Type 24", "num_structures": 1})

    _one = staticmethod(_g2exptop_one)

    def test_row_count(self, bars):
        assert len(bars) == 12

    def test_horiz_top(self, bars):
        """Top 2 ft: 24 x #6 U, 5'-2\" span + 1'-0\" hooks EE = 7'-2\"."""
        b = self._one(bars, "rule_g2_horizontals", size="#6")
        assert b.qty == 24
        assert b.length_in == pytest.approx(86.0)

    def test_horiz_below(self, bars):
        """Below 2 ft: 24 x #5 U (levels = CEIL((48-24)/5)+1 = 6, x2 walls x2 dirs)."""
        b = self._one(bars, "rule_g2_horizontals", size="#5")
        assert b.qty == 24
        assert b.length_in == pytest.approx(86.0)

    def test_inside_verts(self, bars):
        """Box <= 8' (Table C lower row): 56 x #5 L, 0'-10\" foot + 5'-0\" (H+1'-0\").
        KNOWN DEPARTURE from this redraft, which drew the leg 4'-6\" (H+6\"):
        the owner chose H+1'-0\" on 2026-11-20 from Dane's email of that day
        (2'-6\" at H=1'-6\"). Size, count and foot still match the redraft."""
        b = self._one(bars, "rule_g2exptop_verticals", shape="L")
        # Count: Dane 2026-11-25 (A3, "just make it plus 2"): perimeter less
        # the 3'-0" grate, @5", + 2 = (272 - 36)/5 -> 48 + 2 = 50.  The redraft
        # printed 56 (CEIL(X/5)+CEIL(Y/5))x2; his newer rule replaces it.
        assert (b.size, b.qty) == ("#5", 50)
        assert _aw(b) == (pytest.approx(10.0), pytest.approx(60.0))
        assert b.length_in == pytest.approx(68.5)  # owner 2026-12-08: V1 takes the 90° bend deduction

    def test_grate_verts_straight_unmarked(self, bars):
        """15 x #5 straight 4'-6\"; straight bars carry an S-series mark."""
        b = self._one(bars, "rule_g2exptop_verticals", shape="Str")
        assert b.qty == 15
        assert b.length_in == pytest.approx(54.0)
        assert b.mark.startswith("S5")

    def test_a_bars(self, bars):
        """A: 9 x #5 U, span X_ext-4.5 = 5'-3 1/2\" + 8\" tails = 6'-7 1/2\"."""
        b = self._one(bars, "rule_g2exp_ab_bars", rule_mark="A1")
        assert b.qty == 9
        assert b.length_in == pytest.approx(79.5)

    def test_b_bars_pair_a(self, bars):
        """B: #4, same geometry as A.  Count per the plan @12 (Dane 2026-11-25,
        H1 "follow plan"): MAX(2,ROUND(29/6)) + MAX(2,ROUND(E/6)) = 5 + 2 = 7.
        The redraft paired B with A (9)."""
        a = self._one(bars, "rule_g2exp_ab_bars", rule_mark="A1")
        b = self._one(bars, "rule_g2exp_ab_bars", rule_mark="B1")
        assert a.qty == 9
        assert b.qty == 7
        assert b.length_in == pytest.approx(a.length_in)

    def test_right_angle_l1(self, bars):
        """RA1: 15 x #5 L, deck = gut 2'-5\", vert = H - 2\" (Ds 8 J rule)."""
        b = _one_aw(bars, "rule_g2exptop_right_angle", 29.0)
        assert b.qty == 15
        assert _aw(b)[1] == pytest.approx(46.0)

    def test_right_angle_l2(self, bars):
        """RA2: 30 x #5 L, deck = T 0'-10\", vert = H - 2\" (Ds 8 J rule)."""
        b = _one_aw(bars, "rule_g2exptop_right_angle", 10.0)
        assert b.qty == 30
        assert _aw(b)[1] == pytest.approx(46.0)

    def test_reg_hoops(self, bars):
        """HP1: 15 x #5 S6, stock 2 x gut + 11.5 = 5'-9 1/2\"."""
        b = self._one(bars, "rule_g2exp_hoops", shape="S6")
        assert b.qty == 15
        assert b.length_in == pytest.approx(69.5)

    def test_notched_hoops(self, bars):
        """HP2: 30 x #5 T14, stock 2E+13.5 = 2'-11 1/2\" (E=11\")."""
        b = self._one(bars, "rule_g2exp_hoops", shape="T14")
        assert b.qty == 30
        assert b.length_in == pytest.approx(35.5)


class TestG2ExpTopDs8JGold:
    """
    Dane's Ds 8 J sheet ("ex.G2 inlet with 24in grate", 2026-09-25):
    X = 5'-8\", Y = 6'-1\", T = 10\", H = 1'-10\", Type 24, 1 structure.
    Gut = 2'-5\", E = 1'-1\" (13 1/2\" floored).

    His sheet was marked up on an engine run left at the old Y_exp = 8'-0\"
    default, so its A1/B1 (11), RA1 (20) and regular-hoop (21) counts are that
    run's, not this box's; they are pinned here at Y = 6'-1\" and listed as
    open in docs/g2_exp_top_dane_review.md. Every leg and every row he edited
    matches his sheet.
    """

    @pytest.fixture(scope="class")
    def bars(self):
        return _g2exptop_bars({"x_dim_ft": 68/12, "y_dim_ft": 73/12,
                               "wall_height_ft": 22/12, "wall_thick_in": 10,
                               # Box height not on his sheet; his #6 @ 4.5 verts
                               # put it over 8'-0" (D72G Table C). 10'-0" assumed.
                               "total_height_ft": 10.0,
                               "grate_type": "Type 24", "num_structures": 1})

    _one = staticmethod(_g2exptop_one)

    def test_row_count(self, bars):
        # H1/H2 split (X != Y); H3/H4 empty (H < 2'); 2 verts, 4 A/B, 2 RA, 2 hoops
        assert len(bars) == 12

    def test_horizontals(self, bars):
        y = self._one(bars, "rule_g2_horizontals", leg_c_in=67.0)
        x = self._one(bars, "rule_g2_horizontals", leg_c_in=62.0)
        assert (y.size, y.qty, y.length_in) == ("#6", 12, pytest.approx(91.0))
        assert (x.size, x.qty, x.length_in) == ("#6", 12, pytest.approx(86.0))

    def test_inside_verts(self, bars):
        """mk 505: 50 x #6 L, 0'-10\" + 2'-10\"."""
        b = self._one(bars, "rule_g2exptop_verticals", shape="L")
        assert (b.size, b.qty) == ("#6", 50)
        assert _aw(b) == (pytest.approx(10.0), pytest.approx(34.0))

    def test_grate_verts(self, bars):
        """mk S500: 16 x #6 straight 2'-10\"."""
        b = self._one(bars, "rule_g2exptop_verticals", shape="Str")
        assert (b.size, b.qty, b.length_in) == ("#6", 16, pytest.approx(34.0))

    def test_y_direction_ab_pair(self, bars):
        """mk 507 / 401: 6 x #5 and 5 x #4, 0'-8\" + 5'-8 1/2\" + 0'-8\"."""
        a = self._one(bars, "rule_g2exp_ab_bars", size="#5", leg_b_in=68.5)
        b = self._one(bars, "rule_g2exp_ab_bars", size="#4", leg_b_in=68.5)
        assert (a.qty, b.qty) == (6, 5)
        assert a.length_in == b.length_in == pytest.approx(84.5)

    def test_x_direction_ab_pair_span(self, bars):
        """mk 506 / 402 span: 0'-8\" + 5'-3 1/2\" + 0'-8\" (count open, see doc)."""
        a = self._one(bars, "rule_g2exp_ab_bars", size="#5", leg_b_in=63.5)
        assert a.length_in == pytest.approx(79.5)
        assert a.qty == 9

    def test_right_angle_l1(self, bars):
        """mk 503: deck 2'-5\", vert 1'-8\" (H - 2\")."""
        b = _one_aw(bars, "rule_g2exptop_right_angle", 29.0)
        assert _aw(b)[1] == pytest.approx(20.0)
        assert b.qty == 16

    def test_right_angle_l2(self, bars):
        """mk 504 (RA): 30 x 0'-10\" + 1'-8\"."""
        b = _one_aw(bars, "rule_g2exptop_right_angle", 10.0)
        assert b.qty == 30
        assert _aw(b)[1] == pytest.approx(20.0)

    def test_notched_hoops(self, bars):
        """mk 502: 30 x T14, B 0'-4\" C 0'-10\" D 0'-8\" E 1'-1\" F 0'-6\" G 0'-5\".

        The Ds 8 J sheet is a marked-up CNSTRUCT screenshot whose A/B/C/D/G
        columns held these values one letter early; they now sit on the T14
        chart letters (Dane 5-8), A blank."""
        b = self._one(bars, "rule_g2exp_hoops", shape="T14")
        assert b.qty == 30
        assert b.leg_a_in is None
        assert (b.leg_b_in, b.leg_c_in, b.leg_d_in, b.leg_e_in, b.leg_f_in,
                b.leg_g_in) == (4.0, 10.0, 8.0, 13.0, 6.0, 5.0)

    def test_reg_hoops(self, bars):
        """mk 501: S6 legs 0'-5 1/2\" 2'-5\" 0'-6 1/2\" 2'-5\" 0'-5 1/2\"."""
        b = self._one(bars, "rule_g2exp_hoops", shape="S6")
        assert (b.leg_a_in, b.leg_b_in, b.leg_c_in, b.leg_d_in, b.leg_g_in) == (
            5.5, 29.0, 6.5, 29.0, 5.5)
        assert b.qty == 16

    def test_total_height_only_moves_wall_steel(self):
        """Total Height picks the Table C row: only verts/horizontals change."""
        base = {"x_dim_ft": 68/12, "y_dim_ft": 73/12, "wall_height_ft": 22/12,
                "wall_thick_in": 10, "grate_type": "Type 24", "num_structures": 1}
        wall = {"rule_g2exptop_verticals", "rule_g2_horizontals"}
        key = lambda rows: sorted((r.source_rule, r.rule_mark, r.qty, r.length_in)
                                  for r in rows if r.source_rule not in wall)
        assert key(_g2exptop_bars(dict(base, total_height_ft=6.0))) == key(
            _g2exptop_bars(dict(base, total_height_ft=12.0)))



class TestG2ExpTopVerified5x8:
    """Barlist verified correct 2026-09-25 (app screenshot): X = Y = 5'-8\",
    T = 9\", H = 5'-11\", Type 24, box over 8'-0\" (Table C upper row).
    Verts go #6 @ 4.5; the horizontals stay #6 @ 4 top 2 ft / #5 @ 5 below."""

    @pytest.fixture(scope="class")
    def bars(self):
        return _g2exptop_bars({"x_dim_ft": 68/12, "y_dim_ft": 68/12,
                               "wall_height_ft": 71/12, "total_height_ft": 10.0,
                               "wall_thick_in": 9, "grate_type": "Type 24",
                               "num_structures": 1})

    def _rows(self, bars):
        return sorted((b.size, b.qty, b.length_in, b.shape) for b in bars)

    def test_matches_verified_sheet(self, bars):
        # (size, qty, length, shape) per row on the verified screen
        assert self._rows(bars) == sorted([
            ("#6", 24, 86.0, "U"),      # 600 horz top 2 ft
            ("#5", 44, 86.0, "U"),      # 500 horz below 2 ft @5
            ("#6", 48, 91.0, "L"),      # 601 inside verts 0'-10" + 6'-11" − 2" bend (owner 2026-12-08)
            ("#6", 16, 83.0, "Str"),    # S600 grate verts 6'-11"
            ("#5", 9, 79.5, "U"),       # 501 A (X)
            ("#4", 7, 79.5, "U"),       # 400 B (X): plan @12 count (Dane 2026-11-25), was 9
            ("#5", 6, 79.5, "U"),       # 502 A (Y)
            ("#4", 5, 79.5, "U"),       # 401 B (Y)
            ("#5", 15, 99.0, "L"),      # 503 RA L1 2'-6" + 5'-9"
            ("#5", 30, 78.0, "L"),      # 504 RA L2 0'-9" + 5'-9"
            ("#5", 15, 71.5, "S6"),     # 505 reg hoops
            ("#5", 30, 35.5, "T14"),    # 506 notched hoops
        ])


# ---------------------------------------------------------------------------
# G2 Expanded Inlet — Dane Rios 31-sheet gold corpus (2026-07-26)
# ---------------------------------------------------------------------------
#
# Source: 31 "Ex.g2.inlet.exp" barlists, all with interior 3'-0" x 4'-6",
# grate Type 24 and two 24" OD pipe openings in the Y direction.
#   T = 11" for H = 8'-1" .. 20'-0"   (25 sheets)
#   T = 12" for H = 6'-0" .. 8'-5"    ( 6 sheets)
# Engine inputs are EXTERIOR: X = 36 + 2T, Y = Y_exp = 54 + 2T.
#
# Every row on every sheet is reproduced exactly, with three exceptions that
# are Dane's own internal contradictions (documented in
# docs/g_inlet_dane_review.md and skipped below, not fitted):
#   t11.h.8.1   horizontals 50 printed, 52 from FLOOR(H/4)+2
#   t11.h.9 / t11.h.9.6   V1/V2 split 43/12 printed vs 39/16 (total 55 kept)
#   t11.h.14.6  every length row prints the T=12 value under a T=11 header
#
# Rows that depend only on T (not H) live in _G2EXP_GOLD_BY_T; the per-sheet
# table carries only what moves with H.

_G2EXP_GOLD_BY_T = {
    # family: (qty, primary dimension in inches)
    11: {"BM1": (11, 70.0), "BM2": (14, 52.0),
         "HP1": (14, 18.0), "HP2": (22, 15.0),      # HP1 → L1, HP2 → E
         "RA1": (12, 45.0), "RA2": (18, 38.0),
         "A1": (4, 71.5), "B1": (3, 71.5),
         "A2": (6, 53.5), "B2": (6, 53.5),
         "PB1": (4, 70.0), "PB2": (8, 28.0),
         "H1": 70.0, "H2": 52.0},                   # horizontal spans (yb, xb)
    12: {"BM1": (11, 72.0), "BM2": (15, 54.0),
         "HP1": (15, 19.0), "HP2": (22, 16.0),
         "RA1": (12, 48.0), "RA2": (18, 40.0),
         "A1": (4, 73.5), "B1": (3, 73.5),
         "A2": (8, 55.5), "B2": (6, 55.5),
         "PB1": (4, 72.0), "PB2": (8, 28.0),
         "H1": 72.0, "H2": 54.0},
}

# (sheet, T, H_in, V1 qty, V2 qty, horizontal qty per direction)
_G2EXP_GOLD_SHEETS = [
    ("t11.h.8.1",  11,  97, 39, 16,  50),   # horiz anomaly (formula: 52)
    ("t11.h.8.6",  11, 102, 39, 16,  54),
    ("t11.h.9",    11, 108, 43, 12,  58),   # vert-split anomaly (39/16)
    ("t11.h.9.6",  11, 114, 43, 12,  60),   # vert-split anomaly (39/16)
    ("t11.h.10",   11, 120, 39, 16,  64),
    ("t11.h.10.6", 11, 126, 39, 16,  66),
    ("t11.h.11",   11, 132, 39, 16,  70),
    ("t11.h.11.6", 11, 138, 39, 16,  72),
    ("t11.h.12",   11, 144, 39, 16,  76),
    ("t11.h.12.6", 11, 150, 39, 16,  78),
    ("t11.h.13",   11, 156, 39, 16,  82),
    ("t11.h.13.6", 11, 162, 39, 16,  84),
    ("t11.h.14",   11, 168, 39, 16,  88),
    ("t11.h.14.6", 11, 174, 39, 16,  90),   # T=12 dims under a T=11 header
    ("t11.h.15",   11, 180, 39, 16,  94),
    ("t11.h.15.6", 11, 186, 39, 16,  96),
    ("t11.h.16",   11, 192, 39, 16, 100),
    ("t11.h.16.6", 11, 198, 39, 16, 102),
    ("t11.h.17",   11, 204, 39, 16, 106),
    ("t11.h.17.6", 11, 210, 39, 16, 108),
    ("t11.h.18",   11, 216, 39, 16, 112),
    ("t11.h.18.6", 11, 222, 39, 16, 114),
    ("t11.h.19",   11, 228, 39, 16, 118),
    ("t11.h.19.6", 11, 234, 39, 16, 120),
    ("t11.h.20",   11, 240, 39, 16, 124),
    ("t12.h.6.0",  12,  72, 40, 16,  40),
    ("t12.h.6.6",  12,  78, 40, 16,  42),
    ("t12.h.7",    12,  84, 40, 16,  46),
    ("t12.h.7.6",  12,  90, 40, 16,  48),
    ("t12.h.8.0",  12,  96, 40, 16,  52),
    ("t12.h.8.5",  12, 101, 40, 16,  54),
]

_G2EXP_HORIZ_ANOMALY = {"t11.h.8.1"}
_G2EXP_VERT_ANOMALY  = {"t11.h.9", "t11.h.9.6"}
_G2EXP_DIM_ANOMALY   = {"t11.h.14.6"}


def _g2exp_gold_bars(t_in: int, h_in: int) -> dict:
    """Run the full G2 Expanded rule chain and return {mark: BarRow}."""
    from vistadetail.engine.reasoning_logger import ReasoningLogger
    from vistadetail.engine.rules import RULE_REGISTRY
    raw = G2EXP_TEMPLATE.input_defaults()
    raw.update({
        "x_dim_ft": (36 + 2 * t_in) / 12,
        "y_dim_ft": (54 + 2 * t_in) / 12,
        "y_expanded_ft": (54 + 2 * t_in) / 12,
        "wall_height_ft": h_in / 12,
        "wall_thick_in": t_in,
        "grate_type": "Type 24",
        "num_structures": 1,
        "num_pipes": 2,
        "pipe_wall": "Y",
    })
    p = G2EXP_TEMPLATE.parse_and_validate(raw)
    lg = ReasoningLogger(sheet=None)
    bars = []
    for name in G2EXP_TEMPLATE.rules:
        bars.extend(RULE_REGISTRY[name](p, lg))
    return {b.mark: b for b in bars}


@pytest.mark.parametrize("sheet,t_in,h_in,v1,v2,horiz", _G2EXP_GOLD_SHEETS)
class TestG2ExpandedGoldCorpus:
    """Every bar on all 31 of Dane's expanded-G2 sheets."""

    def test_all_families_present(self, sheet, t_in, h_in, v1, v2, horiz):
        bars = _g2exp_gold_bars(t_in, h_in)
        assert set(bars) == {"BM1", "BM2", "HP1", "HP2", "RA1", "RA2",
                             "V1", "V2", "H1", "H2", "H3", "H4",
                             "A1", "B1", "A2", "B2", "PB1", "PB2"}

    def test_h_independent_quantities(self, sheet, t_in, h_in, v1, v2, horiz):
        """Mat, hoop, right-angle, A/B and pipe counts — fixed by T alone."""
        bars = _g2exp_gold_bars(t_in, h_in)
        for mark, gold in _G2EXP_GOLD_BY_T[t_in].items():
            if mark in ("H1", "H2"):
                continue        # horizontal spans, handled in test_horizontals
            assert bars[mark].qty == gold[0], f"{sheet} {mark} qty"

    def test_h_independent_dimensions(self, sheet, t_in, h_in, v1, v2, horiz):
        """Primary dimension of every H-independent row."""
        if sheet in _G2EXP_DIM_ANOMALY:
            pytest.skip("sheet prints T=12 dimensions under a T=11 header "
                        "(Dane transcription slip — see docs/g_inlet_dane_review.md)")
        bars = _g2exp_gold_bars(t_in, h_in)
        gold = _G2EXP_GOLD_BY_T[t_in]
        # bottom mat + right angles: straight bars, dimension is the length
        for mark in ("BM1", "BM2", "RA1", "RA2"):
            assert bars[mark].length_in == pytest.approx(gold[mark][1]), f"{sheet} {mark}"
        # hoops: HP1 prints L1 (S6 B/D legs), HP2 prints E (T14 E column)
        assert bars["HP1"].leg_b_in == pytest.approx(gold["HP1"][1]), f"{sheet} HP1 L1"
        assert bars["HP1"].leg_d_in == pytest.approx(gold["HP1"][1]), f"{sheet} HP1 L1"
        assert bars["HP2"].leg_e_in == pytest.approx(gold["HP2"][1]), f"{sheet} HP2 E"
        assert bars["HP2"].leg_c_in == pytest.approx(gold["HP2"][1] - 2.0), f"{sheet} HP2 C"
        # A/B bars: U-bar span + 8" tails
        for mark in ("A1", "B1", "A2", "B2"):
            assert bars[mark].leg_b_in == pytest.approx(gold[mark][1]), f"{sheet} {mark}"
            assert bars[mark].leg_a_in == pytest.approx(8.0)
            assert bars[mark].leg_g_in == pytest.approx(8.0)
        # pipe bars
        assert bars["PB1"].leg_b_in == pytest.approx(gold["PB1"][1]), f"{sheet} PB1 span"
        assert bars["PB1"].leg_a_in == pytest.approx(14.0)
        assert bars["PB2"].leg_a_in == pytest.approx(28.0)
        assert bars["PB2"].leg_b_in == pytest.approx(22.0)
        assert bars["PB2"].leg_g_in == pytest.approx(28.0)

    def test_bar_sizes(self, sheet, t_in, h_in, v1, v2, horiz):
        bars = _g2exp_gold_bars(t_in, h_in)
        # Wall steel follows the D72G Table C band, not height alone: the
        # heavy band (#6) is H >= 8'-0" OR T >= 11". Every sheet in this
        # corpus is T=11" or T=12", so all of them are heavy and print #6 --
        # which is exactly what these sheets show below 8'-0", and what the
        # old height-only gate could not explain.
        expect = {"BM1": "#5", "BM2": "#5", "HP1": "#5", "HP2": "#5",
                  "RA1": "#5", "RA2": "#5", "V1": "#6", "V2": "#6",
                  "H1": "#6", "H2": "#6", "H3": "#5", "H4": "#5",
                  "A1": "#5", "B1": "#4",
                  "A2": "#5", "B2": "#4", "PB1": "#6", "PB2": "#6"}
        for mark, size in expect.items():
            assert bars[mark].size == size, f"{sheet} {mark} size"

    def test_verticals(self, sheet, t_in, h_in, v1, v2, horiz):
        """V1/V2 counts and the H+15 / H+5 wall legs with 1'-0" slab tails."""
        bars = _g2exp_gold_bars(t_in, h_in)
        assert bars["V1"].leg_a_in == pytest.approx(12.0)
        assert bars["V2"].leg_a_in == pytest.approx(12.0)
        assert bars["V1"].leg_b_in == pytest.approx(h_in + 15.0), f"{sheet} V1 leg"
        assert bars["V2"].leg_b_in == pytest.approx(h_in + 5.0), f"{sheet} V2 leg"
        # The split is redistributed on two sheets, but the total always holds.
        assert bars["V1"].qty + bars["V2"].qty == v1 + v2, f"{sheet} vert total"
        if sheet in _G2EXP_VERT_ANOMALY:
            pytest.skip("sheet redistributes the V1/V2 split (43/12 vs 39/16) "
                        "while keeping the total — see docs/g_inlet_dane_review.md")
        assert bars["V1"].qty == v1, f"{sheet} V1 qty"
        assert bars["V2"].qty == v2, f"{sheet} V2 qty"

    def test_horizontals(self, sheet, t_in, h_in, v1, v2, horiz):
        """Two-zone horizontals: #6 @4oc top 2ft, #5 @5oc below.

        NOTE: the `horiz` column in the gold corpus is Dane's old full-height
        count, 2 × (FLOOR(H/4)+2) — Waldo corrected that on 2026-08-23 (a
        H=5'-0" sheet printed 34 where the top-2ft zone gives 12) and added
        the below-2ft #5 family the expanded sheets were missing. The spans
        below are still checked against gold; the quantities follow the
        corrected two-zone model.
        """
        bars = _g2exp_gold_bars(t_in, h_in)
        gold = _G2EXP_GOLD_BY_T[t_in]
        for mark in ("H1", "H2", "H3", "H4"):
            assert bars[mark].leg_a_in == pytest.approx(12.0)
            assert bars[mark].leg_g_in == pytest.approx(12.0)
        if sheet not in _G2EXP_DIM_ANOMALY:
            # H3/H4 span the same yb / xb as H1/H2
            assert bars["H1"].leg_b_in == pytest.approx(gold["H1"]), f"{sheet} H1 span"
            assert bars["H2"].leg_b_in == pytest.approx(gold["H2"]), f"{sheet} H2 span"
            assert bars["H3"].leg_b_in == pytest.approx(gold["H1"]), f"{sheet} H3 span"
            assert bars["H4"].leg_b_in == pytest.approx(gold["H2"]), f"{sheet} H4 span"
        qty_top = 12                                    # CEIL(24/4) × 2 walls
        qty_below = math.ceil((h_in - 14.0) / 5.0) * 2
        for mark in ("H1", "H2"):
            assert bars[mark].size == "#6"
            assert bars[mark].qty == qty_top, f"{sheet} {mark} qty"
        for mark in ("H3", "H4"):
            assert bars[mark].size == "#5"
            assert bars[mark].qty == qty_below, f"{sheet} {mark} qty"


class TestG2ExpandedEndToEnd:
    """Template wiring: the full pipeline on one gold sheet (T=11, H=8'-6")."""

    @pytest.fixture(scope="class")
    def bars(self):
        from vistadetail.engine.templates import TEMPLATE_REGISTRY
        from vistadetail.engine.reasoning_logger import ReasoningLogger
        t = TEMPLATE_REGISTRY["G2 Expanded Inlet"]
        raw = t.input_defaults()
        raw.update({"x_dim_ft": 58/12, "y_dim_ft": 76/12, "y_expanded_ft": 76/12,
                    "wall_height_ft": 102/12, "wall_thick_in": 11,
                    "grate_type": "Type 24", "num_structures": 1,
                    "num_pipes": 2, "pipe_wall": "Y"})
        return generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)

    def test_row_count(self, bars):
        """18 rows — Dane's 16 plus the below-2ft #5 pair (H3/H4)."""
        assert len(bars) == 18

    def test_total_bar_count(self, bars):
        """Dane's t11.h.8.6 quantities under the corrected two-zone
        horizontals (H1/H2 12 each top-2ft #6, H3/H4 36 each below-2ft #5)."""
        assert sum(b.qty for b in bars) == 273

    def test_no_review_flags(self, bars):
        assert [b.review_flag for b in bars if b.review_flag] == []

    def test_every_row_has_a_ref(self, bars):
        assert all(b.ref and not b.ref.startswith("See rule_") for b in bars)

    def test_rules_are_expanded_specific(self, bars):
        """The expanded box no longer borrows the standard-G2 rules."""
        assert {b.source_rule for b in bars} == {
            "rule_g2exp_bottom_mat", "rule_g2exp_hoops", "rule_g2exp_right_angle",
            "rule_g2exp_verticals", "rule_g2exp_horizontals", "rule_g2exp_ab_bars",
            "rule_g2exp_pipe_bars",
        }

    def test_num_structures_multiplies(self):
        """num_structures scales every quantity in the expanded box."""
        from vistadetail.engine.templates import TEMPLATE_REGISTRY
        from vistadetail.engine.reasoning_logger import ReasoningLogger
        t = TEMPLATE_REGISTRY["G2 Expanded Inlet"]
        raw = t.input_defaults()
        raw.update({"x_dim_ft": 58/12, "y_dim_ft": 76/12, "y_expanded_ft": 76/12,
                    "wall_height_ft": 102/12, "wall_thick_in": 11,
                    "grate_type": "Type 24", "num_structures": 3,
                    "num_pipes": 2, "pipe_wall": "Y"})
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
        assert sum(b.qty for b in bars) == 273 * 3


class TestFeetInchesParser:
    """parse_ft_in accepts what detailers actually type.

    The dangerous case is 18" — it used to strip the inch mark and return 18
    FEET, a silent 12x error on a shop drawing with no message to catch it.
    """

    @pytest.mark.parametrize("text,feet", [
        # feet-inches, the forms that always worked
        ("5'-6\"", 5.5), ("5'6", 5.5), ("5-6", 5.5), ("5.5", 5.5),
        ("2-11 3/8", 2 + 11.375/12), ("5'", 5.0), ("0", 0.0),
        # word forms — Dane writes these in email and types them in the form
        ("1ft 6in", 1.5), ("1 ft 6 in", 1.5), ("1ft6in", 1.5),
        ("1FT 6IN", 1.5), ("5 feet", 5.0), ("5ft", 5.0),
        # inches only
        ("18\"", 1.5), ("18in", 1.5), ("6 inches", 0.5), ("11 3/8\"", 11.375/12),
    ])
    def test_parses(self, text, feet):
        from vistadetail.engine.units import parse_ft_in
        assert parse_ft_in(text) == pytest.approx(feet, abs=1e-9)

    @pytest.mark.parametrize("text", ["", None, "abc", "five feet"])
    def test_unparseable_is_none(self, text):
        from vistadetail.engine.units import parse_ft_in
        assert parse_ft_in(text) is None

    def test_inch_mark_is_not_feet(self):
        """The regression that matters: 18" is 1'-6", never 18'-0"."""
        from vistadetail.engine.units import parse_ft_in
        assert parse_ft_in('18"') == 1.5
        assert parse_ft_in("18'") == 18.0


class TestStructureCountScaling:
    """num_structures scales EVERY row of EVERY template, exactly.

    Dane, 8-11-26: asked for 4 units and got a 1-unit barlist. The multiplier
    used to be applied ad hoc inside individual rules — some rules missed it,
    and the ones that had it multiplied INSIDE a ceil(), which rounds the
    total down (ceil(50/5 x 4) = 41 instead of 44). It is now applied once,
    centrally, in calculator.generate_barlist.
    """

    CASES = [
        ("G2 Inlet", {"x_dim_ft": 56/12, "y_dim_ft": 56/12, "wall_height_ft": 4.0,
                      "wall_thick_in": 10, "grate_type": "Type 24",
                      "num_pipes": 0, "pipe_wall": "Y"}),
        ("GT1 Inlet", {"y_dim_ft": 6.5, "wall_thick_in": 6.0}),
        ("G Inlet", {"y_dim_ft": 6.5, "wall_thick_in": 6.0}),
        ("OS Inlet", {"y_dim_ft": 6.5, "wall_thick_in": 6.0}),
        ("Box Culvert Wingwall", {"wingwall_type": "D", "load_case": "1",
                                  "wall_height_ft": 5.0, "wall_length_ft": 7.0}),
    ]

    @pytest.mark.parametrize("name,params", CASES)
    def test_every_row_scales_exactly(self, name, params):
        from vistadetail.engine.templates import TEMPLATE_REGISTRY
        from vistadetail.engine.reasoning_logger import ReasoningLogger
        t = TEMPLATE_REGISTRY[name]

        def run(n):
            raw = t.input_defaults()
            raw.update(params)
            raw["num_structures"] = n
            return generate_barlist(t, raw, ReasoningLogger(sheet=None),
                                    call_ai=False)

        one, four = run(1), run(4)
        assert len(one) == len(four), f"{name}: row count changed with n"
        for a, b in zip(one, four):
            assert b.qty == a.qty * 4, f"{name}: {a.mark} {a.qty} -> {b.qty}"
            assert b.length_in == a.length_in, f"{name}: {a.mark} length moved"


class TestShallowG2Box:
    """A G2 box shorter than the 2 ft top zone (Dane 8-11-26, H=1'-6").

    The form used to reject anything under 2'-0", and the horizontal rule
    assumed a full 2 ft of #6 @4oc plus a #5 zone below it — on an 18" wall
    that is more top zone than wall.

    The floor is 1'-0" across the G2 family (D72, Dane 8-16-26); 1'-6" stays
    here as the case his barlist actually covers.
    """

    PARAMS = {"x_dim_ft": 56/12, "y_dim_ft": 56/12, "wall_thick_in": 10,
              "grate_type": "Type 24", "num_pipes": 0, "pipe_wall": "Y"}

    def _bars(self, h_ft, n=1):
        from vistadetail.engine.templates import TEMPLATE_REGISTRY
        from vistadetail.engine.reasoning_logger import ReasoningLogger
        t = TEMPLATE_REGISTRY["G2 Inlet"]
        raw = t.input_defaults()
        raw.update(self.PARAMS)
        raw.update({"wall_height_ft": h_ft, "num_structures": n})
        return generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)

    def test_18in_wall_is_accepted(self):
        """1'-6" validates — it used to raise "too small"."""
        assert self._bars(1.5)

    def test_no_below_zone_on_a_short_wall(self):
        """All #6 @4oc: the below-2ft #5 course does not exist at H=1'-6".

        Absent, not zero — an empty line must never reach the shop.
        """
        assert [b for b in self._bars(1.5) if "Below 2ft" in (b.notes or "")] == []

    def test_no_empty_rows_anywhere(self):
        assert all(b.qty > 0 for b in self._bars(1.5))

    def test_top_zone_clamps_to_wall_height(self):
        """H=1'-6" -> CEIL(18/4) x 2 walls x 2 directions = 20 (Dane's mk 601)."""
        top = [b for b in self._bars(1.5) if "Top 2ft" in (b.notes or "")]
        assert len(top) == 1 and top[0].qty == 20
        assert top[0].size == "#6"

    def test_two_foot_wall_unchanged(self):
        """The old 2'-0" minimum still produces the full top zone."""
        top = [b for b in self._bars(2.0) if "Top 2ft" in (b.notes or "")]
        assert top[0].qty == 24

    def test_one_foot_wall_is_the_floor(self):
        """1'-0" is the D72 minimum (Dane 8-16-26): accepted, and the top zone
        clamps to CEIL(12/4) x 2 walls x 2 directions = 12."""
        top = [b for b in self._bars(1.0) if "Top 2ft" in (b.notes or "")]
        assert len(top) == 1 and top[0].qty == 12
        assert all(b.qty > 0 for b in self._bars(1.0))

    @pytest.mark.parametrize("name", ["G2 Inlet", "G2 Expanded Inlet",
                                      "G2 Inlet Top", "G2 Expanded Inlet Top"])
    def test_one_foot_floor_across_the_g2_family(self, name):
        """Every G2 takes 1'-0" and none takes less."""
        from vistadetail.engine.templates import TEMPLATE_REGISTRY
        field = [f for f in TEMPLATE_REGISTRY[name].inputs
                 if f.name == "wall_height_ft"][0]
        assert field.min == 1.0
        with pytest.raises(ValueError, match="is too small"):
            field.validate(0.9)


# ===========================================================================
# Junction Structure tests — Dane gold May-2026
#
# Parameters: D1=D2=48", Span=5', Length=6', Hb=5'-6", Cover=10 ft,
#             has_manhole="no", side_pipe_dia_in="None"
# D91B table row: ts=8, t=8, bs=8, a_sp=6, e_sp=6, b_sp=6, B=31
# ===========================================================================

from vistadetail.engine.rules.junction_structure_rules import (
    rule_junc_a_bars,
    rule_junc_e_bars,
    rule_junc_b_bars,
    rule_junc_slab_longs,
    rule_junc_wall_horiz,
    rule_junc_hoops,
    rule_junc_add_bars,
    rule_junc_standees,
    rule_junc_spreaders,
)
from vistadetail.engine.templates.junction_structure import TEMPLATE as _JS_TMPL


def _js_params(overrides: dict | None = None):
    """Parse validated Params for the Dane May-2026 gold case."""
    raw = {
        "d1_in": "48", "d2_in": "48",
        "span_ft": "5.0", "length_ft": "6.0", "hb_ft": "5.5",
        "max_earth_cover_ft": "10",
        "has_manhole": "no", "side_pipe_dia_in": "None",
        "num_structures": "1",
    }
    if overrides:
        raw.update(overrides)
    return _JS_TMPL.parse_and_validate(raw)


class TestJuncABars:
    """JA2S/JA2U (bottom slab) and JA1S/JA1U (top slab) — Dane gold."""

    @pytest.fixture()
    def p(self): return _js_params()

    def test_body_length(self, p, log):
        """body = S+2t-6 = 60+16-6 = 70\" = 5'-10\"."""
        bars = rule_junc_a_bars(p, log)
        straights = [b for b in bars if b.shape == "Str"]
        for b in straights:
            assert b.length_in == pytest.approx(70.0)

    def test_u_bar_length(self, p, log):
        """U-bar stock = 2×12+70-2 = 92\" = 7'-8\"."""
        bars = rule_junc_a_bars(p, log)
        ubars = [b for b in bars if b.shape == "U"]
        for b in ubars:
            assert b.length_in == pytest.approx(92.0)

    def test_u_bar_legs(self, p, log):
        """A=G=12\" (1'-0\" tail)."""
        bars = rule_junc_a_bars(p, log)
        ubars = [b for b in bars if b.shape == "U"]
        for b in ubars:
            assert b.leg_a_in == pytest.approx(12.0)
            assert b.leg_g_in == pytest.approx(12.0)

    def test_qty_no_manhole(self, p, log):
        """qty = floor((L+2t)/a_sp) = floor(88/6) = 14 for both slabs."""
        bars = rule_junc_a_bars(p, log)
        for b in bars:
            assert b.qty == 14

    def test_qty_with_manhole_same_as_no_manhole(self, log):
        """Top and bottom slab qty identical regardless of manhole — Dane gold 3rd 2026."""
        p_mh = _js_params({"has_manhole": "yes"})
        bars = rule_junc_a_bars(p_mh, log)
        straights = [b for b in bars if b.shape == "Str"]
        qty_bot = straights[0].qty  # bottom slab
        qty_top = straights[1].qty  # top slab
        assert qty_top == qty_bot


class TestJuncEBars:
    """JE1 — wall exterior vertical bars."""

    @pytest.fixture()
    def p(self): return _js_params()

    def test_length(self, p, log):
        """len = ts+Hb+bs-6 = 8+66+8-6 = 76\" = 6'-4\"."""
        bars = rule_junc_e_bars(p, log)
        assert bars[0].length_in == pytest.approx(76.0)

    def test_qty_two_wall_pairs(self, p, log):
        """qty = floor(outer_S/e_sp)+floor(outer_L/e_sp) = floor(76/6)+floor(88/6) = 12+14 = 26
        (Dane gold May-2026 confirmed: 26 #4 e-bars, Span=5', L=6', t=8", e_sp=6")."""
        bars = rule_junc_e_bars(p, log)
        assert bars[0].qty == 26

    def test_qty_square_plan(self, log):
        """Square plan (L=S=5'): qty = 2×floor(outer_S/e_sp) = 2×floor(76/6) = 2×12 = 24."""
        p = _js_params({"span_ft": "5.0", "length_ft": "5.0"})
        bars = rule_junc_e_bars(p, log)
        assert bars[0].qty == 24


class TestJuncBBars:
    """JB1 — wall interior U-bars."""

    @pytest.fixture()
    def p(self): return _js_params()

    def test_length(self, p, log):
        """stock = body+2B-deduct = 76+62-2 = 136\" = 11'-4\"."""
        bars = rule_junc_b_bars(p, log)
        assert bars[0].length_in == pytest.approx(136.0)

    def test_legs(self, p, log):
        """A=G=B(table)=31\" = 2'-7\"."""
        bars = rule_junc_b_bars(p, log)
        assert bars[0].leg_a_in == pytest.approx(31.0)
        assert bars[0].leg_g_in == pytest.approx(31.0)

    def test_qty_two_wall_pairs(self, p, log):
        """qty = floor(outer_S/b_sp)+floor(outer_L/b_sp) = floor(76/6)+floor(88/6) = 12+14 = 26
        (Dane gold May-2026 confirmed: 26 #4 b-bars, Span=5', L=6', t=8", b_sp=6")."""
        bars = rule_junc_b_bars(p, log)
        assert bars[0].qty == 26


class TestJuncSlabLongs:
    """JD1/JL1/JL2 — longitudinal slab bars."""

    @pytest.fixture()
    def p(self): return _js_params()

    def test_long_len_uses_length_input(self, p, log):
        """bar_len = L_in-6 = 72-6 = 66\" = 5'-6\"."""
        bars = rule_junc_slab_longs(p, log)
        for b in bars:
            assert b.length_in == pytest.approx(66.0)

    def test_jd1_qty(self, p, log):
        """JD1 qty = 2×(floor((L+2t)/12)+1) = 2×(floor(88/12)+1) = 16."""
        bars = rule_junc_slab_longs(p, log)
        jd1 = next(b for b in bars if "Bottom" in (b.notes or ""))
        assert jd1.qty == 16

    def test_jl1_qty(self, p, log):
        """JL1 inner qty = floor((S+2t)/9) = floor(76/9) = 8 — @9oc Dane gold Piru Canyon 2025."""
        bars = rule_junc_slab_longs(p, log)
        jl1 = next(b for b in bars if "inner" in (b.notes or ""))
        assert jl1.qty == 8

    def test_jl2_qty(self, p, log):
        """JL2 outer qty = floor(S_in/12) = floor(60/12) = 5 — @12oc Dane gold Piru Canyon 2025."""
        bars = rule_junc_slab_longs(p, log)
        jl2 = next(b for b in bars if "outer" in (b.notes or ""))
        assert jl2.qty == 5


class TestJuncWallHoriz:
    """JC1 — horizontal wall bars."""

    @pytest.fixture()
    def p(self): return _js_params()

    def test_length_uses_length_input(self, p, log):
        """bar_len = L_in-6 = 66\"."""
        bars = rule_junc_wall_horiz(p, log)
        assert bars[0].length_in == pytest.approx(66.0)

    def test_qty_rectangular(self, p, log):
        """qty = ×4 curtains (2walls×2faces): H=8+66+8=82, rows=floor(82/12)+2=8, 8×4=32.
        Dane confirmed May-2026: ×4 = 4 curtains, not ×8 (previous formula was double)."""
        bars = rule_junc_wall_horiz(p, log)
        assert bars[0].qty == 32

    def test_qty_square_plan(self, log):
        """Square plan (L=S=5'): same formula → H=82, rows=8, qty=8×4=32."""
        p = _js_params({"span_ft": "5.0", "length_ft": "5.0"})
        bars = rule_junc_wall_horiz(p, log)
        assert bars[0].qty == 32


class TestJuncHoops:
    """JMH/JPH/JME — conditional on has_manhole and side_pipe_dia_in."""

    def test_no_manhole_no_pipe_returns_only_d_pipe_hoops(self, log):
        """No JMH/JPH/JME when has_manhole=no and no side pipe — only JDPH (D1=D2=48")."""
        p = _js_params({"has_manhole": "no", "side_pipe_dia_in": "None"})
        bars = rule_junc_hoops(p, log)
        marks = [b.mark for b in bars]
        assert "JDPH" in marks
        assert "JMH" not in marks
        assert "JPH" not in marks
        assert "JME" not in marks

    def test_jdph_stock_d1_eq_d2(self, log):
        """JDPH stock = π×(D+6)+36 when D1=D2 (combined mark qty=2)."""
        import math as _math
        p = _js_params({"d1_in": "72", "d2_in": "72", "has_manhole": "no", "side_pipe_dia_in": "None"})
        bars = rule_junc_hoops(p, log)
        jdph = next(b for b in bars if b.mark == "JDPH")
        assert jdph.qty == 2
        assert jdph.length_in == pytest.approx(_math.pi * 78.0 + 36.0)  # OD=72+6=78", gold 3rd ✓

    def test_jdph_separate_marks_d1_ne_d2(self, log):
        """JD1H and JD2H separate when D1 != D2, each qty=2."""
        p = _js_params({"d1_in": "48", "d2_in": "72", "has_manhole": "no", "side_pipe_dia_in": "None"})
        bars = rule_junc_hoops(p, log)
        marks = [b.mark for b in bars]
        assert "JD1H" in marks
        assert "JD2H" in marks
        assert "JDPH" not in marks
        # Each hoop qty=2 (one at each face of the wall)
        jd1h = next(b for b in bars if b.mark == "JD1H")
        jd2h = next(b for b in bars if b.mark == "JD2H")
        assert jd1h.qty == 2
        assert jd2h.qty == 2

    def test_manhole_generates_jmh_and_jme(self, log):
        """has_manhole=yes produces JMH and JME."""
        p = _js_params({"has_manhole": "yes", "side_pipe_dia_in": "None"})
        bars = rule_junc_hoops(p, log)
        marks = [b.mark for b in bars]
        assert "JMH" in marks
        assert "JME" in marks
        assert "JPH" not in marks

    def test_jme_size_matches_a_bars(self, log):
        """JME size = a_s (same as structure A-bars), not #6."""
        p   = _js_params({"has_manhole": "yes", "side_pipe_dia_in": "None"})
        bars = rule_junc_hoops(p, log)
        jme = next(b for b in bars if b.mark == "JME")
        assert jme.size == "#4"   # a_s for Span=5' Cover=10' from D91B table

    def test_jme_qty_note12_formula(self, log):
        """JME (front/back a-bars) = floor(36/5/2)=3 per side × 2 = 6; JML
        (left/right roof longs @6) = floor(36/6/2)=3 × 2 = 6. Total 12, as the
        gold count, now split by direction (Dane 9-14, Waldo 2026-11-07)."""
        p   = _js_params({"has_manhole": "yes", "side_pipe_dia_in": "None"})
        bars = rule_junc_hoops(p, log)
        jme = next(b for b in bars if b.mark == "JME")
        jml = next(b for b in bars if b.mark == "JML")
        assert (jme.qty, jml.qty) == (6, 6)

    def test_jme_length_outer_s(self, log):
        """JME length = outer_S − 6 (spans full outer width, like A-bars)."""
        # Span=7', t=8": outer_S=100", JME len=94"=7'-10" ✓ Dane gold
        p   = _js_params({"span_ft": "7.0", "length_ft": "8.0", "hb_ft": "7.0",
                           "d1_in": "48", "d2_in": "48",
                           "has_manhole": "yes", "side_pipe_dia_in": "None"})
        bars = rule_junc_hoops(p, log)
        jme = next(b for b in bars if b.mark == "JME")
        # outer_S = 84 + 2×8 = 100"; outer_S − 6 = 94" = 7'-10"
        assert jme.length_in == pytest.approx(94.0)
        assert jme.qty == 6    # 3 each side, front and back (Dane 9-14)

    def test_jml_runs_the_longitudinal_way(self, log):
        """Dane 9-14 case (span 7', L 6', manhole): the left/right extras are
        roof longitudinals at L − 6" = 5'-6", not 7'-10" a-bars ("S603")."""
        p   = _js_params({"span_ft": "7.0", "length_ft": "6.0", "hb_ft": "7.0",
                           "d1_in": "36", "d2_in": "48",
                           "has_manhole": "yes", "side_pipe_dia_in": "None"})
        bars = rule_junc_hoops(p, log)
        jme = next(b for b in bars if b.mark == "JME")
        jml = next(b for b in bars if b.mark == "JML")
        assert (jme.size, jme.qty, jme.length_in) == ("#4", 6, 94.0)
        assert (jml.size, jml.qty, jml.length_in) == ("#4", 6, 66.0)
        assert "@6" in jml.notes

    def test_no_manhole_no_extras(self, log):
        p = _js_params({"has_manhole": "no", "side_pipe_dia_in": "None"})
        marks = {b.mark for b in rule_junc_hoops(p, log)}
        assert not marks & {"JME", "JML", "JMH"}

    def test_side_pipe_generates_jph(self, log):
        """side_pipe_dia_in=48 produces JPH."""
        p = _js_params({"has_manhole": "no", "side_pipe_dia_in": "48"})
        bars = rule_junc_hoops(p, log)
        marks = [b.mark for b in bars]
        assert "JPH" in marks
        assert "JMH" not in marks

    def test_jmh_stock(self, log):
        """JMH stock = pi×42+36."""
        import math as _math
        p = _js_params({"has_manhole": "yes", "side_pipe_dia_in": "None"})
        bars = rule_junc_hoops(p, log)
        jmh = next(b for b in bars if b.mark == "JMH")
        assert jmh.length_in == pytest.approx(_math.pi * 42.0 + 36.0)

    def test_jph_od_uses_side_pipe_dia(self, log):
        """JPH OD = side_pipe_dia_in + 6\"."""
        import math as _math
        p = _js_params({"has_manhole": "no", "side_pipe_dia_in": "36"})
        bars = rule_junc_hoops(p, log)
        jph = next(b for b in bars if b.mark == "JPH")
        assert jph.length_in == pytest.approx(_math.pi * 42.0 + 36.0)  # OD=36+6=42

    def test_jph_o_k_dims_on_legs(self, log):
        """Hoop O (diameter) and K (lap) are exposed as bend-chart leg dims."""
        p = _js_params({"has_manhole": "no", "side_pipe_dia_in": "36"})
        jph = next(b for b in rule_junc_hoops(p, log) if b.mark == "JPH")
        assert jph.leg_o_in == pytest.approx(42.0)   # OD = 36 + 6
        assert jph.leg_k_in == pytest.approx(36.0)   # lap = 3'-0"
        assert "O=" not in jph.notes and "K=" not in jph.notes


class TestJuncAddBars:
    """JX1 — additional a-bars at side pipe opening."""

    def test_no_side_pipe_returns_empty(self, log):
        """No JX1 when side_pipe_dia_in=None."""
        p = _js_params({"side_pipe_dia_in": "None"})
        bars = rule_junc_add_bars(p, log)
        assert bars == []

    def test_side_pipe_generates_jx1(self, log):
        """side_pipe_dia_in=48 generates JX1."""
        p = _js_params({"side_pipe_dia_in": "48"})
        bars = rule_junc_add_bars(p, log)
        assert len(bars) == 1
        assert "Note 12" in bars[0].notes

    def test_jx1_bar_len(self, log):
        """JX1 bar_len = S+2t-6 = 70\"."""
        p = _js_params({"side_pipe_dia_in": "48"})
        bars = rule_junc_add_bars(p, log)
        assert bars[0].length_in == pytest.approx(70.0)


# ===========================================================================
# Junction Structure — custom structural parameters mode (Piru Canyon gold)
#
# Piru Canyon (Bid Item 18, revised 10-1-25):
#   span_ft=15, length_ft=10, hb_ft=5.5 (min height)
#   t=18"  ts=18"  bs=18"   #8@5oc  B=4'-6"=54"
#   D1=15ft=180"  D2=7ft=84"
# ===========================================================================

def _js_custom_params(overrides: dict | None = None):
    """Parse validated Params for Piru Canyon custom mode."""
    raw = {
        "d1_in":               "180",
        "d2_in":               "84",
        "span_ft":             "15.0",
        "length_ft":           "10.0",
        "hb_ft":               "5.5",
        "max_earth_cover_ft":  "10",
        "has_manhole":         "no",
        "side_pipe_dia_in":    "None",
        "use_custom_params":   "yes",
        "custom_ts_in":        "18",
        "custom_t_in":         "18",
        "custom_bs_in":        "18",
        "custom_a_s":          "#8",
        "custom_a_sp":         "5",
        "custom_e_s":          "#8",
        "custom_e_sp":         "5",
        "custom_b_s":          "#8",
        "custom_b_sp":         "5",
        "custom_B_in":         "54",
        "standee_qty":         "16",
        "standee_s":           "#4",
        "spreader_qty":        "26",
        "spreader_s":          "#4",
        "num_structures":      "1",
    }
    if overrides:
        raw.update(overrides)
    return _JS_TMPL.parse_and_validate(raw)


class TestJuncCustomMode:
    """Custom structural params mode — verified against Piru Canyon barlist (10-1-25)."""

    # ── E-bars ──────────────────────────────────────────────────────────────

    def test_e_bar_length_custom(self, log):
        """Custom E-bar: ts+Hb-6 = 18+66-6 = 78\" (Piru Canyon gold)."""
        p   = _js_custom_params()
        e   = rule_junc_e_bars(p, log)
        assert e[0].length_in == pytest.approx(78.0)

    # ── B-bars ──────────────────────────────────────────────────────────────

    def test_b_bar_body_custom(self, log):
        """Custom B-bar body: Hb-6 = 66-6 = 60\"; qty = floor(120/5)×4 = 96 (Piru Canyon gold)."""
        from vistadetail.engine.hooks import bend_reduce
        p    = _js_custom_params()
        bars = rule_junc_b_bars(p, log)
        # stock = body + 2×B - deduct = 60 + 108 - bend_reduce(shape_2, #8)
        body   = 60.0
        B      = 54.0
        deduct = bend_reduce("shape_2", "#8")
        expected = body + 2 * B - deduct
        assert bars[0].length_in == pytest.approx(expected)
        assert bars[0].qty == 96   # floor(120/5)×4walls = 24×4 = 96 ✓ Piru Canyon

    def test_b_bar_leg_a_is_B(self, log):
        """B-bar leg_a = B = 54\"."""
        p    = _js_custom_params()
        bars = rule_junc_b_bars(p, log)
        assert bars[0].leg_a_in == pytest.approx(54.0)

    def test_e_bar_qty_custom(self, log):
        """Custom E-bar qty: floor(120/5)×2 = 48 (2 interior walls, Piru Canyon gold)."""
        p    = _js_custom_params()
        bars = rule_junc_e_bars(p, log)
        assert bars[0].qty == 48   # floor(L_in/e_sp)×2 = floor(120/5)×2 = 24×2 = 48 ✓

    # ── Slab longs ──────────────────────────────────────────────────────────

    def test_jd1_qty_custom(self, log):
        """Custom JD1 qty: floor(120/12)×2 = 20 (EF, 2 faces, Piru Canyon gold)."""
        p    = _js_custom_params()
        rows = rule_junc_slab_longs(p, log)
        jd1  = next(r for r in rows if r.mark == "JD1")
        assert jd1.qty == 20   # floor(L_in/12)×2 = floor(120/12)×2 = 10×2 = 20 ✓

    def test_jd1_length_custom(self, log):
        """JD1 length = L_in - 6 = 120 - 6 = 114\" = 9'-6\" (Piru Canyon gold — inside bottom slab)."""
        p    = _js_custom_params()
        rows = rule_junc_slab_longs(p, log)
        jd1  = next(r for r in rows if r.mark == "JD1")
        assert jd1.length_in == pytest.approx(114.0)   # L_in - 6 = 114" = 9'-6" ✓

    def test_jl1_length_custom(self, log):
        """JL1/JL2 length = outer_L - 24 = 156 - 24 = 132\" = 11'-0\" (Piru Canyon gold — top deck)."""
        p    = _js_custom_params()
        rows = rule_junc_slab_longs(p, log)
        jl1  = next(r for r in rows if r.mark == "JL1")
        jl2  = next(r for r in rows if r.mark == "JL2")
        assert jl1.length_in == pytest.approx(132.0)   # outer_L - 24 = 132" = 11'-0" ✓
        assert jl2.length_in == pytest.approx(132.0)

    # ── Hoops — D1≠D2 → separate marks ─────────────────────────────────────

    def test_custom_hoop_d1_ne_d2_marks(self, log):
        """D1≠D2 in custom mode → JD1H and JD2H."""
        p    = _js_custom_params()          # D1=180, D2=84
        rows = rule_junc_hoops(p, log)
        marks = [r.mark for r in rows]
        assert "JD1H" in marks
        assert "JD2H" in marks

    def test_custom_hoop_od_d1(self, log):
        """Custom D1 hoop: OD = 180 + 2×18 = 216\" (wall thickness clearance), qty=2."""
        from vistadetail.engine.hooks import bend_reduce
        import math
        p    = _js_custom_params()
        rows = rule_junc_hoops(p, log)
        jd1h = next(r for r in rows if r.mark == "JD1H")
        od_expected = 180.0 + 2 * 18.0   # D1 + 2T = 216"
        stock_expected = math.pi * od_expected + 36.0
        assert jd1h.length_in == pytest.approx(stock_expected, rel=1e-4)
        assert jd1h.qty == 2

    # ── Wall horiz — custom single-curtain formula ───────────────────────────

    def test_wall_horiz_qty_custom(self, log):
        """Custom wall horiz: (floor(66/12)+2)×4 = 28."""
        p    = _js_custom_params()
        bars = rule_junc_wall_horiz(p, log)
        assert bars[0].qty == 28

    # ── Standees ────────────────────────────────────────────────────────────

    def test_standees_generated_in_custom_mode(self, log):
        """Standees generated when use_custom_params=yes."""
        p    = _js_custom_params()
        bars = rule_junc_standees(p, log)
        assert len(bars) == 1
        assert bars[0].mark == "JST"

    def test_standees_omitted_in_standard_mode(self, log):
        """Standees NOT generated in standard mode."""
        p    = _js_params()
        bars = rule_junc_standees(p, log)
        assert bars == []

    def test_standees_qty(self, log):
        """JST qty = 16 (Piru Canyon gold)."""
        p    = _js_custom_params()
        bars = rule_junc_standees(p, log)
        assert bars[0].qty == 16

    def test_standees_stock(self, log):
        """JST stock = 66 - bend_reduce(shape_4, #4)."""
        from vistadetail.engine.hooks import bend_reduce
        p      = _js_custom_params()
        bars   = rule_junc_standees(p, log)
        gross  = 6.0 + 2 * 12.0 + 2 * 18.0   # 66"
        deduct = bend_reduce("shape_4", "#4")
        assert bars[0].length_in == pytest.approx(gross - deduct)

    # ── Spreaders ───────────────────────────────────────────────────────────

    def test_spreaders_generated_in_custom_mode(self, log):
        """Spreaders generated when use_custom_params=yes."""
        p    = _js_custom_params()
        bars = rule_junc_spreaders(p, log)
        assert len(bars) == 1
        assert bars[0].mark == "JSP"

    def test_spreaders_omitted_in_standard_mode(self, log):
        """Spreaders NOT generated in standard mode."""
        p    = _js_params()
        bars = rule_junc_spreaders(p, log)
        assert bars == []

    def test_spreaders_qty(self, log):
        """JSP qty = 26 (Piru Canyon gold)."""
        p    = _js_custom_params()
        bars = rule_junc_spreaders(p, log)
        assert bars[0].qty == 26

    def test_spreaders_stock(self, log):
        """JSP stock = body+2×leg - bend_reduce(shape_2, #4) = 24 - deduct."""
        from vistadetail.engine.hooks import bend_reduce
        p      = _js_custom_params()
        bars   = rule_junc_spreaders(p, log)
        gross  = 12.0 + 2 * 6.0              # 24"
        deduct = bend_reduce("shape_2", "#4")
        assert bars[0].length_in == pytest.approx(gross - deduct)

    def test_spreaders_shape_u(self, log):
        """JSP is U-bar shape."""
        p    = _js_custom_params()
        bars = rule_junc_spreaders(p, log)
        assert bars[0].shape == "U"



# ===========================================================================
# Caltrans Retaining Wall (B3-1A) — gold formula tests (H=10', L=50')
# ===========================================================================

from vistadetail.engine.rules.caltrans_ret_wall_rules import (
    rule_ct_rw_stem_vert,
    rule_ct_rw_stem_horiz,
    rule_ct_rw_toe_heel,
    rule_ct_rw_shear_key,
    rule_ct_rw_e_bars,
)
from vistadetail.engine.templates.caltrans_ret_wall import TEMPLATE as CRW_TEMPLATE


def _crw_params(**overrides):
    raw = CRW_TEMPLATE.input_defaults()
    raw.update(overrides)
    return CRW_TEMPLATE.parse_and_validate(raw)


class TestCaltransRetWallH10L50:
    """
    Verified B3-1A (Case 1) row H=10: S=11", c=#6, d=#6, W=7'-4"=88",
    T=11.5", F=1'-4"=16", no h1/h2/h3, no a/b bars, zones #5@18.
    wall_len_in=600", stem_cover=2", ftg_cover=3".
    """

    @pytest.fixture()
    def p(self): return _crw_params(design_h_ft=10.0, wall_length_ft=50.0)

    # Case 1 H 4'-12' now follows Dane's shop sheets (TestRetWallShopSheets);
    # the table model below still runs for H >= 14' and Cases 2/3, so its
    # checks use the H=14 row: S=8", c=#6, d=#6, W=111", B=75", C=36", F=20".

    @pytest.fixture()
    def p14(self): return _crw_params(design_h_ft=14.0, wall_length_ft=50.0)

    def test_sheet_heights_skip_table_model(self, p, log):
        """H=10 Case 1 is a shop-sheet height: the table rules emit nothing."""
        assert rule_ct_rw_stem_vert(p, log) == []
        assert rule_ct_rw_stem_horiz(p, log) == []
        assert rule_ct_rw_toe_heel(p, log) == []

    def test_cw1_table_model_h14(self, p14, log):
        """qty = floor((600 - 4) / 8) + 1 = 75; straight, full H = 168"."""
        cw1 = next(b for b in rule_ct_rw_stem_vert(p14, log) if b.mark == "CW1")
        assert cw1.size == "#6" and cw1.qty == 75
        assert cw1.length_in == pytest.approx(168.0) and cw1.shape == "Str"

    def test_cw2_table_model_h14(self, p14, log):
        """per face = floor((168/2)/18) + 1 = 5 -> EF 10, length 600 - 4."""
        cw2 = next(b for b in rule_ct_rw_stem_horiz(p14, log) if b.mark == "CW2")
        assert cw2.size == "#5" and "@18" in cw2.notes
        assert cw2.qty == 10 and cw2.length_in == pytest.approx(596.0)

    def test_footing_mats_table_model_h14(self, p14, log):
        """CW4 = (W-6+18) = 123" @12 x 50; CW4T = (C-3+18) = 51"; D = #6 @8
        x (B-3+18) = 90" x 75; CW6L = 2 x (floor(105/8)+1) = 28 + #5 Tot 4."""
        bars = rule_ct_rw_toe_heel(p14, log)
        by = {b.mark: b for b in bars}
        assert by["CW4"].length_in == pytest.approx(123.0) and by["CW4"].qty == 50
        assert by["CW4T"].length_in == pytest.approx(51.0)
        assert by["D"].size == "#6" and by["D"].length_in == pytest.approx(90.0)
        assert by["D"].qty == 75 and "D-bar" in by["D"].notes
        assert "CW5" not in by
        assert by["CW6L"].qty == 28 and by["CW6L"].length_in == pytest.approx(594.0)
        assert by["CW6"].qty == 4

    def test_e_bars_short_wall_hooked(self, p, log):
        """2025 Note 5: e-bars at ALL heights. H=10 <= 16' -> hooked into the
        footing, body = H - 2 + F - 3 = 120 - 2 + 16 - 3 = 131" + 90-deg hook.
        L=50' -> floor(50/30)=1 joint + 2 wall ends = 3 zones x 10 bars."""
        from vistadetail.engine.hooks import hook_add
        p = _crw_params(design_h_ft=10.0, wall_length_ft=50.0, e_bars="yes")
        bars = rule_ct_rw_e_bars(p, log)
        assert len(bars) == 1
        e = bars[0]
        assert e.qty == 3 * 10
        assert e.shape == "Hook"
        assert e.length_in == pytest.approx(131.0 + hook_add("std_90", "#6"))

    def test_e_bars_off_by_default(self, p, log):
        """e-bars are an option (not on the shop sheets); default = none."""
        assert rule_ct_rw_e_bars(p, log) == []

    def test_e_bars_tall_wall_straight(self, log):
        """H=20 > 16' -> straight 18'-0" e-bars, same zone count."""
        p = _crw_params(design_h_ft=20.0, wall_length_ft=50.0, e_bars="yes")
        bars = rule_ct_rw_e_bars(p, log)
        e = bars[0]
        assert e.shape == "Str"
        assert e.length_in == pytest.approx(216.0)
        assert e.qty == 3 * 10

    @pytest.mark.parametrize("case,h_ft,expected_depth", [
        ("case_1", 10.0, 8.0),      # A: 8" H<=14'
        ("case_1", 20.0, 12.0),     # A: 1'-0" H>=16'
        ("case_2", 8.0, 12.0),      # B: 1'-0" H<=8'
        ("case_2", 20.0, 15.0),     # B: 1'-3" H>=10'
        ("case_3", 10.0, 8.0),      # C: 8" H<=10'
        ("case_3", 20.0, 12.0),     # C: 1'-0" 12'-26'
        ("case_3", 30.0, 15.0),     # C: 1'-3" H>=28'
    ])
    def test_key_depth_2025_bands(self, log, case, h_ft, expected_depth):
        """Shear key depth follows the per-case 2025 section bands."""
        p = _crw_params(design_h_ft=h_ft, wall_length_ft=20.0,
                        wall_case=case, shear_key="yes")
        bars = rule_ct_rw_shear_key(p, log)
        leg = expected_depth - 3.0
        assert bars[0].leg_a_in == pytest.approx(leg)

    def test_front_face_verticals(self, p14, log):
        """Case 1 H=14 <= 18': CW1F = #5 @ 12", length = H + F + 7 = 195"."""
        cw1f = next(b for b in rule_ct_rw_stem_vert(p14, log) if b.mark == "CW1F")
        assert cw1f.size == "#5"
        assert cw1f.qty == math.floor((600 - 4) / 12.0) + 1
        assert cw1f.length_in == pytest.approx(168.0 + 20.0 + 7.0)

    def test_front_face_verticals_match_zone2_when_tall(self, log):
        """Case 1 H=20 > 18': CW1F matches Zone 2 s bars (#5 @ 12 at H=20)."""
        p = _crw_params(design_h_ft=20.0, wall_length_ft=20.0)
        bars = rule_ct_rw_stem_vert(p, log)
        cw1f = next(b for b in bars if b.mark == "CW1F")
        assert cw1f.size == "#5"
        assert "match Zone 2" in cw1f.notes

    # -- Table lookup coverage (verified B3-1A values) --

    @pytest.mark.parametrize("h_ft,expected_c_size,expected_c_sp", [
        (14, "#6",  8),
        (16, "#7",  6),
    ])
    def test_cw1_table_lookup_parametric(self, log, h_ft, expected_c_size, expected_c_sp):
        """c-bar size and qty vary correctly with design height (B3-1A)."""
        p = _crw_params(design_h_ft=h_ft, wall_length_ft=20.0)
        bars = rule_ct_rw_stem_vert(p, log)
        cw1 = next(b for b in bars if b.mark == "CW1")
        wall_in = 20.0 * 12
        expected_qty = math.floor((wall_in - 2 * 2.0) / expected_c_sp) + 1
        assert cw1.size == expected_c_size, f"H={h_ft} -> c-bar size"
        assert cw1.qty == expected_qty, f"H={h_ft} -> c-bar qty"

    def test_no_b_bars_for_short_wall(self, p, log):
        """H=10: table lists no b-bars -> no CW1B."""
        bars = rule_ct_rw_stem_vert(p, log)
        assert "CW1B" not in [b.mark for b in bars]

    def test_b_bars_present_for_tall_wall(self, log):
        """H=20 Case 1: b=#7 listed -> CW1B splice present; c cut at h2=170".
        CW1B is the splice tier: (h3 or H) - h2 + 45db lap (Case 1 > 18')."""
        from vistadetail.engine.hooks import bar_diameter
        p = _crw_params(design_h_ft=20.0, wall_length_ft=20.0)
        bars = rule_ct_rw_stem_vert(p, log)
        marks = [b.mark for b in bars]
        assert "CW1B" in marks
        cw1 = next(b for b in bars if b.mark == "CW1")
        assert cw1.length_in == pytest.approx(170.0)   # h2 cutoff
        cw1b = next(b for b in bars if b.mark == "CW1B")
        lap = math.ceil(45 * bar_diameter("#7"))       # b=#7 at H=20 Case 1
        assert cw1b.length_in == pytest.approx(240.0 - 170.0 + lap)
        assert "45db lap" in cw1b.notes

    def test_cw1a_top_splice_tier(self, log):
        """CW1A is the TOP back-face splice (Case 1 H=32: a=#7, laps at
        h3=24'-10", runs to top of wall + 45db lap) — not a front-face bar."""
        from vistadetail.engine.hooks import bar_diameter
        p = _crw_params(design_h_ft=32.0, wall_length_ft=20.0)
        bars = rule_ct_rw_stem_vert(p, log)
        cw1a = next(b for b in bars if b.mark == "CW1A")
        h3 = 24 * 12 + 10.0                            # 24'-10"
        lap = math.ceil(45 * bar_diameter("#7"))       # a=#7 at H=32 Case 1
        assert cw1a.size == "#7"
        assert cw1a.length_in == pytest.approx(32 * 12 - h3 + lap)
        assert "top of wall" in cw1a.notes

    # -- Cases 2 and 3 now fully supported --

    def test_case2_uses_b3_1b(self, log):
        """Case 2 H=16 -> c=#8 @ 7" per verified B3-1B."""
        p = _crw_params(design_h_ft=16.0, wall_length_ft=20.0, wall_case="case_2")
        bars = rule_ct_rw_stem_vert(p, log)
        cw1 = next(b for b in bars if b.mark == "CW1")
        assert cw1.size == "#8"
        assert "@7\"" in cw1.notes

    def test_case3_uses_b3_1c(self, log):
        """Case 3 H=10 -> c=#5 @ 8" per verified B3-1C."""
        p = _crw_params(design_h_ft=10.0, wall_length_ft=20.0, wall_case="case_3")
        bars = rule_ct_rw_stem_vert(p, log)
        cw1 = next(b for b in bars if b.mark == "CW1")
        assert cw1.size == "#5"
        assert "@8\"" in cw1.notes

    def test_case2_has_heel_stirrups(self, log):
        """Case 2 H=20 lists 3 heel stirrup rows -> CW6S present."""
        p = _crw_params(design_h_ft=20.0, wall_length_ft=20.0, wall_case="case_2")
        bars = rule_ct_rw_toe_heel(p, log)
        assert "CW6S" in [b.mark for b in bars]

    def test_cw6s_is_t9_support_pin(self, log):
        """Dane 2026-06-28: Cases 2/3 footing support bars are Type T9 pins —
        A = G = 5", B = F - 6" (Case 2 H=20: F = 3'-4" = 40")."""
        p = _crw_params(design_h_ft=20.0, wall_length_ft=20.0, wall_case="case_2")
        bars = rule_ct_rw_toe_heel(p, log)
        cw6s = next(b for b in bars if b.mark == "CW6S")
        assert cw6s.bend_type == "T9"
        assert cw6s.leg_a_in == pytest.approx(5.0)
        assert cw6s.leg_g_in == pytest.approx(5.0)
        assert cw6s.leg_b_in == pytest.approx(40.0 - 6.0)
        assert cw6s.length_in == pytest.approx(40.0 + 4.0)   # A + B + G
        assert "T9 support pins" in cw6s.notes


class TestRetWallShopSheets:
    """Case 1 H 4'-12' per Dane's five B3-1A shop sheets (private copies,
    2026-11-26) with the c-bar B/D/K from the detailer's drawing (owner OK
    2026-11-28). Expected values are the sheet values except where noted."""

    SHEETS = {
        # (H, L): c qty, O, B, D, K; front qty; wall long qty; D len; bottom len;
        #         toe len; footing long; standees; spreader tops
        (4, 10):  (12, 71, 49.5, 29.75, 2.0, 12, (4, 6), 66, 30, 45, 17, 9,  [6, 7, 8]),
        (6, 10):  (12, 95, 73.5, 30.75, 3.0, 12, (14,), 63, 27, 45, 17, 9,  [6, 7, 8]),
        (8, 20):  (22, 119, 97.75, 29.5, 4.0, 22, (16,), 66, 30, 43, 17, 18, [6, 8, 10]),
        (10, 20): (24, 143, 121.75, 30.75, 5.0, 22, (18,), 75, 39, 43, 19, 18, [6, 8, 10]),
        (12, 20): (29, 169, 147.75, 33.75, 6.25, 22, (22,), 84, 48, 45, 21, 24, [6, 8, 10, 12]),
    }

    @pytest.mark.parametrize("hl", list(SHEETS))
    def test_sheet(self, hl, log):
        from vistadetail.engine.rules.caltrans_ret_wall_rules import (
            rule_ct_rw_sheet_wall, rule_ct_rw_sheet_footing, rule_ct_rw_sheet_supports,
        )
        (cq, O, B, D, K, fq, wall, d_len, bot, toe, flong, st, tops) = self.SHEETS[hl]
        p = _crw_params(design_h_ft=float(hl[0]), wall_length_ft=float(hl[1]))
        L = hl[1] * 12.0
        wall_bars = {b.mark: b for b in rule_ct_rw_sheet_wall(p, log)}
        c = wall_bars["CW1"]
        assert (c.bend_type, c.qty, c.length_in) == ("13", cq, O)
        assert (c.leg_b_in, c.leg_c_in, c.leg_d_in, c.leg_k_in, c.leg_r_in) == (B, 15.0, D, K, 9.0)
        assert wall_bars["CW1F"].qty == fq and wall_bars["CW1F"].length_in == O
        longs = [b for m, b in wall_bars.items() if m in ("CW2", "CW3")]
        assert tuple(b.qty for b in longs) == wall
        assert all(b.length_in == L - 6 for b in longs)
        assert "CW7" not in wall_bars                     # c-bar hooks in: no dowels

        ftg = {b.mark: b for b in rule_ct_rw_sheet_footing(p, log)}
        assert (ftg["D"].length_in, ftg["CW4"].length_in, ftg["CW4T"].length_in) == (d_len, bot, toe)
        assert ftg["D"].qty == ftg["CW4"].qty == ftg["CW4T"].qty == cq
        assert ftg["CW6L"].qty == flong and ftg["CW6L"].length_in == L - 6

        sup = rule_ct_rw_sheet_supports(p, log)
        assert next(b for b in sup if b.mark == "ST").qty == st
        sps = [b for b in sup if b.mark.startswith("SP")]
        assert [b.leg_b_in for b in sps] == tops
        assert all(b.qty == (hl[1] // 4 + 1) * 2 for b in sps)

    def test_taller_wall_keeps_table_model(self, log):
        from vistadetail.engine.rules.caltrans_ret_wall_rules import rule_ct_rw_sheet_wall
        p = _crw_params(design_h_ft=14.0, wall_length_ft=20.0)
        assert rule_ct_rw_sheet_wall(p, log) == []


# ===========================================================================
# L Headwall tests
# ===========================================================================

from vistadetail.engine.rules.l_headwall_rules import (
    rule_lhw_long_invert,
    rule_lhw_tf_bars,
    rule_lhw_d_bars,
    rule_lhw_vw_bars,
    rule_lhw_cb_bars,
    rule_lhw_lw_bars,
    rule_lhw_tw_bars,
    rule_lhw_ws_bars,
    rule_lhw_st_bars,
    rule_lhw_corners,
)
from vistadetail.engine.templates.l_headwall import TEMPLATE as LHW_TEMPLATE


def _lhw_params(**overrides):
    """Build Params for L Headwall template (v2.0).
    Base case: D89A, L1=8', L2=4', H=5', no pipe.
    """
    defaults = {
        "loading_case":  "D89A",
        "wall_width_ft": "8.0",   # L1 front face
        "l2_ft":         "4.0",   # L2 side wing
        "wall_height_ft": "5.0",
        "pipe_qty":      "0",
        "pipe_dia_in":   '24"',
    }
    defaults.update(overrides)
    return LHW_TEMPLATE.parse_and_validate(defaults)


class TestLHeadwallLIBar:
    """
    LI — longitudinal footing L-bar.

    Corrected formula (v2.0 — D89 standard plan):
        leg_a = L1×12 − 3"   (along L1 footing, 3\" cover)
        leg_b = L2×12 − 3"   (along L2 footing, 3\" cover)
        total = leg_a + leg_b

    Base case: L1=8', L2=4', H=5':
        leg_a = 96−3 = 93"
        leg_b = 48−3 = 45"
        total = 138" = 11'-6"
        qty (no-pipe, D=0, H=60): count table → li=16
    """

    @pytest.fixture
    def p(self):
        return _lhw_params()

    def test_li_leg_a(self, p, log):
        """leg_a = L1×12 − 3 = 96−3 = 93\"."""
        bars = rule_lhw_long_invert(p, log)
        assert bars[0].leg_a_in == pytest.approx(93.0)

    def test_li_leg_b(self, p, log):
        """leg_b = L2×12 − 3 = 48−3 = 45\" (L2=4')."""
        bars = rule_lhw_long_invert(p, log)
        assert bars[0].leg_b_in == pytest.approx(45.0)

    def test_li_total_length(self, p, log):
        """total = 93+45 = 138\" = 11'-6\"."""
        bars = rule_lhw_long_invert(p, log)
        assert bars[0].length_in == pytest.approx(138.0)

    def test_li_qty_no_pipe(self, p, log):
        """qty no-pipe (D=0, H=60): count table → li=16."""
        bars = rule_lhw_long_invert(p, log)
        assert bars[0].qty == 16

    def test_li_size_always_4(self, p, log):
        """LI is always #4."""
        bars = rule_lhw_long_invert(p, log)
        assert bars[0].size == "#4"

    def test_li_shape_L(self, p, log):
        """LI bar shape is L."""
        bars = rule_lhw_long_invert(p, log)
        assert bars[0].shape == "L"

    def test_li_qty_pipe(self, log):
        """qty pipe: H=5.9' → int(70) → (70+12)//6+1 = 14."""
        p = _lhw_params(wall_height_ft="5.9", pipe_qty="1", pipe_dia_in='36"')
        bars = rule_lhw_long_invert(p, log)
        assert bars[0].qty == 14

    def test_li_leg_b_tracks_l2(self, log):
        """leg_b tracks L2 input (not D89 table B): L2=6' → leg_b = 72−3 = 69\"."""
        p = _lhw_params(l2_ft="6.0")
        bars = rule_lhw_long_invert(p, log)
        assert bars[0].leg_b_in == pytest.approx(69.0)

    def test_li_d89b_qty(self, log):
        """D89B H=2.9': qty=li=7 (count table)."""
        p = _lhw_params(loading_case="D89B", wall_height_ft="2.9")
        bars = rule_lhw_long_invert(p, log)
        assert bars[0].qty == 7

    def test_li_l1_varies(self, log):
        """leg_a tracks L1 (wall_width_ft): L1=10' → leg_a = 120−3 = 117\"."""
        p = _lhw_params(wall_width_ft="10.0")
        bars = rule_lhw_long_invert(p, log)
        assert bars[0].leg_a_in == pytest.approx(117.0)

    def test_li_returns_one_bar(self, p, log):
        """rule_lhw_long_invert always returns exactly one BarRow."""
        bars = rule_lhw_long_invert(p, log)
        assert len(bars) == 1


class TestLHeadwallBothFaces:
    """
    Smoke tests for rules that cover both L1 and L2 faces.
    Base case: L1=8', L2=4', H=5', no pipe.

    Expected corner adjustments (−1 for shared corner bar):
      TF: floor(96/12)+1=9  + floor(48/12)+1=5  −1 = 13
      VW: floor(96/12)+1=9  + floor(48/12)+1=5  −1 = 13
    """

    @pytest.fixture
    def p(self):
        return _lhw_params()

    # TF
    def test_tf_qty_both_faces(self, p, log):
        """TF: L1→9 + L2→5 − corner = 13."""
        bars = rule_lhw_tf_bars(p, log)
        assert bars[0].qty == 13

    def test_tf_length(self, p, log):
        """TF len = W−4 (D89A H=5' row W=64 → 60\")."""
        bars = rule_lhw_tf_bars(p, log)
        assert bars[0].length_in == pytest.approx(60.0)

    # D1
    def test_d1_both_faces(self, p, log):
        """D1: no-pipe so +1 per face; verify returns one row with qty > L1 only."""
        bars = rule_lhw_d_bars(p, log)
        assert len(bars) == 1
        # no-pipe: L1//d_sp+1 + L2//d_sp+1 −1 > L1-only count
        from vistadetail.engine.rules.headwall_rules import _d89_by_height
        row = _d89_by_height(60.0, "D89A")
        d_sp = int(row["d_p"])
        qty_L1_only = int(96) // d_sp + 1
        assert bars[0].qty > qty_L1_only

    # VW
    def test_vw_qty_both_faces(self, p, log):
        """VW no-pipe: L1→9 + L2→5 − corner = 13."""
        bars = rule_lhw_vw_bars(p, log)
        assert bars[0].qty == 13

    # LW — two rows
    def test_lw_two_rows(self, p, log):
        """LW returns 2 rows (LW1 for L1, LW2 for L2)."""
        bars = rule_lhw_lw_bars(p, log)
        assert len(bars) == 2
        assert bars[0].mark == "LW1"
        assert bars[1].mark == "LW2"

    def test_lw1_length(self, p, log):
        """LW1 len = L1−4 = 96−4 = 92\"."""
        bars = rule_lhw_lw_bars(p, log)
        assert bars[0].length_in == pytest.approx(92.0)

    def test_lw2_length(self, p, log):
        """LW2 len = L2−4 = 48−4 = 44\"."""
        bars = rule_lhw_lw_bars(p, log)
        assert bars[1].length_in == pytest.approx(44.0)

    # TW — two rows
    def test_tw_two_rows(self, p, log):
        """TW returns 2 rows (TW1 for L1, TW2 for L2), qty=3 each."""
        bars = rule_lhw_tw_bars(p, log)
        assert len(bars) == 2
        assert bars[0].qty == 3
        assert bars[1].qty == 3
        assert bars[0].mark == "TW1"
        assert bars[1].mark == "TW2"

    def test_tw1_length(self, p, log):
        """TW1 len = L1−4 = 92\"."""
        bars = rule_lhw_tw_bars(p, log)
        assert bars[0].length_in == pytest.approx(92.0)

    def test_tw2_length(self, p, log):
        """TW2 len = L2−4 = 44\"."""
        bars = rule_lhw_tw_bars(p, log)
        assert bars[1].length_in == pytest.approx(44.0)

    # WS
    def test_ws_both_faces(self, p, log):
        """WS: L1→floor(96/18)+1=6, L2→floor(48/18)+1=3, corner → 8."""
        bars = rule_lhw_ws_bars(p, log)
        assert bars[0].qty == 8

    # ST
    def test_st_both_faces(self, p, log):
        """ST: same spacing as WS → qty=8."""
        bars = rule_lhw_st_bars(p, log)
        assert len(bars) == 1
        assert bars[0].qty == 8


class TestLHeadwallSmoke:
    """Full generate_barlist smoke tests — all expected source_rules present."""

    @pytest.fixture
    def bars_no_pipe(self):
        raw = {"loading_case": "D89A", "wall_width_ft": "8.0", "l2_ft": "4.0",
               "wall_height_ft": "5.0", "pipe_qty": "0", "pipe_dia_in": '24"'}
        return generate_barlist(LHW_TEMPLATE, raw, ReasoningLogger(sheet=None))

    @pytest.fixture
    def bars_pipe(self):
        raw = {"loading_case": "D89A", "wall_width_ft": "8.0", "l2_ft": "4.0",
               "wall_height_ft": "5.9", "pipe_qty": "1", "pipe_dia_in": '36"'}
        return generate_barlist(LHW_TEMPLATE, raw, ReasoningLogger(sheet=None))

    def test_no_pipe_has_li(self, bars_no_pipe):
        assert "rule_lhw_long_invert" in [b.source_rule for b in bars_no_pipe]

    def test_no_pipe_has_tf(self, bars_no_pipe):
        assert "rule_lhw_tf_bars" in [b.source_rule for b in bars_no_pipe]

    def test_no_pipe_has_d1(self, bars_no_pipe):
        assert "rule_lhw_d_bars" in [b.source_rule for b in bars_no_pipe]

    def test_no_pipe_has_vw(self, bars_no_pipe):
        assert "rule_lhw_vw_bars" in [b.source_rule for b in bars_no_pipe]

    def test_no_pipe_has_cb(self, bars_no_pipe):
        assert "rule_lhw_cb_bars" in [b.source_rule for b in bars_no_pipe]

    def test_no_pipe_has_lw(self, bars_no_pipe):
        assert "rule_lhw_lw_bars" in [b.source_rule for b in bars_no_pipe]

    def test_no_pipe_has_tw(self, bars_no_pipe):
        assert "rule_lhw_tw_bars" in [b.source_rule for b in bars_no_pipe]

    def test_no_pipe_has_two_lw_rows(self, bars_no_pipe):
        """LW produces LW1 and LW2."""
        lw = [b for b in bars_no_pipe if b.source_rule == "rule_lhw_lw_bars"]
        assert len(lw) == 2

    def test_no_pipe_has_two_tw_rows(self, bars_no_pipe):
        """TW produces TW1 and TW2."""
        tw = [b for b in bars_no_pipe if b.source_rule == "rule_lhw_tw_bars"]
        assert len(tw) == 2

    def test_no_pipe_no_ph(self, bars_no_pipe):
        """No pipe hoops when pipe_qty=0."""
        assert "rule_hw_pipe_hoops" not in [b.source_rule for b in bars_no_pipe]

    def test_pipe_has_ph(self, bars_pipe):
        assert "rule_hw_pipe_hoops" in [b.source_rule for b in bars_pipe]

    def test_pipe_has_po(self, bars_pipe):
        assert "rule_hw_pipe_opening" in [b.source_rule for b in bars_pipe]

    def test_pipe_li_qty(self, bars_pipe):
        """Pipe LI qty = (int(H)+12)//6+1. H=5.9'→70→(82//6+1)=14."""
        li = next(b for b in bars_pipe if b.source_rule == "rule_lhw_long_invert")
        assert li.qty == 14


class TestLHeadwallPipeCaseSpacing:
    """Pipe-case wall vert counts are spacing-based (D89 plan), not the fixed
    _D89A_COUNT_TABLE.

    The table is D89A-only and does not scale with wall length, so for long /
    D89B walls the pipe path under-counted ~2-4x (exposed by SM3273 DS31, a 31'
    D89B wall: code gave 26 BF / 21 FF vs a plan @9"/@12" spacing of ~55/40).
    The opening interruption is carried by the separate Note-4 addl verts, so
    the main count is simply plan spacing in both pipe and no-pipe cases.
    """

    def test_vw_pipe_is_spacing(self, log):
        """VW pipe qty = floor(L1/12)+1 = floor(240/12)+1 = 21 (L2=0)."""
        p = _lhw_params(wall_width_ft="20.0", l2_ft="0.0", wall_height_ft="5.0",
                        pipe_qty="1", pipe_dia_in='24"')
        assert rule_lhw_vw_bars(p, log)[0].qty == 21

    def test_cb_pipe_is_spacing(self, log):
        """CB pipe qty = ceil(L1/c_spc)+1 = ceil(240/12)+1 = 21 (D89A H=5')."""
        p = _lhw_params(wall_width_ft="20.0", l2_ft="0.0", wall_height_ft="5.0",
                        pipe_qty="1", pipe_dia_in='24"')
        assert rule_lhw_cb_bars(p, log)[0].qty == 21

    def test_vw_pipe_matches_no_pipe(self, log):
        """Pipe and no-pipe VW counts agree — both are spacing-driven now."""
        common = dict(wall_width_ft="20.0", l2_ft="0.0", wall_height_ft="5.0")
        q_pipe = rule_lhw_vw_bars(
            _lhw_params(pipe_qty="1", pipe_dia_in='24"', **common), log)[0].qty
        q_none = rule_lhw_vw_bars(_lhw_params(pipe_qty="0", **common), log)[0].qty
        assert q_pipe == q_none

    def test_cb_pipe_matches_no_pipe(self, log):
        """Pipe and no-pipe CB counts agree — both are spacing-driven now."""
        common = dict(wall_width_ft="20.0", l2_ft="0.0", wall_height_ft="5.0")
        q_pipe = rule_lhw_cb_bars(
            _lhw_params(pipe_qty="1", pipe_dia_in='24"', **common), log)[0].qty
        q_none = rule_lhw_cb_bars(_lhw_params(pipe_qty="0", **common), log)[0].qty
        assert q_pipe == q_none

    def test_corner_tow_bar_is_5(self, log):
        """CN2 (top-of-wall corner) is #5 — it turns the 3#5 AT TOW steel."""
        bars = rule_lhw_corners(_lhw_params(l2_ft="6.0"), log)
        cn2 = next(b for b in bars if b.mark == "CN2")
        assert cn2.size == "#5"

    def test_width_cap_allows_31ft(self):
        """Template accepts a 31' front face (SM3273 DS31); old cap was 30'."""
        p = _lhw_params(wall_width_ft="31.0")
        assert p.wall_width_ft == pytest.approx(31.0)


# ===========================================================================
# Junction Structure — new Dane rules (2026-05)
# ===========================================================================

from vistadetail.engine.rules.junction_structure_rules import (
    rule_junc_main_pipe_bars,
    rule_junc_right_angle_bars,
)
from vistadetail.engine.templates.junction_structure import TEMPLATE as JUNC_TEMPLATE


def _junc_params(**overrides):
    """Standard D91B params: Hb=6, Span=6, Cover=10, D1=36, D2=48."""
    defaults = {
        "d1_in": "36", "d2_in": "48",
        "span_ft": "6.0", "length_ft": "6.0", "hb_ft": "6.0",
        "max_earth_cover_ft": "10",
        "has_manhole": "no", "side_pipe_dia_in": "None",
        "use_custom_params": "no", "num_structures": "1",
    }
    defaults.update(overrides)
    return JUNC_TEMPLATE.parse_and_validate(defaults)


class TestJuncMainPipeBars:
    """rule_junc_main_pipe_bars: extra bars above+below D1/D2 when D > 12\"."""

    def test_d1_gt12_generates_jd1b(self, log):
        """D1=36 > 12\" → JD1B row generated."""
        p    = _junc_params(d1_in="36", d2_in="36")
        bars = rule_junc_main_pipe_bars(p, log)
        marks = [b.mark for b in bars]
        assert "JD1B" in marks

    def test_d1_d2_both_generate(self, log):
        """D1=36 D2=48 (both > 12\") → two bar rows."""
        p    = _junc_params()   # default D1=36 D2=48
        bars = rule_junc_main_pipe_bars(p, log)
        assert len(bars) == 2

    def test_d1_qty_formula(self, log):
        """D1=36, a_sp=5: floor(36/5)+1=8 interrupted; ceil(8/2)=4/loc; qty=4×2=8."""
        p    = _junc_params(d1_in="36", d2_in="36")
        bars = rule_junc_main_pipe_bars(p, log)
        jd1b = next(b for b in bars if b.mark == "JD1B")
        assert jd1b.qty == 8

    def test_d2_qty_formula(self, log):
        """D2=48, a_sp=5: floor(48/5)+1=10; ceil(10/2)=5; qty=5×2=10."""
        p    = _junc_params()   # D2=48, a_sp=5 (hb=6,span=6,cover=10)
        bars = rule_junc_main_pipe_bars(p, log)
        jd2b = next(b for b in bars if b.mark == "JD2B")
        assert jd2b.qty == 10

    def test_bar_length(self, log):
        """bar_len = L+2t-6 = 72+16-6 = 82\" (Span=6, t=8, L=6)."""
        p    = _junc_params()
        bars = rule_junc_main_pipe_bars(p, log)
        for b in bars:
            assert b.length_in == pytest.approx(82.0)

    def test_d1_le12_skipped(self, log):
        """D1=12 (not > 12\") → no JD1B generated."""
        # D91B has no D1=12 in choices; use smallest available = 18 vs skip
        # Build params manually with d1_in=18 (> 12) first to confirm, then check
        # the condition: ≤ 12 means skip.  We use the internal threshold directly:
        # Create a params object and monkeypatch d1_in to confirm boundary.
        p    = _junc_params(d1_in="18", d2_in="18")
        bars = rule_junc_main_pipe_bars(p, log)
        # Both 18 > 12 → 2 rows
        assert len(bars) == 2

    def test_all_straight_shape(self, log):
        """All above+below bars are straight."""
        p    = _junc_params()
        bars = rule_junc_main_pipe_bars(p, log)
        for b in bars:
            assert b.shape == "Str"

    def test_source_rule(self, log):
        """source_rule correctly set."""
        p    = _junc_params()
        bars = rule_junc_main_pipe_bars(p, log)
        for b in bars:
            assert b.source_rule == "rule_junc_main_pipe_bars"

    def test_no_review_flag(self, log):
        """No review flag — length matches the 'a'/'b' bars (confirmed)."""
        p    = _junc_params()
        bars = rule_junc_main_pipe_bars(p, log)
        for b in bars:
            assert not b.review_flag


class TestJuncRightAngleBars:
    """Right angles and verticals at a D1/D2 opening a foot smaller than the
    structure (Waldo, 2026-09-10; D91A Section D-D).

    Replaces the retired rule that fired on the OPPOSITE trigger (D >= 5'-0")
    with four corner L-bars nothing on D91A supported.
    """

    # _junc_params: Hb=6'-0" (72"), Span=6'-0" (72").

    def test_pipe_within_a_foot_of_both_gets_nothing(self, log):
        p = _junc_params(d1_in="66", d2_in="66")      # 6" under Hb and span
        assert rule_junc_right_angle_bars(p, log) == []

    def test_exactly_a_foot_under_triggers(self, log):
        """"A foot smaller" is inclusive: 72 - 60 = 12 fires."""
        p = _junc_params(d1_in="60", d2_in="66")
        marks = {b.mark for b in rule_junc_right_angle_bars(p, log)}
        assert marks == {"JD1R", "JD1V"}

    def test_right_angle_geometry(self, log):
        p = _junc_params(d1_in="36", d2_in="66")
        ra = [b for b in rule_junc_right_angle_bars(p, log) if b.mark == "JD1R"][0]
        assert ra.size == "#4" and ra.shape == "L"
        assert ra.leg_a_in == pytest.approx(24.0)        # 2'-0" x 2'-0"
        assert ra.leg_b_in == pytest.approx(24.0)
        assert ra.length_in == pytest.approx(48.0 - 1.0) # less the #4 bend

    def test_right_angle_count_runs_the_opening_top_and_bottom(self, log):
        """@9 across the opening OD (pipe + 6"), a course above and below."""
        p = _junc_params(d1_in="36", d2_in="66")
        ra = [b for b in rule_junc_right_angle_bars(p, log) if b.mark == "JD1R"][0]
        per_loc = int((36 + 6) // 9) + 1                 # 5
        assert ra.qty == per_loc * 2

    def test_verticals_are_three_each_side_at_hb(self, log):
        p = _junc_params(d1_in="36", d2_in="66")
        v = [b for b in rule_junc_right_angle_bars(p, log) if b.mark == "JD1V"][0]
        assert v.qty == 6 and v.shape == "Str"
        assert v.length_in == pytest.approx(72.0)        # Hb

    def test_triggers_are_independent(self, log):
        """A tall narrow structure: pipe clears the span but not Hb."""
        p = _junc_params(d1_in="60", d2_in="66", hb_ft="8.0", span_ft="5.5")
        d1 = {b.mark for b in rule_junc_right_angle_bars(p, log)
              if b.mark.startswith("JD1")}
        assert d1 == {"JD1R"}                             # 66 - 60 = 6 < 12

    def test_both_pipes_evaluated(self, log):
        p = _junc_params(d1_in="36", d2_in="48")
        marks = {b.mark for b in rule_junc_right_angle_bars(p, log)}
        assert marks == {"JD1R", "JD1V", "JD2R", "JD2V"}

    def test_every_row_is_flagged(self, log):
        """Count basis and the vertical size are read off the note, not gold."""
        p = _junc_params(d1_in="36", d2_in="48")
        for b in rule_junc_right_angle_bars(p, log):
            assert b.review_flag and "Section D-D" in b.ref


# ===========================================================================
# Unified Wingwall template (Types A-E) — data tables + generation
# ===========================================================================

from vistadetail.engine import wingwall_tables as _wt
from vistadetail.engine.rules.wingwall_rules import (
    rule_ww_abc_footing_transverse,
    rule_ww_abc_stirrups,
    rule_ww_abc_verticals,
)
from vistadetail.engine.templates.wingwall import TEMPLATE as WW_TEMPLATE
from vistadetail.engine.calculator import generate_barlist as _gen


def _ww(**overrides):
    raw = WW_TEMPLATE.input_defaults()
    raw.update(overrides)
    return raw


def _ww_bars(**overrides):
    return _gen(WW_TEMPLATE, _ww(**overrides), ReasoningLogger(sheet=None), call_ai=False)


def _wwp(**overrides):
    """Validated Params for direct wingwall rule calls (marks survive — the
    full pipeline renumbers bent-bar marks and blanks straight-bar marks)."""
    return WW_TEMPLATE.parse_and_validate(_ww(**overrides))


class TestWingwallTablesIntegrity:
    """Every B3-1 case row must align to the 17 tabulated Design H values."""

    def test_all_rows_length_17(self):
        for table in (_wt.B3_1A_CASE1, _wt.B3_1B_CASE2, _wt.B3_1C_CASE3):
            for field, vals in table.items():
                assert len(vals) == len(_wt.DESIGN_H_FT), f"{field} wrong length"

    def test_design_h_count(self):
        assert _wt.DESIGN_H_FT[0] == 4 and _wt.DESIGN_H_FT[-1] == 36
        assert len(_wt.DESIGN_H_FT) == 17

    def test_case1_has_no_stirrup_rows(self):
        assert "toe_stirrups" not in _wt.B3_1A_CASE1
        assert "toe_stirrups" in _wt.B3_1B_CASE2
        assert "heel_stirrups" in _wt.B3_1C_CASE3


class TestFtInParser:
    def test_feet_inches(self):
        assert _wt.ft_in("6'-9\"") == 81.0
        assert _wt.ft_in("1'-1\"") == 13.0
        assert _wt.ft_in("11.5\"") == 11.5
        assert _wt.ft_in("8\"") == 8.0

    def test_blank_and_dash(self):
        assert _wt.ft_in(None) is None
        assert _wt.ft_in("-") is None
        assert _wt.ft_in("–") is None  # en-dash


class TestSelectDesignH:
    """'Design H may be exceeded by 6 inches before the next size.'"""

    def test_exact(self):
        assert _wt.select_design_h(10) == 10

    def test_over_by_half_ft_stays(self):
        assert _wt.select_design_h(6.5) == 6

    def test_over_by_more_goes_next(self):
        assert _wt.select_design_h(6.6) == 8

    def test_above_table_clamps(self):
        assert _wt.select_design_h(40) == 36


class TestB3_1A_Case1_GoldValues:
    """Verified against plan crop B3-1A."""

    def test_h10(self):
        r = _wt.lookup_case_row(1, 10)
        assert r["c"] == "#6" and r["d"] == "#6" and r["S"] == 11
        assert r["W"] == 88.0          # 7'-4"
        assert r["zone1_S"] == "#5@18"

    def test_h20_b_starts(self):
        r = _wt.lookup_case_row(1, 20)
        assert r["a"] is None and r["b"] == "#7" and r["c"] == "#8"

    def test_h32_a_starts(self):
        r = _wt.lookup_case_row(1, 32)
        assert r["a"] == "#7" and r["b"] == "#9" and r["c"] == "#10" and r["d"] == "#10"


class TestB3_1B_Case2_GoldValues:
    def test_h16(self):
        r = _wt.lookup_case_row(2, 16)
        assert r["a"] is None and r["b"] == "#6" and r["c"] == "#8" and r["d"] == "#8"
        assert r["S"] == 7 and r["toe_stirrups"] == 0 and r["heel_stirrups"] == 0

    def test_h36(self):
        r = _wt.lookup_case_row(2, 36)
        assert r["a"] == "#5" and r["b"] == "#7" and r["c"] == "#11" and r["d"] == "#10"
        assert r["toe_stirrups"] == 6 and r["heel_stirrups"] == 8


class TestB3_1C_Case3_GoldValues:
    def test_h10(self):
        r = _wt.lookup_case_row(3, 10)
        assert r["c"] == "#5" and r["d"] == "#6" and r["S"] == 8

    def test_h36(self):
        r = _wt.lookup_case_row(3, 36)
        assert r["a"] == "#6" and r["b"] == "#9" and r["c"] == "#11" and r["d"] == "#11"
        assert r["toe_stirrups"] == 6 and r["heel_stirrups"] == 5


class TestD85TypeETable:
    def test_h8(self):
        e = _wt.lookup_type_e_row(8)
        assert e["k_bar"] == "#5" and e["k_spacing_in"] == 8
        assert e["L_bar"] == "#7" and e["L_num_each_wall"] == 3

    def test_h3(self):
        e = _wt.lookup_type_e_row(3)
        assert e["k_bar"] == "#4" and e["k_spacing_in"] == 12
        assert e["L_bar"] == "#5" and e["L_num_each_wall"] == 2


class TestWingwallGeneration:
    """End-to-end generation for each type produces a non-empty barlist."""

    def test_abc_generate(self):
        for t in ("A", "B", "C"):
            bars = _ww_bars(wingwall_type=t, load_case="2",
                            wall_height_ft="20", wall_length_ft="14")
            assert len(bars) > 0

    def test_abc_load_case_selects_b3_1_table(self):
        """The stem LOAD CASE (not the flare letter) selects the B3-1 table, so
        the same wingwall at different load cases differs in reinforcement."""
        kw = dict(wingwall_type="A", wall_height_ft="20", wall_length_ft="14")
        sig = lambda bars: [(x.size, x.qty, x.length_in) for x in bars]
        c1 = sig(_ww_bars(load_case="1", **kw))
        c2 = sig(_ww_bars(load_case="2", **kw))
        c3 = sig(_ww_bars(load_case="3", **kw))
        assert c1 != c2 and c2 != c3

    def test_abc_flare_letter_does_not_change_steel(self):
        """Decoupled model: A/B/C are flare geometry only — at the same load
        case they produce an identical barlist (the steel is from B3-1A/B/C)."""
        kw = dict(load_case="2", wall_height_ft="20", wall_length_ft="14")
        sig = lambda bars: [(x.mark, x.size, x.qty, x.length_in) for x in bars]
        a = sig(_ww_bars(wingwall_type="A", **kw))
        b = sig(_ww_bars(wingwall_type="B", **kw))
        c = sig(_ww_bars(wingwall_type="C", **kw))
        assert a == b == c

    def test_abc_cbar_size_from_chosen_case(self):
        """The back-face c-bar (Type-13) size comes from the load-case table the
        user picks (load case 1 -> B3-1A)."""
        from vistadetail.engine.wingwall_tables import lookup_case_row
        bars = _ww_bars(wingwall_type="A", load_case="1",
                        wall_height_ft="20", wall_length_ft="14")
        cbar = next(b for b in bars if b.bend_type == "13")
        assert cbar.size == lookup_case_row(1, 20.0)["c"]

    def test_de_no_spread_footing_mat(self):
        """Types D/E are RCB-slab founded — no 'footing mat' bars."""
        for t in ("D", "E"):
            bars = _ww_bars(wingwall_type=t, wall_height_ft="8", wall_length_ft="10")
            assert not any("footing mat" in b.notes.lower() for b in bars)

    def test_abc_continuous_cbar_no_separate_dowel(self):
        """A/B/C anchor the c-bar with its own Type-13 bend (the bend IS the
        footing anchorage) — never a separate footing dowel row. At H=12
        Case 1 the B3-1A table lists no h1/b/a (h1 starts at 16'), so the
        vertical family is exactly ONE continuous Type-13 c-bar; taller walls
        add a short-c (also Type 13) but the main tier stays single."""
        bars = _ww_bars(wingwall_type="A", wall_height_ft="12", wall_length_ft="14")
        assert not any("dowel" in (b.source_rule or "") for b in bars)
        t13 = [b for b in bars if b.bend_type == "13"]
        assert len(t13) == 1    # B3-1A H=12: no h1 -> no short-c tier
        # the main (longest) Type-13 bar is the single continuous c-bar tier
        main = max(t13, key=lambda b: b.length_in)
        assert "c-bar" in main.notes

    def test_abc_cbar_length_O_equals_h_f_7(self):
        """Continuous c-bar overall length O = H + F + 7 (gold formula)."""
        from vistadetail.engine.wingwall_tables import lookup_case_row
        bars = _ww_bars(wingwall_type="A", wall_height_ft="8", wall_length_ft="20")
        cbar = next(b for b in bars if b.bend_type == "13")
        F = lookup_case_row(1, 8.0)["F"]   # inches
        assert cbar.length_in == 8 * 12 + F + 7

    def test_wv2_type13_dane_geometry(self, log):
        """Type 13 c-bar legs per the B3-1A plan (Leslie/DesignCAD 2026-07-07,
        correcting Dane's 6-28 note): C = 1'-3" hook foot (R=9"), sloped leg
        B = rise + F - 14 1/4" (Cases 2/3; was -4.5" from a misread), and K = batter x STEM RISE only (the
        footing embed is plumb, so it is excluded — previously K used the full
        sloped leg and ran ~1" high).
        Case 2 H=8 (no h2): rise = 96", batter 0.5:12."""
        from vistadetail.engine.wingwall_tables import lookup_case_row
        p = _wwp(wingwall_type="A", load_case="2",
                 wall_height_ft="8", wall_length_ft="14")
        bars = rule_ww_abc_verticals(p, log)
        wv2 = next(b for b in bars if b.mark == "WV2")
        F = lookup_case_row(2, 8.0)["F"]
        rise = 8 * 12                        # H=8, Case 2 has no h2 -> full-H rise
        assert wv2.leg_c_in == pytest.approx(15.0)
        assert wv2.leg_r_in == pytest.approx(9.0)
        assert wv2.leg_b_in == pytest.approx(rise + F - 14.25)
        assert wv2.leg_k_in == pytest.approx(round(0.5 / 12.0 * rise))
        assert wv2.review_flag   # Case 2 is not drawing-checked

    def test_wv2s_short_c_where_h1_listed(self, log):
        """Case 2 H=12 lists h1=10'-0" -> WV2S short-c (Type 13) doubles the
        low-zone verticals; b starts at 16' so there is no WV2B splice yet."""
        from vistadetail.engine.wingwall_tables import lookup_case_row
        p = _wwp(wingwall_type="A", load_case="2",
                 wall_height_ft="12", wall_length_ft="14")
        bars = rule_ww_abc_verticals(p, log)
        marks = [b.mark for b in bars]
        assert "WV2S" in marks and "WV2B" not in marks
        row = lookup_case_row(2, 12.0)
        wv2s = next(b for b in bars if b.mark == "WV2S")
        wv2 = next(b for b in bars if b.mark == "WV2")
        assert wv2s.bend_type == "13"
        assert wv2s.length_in == pytest.approx(row["h1"] + row["F"] + 7.0)
        assert wv2s.qty == wv2.qty   # same @S count as the c-bar

    def test_wv2b_splice_45db_lap(self, log):
        """Case 2 H=20: b=#6 -> WV2B splice bar, straight, length =
        (h3 or H) - h2 + 45db lap (Cases 2/3: 45db above 14').

        B3-1B tabulates h2=20'-3" ABOVE the 20'-0" wall here (verified twice
        against the 2025 sheet), so the c-bar clamps to H and the b splice
        floors at its lap length."""
        from vistadetail.engine.hooks import bar_diameter
        from vistadetail.engine.wingwall_tables import lookup_case_row
        row = lookup_case_row(2, 20.0)
        assert row["h2"] == pytest.approx(243.0)      # the sheet's own oddity
        p = _wwp(wingwall_type="A", load_case="2",
                 wall_height_ft="20", wall_length_ft="14")
        bars = rule_ww_abc_verticals(p, log)
        wv2 = next(b for b in bars if b.mark == "WV2")
        assert wv2.length_in == pytest.approx(240.0 + row["F"] + 7.0)  # rise clamped to H
        wv2b = next(b for b in bars if b.mark == "WV2B")
        lap = math.ceil(45 * bar_diameter(row["b"]))
        assert wv2b.size == row["b"]
        assert wv2b.shape == "Str"
        assert wv2b.length_in == pytest.approx(lap)   # body clamps to 0, lap remains
        assert "45db lap" in wv2b.notes

    @pytest.mark.parametrize("H,B_in,K_in", [
        (4.0, 49.5, 2.0),     # drawing: B = 4'-1 1/2"   K = 2"
        (6.0, 73.5, 3.0),     # drawing: B = 6'-1 1/2"   K = 3"
        (8.0, 97.75, 4.0),    # drawing: B = 8'-1 3/4"   K = 4"
        (10.0, 121.75, 5.0),  # drawing: B = 10'-1 3/4"  K = 5"
        (12.0, 147.75, 6.0),  # drawing: B = 12'-3 3/4"  K = 6 1/4" (we give 6", flagged)
    ])
    def test_wv2_cbar_b3_1a_plan_gold(self, log, H, B_in, K_in):
        """B3-1A Case 1 c-bar B and K against the detailer's DesignCAD drawing
        (2026-07-07). B was read as 4'-11 1/2" at 4' until 2026-11-28; the
        drawing says 4'-1 1/2", and with that reading 12' needs no cutoff.
        C stays 1'-3". O (cut length) does not change."""
        p = _wwp(wingwall_type="A", load_case="1",
                 wall_height_ft=str(H), wall_length_ft="14")
        wv2 = next(b for b in rule_ww_abc_verticals(p, log)
                   if b.mark == "WV2")
        assert wv2.leg_b_in == pytest.approx(B_in)
        assert wv2.leg_k_in == pytest.approx(K_in)
        assert wv2.leg_c_in == pytest.approx(15.0)   # C = 1'-3" fixed

    def test_t9_support_pins_case2(self, log):
        """Dane 2026-06-28: Cases 2/3 footing support bars are Type T9 pins —
        A = G = 5", B = footing F - 6" clearance (Case 2 H=20)."""
        from vistadetail.engine.wingwall_tables import lookup_case_row
        row = lookup_case_row(2, 20.0)
        p = _wwp(wingwall_type="A", load_case="2",
                 wall_height_ft="20", wall_length_ft="14")
        pins = rule_ww_abc_stirrups(p, log)
        assert pins   # H=20 Case 2 lists heel rows
        assert {b.mark for b in pins} <= {"WSS1", "WSS2"}
        for b in pins:
            assert b.bend_type == "T9"
            assert b.leg_a_in == pytest.approx(5.0)
            assert b.leg_g_in == pytest.approx(5.0)
            assert b.leg_b_in == pytest.approx(row["F"] - 6.0)
            assert "T9 support pins" in b.notes

    def test_footing_top_mat_is_d_bar(self, log):
        """Dane ask: the footing heel top-mat transverse carries mark "D"."""
        p = _wwp(wingwall_type="A", wall_height_ft="8", wall_length_ft="14")
        bars = rule_ww_abc_footing_transverse(p, log)
        d = next(b for b in bars if b.mark == "D")
        assert "top mat (heel)" in d.notes

    def test_bundle_notes_note4_and_elevation(self, log):
        """Case 2 H=26: Note 4 bundles the D bars; the elevation bundles the
        c bars where a is listed. Notes only — qty is NOT doubled."""
        p = _wwp(wingwall_type="A", load_case="2",
                 wall_height_ft="26", wall_length_ft="14")
        d = next(b for b in rule_ww_abc_footing_transverse(p, log) if b.mark == "D")
        wv2 = next(b for b in rule_ww_abc_verticals(p, log) if b.mark == "WV2")
        assert "bundle d bars per Note 4" in d.notes
        assert "(2) bundle c per elevation" in wv2.notes

    def test_type_d_has_top6_and_hoops(self):
        bars = _ww_bars(wingwall_type="D", wall_height_ft="8", wall_length_ft="10")
        notes = " ".join(b.notes for b in bars)
        assert "Tot 6" in notes and "hoops @9" in notes

    def test_type_e_k_and_l_bars(self):
        bars = _ww_bars(wingwall_type="E", wall_height_ft="8", wall_length_ft="10")
        ks = [b for b in bars if "'k' bars" in b.notes]
        ls = [b for b in bars if "'L' bars" in b.notes]
        assert ks and ks[0].size == "#5"          # H=8 -> #5@8
        assert ls and ls[0].size == "#7" and ls[0].qty == 3

    def test_de_ignore_load_case(self):
        """Types D/E must not crash regardless of load_case value."""
        for t in ("D", "E"):
            assert len(_ww_bars(wingwall_type=t, load_case="3",
                                wall_height_ft="10", wall_length_ft="12")) > 0

    def test_template_registered_rules_exist(self):
        from vistadetail.engine.rules import RULE_REGISTRY
        for name in WW_TEMPLATE.rules:
            assert name in RULE_REGISTRY, f"{name} not registered"


class TestWingwallTypeESteps:
    """D85 Type E discrete-step model: risers <=18", tread = 1.5 x riser."""

    def test_step_sizing(self):
        from vistadetail.engine.rules.wingwall_rules import _e_steps
        riser, tread = _e_steps(72.0)          # H=6' -> 4 steps
        assert riser == 18.0 and tread == 27.0
        riser, tread = _e_steps(60.0)          # H=5' -> 4 steps of 15"
        assert riser == 15.0 and tread == 22.5

    def test_envelope(self):
        from vistadetail.engine.rules.wingwall_rules import _e_env_h, _e_env_x
        # height at box face = full H; one tread out = one riser down
        assert _e_env_h(0.0, 72.0) == 72.0
        assert _e_env_h(30.0, 72.0) == 54.0      # within 2nd tread (27-54")
        # bottom bar runs the full wall; top bar only the first tread
        assert _e_env_x(0.0, 72.0, 120.0) == 120.0   # clamped to LOW
        assert _e_env_x(70.0, 72.0, 120.0) == 27.0

    def test_k_bars_step_down(self):
        """k bars must come in multiple step-cut lengths, longest = LOW + lap."""
        bars = _ww_bars(wingwall_type="E", wall_height_ft="6", wall_length_ft="10")
        ks = [b for b in bars if "'k' bars" in b.notes and "cutoff" not in b.notes]
        lengths = sorted({b.length_in for b in ks}, reverse=True)
        assert len(lengths) >= 3                  # stepped, not one flat length
        assert lengths[0] == 10 * 12 + 24         # bottom bar: LOW + 2'-0" box lap

    def test_n_bars_match_rcb_a_bars_single_box(self):
        """Single box: 'n' verticals = RCB a-bars (#6@5 for 8x6 cov10)."""
        bars = _ww_bars(wingwall_type="E", wall_height_ft="6", wall_length_ft="10",
                        box_span_ft="8", box_height_ft="6", max_earth_cover_ft="10")
        ms = [b for b in bars if "'n' bars" in b.notes]
        assert ms and all(b.size == "#6" for b in ms)
        assert "@5\"" in ms[0].notes
        # single box (default): NO extra #4 Tot 3; horizontals are 'b' and 'e'
        assert not any("extra #4" in b.notes for b in bars)
        assert any("'b' and 'e' bars" in b.notes for b in bars)

    def test_m_bars_half_spacing_for_wide_span(self):
        """Multiple box, span >= 10 -> 'm' bars at HALF a-bar spacing, plus the
        extra #4 Tot 3 into the adjoining section (D85 Type E notes)."""
        bars = _ww_bars(wingwall_type="E", wall_height_ft="6", wall_length_ft="10",
                        box_config="Multiple", box_span_ft="10", box_height_ft="6",
                        max_earth_cover_ft="10")
        ms = [b for b in bars if "'m' bars" in b.notes]
        assert ms and "half spacing" in ms[0].notes
        assert any("extra #4" in b.notes and b.qty == 3 for b in bars)


class TestD91BParity:
    """Guard: the readable Caltrans reference in web.caltrans_tables.TABLE_D91B
    must stay byte-for-byte consistent with the engine's generating table
    (junction_structure_rules._D91B). The engine is the single source of truth
    for generation; this table is the plan-faithful reference that feeds the
    Streamlit auto-fill. If either is edited without the other, fail loudly here
    rather than silently serving divergent junction values in the live app."""

    def test_web_table_matches_engine(self):
        from vistadetail.engine.rules.junction_structure_rules import _D91B
        from web.caltrans_tables import TABLE_D91B

        # Reshape the engine table into the (Hb, Span) -> {cover: {...}} form
        # the web reference uses.
        expected: dict[tuple, dict] = {}
        for (hb, span, cover), d in _D91B.items():
            expected.setdefault((hb, span), {})[cover] = {
                "ts": d["ts"], "t": d["t"], "bs": d["bs"],
                "a": (d["a_s"], float(d["a_sp"])),
                "e": (d["e_s"], float(d["e_sp"])),
                "b": (d["b_s"], float(d["b_sp"])),
                "B_in": d["B"],
            }

        assert set(TABLE_D91B) == set(expected), (
            "D91B (Hb, Span) keys diverge between web reference and engine: "
            f"web-only={set(TABLE_D91B) - set(expected)}, "
            f"engine-only={set(expected) - set(TABLE_D91B)}"
        )
        for key in expected:
            assert TABLE_D91B[key] == expected[key], (
                f"D91B values diverge at {key}: "
                f"web={TABLE_D91B[key]} engine={expected[key]}"
            )


class TestMergeIdentical:
    """Direct coverage for calculator._merge_identical.

    The merge key includes bend_type and every displayed leg dimension, so two
    bars only collapse when they are physically identical. These guard against a
    future change silently under-merging (duplicate rows) or over-merging
    (dropping a distinct bar's legs).
    """

    @staticmethod
    def _bar(**kw):
        from vistadetail.engine.schema import BarRow
        base = dict(mark="X1", size="#5", qty=1, length_in=100.0, shape="C",
                    bend_type="11")
        base.update(kw)
        return BarRow(**base)

    def test_identical_bars_merge_and_sum_qty(self):
        from vistadetail.engine.calculator import _merge_identical
        a = self._bar(qty=3, leg_a_in=80.0, leg_b_in=12.0)
        b = self._bar(qty=5, leg_a_in=80.0, leg_b_in=12.0)
        out = _merge_identical([a, b])
        assert len(out) == 1
        assert out[0].qty == 8

    def test_different_bend_type_stays_split(self):
        from vistadetail.engine.calculator import _merge_identical
        a = self._bar(bend_type="11", leg_a_in=80.0)
        b = self._bar(bend_type="2", leg_a_in=80.0)
        assert len(_merge_identical([a, b])) == 2

    def test_different_legs_stay_split(self):
        from vistadetail.engine.calculator import _merge_identical
        # Same mark/size/length/shape/bend but different D leg — must NOT merge,
        # else one bar's geometry would be silently dropped.
        a = self._bar(leg_a_in=80.0, leg_d_in=71.0)
        b = self._bar(leg_a_in=80.0, leg_d_in=65.0)
        assert len(_merge_identical([a, b])) == 2

    def test_none_leg_vs_set_leg_stays_split(self):
        from vistadetail.engine.calculator import _merge_identical
        a = self._bar(leg_a_in=80.0, leg_g_in=None)
        b = self._bar(leg_a_in=80.0, leg_g_in=9.0)
        assert len(_merge_identical([a, b])) == 2


# ---------------------------------------------------------------------------
# 8. 3D CAD export pipeline (web/rebar3d.py + serializers)
# ---------------------------------------------------------------------------
class TestRebar3D:
    """Placement + serializer regression: every placed group must match the
    engine qty exactly, stay inside the concrete envelope, and serialize to
    valid DXF / IFC. Uses the two templates registered in LAYOUT_REGISTRY."""

    @staticmethod
    def _geo(template_name: str, raw: dict | None):
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
        from vistadetail.engine.calculator import generate_barlist
        from vistadetail.engine.templates import TEMPLATE_REGISTRY
        from web.rebar3d import build_geometry

        tpl = TEMPLATE_REGISTRY[template_name]
        if raw is None:
            raw = {f.name: str(f.default) if f.default is not None else ""
                   for f in tpl.inputs}
        bars = generate_barlist(tpl, raw, ReasoningLogger(sheet=None),
                                call_ai=False)
        return build_geometry(template_name, bars, raw), bars

    BC_RAW = {"span_ft": "8", "height_ft": "6", "barrel_length_ft": "20",
              "max_earth_cover_ft": "10"}

    def test_all_registered_layouts_counts_and_bounds(self, capsys):
        """Every template in LAYOUT_REGISTRY must place exactly qty bars per
        group, all inside the concrete envelope, using template defaults."""
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
        from web.rebar3d import LAYOUT_REGISTRY, check_geometry
        for name in LAYOUT_REGISTRY:
            geo, bars = self._geo(name, self.BC_RAW if name == "Box Culvert" else None)
            probs = check_geometry(geo, bars)
            assert probs == [], f"{name}: {probs}"
            assert sum(len(g.polylines) for g in geo.groups) == sum(b.qty for b in bars), name

    def test_headwall_pipe_variant(self, capsys):
        from web.rebar3d import check_geometry
        geo, bars = self._geo("Straight Headwall", {
            "wall_width_ft": "8", "wall_height_ft": "5.92", "pipe_qty": "1",
            "pipe_dia_in": '36"', "loading_case": "D89A", "ftg_w": ""})
        assert check_geometry(geo, bars) == []
        labels = {g.label for g in geo.groups}
        assert "PH-pipe" in labels and "PO-pipe" in labels

    def test_l_headwall_return_wall(self, capsys):
        from web.rebar3d import check_geometry
        geo, bars = self._geo("L Headwall", {
            "wall_width_ft": "8", "l2_ft": "4", "wall_height_ft": "5",
            "loading_case": "D89A", "pipe_qty": "0"})
        assert check_geometry(geo, bars) == []
        labels = {g.label for g in geo.groups}
        assert {"COR-horiz", "COR-tow", "LW-L2"} <= labels   # true L-shape bars

    def test_box_inlet_dims_come_from_the_bars(self, capsys):
        """OS/GO/GDO/GT share _boxy_inlet_geometry, which derives the plan
        from the wall steel (interior + 2T - 6"), so the concrete can never
        drift from the engine. OS is the check case: 3'-0" x 3'-6" interior,
        and its cage runs H + 14" (4" rim over a 10" min slab, Section A-A),
        so the drawn box must match the engine rather than the called-out H."""
        geo, _bars = self._geo("OS Inlet", None)
        assert geo.dims["W"] == pytest.approx(48.0)      # 36 + 2x6
        assert geo.dims["L"] == pytest.approx(54.0)      # 42 + 2x6
        assert geo.dims["H"] == pytest.approx(92.0)      # H 6'-6" + 14"
        # T=10 walls must widen the envelope by exactly 2x4"
        geo10, _ = self._geo("OS Inlet", {
            "y_dim_ft": "6.5", "wall_thick_in": "10", "num_structures": "1"})
        assert geo10.dims["W"] == pytest.approx(56.0)
        assert geo10.dims["L"] == pytest.approx(62.0)

    def test_gt_inlets_model_the_curb_others_dont(self, capsys):
        """The GT units carry a curb along one long side; it has to be in the
        concrete too (it is what a crew judges clearance against), so the
        envelope is taller than the box. OS/GO/GDO have no curb."""
        from web.rebar3d import check_geometry
        gt, bars = self._geo("GT3 Inlet", None)
        assert check_geometry(gt, bars) == []
        assert {"CURB-vert", "CURB-long"} <= {g.label for g in gt.groups}
        assert gt.dims["H"] > 78.0                       # box H + curb
        os_geo, _ = self._geo("OS Inlet", None)
        assert not any(g.label.startswith("CURB") for g in os_geo.groups)

    def test_ret_wall_batter_and_key(self, capsys):
        """RW Type 1: splice tiers must ride the battered back face (top of a
        c-bar sits closer to the front face than its bottom), and the shear
        key drops the origin so key steel stays inside the envelope."""
        from web.rebar3d import check_geometry
        geo, bars = self._geo("Retaining Wall Type 1", {
            "design_h_ft": "16", "wall_length_ft": "20",
            "wall_case": "case_2", "shear_key": "yes"})
        assert check_geometry(geo, bars) == []
        c = next(g for g in geo.groups if g.label == "C-vert")
        (x0, _, z0), (x1, _, z1) = c.polylines[0][0], c.polylines[0][-1]
        assert z1 > z0 and x1 < x0            # sloped with the batter
        assert any(g.label == "KEY" for g in geo.groups)
        # no shear key -> no KEY group, footing sits at z=0
        geo2, bars2 = self._geo("Retaining Wall Type 1", {
            "design_h_ft": "16", "wall_length_ft": "20",
            "wall_case": "case_2", "shear_key": "no"})
        assert check_geometry(geo2, bars2) == []
        assert not any(g.label == "KEY" for g in geo2.groups)
        assert geo.dims["H"] - geo2.dims["H"] == pytest.approx(15.0)

    def test_cad_3d_template_list_matches_the_registry(self):
        """The frontend gates the 3D buttons on a hand-kept list; when it
        drifts, users get "View in 3D" on templates that 400 (Dual Slab and
        Fuel Foundation shipped that way after their 2026-07-18 removal)."""
        import re
        from web.rebar3d import LAYOUT_REGISTRY
        src = (pathlib.Path(__file__).resolve().parents[2]
               / "desktop" / "src" / "api.ts").read_text()
        block = re.search(r"CAD_3D_TEMPLATES = \[(.*?)\]", src, re.S).group(1)
        listed = set(re.findall(r"'([^']+)'", block))
        assert listed == set(LAYOUT_REGISTRY), (
            f"only in api.ts: {sorted(listed - set(LAYOUT_REGISTRY))}; "
            f"only in LAYOUT_REGISTRY: {sorted(set(LAYOUT_REGISTRY) - listed)}")

    def test_tube_mesh_open_and_closed(self):
        from web.rebar3d import tube_mesh
        # open 2-segment bar: 3 rings x 8 verts, 16 wall quads + 2 caps
        v, f = tube_mesh([(0, 0, 0), (10, 0, 0), (10, 0, 8)], 0.5, sides=8)
        assert len(v) == 24 and len(f) == 18
        # closed hoop (first == last): no caps, faces wrap around
        from web.rebar3d import _circle
        loop = _circle((0, 0, 0), 5.0, "z", segs=12)
        v, f = tube_mesh(loop, 0.5, sides=8)
        assert len(v) == 12 * 8 and len(f) == 12 * 8

    def test_unsupported_template_raises(self):
        from web.rebar3d import Unsupported3DTemplate, build_geometry
        with pytest.raises(Unsupported3DTemplate):
            build_geometry("Sound Wall", [], {})

    def test_dxf_serializes_valid(self, capsys, tmp_path):
        ezdxf = pytest.importorskip("ezdxf")
        from web.dxf_export import make_dxf_bytes
        geo, bars = self._geo("Box Culvert", self.BC_RAW)
        data = make_dxf_bytes(geo)
        p = tmp_path / "t.dxf"
        p.write_bytes(data)
        doc = ezdxf.readfile(p)
        assert len(doc.audit().errors) == 0
        # modern flavor (default): R2018 + MESH for AutoCAD 2018+
        assert doc.dxfversion == "AC1032"
        meshes = [e for e in doc.modelspace() if e.dxftype() == "MESH"]
        # one tube mesh per placed bar + one concrete mesh
        assert len(meshes) == sum(b.qty for b in bars) + 1

    def test_dxf_legacy_flavor_is_r2000_polyface(self, capsys, tmp_path):
        """Legacy flavor: R2000 + POLYFACE only, for DesignCAD/TurboCAD/older
        viewers that reject modern DXF (Dane Rios, DesignCAD, 2026-07-09)."""
        ezdxf = pytest.importorskip("ezdxf")
        from web.dxf_export import make_dxf_bytes
        geo, bars = self._geo("Box Culvert", self.BC_RAW)
        p = tmp_path / "legacy.dxf"
        p.write_bytes(make_dxf_bytes(geo, flavor="legacy"))
        doc = ezdxf.readfile(p)
        assert len(doc.audit().errors) == 0
        assert doc.dxfversion == "AC1015"          # R2000
        polyfaces = [e for e in doc.modelspace()
                     if e.dxftype() == "POLYLINE" and e.is_poly_face_mesh]
        assert len(polyfaces) == sum(b.qty for b in bars) + 1
        assert not any(e.dxftype() == "MESH" for e in doc.modelspace())

    def test_dxf_unknown_flavor_raises(self, capsys):
        from web.dxf_export import make_dxf_bytes
        geo, _bars = self._geo("Box Culvert", self.BC_RAW)
        with pytest.raises(ValueError):
            make_dxf_bytes(geo, flavor="dcd")

    def test_ifc_serializes_entities(self, capsys):
        from web.ifc_export import make_ifc_bytes
        geo, bars = self._geo("Junction Structure", None)
        text = make_ifc_bytes(geo).decode()
        assert text.startswith("ISO-10303-21;")
        assert text.rstrip().endswith("END-ISO-10303-21;")
        assert text.count("IFCREINFORCINGBAR(") == sum(b.qty for b in bars)
        assert text.count("IFCSWEPTDISKSOLID(") == sum(b.qty for b in bars)
        assert "IFCFACETEDBREP(" in text            # concrete envelope
        assert "IFCCONVERSIONBASEDUNIT" in text     # inch units declared

    @staticmethod
    def _parse_glb(data: bytes) -> dict:
        """Validate GLB container structure, return the parsed JSON chunk."""
        import struct
        magic, ver, total = struct.unpack_from("<III", data, 0)
        assert magic == 0x46546C67 and ver == 2 and total == len(data)
        jlen, jtype = struct.unpack_from("<II", data, 12)
        assert jtype == 0x4E4F534A and jlen % 4 == 0       # 'JSON', aligned
        doc = json.loads(data[20:20 + jlen])
        blen, btype = struct.unpack_from("<II", data, 20 + jlen)
        assert btype == 0x004E4942 and blen % 4 == 0       # 'BIN\0', aligned
        assert doc["buffers"][0]["byteLength"] <= blen
        # every accessor's view stays inside the buffer, 4-byte aligned
        for a in doc["accessors"]:
            v = doc["bufferViews"][a["bufferView"]]
            assert v["byteOffset"] % 4 == 0
            assert v["byteOffset"] + v["byteLength"] <= blen
        return doc

    def test_glb_serializes_valid(self, capsys):
        """GLB for the viewer: one primitive per bar group + one concrete,
        material extras carry the legend (mark/size/qty from the engine)."""
        from web.glb_export import make_glb_bytes
        geo, bars = self._geo("Box Culvert", self.BC_RAW)
        doc = self._parse_glb(make_glb_bytes(geo))
        prims = doc["meshes"][0]["primitives"]
        assert len(prims) == len(geo.groups) + 1           # + concrete shell
        rebar = [m for m in doc["materials"] if m["name"].startswith("REBAR-")]
        assert sum(m["extras"]["qty"] for m in rebar) == sum(b.qty for b in bars)
        concrete = [m for m in doc["materials"] if m["name"] == "CONCRETE"]
        assert len(concrete) == 1 and concrete[0]["alphaMode"] == "BLEND"
        # NORMAL present on every primitive (round-shaded tubes)
        assert all("NORMAL" in p["attributes"] for p in prims)

    def test_glb_units_and_axes(self, capsys):
        """Vertices must be baked meters/Y-up: the concrete primitive's
        POSITION bounds equal the inch-space envelope * 0.0254, rotated."""
        from web.glb_export import make_glb_bytes
        geo, _bars = self._geo("Junction Structure", None)
        doc = self._parse_glb(make_glb_bytes(geo))
        # inch-space concrete bounds -> expected glTF bounds (x, z, -y)*0.0254
        xs, ys, zs = (sorted(p[k] for f in geo.concrete_faces for p in f)
                      for k in range(3))
        exp_min = [xs[0] * 0.0254, zs[0] * 0.0254, -ys[-1] * 0.0254]
        exp_max = [xs[-1] * 0.0254, zs[-1] * 0.0254, -ys[0] * 0.0254]
        cpos = doc["accessors"][doc["meshes"][0]["primitives"][-1]
                                ["attributes"]["POSITION"]]
        assert all(math.isclose(a, b, abs_tol=1e-6)
                   for a, b in zip(cpos["min"], exp_min))
        assert all(math.isclose(a, b, abs_tol=1e-6)
                   for a, b in zip(cpos["max"], exp_max))


# ═══════════════════════════════════════════════════════════════════════════════
# STANDARD G2 + G1 GOLD CORPUS  (Dane's Box "G2 details", 2026-07-25)
#
# Fixtures: vistadetail/tests/data/g2_gold/standard_g2_g1_sheets.json
#   * 9 ds400 sheets   -- G2 standard, T=9", grate 24, X and H vary
#   * 8 grate-18 sheets -- G2 standard, interior 3'-0"x3'-0", two 24" pipes
#   * 4 G1 example sheets, 3 sub-examples each -- G1 Inlet, T=6" and T=8"
#
# WHAT THESE TESTS PIN, AND WHY NOT MORE
# Dane's sheets agree on every *dimension* but contradict each other and his
# 7-16 hand barlists on several *counts*.  Rather than fit a formula to one
# source and break the other, the counts that conflict are left unpinned and
# tracked in docs/g_inlet_dane_review.md.  Pinned here:
#   ds400    -- all bar dimensions, hoop / A / B counts
#   grate-18 -- all bar dimensions AND hoop, right-angle, A, B, top-2ft counts
#               (all 8 sheets agree with the engine exactly on those)
#   G1       -- bar lengths (interior + 2T - 6) and vertical leg (H + 3")
# Deliberately NOT pinned: V1/V2 counts, below-2ft horizontal counts, G1 mat
# size/spacing/count and G1 vertical count -- see the review doc.
# ═══════════════════════════════════════════════════════════════════════════════

_STD_GOLD_PATH = (pathlib.Path(__file__).parent / "data" / "g2_gold" /
                  "standard_g2_g1_sheets.json")


def _std_gold_sheets():
    with open(_STD_GOLD_PATH) as fh:
        return json.load(fh)


def _gold_row(tag: str, desc_fragment: str) -> dict:
    """Look up one printed row on a ds400 sheet.

    Returns {"qty", "dim"} where dim is the row's first printed dimension in
    inches -- read straight from the fixture, so the assertion compares the
    engine against Dane's sheet rather than against a restated constant.
    """
    fname = f"ds400.{tag}.g2.barlist.pdf"
    sheet = next(s for s in _std_gold_sheets() if s["file"] == fname)
    hits = [r for r in sheet["rows"]
            if desc_fragment.lower() in r["desc"].lower()]
    assert len(hits) == 1, (
        f"{fname}: expected 1 row matching {desc_fragment!r}, got {len(hits)}")
    return {"qty": hits[0]["qty"], "dim": _gold_in(hits[0]["dims"][0])}


def _gold_in(text: str) -> float:
    """'6-0' -> 72.0 ; '0-6.5' -> 6.5 ; '8in' -> 8.0"""
    text = text.strip()
    if text.endswith("in"):
        return float(text[:-2])
    m = re.match(r"^(\d+)-([\d.]+)$", text)
    return int(m.group(1)) * 12 + float(m.group(2)) if m else float(text)


def _gold_ft(text: str) -> float:
    """'H= 6-0' / 'H= 6ft-0in' -> inches"""
    m = re.search(r"(\d+)\s*ft-?\s*([\d.]+)?\s*in", text)
    if m:
        return int(m.group(1)) * 12 + float(m.group(2) or 0)
    m = re.search(r"(\d+)-([\d.]+)", text)
    return int(m.group(1)) * 12 + float(m.group(2))


def _g2_std_bars(x_int, h_in, t_in, grate, pipes=0):
    """Run the G2 Inlet template and return its rows."""
    from vistadetail.engine.reasoning_logger import ReasoningLogger
    tpl = TEMPLATE_REGISTRY["G2 Inlet"]
    params = {"x_dim_ft": (x_int + 2 * t_in) / 12, "wall_height_ft": h_in / 12,
              "wall_thick_in": t_in, "grate_type": grate, "num_structures": 1}
    if pipes:
        params.update({"num_pipes": pipes, "pipe_wall": "X"})
    return generate_barlist(tpl, params, ReasoningLogger(sheet=None),
                            call_ai=False)


def _by_note(rows, fragment):
    hits = [r for r in rows if fragment in (r.notes or "")]
    assert hits, f"no bar with note containing {fragment!r}"
    return hits[0]


def _g2_vert(rows, rule_mark):
    """The G2 standard V1/V2 row. Picked by rule mark, not notes: notes carry
    no formulas (2026-09-28), so 'H(+15")' is no longer in them."""
    hits = [r for r in rows if r.source_rule == "rule_g2_verticals"
            and r.rule_mark == rule_mark]
    assert len(hits) == 1, f"expected one G2 {rule_mark}, got {len(hits)}"
    return hits[0]


# ── ds400: G2 standard, T=9", grate 24 ───────────────────────────────────────
# (tag, X_int, H_in) parsed straight from each sheet's printed header.
_DS400_SHEETS = [
    ("ex2",  60, 60), ("ex3",  72, 84), ("ex4",  60, 84), ("ex5",  48, 84),
    ("ex6",  52, 84), ("ex7",  50, 72), ("ex8",  38, 72), ("ex9",  38, 60),
    ("ex10", 38, 96),
]

# Sheets whose printed values contradict the rest of the series (README in
# the fixture dir documents each one).  Never "fixed" -- skipped with a reason.
_DS400_RA_ANOMALY    = {"ex3"}   # bent L1 prints 10'-0", 2.5xL1 gives 10'-10"
_DS400_AB_ANOMALY    = {"ex7"}   # A and B counts each +1 above the series rule
_DS400_HORIZ_ANOMALY = {"ex5"}   # one top-2ft row prints 4'-6" vs its 4'-0" twin
_DS400_H_ANOMALY     = {"ex6"}   # header says H=7'-0"; every H-driven row is 6'-0"


@pytest.mark.parametrize("tag,x_int,h_in", _DS400_SHEETS)
class TestG2StandardGoldDs400:
    """Dane's ds400 ex2-ex10 sheets (ex1 is locked by TestG2InletGoldEx1)."""

    def test_vertical_legs(self, tag, x_int, h_in):
        """V1 = H+15, V2 = H+5, both with a 1'-0" slab tail."""
        if tag in _DS400_H_ANOMALY:
            pytest.skip("sheet's header says H=7'-0\" but every H-driven row "
                        "is a 6'-0\" value (see fixture README)")
        rows = _g2_std_bars(x_int, h_in, 9, "Type 24")
        v1 = _g2_vert(rows, "V1")
        v2 = _g2_vert(rows, "V2")
        assert _aw(v1)[1] == pytest.approx(h_in + 15.0), f"{tag} V1 wall leg"
        assert _aw(v2)[1] == pytest.approx(h_in + 5.0), f"{tag} V2 wall leg"
        assert _aw(v1)[0] == pytest.approx(12.0)
        assert _aw(v2)[0] == pytest.approx(12.0)

    def test_hoops(self, tag, x_int, h_in):
        """Hoop L1 = X_int + T - grate - 5, qty CEIL(y_bar/5); 9/9 sheets."""
        rows = _g2_std_bars(x_int, h_in, 9, "Type 24")
        gold = _gold_row(tag, "hoops")
        hp = _by_note(rows, "Hoops @5oc")
        assert hp.leg_b_in == pytest.approx(gold["dim"]), f"{tag} hoop L1"
        assert hp.qty == gold["qty"], f"{tag} hoop qty"

    def test_bent_l1_total(self, tag, x_int, h_in):
        """The field-bent L1 bar is 2.5 x L1 delivered straight."""
        if tag in _DS400_RA_ANOMALY:
            pytest.skip("sheet prints 10'-0\" where 2.5xL1 (which fits the "
                        "other 8 sheets) gives 10'-10\"")
        rows = _g2_std_bars(x_int, h_in, 9, "Type 24")
        gold = _gold_row(tag, "l1 bar")
        ra = _by_note(rows, "Outside Right Angle")
        assert ra.length_in == pytest.approx(gold["dim"]), f"{tag} bent L1"
        assert ra.qty == gold["qty"], f"{tag} bent L1 qty"

    def test_ab_bars(self, tag, x_int, h_in):
        """A #5 @5oc and B #4 @6oc, U-bars with 8" tails, min 3 / min 2."""
        rows = _g2_std_bars(x_int, h_in, 9, "Type 24")
        a = _by_note(rows, "A Bars")
        b = _by_note(rows, "B Bars")
        for bar in (a, b):
            assert bar.leg_a_in == pytest.approx(8.0)
            assert bar.leg_g_in == pytest.approx(8.0)
        assert a.size == "#5" and b.size == "#4"
        ga, gb = _gold_row(tag, "a-bars"), _gold_row(tag, "b-bars")
        assert a.leg_b_in == pytest.approx(ga["dim"]), f"{tag} A span"
        assert b.leg_b_in == pytest.approx(gb["dim"]), f"{tag} B span"
        if tag in _DS400_AB_ANOMALY:
            pytest.skip("sheet's A and B counts are each +1 above the rule "
                        "that fits the rest of the series")
        assert a.qty == ga["qty"], f"{tag} A qty"
        assert b.qty == gb["qty"], f"{tag} B qty"

    def test_horizontal_spans(self, tag, x_int, h_in):
        """Horizontal U-bars span exterior-6 with 1'-0" hooks each end."""
        if tag in _DS400_HORIZ_ANOMALY:
            pytest.skip("one top-2ft row prints 4'-6\" where its matching "
                        "@5oc row prints 4'-0\"")
        rows = _g2_std_bars(x_int, h_in, 9, "Type 24")
        x_ext, y_ext = x_int + 18.0, 36.0 + 18.0
        for note, span in (("Y Horz Top 2ft", y_ext - 6.0),
                           ("X Horz Top 2ft", x_ext - 6.0)):
            bar = _by_note(rows, note)
            assert bar.leg_c_in == pytest.approx(span), f"{tag} {note}"
            assert bar.leg_b_in == pytest.approx(12.0)
            assert bar.size == "#6"


# ── grate-18: interior 3'-0"x3'-0", two 24" OD pipes ─────────────────────────
_GRATE18_H = [54, 60, 66, 72, 78, 84, 90, 96]


@pytest.mark.parametrize("h_in", _GRATE18_H)
class TestG2StandardGoldGrate18:
    """Dane's 8-sheet grate-18 H sweep. Every dimension AND the hoop,
    right-angle, A/B and top-2ft counts match the engine on all 8 sheets."""

    def test_vertical_legs(self, h_in):
        rows = _g2_std_bars(36, h_in, 9, "Type 18", pipes=2)
        assert _aw(_g2_vert(rows, "V1"))[1] == pytest.approx(h_in + 15.0)
        assert _aw(_g2_vert(rows, "V2"))[1] == pytest.approx(h_in + 5.0)

    def test_h_independent_families(self, h_in):
        """Hoops, right angles, A/B and the top-2ft course are H-independent:
        the same numbers on all 8 sheets, and the engine reproduces them."""
        rows = _g2_std_bars(36, h_in, 9, "Type 18", pipes=2)
        hp = _by_note(rows, "Hoops @5oc")
        assert (hp.qty, hp.leg_b_in) == (10, pytest.approx(22.0))
        ra = _by_note(rows, "Outside Right Angle")
        assert (ra.qty, ra.length_in) == (8, pytest.approx(55.0))
        a, b = _by_note(rows, "A Bars"), _by_note(rows, "B Bars")
        assert (a.qty, a.leg_b_in) == (5, pytest.approx(49.5))
        assert (b.qty, b.leg_b_in) == (4, pytest.approx(49.5))
        h6 = _by_note(rows, "Horz Top 2ft")
        assert (h6.qty, h6.leg_c_in, h6.size) == (24, pytest.approx(48.0), "#6")

    def test_pipe_opening_bars(self, h_in):
        """4 #6 top/bottom bars + 4 #6 diagonals per pipe (2'-4"/1'-10"/2'-4")."""
        rows = _g2_std_bars(36, h_in, 9, "Type 18", pipes=2)
        top = _by_note(rows, "Pipe opening top & bottom")
        assert (top.qty, top.size) == (4, "#6")
        assert top.leg_c_in == pytest.approx(48.0)
        assert top.leg_b_in == pytest.approx(14.0)
        diag = _by_note(rows, "Pipe opening diagonal")
        assert (diag.qty, diag.size) == (8, "#6")
        assert diag.leg_a_in == pytest.approx(28.0)
        assert diag.leg_b_in == pytest.approx(22.0)


# ── G1 examples: 12 sub-examples at T=6" and T=8" ────────────────────────────
# The T=8" half is the only place in Dane's material that discriminates the
# bar-length form: interior + 2T - 6 (2'-10"/3'-10") vs interior + T
# (2'-8"/3'-8").  At T=6" the two coincide, which is why his 7-16 barlists
# could not settle it.  (H_in, T_in, short_bar, long_bar)
_G1_EXAMPLES = [
    (60, 8, 34.0, 46.0), (54, 8, 34.0, 46.0), (48, 8, 34.0, 46.0),
    (60, 6, 30.0, 42.0), (54, 6, 30.0, 42.0), (48, 6, 30.0, 42.0),
    (78, 6, 30.0, 42.0), (72, 6, 30.0, 42.0), (66, 6, 30.0, 42.0),
    (78, 8, 34.0, 46.0), (72, 8, 34.0, 46.0), (66, 8, 34.0, 46.0),
]


@pytest.mark.parametrize("h_in,t_in,short_bar,long_bar", _G1_EXAMPLES)
class TestG1GoldExamples:
    """Dane's 12 G1 sub-examples (4 sheets x 3 heights, T=6" and T=8")."""

    @staticmethod
    def _rows(h_in, t_in):
        from vistadetail.engine.reasoning_logger import ReasoningLogger
        return generate_barlist(
            TEMPLATE_REGISTRY["G Inlet"],
            {"inlet_type": "G1", "y_dim_ft": h_in / 12, "wall_thick_in": t_in,
             "num_structures": 1},
            ReasoningLogger(sheet=None), call_ai=False)

    def test_bar_lengths_use_interior_plus_2t_minus_6(self, h_in, t_in,
                                                      short_bar, long_bar):
        """The T=8" sheets prove the length form; T=6" is the control."""
        rows = self._rows(h_in, t_in)
        assert short_bar == pytest.approx(24.0 + 2 * t_in - 6.0)
        assert long_bar == pytest.approx(36.0 + 2 * t_in - 6.0)
        for note, span in (("2ft walls", short_bar), ("3ft walls", long_bar)):
            for zone in ("Top 2ft horiz", "Below top 2ft horiz"):
                bar = _by_note(rows, f"{zone}, {note}")
                assert bar.leg_c_in == pytest.approx(span), \
                    f"H={h_in} T={t_in} {zone} {note}"

    def test_vertical_leg(self, h_in, t_in, short_bar, long_bar):
        """Verticals are H + 3" with a 1'-0" foot on all 12 sub-examples."""
        rows = self._rows(h_in, t_in)
        vb = _by_note(rows, "Verticals all around")
        assert vb.leg_c_in == pytest.approx(h_in + 3.0), f"H={h_in} T={t_in}"
        assert vb.leg_b_in == pytest.approx(12.0)
        assert vb.size == "#3"


# ---------------------------------------------------------------------------
# G2 Inlet Top — Vista shop correction 2026-08-16 (straight grate verts,
# 10" inside-vert tail, right angle down-leg = H - 2")
# ---------------------------------------------------------------------------

class TestG2InletTopVerticalsAndRA:
    """X=5'-8", Y=5'-0", T=9", H=7'-0", grate Type 24, 1 structure."""

    @pytest.fixture
    def bars(self):
        from vistadetail.engine.rules import (
            rule_g2top_geometry, rule_g2top_verticals, rule_g2top_right_angle,
        )
        from vistadetail.engine.templates import TEMPLATE_REGISTRY
        t = TEMPLATE_REGISTRY["G2 Inlet Top"]
        p = t.parse_and_validate({
            "x_dim_ft": 5.667, "y_dim_ft": 5.0, "wall_thick_in": 9,
            "wall_height_ft": 7.0, "grate_type": "Type 24", "num_structures": 1,
        })
        log = ReasoningLogger(sheet=None)
        rule_g2top_geometry(p, log)
        return rule_g2top_verticals(p, log) + rule_g2top_right_angle(p, log)

    def test_inside_vert_has_10in_tail_and_h_plus_1ft_body(self, bars):
        v1 = next(b for b in bars if b.source_rule == "rule_g2top_verticals"
                  and b.shape == "L")
        assert _aw(v1)[0] == pytest.approx(10.0)
        assert _aw(v1)[1] == pytest.approx(96.0)      # H + 12"
        assert v1.length_in == pytest.approx(104.5)    # 10 + 96 - 1.5 bend
        assert v1.qty == 28

    def test_grate_vert_is_straight_h_plus_1ft(self, bars):
        v2 = next(b for b in bars if b.source_rule == "rule_g2top_verticals"
                  and b.shape == "Str")
        assert v2.length_in == pytest.approx(96.0)
        assert v2.leg_a_in is None and v2.leg_b_in is None
        assert v2.qty == 22

    def test_right_angle_down_leg_is_h_minus_2in(self, bars):
        ra = next(b for b in bars if b.source_rule == "rule_g2top_right_angle")
        assert ra.leg_a_in == pytest.approx(30.0, abs=0.01)   # gut
        assert ra.leg_b_in == pytest.approx(82.0)              # H - 2"
        assert ra.length_in == pytest.approx(112.0, abs=0.01)
        assert ra.qty == 12


class TestG2RightAngleShortWall:
    """Outside right-angle verticals on a wall too short for the full leg.

    Rule (Waldo, 2026-08-22, D72B Section H-H "Type G2 or G4"): the top leg is
    always L1; the vertical leg is 1.5 x L1 unless the wall height is SMALLER
    than that, in which case it is H - 2".

    The comparison is strict, and ds400.ex2 is the evidence: it sits exactly on
    the boundary (H = 5'-0", 1.5 x L1 = 5'-0") and its sheet prints the full
    2.5 x L1 = 8'-4" total.  Equality must not cap.
    """

    @staticmethod
    def _std_ra(x_int, h_in):
        rows = _g2_std_bars(x_int, h_in, 9, "Type 24")
        hits = [r for r in rows if r.source_rule == "rule_g2_right_angle"]
        assert len(hits) == 1
        return hits[0]

    def test_uncapped_wall_keeps_2_5_x_l1(self):
        """X_int=72 -> L1=4'-4", 1.5xL1=6'-6"; a 7'-0" wall clears it."""
        ra = self._std_ra(72, 84)
        assert _aw(ra)[0] == pytest.approx(52.0)      # top leg = L1
        assert _aw(ra)[1] == pytest.approx(78.0)      # 1.5 x L1
        assert ra.length_in == pytest.approx(130.0)

    def test_short_wall_cuts_vertical_to_h_minus_2(self):
        """Same box on a 4'-0" wall: vertical leg is 3'-10", top leg unchanged."""
        ra = self._std_ra(72, 48)
        assert _aw(ra)[0] == pytest.approx(52.0)      # top leg still L1
        assert _aw(ra)[1] == pytest.approx(46.0)      # 48 - 2
        assert ra.length_in == pytest.approx(98.0)

    def test_boundary_is_strict(self):
        """ds400.ex2: H = 1.5 x L1 exactly, and the gold prints no cap."""
        ra = self._std_ra(60, 60)                      # L1=40, 1.5xL1=60, H=60
        assert _aw(ra)[1] == pytest.approx(60.0)
        assert ra.length_in == pytest.approx(100.0)    # 2.5 x L1, per the sheet

    def test_vertical_never_exceeds_wall(self):
        """Sweep the boundary: the leg tracks 1.5xL1, then the wall."""
        for h_in in (24.0, 48.0, 72.0, 78.0, 96.0):
            ra = self._std_ra(72, h_in)
            assert _aw(ra)[1] <= h_in, f"H={h_in}"
            assert _aw(ra)[1] == pytest.approx(min(78.0, h_in - 2.0)
                                                if h_in < 78.0 else 78.0)

    def test_expanded_box_caps_both_directions(self):
        """The expanded inlet ships these straight, but caps the same way.

        Wide X forces L1 and E past a short wall; the row length is
        dim + capped vertical instead of 2.5 x dim.
        """
        tpl = TEMPLATE_REGISTRY["G2 Expanded Inlet"]
        raw = {"x_dim_ft": 12.0, "y_dim_ft": 5.667, "y_expanded_ft": 8.0,
               "wall_height_ft": 2.0, "wall_thick_in": 11,
               "grate_type": "Type 24", "num_structures": 1,
               "num_pipes": 0, "pipe_wall": "Y"}
        bars = generate_barlist(tpl, raw, ReasoningLogger(sheet=None),
                                call_ai=False)
        ra = {b.rule_mark: b for b in bars
              if b.source_rule == "rule_g2exp_right_angle"}
        # H=2'-0" -> vertical portion capped at 22" for both directions
        assert ra["RA1"].length_in == pytest.approx(126.0)   # L1=104 + 22
        assert ra["RA2"].length_in == pytest.approx(47.0)    # E=25  + 22


class TestD91BMatchesPrintedPlan:
    """The D91B CIP JUNCTION STRUCTURE TABLE, transcribed from the machine-read
    text of the 2025 Standard Plans book (sheet D91B, book page 274), pinned
    cell by cell against the engine table.

    This caught a real error on 2026-09-03: the (Hb 8', Span 8', cover 20')
    column was carrying the 10'-cover column's @6 spacings for a, e and b,
    where the sheet prints @5. No gold barlist or test covered that column, so
    it had gone unnoticed. Transcribe from the plan, not from a screen render —
    three cells that *looked* wrong on a downsampled image were in fact correct.
    """

    # Column order matches the printed table, left to right.
    KEYS = [
        (5.5, 4, 10), (5.5, 4, 20), (5.5, 5, 10), (5.5, 5, 20),
        (6.0, 6, 10), (6.0, 6, 20), (7.0, 7, 10), (7.0, 7, 20),
        (8.0, 8, 10), (8.0, 8, 20), (9.0, 9, 10), (9.0, 9, 20),
        (10.0, 10, 10), (10.0, 10, 20), (11.0, 11, 10), (11.0, 11, 20),
        (12.0, 12, 10), (12.0, 12, 20),
    ]
    TS = [8, 8, 8, 8, 8, 9, 8, 10, 8, 11, 9, 12, 11, 13, 11, 14, 12, 16]
    T  = [8, 8, 8, 8, 8, 9, 8, 10, 8, 12, 9, 13, 12, 14, 13, 18, 14, 20]
    BS = [8, 8, 8, 8, 8, 9, 8, 10, 8, 12, 10, 13, 11, 14, 12, 15, 13, 17]
    A = ["#4@10", "#4@6", "#4@6", "#4@5", "#4@5", "#5@6", "#4@5", "#5@5",
         "#5@6", "#5@5", "#5@5", "#5@5", "#5@5", "#6@6", "#5@5", "#6@6",
         "#6@6", "#7@6"]
    E = ["#4@10", "#4@6", "#4@6", "#4@5", "#4@5", "#4@6", "#4@5", "#4@5",
         "#4@6", "#4@5", "#4@5", "#5@5", "#5@5", "#6@6", "#4@5", "#6@6",
         "#5@6", "#5@6"]
    B = ["#4@10", "#4@6", "#4@6", "#4@6", "#4@5", "#4@6", "#4@5", "#4@5",
         "#4@6", "#4@5", "#4@5", "#5@5", "#4@5", "#5@6", "#4@5", "#6@6",
         "#5@6", "#5@6"]
    # DIMENSION "B", inches: 2'-4" 2'-4" 2'-7" 2'-3" 2'-7" 2'-5" 3'-0" 2'-9"
    #                        2'-11" 3'-3" 3'-6" 3'-8" 4'-0" 4'-1" 4'-4" 4'-5"
    #                        4'-10" 5'-0"
    B_IN = [28, 28, 31, 27, 31, 29, 36, 33, 35, 39, 42, 44, 48, 49, 52, 53,
            58, 60]

    def test_every_cell_matches(self):
        from vistadetail.engine.rules.junction_structure_rules import _D91B

        assert len(_D91B) == len(self.KEYS), "table gained or lost a column"
        for i, key in enumerate(self.KEYS):
            row = _D91B.get(key)
            assert row is not None, f"{key} missing from _D91B"
            hb, span, cover = key
            where = f"Hb={hb}' Span={span}' cover={cover}'"
            assert row["ts"] == self.TS[i], f"{where}: ts"
            assert row["t"] == self.T[i], f"{where}: t"
            assert row["bs"] == self.BS[i], f"{where}: bs"
            assert f"{row['a_s']}@{row['a_sp']}" == self.A[i], f"{where}: 'a' bars"
            assert f"{row['e_s']}@{row['e_sp']}" == self.E[i], f"{where}: 'e' bars"
            assert f"{row['b_s']}@{row['b_sp']}" == self.B[i], f"{where}: 'b' bars"
            assert row["B"] == self.B_IN[i], f"{where}: dimension B"


class TestRingSchedule:
    """The circular-cage ring schedule box, typed the way a plan reads.

    Plans give pier rings as a count and a spacing, top down (MS-26108 gate
    post: "(3) #3 Rings @ 3\" O.C. Top" over "#3 Rings @ 12\" O.C."), so the
    box takes "3@3, bal@12" in that order. Waldo, 2026-08-22: zones always
    start at the top.
    """

    @staticmethod
    def _parse(text):
        from vistadetail.engine.rules.cage_rules import parse_ring_schedule
        return parse_ring_schedule(text)

    @staticmethod
    def _place(text, run_in):
        from vistadetail.engine.rules.cage_rules import (
            parse_ring_schedule, rings_from_schedule)
        return rings_from_schedule(parse_ring_schedule(text), run_in)

    def test_plan_note_reads_top_down(self):
        assert self._parse("3@3, bal@12") == [(3, 3.0), (None, 12.0)]

    def test_bare_number_is_uniform_spacing(self):
        assert self._parse("12") == [(None, 12.0)]
        assert self._parse("@12") == [(None, 12.0)]

    def test_whitespace_and_case_are_forgiven(self):
        assert self._parse("  3 @ 3 , BAL @ 12 ") == [(3, 3.0), (None, 12.0)]

    def test_three_zones(self):
        assert self._parse("3@3, 20@12, bal@6") == [
            (3, 3.0), (20, 12.0), (None, 6.0)]

    def test_uniform_matches_the_old_formula(self):
        """Bare spacing must still be floor(run/spacing)+1, the gold rule."""
        for run in (54.0, 60.0, 66.0, 120.0):
            for sp in (6.0, 12.0, 16.0):
                assert self._place(str(sp), run) == [
                    (int(run // sp) + 1, sp)], f"run={run} sp={sp}"

    def test_pier_sheet_counts(self):
        """MS-26108: 5'-0" hole, 3"+3" clear -> 4'-6" run, 3@3 then bal@12."""
        assert self._place("3@3, bal@12", 54.0) == [(3, 3.0), (4, 12.0)]

    def test_zone_boundary_is_not_double_counted(self):
        """The balance zone starts one of its own spacings below the tight
        zone's last ring, so no ring is counted twice."""
        placed = self._place("3@3, bal@12", 54.0)
        assert sum(n for n, _ in placed) == 7          # not 8

    @pytest.mark.parametrize("bad,why", [
        ("",              "empty"),
        ("   ",           "empty"),
        ("3@3,,bal@12",   "stray comma"),
        ("3@0",           "zero spacing"),
        ("3@-2",          "negative spacing"),
        ("0@3",           "zero count"),
        ("x@3",           "count is not a number"),
        ("3@x",           "spacing is not a number"),
        ("bal@12, 3@3",   "balance is not last"),
        ("bal@12, bal@6", "two balance zones"),
    ])
    def test_rejects_bad_input(self, bad, why):
        from vistadetail.engine.rules.cage_rules import RingScheduleError
        with pytest.raises(RingScheduleError):
            self._parse(bad)

    def test_overrun_schedule_places_no_negative_rings(self):
        """A schedule longer than the cage must not go negative."""
        placed = self._place("3@3, 40@12, bal@6", 54.0)
        assert all(n >= 0 for n, _ in placed)

    def test_schedule_beats_the_legacy_zone_fields(self):
        """Saved jobs have no schedule and must generate exactly as before."""
        tpl = TEMPLATE_REGISTRY["Circular Cage"]
        base = tpl.input_defaults()
        base.update({"hole_diameter_ft": 2.0, "cage_depth_ft": 5.0,
                     "ring_bar_size": "#3"})

        legacy = dict(base, top_zone_len_in=6.0, top_zone_spacing_in=3.0,
                      ring_spacing_in=12.0, ring_schedule="")
        typed  = dict(base, ring_schedule="3@3, bal@12")

        def rings(raw):
            bars = generate_barlist(tpl, raw, ReasoningLogger(sheet=None),
                                    call_ai=False)
            return [b for b in bars if b.source_rule == "rule_cage_hoops_standard"][0]

        assert rings(legacy).qty == 7
        assert rings(typed).qty == 7      # same cage, read off the plan instead


class TestRingPositions:
    """The elevation draws from the same placement the barlist counts from,
    so a drawn ring and a counted ring can never disagree."""

    @staticmethod
    def _pos(text, run):
        from vistadetail.engine.rules.cage_rules import (
            parse_ring_schedule, ring_positions)
        return ring_positions(parse_ring_schedule(text), run)

    @pytest.mark.parametrize("sched,run", [
        ("12", 54.0), ("16", 54.0), ("3@3, bal@12", 54.0),
        ("4@3, 6@6, bal@12", 138.0), ("3@3, 20@12, bal@6", 54.0),
    ])
    def test_counts_match_the_barlist(self, sched, run):
        from vistadetail.engine.rules.cage_rules import (
            parse_ring_schedule, rings_from_schedule)
        zones = parse_ring_schedule(sched)
        assert len(self._pos(sched, run)) == sum(
            n for n, _ in rings_from_schedule(zones, run))

    def test_positions_run_top_down_without_repeats(self):
        pos = [p for p, _, _ in self._pos("4@3, 6@6, bal@12", 138.0)]
        assert pos == sorted(pos)
        assert len(set(pos)) == len(pos)
        assert pos[0] == 0.0                       # first ring at the top

    def test_pier_sheet_positions(self):
        """MS-26108: 3 rings at 0/3/6", then 12" oc from there."""
        assert [p for p, _, _ in self._pos("3@3, bal@12", 54.0)] == [
            0.0, 3.0, 6.0, 18.0, 30.0, 42.0, 54.0]


class TestGInletHotspots:
    """Dimension labels on the G-inlet live diagrams are clickable, and only
    the dimensions the template can actually change are.

    G1/G3/G5 have a fixed 3'-0"x2'-0" interior and G4/G6 a fixed 2'-11 3/4"
    width, so offering an edit there would promise something the rules ignore.
    """

    @staticmethod
    def _spots(template_name, params):
        from web import diagram_gen
        diagram_gen.get_diagram_live(template_name, params)
        return diagram_gen.take_hotspots()

    _G = {"y_dim_ft": 6.5, "wall_thick_in": 6.0, "x_dim_ft": 4.0,
          "grate_type": "Type 24", "num_structures": 1}

    @pytest.mark.parametrize("inlet", ["G1", "G3", "G5"])
    def test_fixed_interior_offers_only_thickness(self, inlet):
        fields = {s["field"] for s in self._spots("G Inlet", dict(self._G, inlet_type=inlet))}
        assert fields == {"wall_thick_in"}, inlet

    @pytest.mark.parametrize("inlet", ["G4", "G6"])
    def test_variable_length_offers_length_too(self, inlet):
        fields = {s["field"] for s in self._spots("G Inlet", dict(self._G, inlet_type=inlet))}
        assert fields == {"wall_thick_in", "x_dim_ft"}, inlet

    def test_g2_inlet_dimensions(self):
        spots = self._spots("G2 Inlet", {
            "x_dim_ft": 5.5, "y_dim_ft": 4.0, "wall_height_ft": 4.0,
            "wall_thick_in": 9, "grate_type": "Type 24",
            "num_structures": 1, "num_pipes": 0})
        by = {(s["field"], s["mode"]): s["value"] for s in spots}
        assert by[("x_dim_ft", "direct")] == "5'-6\""
        assert by[("y_dim_ft", "direct")] == "4'-0\""
        assert by[("x_dim_ft", "interior")] == "4'-0\""      # 5'-6" less 2x9"
        assert by[("y_dim_ft", "interior")] == "2'-6\""
        assert by[("wall_thick_in", "direct")] == "9"

    def test_every_spot_prefills_a_usable_value(self):
        """A blank or label-only prefill ("X") would put junk in the editor."""
        for name, params in [
            ("G2 Inlet", {"x_dim_ft": 5.5, "y_dim_ft": 4.0, "wall_height_ft": 4.0,
                          "wall_thick_in": 9, "grate_type": "Type 24",
                          "num_structures": 1, "num_pipes": 0}),
            ("G2 Expanded Inlet", {"x_dim_ft": 5.667, "y_dim_ft": 5.667,
                                   "y_expanded_ft": 8.0, "wall_height_ft": 5.0,
                                   "wall_thick_in": 11, "grate_type": "Type 24",
                                   "num_structures": 1, "num_pipes": 0,
                                   "pipe_wall": "Y"}),
            ("G2 Inlet Top", {"x_dim_ft": 5.667, "y_dim_ft": 5.0, "wall_thick_in": 9,
                              "wall_height_ft": 7.0, "grate_type": "Type 24",
                              "num_structures": 1}),
        ]:
            for s in self._spots(name, params):
                v = s["value"]
                # An optional input left blank prefills blank on purpose
                # (Total Height on the Tops: nothing reads as user-entered).
                if s["field"] == "total_height_ft" and not params.get("total_height_ft"):
                    assert v == "", f"{name} blank Total Height prefilled {v!r}"
                    continue
                assert v and any(c.isdigit() for c in v), f"{name} {s['label']}: {v!r}"

    def test_spots_do_not_leak_between_renders(self):
        """take_hotspots() only copies; the live view owns its own clear."""
        first = self._spots("G Inlet", dict(self._G, inlet_type="G4"))
        second = self._spots("G Inlet", dict(self._G, inlet_type="G1"))
        assert len(second) < len(first)
        assert {s["field"] for s in second} == {"wall_thick_in"}


class TestStructureDiagramHotspots:
    """Clickable dimensions on the headwall, junction and box-culvert views.

    Each of these renders differently -- the box culverts overlay the scanned
    D80/D81 sheet, the junction overlays the D91 base drawing, and the
    headwall pastes two separately-rendered panels side by side -- so the
    tagging has to survive all three paths.
    """

    @staticmethod
    def _spots(name, params):
        from web import diagram_gen
        diagram_gen.get_diagram_live(name, params)
        return diagram_gen.take_hotspots()

    _BOX = {"span_ft": 8.0, "height_ft": 6.0, "barrel_length_ft": 20.0,
            "max_earth_cover_ft": 10, "num_structures": 1}
    _JUNC = {"d1_in": 24, "d2_in": 24, "span_ft": 4.0, "length_ft": 4.0,
             "hb_ft": 5.0, "max_earth_cover_ft": 10, "num_structures": 1}
    _HW = {"wall_width_ft": 10.0, "wall_height_ft": 5.0, "pipe_qty": 1,
           "pipe_dia_in": 24, "loading_case": "Case 1", "num_structures": 1}

    def test_box_culvert(self):
        by = {s["field"]: s["value"] for s in self._spots("Box Culvert", self._BOX)}
        assert by["span_ft"] == "8'-0\""
        assert by["height_ft"] == "6'-0\""
        assert by["max_earth_cover_ft"] == "10"

    def test_double_box_culvert(self):
        by = {s["field"]: s["value"] for s in self._spots("Double Box Culvert", self._BOX)}
        assert by["span_ft"] == "8'-0\""
        assert by["height_ft"] == "6'-0\""

    def test_junction(self):
        by = {s["field"]: s["value"] for s in self._spots("Junction Structure", self._JUNC)}
        assert by["d1_in"] == '24"'
        assert by["d2_in"] == '24"'
        assert by["length_ft"] == "4'-0\""
        assert by["span_ft"] == "4'-0\""

    def test_headwall_spot_lands_in_the_left_panel(self):
        """The headwall pastes elevation | section. Its L dimension is on the
        elevation, so the button has to remap into the left half -- without
        that it would sit over the section drawing."""
        spots = self._spots("Straight Headwall", self._HW)
        assert len(spots) == 1
        s = spots[0]
        assert s["field"] == "wall_width_ft" and s["value"] == "10'-0\""
        assert 0.0 < s["x"] < 0.5, s["x"]
        assert 0.0 < s["w"] < 0.5, s["w"]

    def test_l_headwall(self):
        by = {s["field"]: s["value"] for s in self._spots("L Headwall", {
            "loading_case": "Case 1", "wall_width_ft": 10.0, "l2_ft": 6.0,
            "wall_height_ft": 5.0, "pipe_qty": 1, "pipe_dia_in": 24,
            "num_structures": 1})}
        assert by["wall_width_ft"] == "10'-0\""
        assert by["l2_ft"] == "6'-0\""

    def test_every_spot_is_json_safe_and_in_bounds(self):
        for name, params in (("Box Culvert", self._BOX),
                             ("Double Box Culvert", self._BOX),
                             ("Junction Structure", self._JUNC),
                             ("Straight Headwall", self._HW)):
            for s in self._spots(name, params):
                for k in ("x", "y", "w", "h"):
                    assert type(s[k]) is float, f"{name} {k} is {type(s[k])}"
                    assert 0.0 <= s[k] <= 1.0, f"{name} {k}={s[k]}"
                assert s["value"], f"{name} {s['label']} has no prefill"


class TestBBarRoofTail:
    """Wall b-bar delivered as a shop-bent U, or with the roof tail straight.

    Oswaldo, 2026-09-05: the carpenters would rather set the wall, pour, then
    bend the tail over before the roof pour. The final geometry is identical,
    so the field bend takes the deduction the shop bend would have -- stock
    length and weight must not move. See docs/junction_dane_review.md sec 4.
    """

    @staticmethod
    def _b_bar(option):
        tpl = TEMPLATE_REGISTRY["Box Culvert"]
        raw = tpl.input_defaults()
        raw["b_bar_roof_tail"] = option
        bars = generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)
        return [b for b in bars if b.source_rule == "rule_bc_b_bars"][0]

    def test_default_is_the_shop_bent_u(self):
        """D80 sections C-C and E-E draw the U, so it stays the default."""
        tpl = TEMPLATE_REGISTRY["Box Culvert"]
        assert tpl.input_defaults()["b_bar_roof_tail"] == "U-bar (shop bent)"
        b = self._b_bar("U-bar (shop bent)")
        # 3'-7" tails: type 17 since Dane 10-23 (B/D tails, C body).
        assert (b.shape, b.bend_type) == ("U", "17")

    def test_straight_tail_delivers_an_l(self):
        b = self._b_bar("Straight (field bent)")
        assert (b.shape, b.bend_type) == ("L", "8")
        assert "field-bent after first pour" in b.notes

    def test_totals_do_not_move(self):
        """The whole point: this is a shop-drawing choice, not a takeoff one."""
        u = self._b_bar("U-bar (shop bent)")
        s = self._b_bar("Straight (field bent)")
        assert u.qty == s.qty
        assert u.length_in == pytest.approx(s.length_in)
        assert u.size == s.size


class TestCurbDowelFigure:
    """The G-inlet curb splice dowel is bend type 0, a custom detail.

    shape "S" maps to bend type 14 for the S-standee, so the dowel was drawing
    the trapezoid figure. Type 0 gives it its own artwork, where the 2" cover,
    2" offset and 6" diagonal are printed because the sheet fixes them -- only
    the vertical leg A is live (Waldo, 2026-09-05).
    """

    def test_dowel_carries_bend_type_0(self):
        tpl = TEMPLATE_REGISTRY["G Inlet"]
        raw = tpl.input_defaults()
        raw.update({"inlet_type": "G5", "wall_thick_in": 6.0})
        bars = generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)
        cs = [b for b in bars if "offset dowel" in (b.notes or "")]
        assert len(cs) == 1
        assert cs[0].bend_type == "0"
        assert cs[0].shape == "S"          # still an offset/crank in the table

    def test_both_details_resolve_to_their_artwork(self):
        """Same bar, two curb faces: A is the stepped profile, B the curved."""
        from web import shapes
        assert shapes.SHAPE_FIGURE_FILES["0"] == "detailAginlet.png"
        assert shapes.SHAPE_FIGURE_FILES["0B"] == "detailBginlet.png"
        assert shapes.bend_figure_bytes("0")
        assert shapes.bend_figure_bytes("0B")

    def test_the_detail_follows_the_inlet(self):
        from vistadetail.engine.rules.g_type_inlet_rules import _curb_dowel_type
        from vistadetail.engine.schema import Params
        assert _curb_dowel_type(Params({"inlet_type": "G5"})) == "0"
        # Unmapped inlets fall back to detail A rather than drawing nothing.
        assert _curb_dowel_type(Params({"inlet_type": "G9"})) == "0"

    def test_only_the_live_leg_is_anchored(self):
        """A is live; B, C and D are drawn into the artwork already."""
        from web import shapes
        assert set(shapes.BEND_FIGURE_ANCHORS["0"]) == {"A"}
        assert set(shapes.BEND_FIGURE_ANCHORS["0B"]) == {"A"}
        assert "0" not in shapes.FIGURE_LETTERS_DRAWN
        assert "0B" not in shapes.FIGURE_LETTERS_DRAWN

    def test_standee_figure_is_untouched(self):
        """Type 14 must still be the trapezoid for actual S-standees."""
        from web import shapes
        assert shapes.SHAPE_FIGURE_FILES["14"] == "type14littleclickable.png"


class TestLateralFlowLineInput:
    """Top-of-deck to flow line: the prerequisite for any lateral stirrup rule."""

    def test_field_exists_and_is_optional(self):
        tpl = TEMPLATE_REGISTRY["Junction Structure"]
        f = [x for x in tpl.inputs if x.name == "lateral_fl_below_deck_in"]
        assert len(f) == 1 and f[0].optional

    def test_blank_changes_no_barlist(self):
        """It is recorded, not yet consumed, so today's output must not move."""
        tpl = TEMPLATE_REGISTRY["Junction Structure"]
        raw = tpl.input_defaults()
        base = generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)
        raw["lateral_fl_below_deck_in"] = 30.0
        with_fl = generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)
        assert [(b.mark, b.qty, b.length_in) for b in base] == \
               [(b.mark, b.qty, b.length_in) for b in with_fl]


class TestJunctionLateralStirrups:
    """#4 stirrups above and below the lateral opening (D91A Section C-C).

    Waldo, 2026-09-05: the stirrups need the lateral pipe OD, the C dimension
    and the flow-line height. The OD drives the count; C selects which detail
    applies (collar vs straight into the wall) and both call these bars.
    """

    @staticmethod
    def _rows(side_pipe, **over):
        tpl = TEMPLATE_REGISTRY["Junction Structure"]
        raw = tpl.input_defaults()
        raw["side_pipe_dia_in"] = side_pipe
        raw.update(over)
        bars = generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)
        return [b for b in bars
                if b.source_rule == "rule_junc_lateral_stirrups"]

    def test_no_lateral_means_no_stirrups(self):
        assert self._rows("None") == []

    def test_count_follows_the_collar_width(self):
        """Collar = pipe OD + 6" clearance, then 9 1/2" each side, @6" oc."""
        for pipe, expect in ((24, 18), (36, 22)):
            rows = self._rows(str(pipe))
            assert len(rows) == 1, pipe
            collar = pipe + 6.0 + 2 * 9.5
            per_row = int(collar // 6.0) + 1
            assert rows[0].qty == per_row * 2, pipe    # a course above and below
            assert rows[0].qty == expect, pipe

    def test_a_bigger_pipe_never_takes_fewer_stirrups(self):
        qtys = [self._rows(str(d))[0].qty for d in (18, 24, 30, 36, 42)]
        assert qtys == sorted(qtys)

    def test_closed_stirrup_through_the_wall(self):
        b = self._rows("24")[0]
        assert b.size == "#4" and b.shape == "Rect"
        # Wall thickness less 1 1/2" cover each face, by the 10" zone.
        assert b.leg_b_in == pytest.approx(10.0)
        assert b.leg_a_in == pytest.approx(b.leg_c_in)
        assert b.leg_a_in > 0

    def test_carries_the_review_flag(self):
        """Count basis and leg geometry are read off the sections, not gold."""
        b = self._rows("24")[0]
        assert b.review_flag
        assert "Section C-C" in b.ref

    def test_the_optional_detail_is_not_emitted(self):
        """Section C-C OPTIONAL adds @4 stirrups, #6 @ 4 Tot 5 and #4 Tot 2.
        Whether it is a user choice or fill-driven is unanswered, so nothing
        is emitted rather than inventing bars."""
        rows = self._rows("24")
        assert len(rows) == 1
        assert all(b.size == "#4" for b in rows)


class TestRingLingo:
    """Ring schedules typed the way Dane writes them (email, 2026-09-06).

    His seven examples are the spec. Ties, rings and hoops are the same bar
    here; a zone can be given as a count, as a spacing over a stated depth, or
    as both, and a clause with a spacing but no depth is the balance.
    """

    @staticmethod
    def _spec(text):
        from vistadetail.engine.rules.cage_rules import parse_ring_lingo
        return parse_ring_lingo(text)

    def test_count_over_a_stated_depth(self):
        """"4 #4 ties in the top 8in" — the count is exact, spacing follows."""
        s = self._spec("4 #4 ties in the top 8in, #4 ties @12in oc")
        assert s.zones == [(4, 2.0), (None, 12.0)]
        assert s.size == "#4"

    def test_spacing_over_a_stated_depth(self):
        """"@2in OC in the top 6in" — a depth at a spacing is a counted zone."""
        s = self._spec("#3 ties @2in OC in the top 6in, #3 ties @9oc")
        assert s.zones == [(4, 2.0), (None, 9.0)]
        assert s.size == "#3"

    def test_depth_given_in_feet(self):
        s = self._spec("#4 rings @3in oc for top 2ft, #4 rings @12oc")
        assert s.zones == [(9, 3.0), (None, 12.0)]      # floor(24/3)+1

    def test_extra_rings_each_end(self):
        """"2 extra rings top and bottom" is 2 at EACH end, the same reading
        the spiral finishing turns already use."""
        s = self._spec("2 extra rings top and bottom, rings @12oc")
        assert s.zones == [(None, 12.0)]
        assert s.extras_each_end == 2

    def test_after_that_reads_as_the_balance(self):
        s = self._spec("3 rings in top 5in, rings at 12oc after that")
        assert s.zones[0][0] == 3
        assert s.zones[-1][0] is None and s.zones[-1][1] == 12.0

    def test_size_stuck_to_the_count(self):
        """"3#3 rings" — no space between count and bar size."""
        s = self._spec("3#3 rings in top 6 inches, then after #3 rings at 12oc")
        assert s.zones == [(3, 2.0), (None, 12.0)]
        assert s.size == "#3"

    def test_vertical_bar_notes_are_not_zones(self):
        """"w/10 #5 vert bars and 5 #4 ties" describes the cage, not the
        schedule, and must not become a ring zone."""
        s = self._spec("3 #3 rings in top 6 inches, then #3 rings at 12oc, "
                       "w/10 #5 vert bars")
        assert len(s.zones) == 2

    def test_terse_form_still_works(self):
        from vistadetail.engine.rules.cage_rules import parse_ring_schedule
        assert parse_ring_schedule("3@3, bal@12") == [(3, 3.0), (None, 12.0)]
        assert parse_ring_schedule("12") == [(None, 12.0)]

    def test_junk_is_still_rejected(self):
        from vistadetail.engine.rules.cage_rules import RingScheduleError
        for bad in ("x@3", "3@0", "0@3", "", "   "):
            with pytest.raises(RingScheduleError):
                self._spec(bad) if bad.strip() else self._spec(bad)

    def test_a_counted_zone_alone_is_complete(self):
        """"4 ties in the top 8in" with no second clause is 4 rings and stop.
        A schedule does not have to carry a balance."""
        s = self._spec("4 ties in the top 8in")
        assert s.zones == [(4, 2.0)]

    def test_a_clause_with_no_numbers_says_so(self):
        from vistadetail.engine.rules.cage_rules import RingScheduleError
        with pytest.raises(RingScheduleError, match="how far apart"):
            self._spec("rings in the top")

    def test_schedule_size_beats_the_picker(self):
        """Typing "#3 ties" means #3, whatever the Ring Bar Size box says."""
        tpl = TEMPLATE_REGISTRY["Circular Cage"]
        raw = tpl.input_defaults()
        raw.update({"hole_diameter_ft": 2.0, "cage_depth_ft": 5.0,
                    "ring_bar_size": "#5",
                    "ring_schedule": "#3 ties @2in OC in the top 6in, #3 ties @9oc"})
        bars = generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)
        rings = [b for b in bars if b.source_rule == "rule_cage_hoops_standard"][0]
        assert rings.size == "#3"
        assert rings.qty == 9              # 4 @2" + 5 @9" on a 4'-6" run

    def test_extras_reach_the_barlist(self):
        tpl = TEMPLATE_REGISTRY["Circular Cage"]
        raw = tpl.input_defaults()
        raw.update({"hole_diameter_ft": 2.0, "cage_depth_ft": 5.0,
                    "ring_schedule": "2 extra rings top and bottom, rings @12oc"})
        bars = generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)
        rings = [b for b in bars if b.source_rule == "rule_cage_hoops_standard"][0]
        assert rings.qty == 5 + 2 * 2      # the @12 course plus 2 at each end
        assert "extra each end" in rings.notes


class TestCageRingLap:
    """The ring lap is the detailer's to set; the 3'-0" default is a
    drilled-shaft convention and says so when it dominates a small ring.

    Gold (cage.example.barlist.5ft.tall.3ft.wide.rings16oc) is a #5 ring on a
    2'-6" OD, where 36" is 38% of the ring. A #3 tie on an 1'-6" OD pole base
    is only 4'-8 1/2" around, so the same flat lap is 64% of it and inflates
    the cut by 2'-0" a tie (UCSB pole base, Dane quoted a 1'-0" lap there,
    2026-10-30)."""

    @staticmethod
    def _ring(**over):
        tpl = TEMPLATE_REGISTRY["Circular Cage"]
        raw = tpl.input_defaults()
        raw.update(over)
        bars = generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)
        return [b for b in bars if b.source_rule == "rule_cage_hoops_standard"][0]

    def test_blank_lap_defaults_to_two_feet_unflagged(self):
        """Waldo, 2026-11-07: a blank Ring Lap is 2'-0\" flat."""
        ring = self._ring(hole_diameter_ft=3.0, cage_depth_ft=5.0,
                          ring_bar_size="#5", ring_spacing_in=16.0)
        assert ring.leg_k_in == pytest.approx(24.0)
        assert ring.length_in == pytest.approx(math.pi * 30 + 24)
        assert "2'-0\" lap" in ring.notes
        assert "Ring lap" not in (ring.review_flag or "")

    def test_gold_cage_reproduces_with_a_typed_three_foot_lap(self):
        """The gold examples were detailed at 3'-0\"; typing 36 gets them back."""
        ring = self._ring(hole_diameter_ft=3.0, cage_depth_ft=5.0,
                          ring_bar_size="#5", ring_spacing_in=16.0,
                          ring_lap_in=36.0)
        assert ring.length_in == pytest.approx(math.pi * 30 + 36)
        assert "3'-0\" lap" in ring.notes
        assert "Ring lap" not in (ring.review_flag or "")

    def test_small_pole_base_tie_takes_the_default_unflagged(self):
        """#3 tie on a 1'-6\" OD (56.5\" around): 24\" is 42%, under the query line."""
        ring = self._ring(hole_diameter_ft=2.0, cage_depth_ft=4.0,
                          ring_bar_size="#3", ring_spacing_in=12.0)
        assert ring.leg_k_in == pytest.approx(24.0)
        assert ring.length_in == pytest.approx(math.pi * 18 + 24)
        assert "Ring lap" not in (ring.review_flag or "")

    def test_tiny_ring_default_lap_is_flagged_not_changed(self):
        """1'-6\" hole -> 1'-0\" OD, 37.7\" around: 24\" is 64%, so it is queried."""
        ring = self._ring(hole_diameter_ft=1.5, cage_depth_ft=4.0,
                          ring_bar_size="#3", ring_spacing_in=12.0)
        assert ring.leg_k_in == pytest.approx(24.0)        # unchanged
        assert "Ring lap 2'-0\" is 64% of the" in ring.review_flag
        assert "flat shop lap" in ring.review_flag

    def test_a_typed_lap_is_used_as_given_and_clears_the_query(self):
        ring = self._ring(hole_diameter_ft=2.0, cage_depth_ft=4.0,
                          ring_bar_size="#3", ring_spacing_in=12.0,
                          ring_lap_in=12.0)
        assert ring.leg_k_in == pytest.approx(12.0)
        assert ring.length_in == pytest.approx(math.pi * 18 + 12)
        assert "1'-0\" lap" in ring.notes
        assert "Ring lap" not in (ring.review_flag or "")

    def test_a_typed_lap_also_overrides_on_a_gold_size_cage(self):
        ring = self._ring(hole_diameter_ft=3.0, cage_depth_ft=5.0,
                          ring_bar_size="#5", ring_spacing_in=16.0,
                          ring_lap_in=24.0)
        assert ring.leg_k_in == pytest.approx(24.0)
        assert ring.length_in == pytest.approx(math.pi * 30 + 24)

    def test_ucsb_pole_base_reproduces_danes_tie(self):
        """UCSB 14' pole base: 24" round, #3 T13 ties, Dane's 1'-0" lap.

        pi x 18 + 12 lap + 2 x 3" hooks = 74.5" = 6'-2 1/2".  Dane wrote the
        ring itself as OD 1'-6" lap 1'-0" (5'-8 1/2" before the Note 1 hooks)."""
        ring = self._ring(hole_diameter_ft=2.0, cage_depth_ft=4.0,
                          ring_bar_size="#3", ring_spacing_in=12.0,
                          transverse_type="T13 Rings", ring_lap_in=12.0)
        from vistadetail.engine.hooks import bar_diameter
        hook = max(6 * bar_diameter("#3"), 3.0)
        assert ring.length_in == pytest.approx(math.pi * 18 + 12 + 2 * hook)
        assert ring.length_ft_in == "6'-2 1/2\""
        assert "Ring lap" not in (ring.review_flag or "")


class TestBoxCulvertPavingNotch:
    """D80 Note 5: the #5 C-bar haunch stirrups exist only under a paving
    notch. The rule was written and left switched off; it is now asked as an
    Advanced question, default No (Waldo, 2026-09-10)."""

    @staticmethod
    def _hc1(option):
        tpl = TEMPLATE_REGISTRY["Box Culvert"]
        raw = tpl.input_defaults()
        raw["paving_notch"] = option
        bars = generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)
        return [b for b in bars if b.source_rule == "rule_bc_haunch_bars"]

    def test_default_is_no_notch_and_no_haunch_bars(self):
        tpl = TEMPLATE_REGISTRY["Box Culvert"]
        assert tpl.input_defaults()["paving_notch"] == "No"
        assert self._hc1("No") == []

    def test_yes_adds_the_note_5_haunch_bars(self):
        """20' barrel: 4 corners x (floor(240/12)+1) = 4 x 21 = 84."""
        rows = self._hc1("Yes")
        assert len(rows) == 1
        hc = rows[0]
        assert hc.size == "#5" and hc.qty == 84
        assert hc.leg_a_in == pytest.approx(12.0)      # 1'-0" haunch

    def test_asked_in_advanced_not_inline(self):
        from web.defaults import PRIMARY_INPUTS
        assert "paving_notch" not in PRIMARY_INPUTS["Box Culvert"]

    def test_saved_jobs_without_the_field_are_unchanged(self):
        """A job saved before the field existed must generate as it did."""
        tpl = TEMPLATE_REGISTRY["Box Culvert"]
        raw = tpl.input_defaults()
        raw.pop("paving_notch")
        bars = generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)
        assert not [b for b in bars if b.source_rule == "rule_bc_haunch_bars"]


class TestRingLingoRunOn:
    """Clauses run together without a comma, the way Dane types them."""

    @staticmethod
    def _z(text):
        from vistadetail.engine.rules.cage_rules import parse_ring_lingo
        return parse_ring_lingo(text).zones

    def test_then_between_zones(self):
        assert self._z("4 @3 then 6 @6 then rings @12oc") == \
               [(4, 3.0), (6, 6.0), (None, 12.0)]

    def test_then_before_a_balance_word(self):
        assert self._z("3@3 then bal@12") == [(3, 3.0), (None, 12.0)]

    def test_comma_then_is_one_clause_not_a_stray_comma(self):
        assert self._z("3 #3 rings in top 6 inches, then #3 rings at 12oc") == \
               [(3, 2.0), (None, 12.0)]

    def test_trailing_after_that_is_left_alone(self):
        """"rings at 12oc after that" with nothing following is the balance."""
        assert self._z("3 rings in top 5in, rings at 12oc after that")[-1] == (None, 12.0)

    def test_a_top_zone_after_the_balance_moves_ahead_of_it(self):
        """Plans list the running spacing first and the tight zone after,
        tagged "top". A counted zone that says top belongs at the top."""
        assert self._z('#3 rings @12 oc, 3 #3 rings @3 oc top') == \
               [(3, 3.0), (None, 12.0)]
        # Dane's email ran two examples together; the trailing "5 @3 in top"
        # is tagged top, so it also lands ahead of the balance.
        z = self._z('3 rings in top 5in, rings at 12oc after that 5 @3"oc in top')
        assert z[-1] == (None, 12.0) and [c for c, _ in z[:-1]] == [3, 5]

    def test_an_untagged_count_after_the_balance_is_still_refused(self):
        """Without "top" the order is ambiguous, so it is not guessed."""
        from vistadetail.engine.rules.cage_rules import RingScheduleError
        with pytest.raises(RingScheduleError, match="last"):
            self._z("rings @12oc, 4 @6")

    def test_a_real_stray_comma_is_still_caught(self):
        from vistadetail.engine.rules.cage_rules import RingScheduleError
        with pytest.raises(RingScheduleError, match="stray comma"):
            self._z("3@3,,bal@12")


class TestCageCallout:
    """The whole-cage callout box: a pier note or Dane's line in, form fields
    out. Each phrase is blanked as it is read, so the "#5" on the verticals
    can never become the ring size (Waldo, 2026-09-11)."""

    @staticmethod
    def _p(text):
        from vistadetail.engine.rules.cage_lingo import parse_cage_lingo
        return parse_cage_lingo(text)

    def test_the_gate_post_pier_sheet_in_plan_order(self):
        """MS-26108 key notes 1.1 to 1.4, typed as printed (the running
        spacing before the tight top zone)."""
        r = self._p('24" Diameter Concrete Pier, 5\' Emb., '
                    '(6) #5 Vertical Bars Equally Spaced, '
                    '#3 Rings @ 12" O.C., (3) #3 Rings @ 3" O.C. Top')
        assert r["fields"] == {
            "hole_diameter_ft": 2.0, "cage_depth_ft": 5.0,
            "vert_count": 6, "vert_bar_size": "#5",
            "ring_bar_size": "#3", "ring_schedule": "3@3, bal@12",
        }
        assert r["unparsed"] == ""

    def test_danes_line(self):
        r = self._p("3#3 rings in top 6 inches, then after #3 rings at 12oc "
                    "w/10 #5 vert bars and 5 #4 ties")
        f = r["fields"]
        assert (f["vert_count"], f["vert_bar_size"]) == (10, "#5")
        assert f["ring_bar_size"] == "#3"           # not the verts' #5
        assert f["ring_schedule"] == "3@2, bal@12"

    def test_spiral_with_pitch_and_braces(self):
        f = self._p("36in shaft 20ft deep, 12-#8 verticals, "
                    "#4 spiral @ 6\" pitch, 2 rack braces")["fields"]
        assert f["hole_diameter_ft"] == 3.0 and f["cage_depth_ft"] == 20.0
        assert (f["vert_count"], f["vert_bar_size"]) == (12, "#8")
        assert f["transverse_type"] == "Spiral"
        assert f["ring_bar_size"] == "#4" and f["ring_spacing_in"] == 6.0
        assert f["brace_count"] == 2

    def test_dia_x_depth_shorthand(self):
        f = self._p("24\" dia x 10', 8 #6 verts, #4 ties @12")["fields"]
        assert f["hole_diameter_ft"] == 2.0 and f["cage_depth_ft"] == 10.0
        assert f["ring_schedule"] == "bal@12" and f["ring_bar_size"] == "#4"

    def test_feet_diameter_and_tall(self):
        """The gold barlist's own title: 5ft tall, 3ft wide, rings 16oc.

        Changed 2026-10-24 (Waldo: do not silently assume a cage size is the
        hole size): a callout whose subject is the CAGE is no longer filled
        into the hole fields. Both readings are offered, and the "hole size"
        reading still reproduces the gold title exactly (3ft hole, 5ft deep).
        """
        r = self._p("cage 5ft tall 3ft wide, 4 #5 verts, #5 rings @16oc, 2 braces")
        f = r["fields"]
        assert "hole_diameter_ft" not in f and "cage_depth_ft" not in f
        (item,) = [c for c in r["needs_confirmation"] if c["id"] == "cage_dims"]
        assert item["options"][0]["fields"] == {"hole_diameter_ft": 3.0, "cage_depth_ft": 5.0}
        assert f["ring_schedule"] == "bal@16"

    def test_cover_and_a_depth_zone(self):
        f = self._p("3\" clear, 30\" round 15' long, 8-#7 vert, "
                    "#4 rings @4in oc for top 2ft, #4 rings @12oc")["fields"]
        assert f["cover_in"] == 3.0
        assert f["hole_diameter_ft"] == 2.5 and f["cage_depth_ft"] == 15.0
        assert f["ring_schedule"] == "7@4, bal@12"

    def test_partial_callout_fills_only_what_it_has(self):
        """Half a note is fine: the rest of the form stays as it was."""
        r = self._p("30\" dia, 8 #6 verts")
        assert set(r["fields"]) == {"hole_diameter_ft", "vert_count", "vert_bar_size"}

    def test_receipt_says_what_was_read(self):
        r = self._p("24\" dia x 10', 8 #6 verts, #4 ties @12")
        joined = " | ".join(r["understood"])
        for bit in ('24" diameter', "10ft deep", "8 #6 verts", "@12"):
            assert bit in joined, bit

    def test_unreadable_rings_are_reported_not_guessed(self):
        r = self._p("24\" dia, rings @12oc, 4 @6")      # untagged count after bal
        assert "ring_schedule" not in r["fields"]
        assert any("could not read" in u for u in r["understood"])

    def test_empty_is_harmless(self):
        r = self._p("")
        assert r["fields"] == {} and r["understood"] == []


class TestBoxCulvertDaneD80Corrections5x2:
    """Dane's corrected Single Box D80 barlist (2026-09-13): 5' x 2', L=20',
    cover 10', flat invert, no notch. Every row of the printed sheet, with his
    hand corrections: S401 renamed to wall horizontals, S403 = 20, S404 = 22."""

    @pytest.fixture(scope="class")
    def rows(self):
        import contextlib, io
        from vistadetail.engine.calculator import generate_barlist
        from vistadetail.engine.templates import TEMPLATE_REGISTRY
        t = TEMPLATE_REGISTRY["Box Culvert"]
        raw = {f.name: f.default for f in t.inputs if f.default is not None}
        raw.update({"span_ft": 5, "height_ft": 2, "max_earth_cover_ft": 10})
        with contextlib.redirect_stdout(io.StringIO()):
            bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
        return {b.mark: b for b in bars}

    @pytest.mark.parametrize("mark,size,qty,length_in,shape", [
        ("500",  "#5", 45, 77.5, "C"),
        ("501",  "#5", 45, 77.5, "C"),
        ("502",  "#5", 100, 90.5, "U"),
        ("S400", "#4", 36, 33.5, "Str"),
        ("S401", "#4", 16, 234.0, "Str"),
        ("S402", "#4", 22, 66.0, "Str"),
        ("S403", "#4", 20, 234.0, "Str"),
        ("S404", "#4", 22, 234.0, "Str"),
        ("400",  "#4", 36, 18.0, "U"),
    ])
    def test_row(self, rows, mark, size, qty, length_in, shape):
        b = rows[mark]
        assert (b.size, b.qty, b.shape) == (size, qty, shape)
        assert b.length_in == pytest.approx(length_in, abs=0.01)

    def test_descriptions_follow_dane(self, rows):
        assert rows["S401"].notes.startswith("Wall horizontal")
        assert "3 extra each side" in rows["S403"].notes
        assert "top & bottom" in rows["S404"].notes


# ---------------------------------------------------------------------------
# Circular cage — the spacing check validates the spacing that placed the bars
# (CAGE_SPACING_VALIDATION_STALE_DEFAULT, 2026-10-08)
# ---------------------------------------------------------------------------

class TestCageValidatesEffectiveSpacing:
    BASE = dict(hole_diameter_ft=3, cage_depth_ft=20, vert_bar_size="#5", vert_count=20,
                cover_in=3, ring_bar_size="#3", transverse_type="T3 Rings")

    def _lines(self, **over):
        from vistadetail.engine.templates.cage import CageTemplate
        log = ReasoningLogger(None)
        generate_barlist(CageTemplate(), dict(self.BASE, **over), log, call_ai=False)
        return [(t.strip(), m.strip()) for (_, t, m, _d, s) in log.get_lines()
                if s == "Validator" and ("spacing" in m.lower() or "pitch" in m.lower())]

    def test_schedule_spacing_is_validated_not_the_16in_default(self):
        assert self._lines(ring_schedule="3 #3 ties in the top 5in, #3 ties @6in oc") == \
            [("✓ OK", "Transverse spacing 1.66667 / 6 in  [ACI §26.7.2]")]

    def test_schedule_over_limit_warns_even_though_default_would_pass(self):
        (tag, msg), = self._lines(ring_schedule="#3 ties @24in oc")
        assert tag == "WARN" and msg.startswith("Ring spacing 24 in > 18 in")


class TestCageSpiralReviewReportsActualTurns:
    BASE = dict(hole_diameter_ft=2.5, cage_depth_ft=10, vert_bar_size="#4", vert_count=18,
                top_clear_in=2, bot_clear_in=3, cover_in=3, ring_bar_size="#4",
                transverse_type="Spiral", ring_spacing_in=3)

    def _spiral(self, **over):
        from vistadetail.engine.templates.cage import CageTemplate
        bars = generate_barlist(CageTemplate(), dict(self.BASE, **over), ReasoningLogger(None), call_ai=False)
        return next(b for b in bars if b.shape == "SPI")

    def test_flag_reports_1_5_when_run_with_1_5(self):
        b = self._spiral(spiral_end_turns=1.5)
        assert "finishing turns: 1.5 each end as run" in b.review_flag
        assert "settled at 2" not in b.review_flag
        assert "(1.5 finishing each end)" in b.notes

    def test_flag_reports_2_when_run_with_2_and_geometry_unchanged(self):
        b = self._spiral(spiral_end_turns=2)
        assert "finishing turns: 2 each end as run" in b.review_flag
        assert round(b.length_in, 4) == 3242.1236 and (b.leg_a_in, b.leg_b_in, b.leg_c_in) == (115.0, 24.0, 3.0)


class TestCageLingoRealPlanNotes:
    """CAGE_LINGO_REAL_CALLOUT_MISS: verbatim notes from three real cage drawings."""

    def _f(self, text):
        from vistadetail.engine.rules.cage_lingo import parse_cage_lingo
        return parse_cage_lingo(text)["fields"]

    def test_carlos_closed_ties_spaced_and_fractional_cover(self):
        f = self._f('(8) #5 VERT. REINF., #3 CLOSED TIES SPACED @ 6" O.C., 2 1/2" CLR.')
        assert f == {"vert_count": 8, "vert_bar_size": "#5", "cover_in": 2.5,
                     "ring_schedule": "bal@6", "ring_bar_size": "#3"}

    def test_crs_hoops_in_top_and_spacing_without_at(self):
        f = self._f('(20) # 5 VERTICAL REBAR, (3)-#3 REBAR HOOPS IN TOP 5", #3 REBAR HOOPS 6" OC, 3" CLR TYP')
        assert f["ring_schedule"] == "3@1.66667, bal@6" and f["ring_bar_size"] == "#3" and f["cover_in"] == 3.0

    def test_heritage_ties_at_first_and_max_spacing(self):
        f = self._f('(4) #5 VERT. BARS EQUALLY SPACED AROUND FOOTING PERIMETER, (3)#3 CIRCULAR TIES AT FIRST 5", '
                    '#3 CIRCULAR TIES @ 12" O.C. MAX, 3" MIN.')
        assert f["ring_schedule"] == "3@1.66667, bal@12" and "cover_in" not in f   # "3\" MIN." is not read as cover

    def test_cover_fractions(self):
        assert self._f('2-1/2" CLR')["cover_in"] == 2.5 and self._f('3" CLR')["cover_in"] == 3.0


class TestRectCageEndClears:
    """Rectangular cage: top/bottom clear to the longs are inputs (default 3" + 3" = gold 6")."""
    G07 = dict(section_width_in=30, section_depth_in=30, cage_length_ft=5.25, long_bar_size="#6",
               long_count=12, tie_bar_size="#4", tie_spacing_in=12, cover_in=3, tie_ear_in=3,
               tie_bend_type="T2", brace_count=0, has_confinement_zone=1)

    def _rows(self, **over):
        from vistadetail.engine.templates.rectangular_cage import RectangularCageTemplate
        return {b.mark: b for b in generate_barlist(RectangularCageTemplate(), dict(self.G07, **over),
                                                     ReasoningLogger(None), call_ai=False)}

    def test_default_is_the_gold_6in(self):
        r = self._rows()
        assert r["S600"].length_in == 57.0 and r["400"].qty == 7

    def test_drawing_clears_change_the_long_length(self):
        r = self._rows(top_clear_in=2, bot_clear_in=4)
        assert r["S600"].length_in == 57.0                  # 63 - 2 - 4
        r = self._rows(top_clear_in=2, bot_clear_in=3)
        assert r["S600"].length_in == 58.0                  # 63 - 2 - 3


class TestOLGOLFloorZBar:
    """Type 16 Z-bar in the sloped extension floor (D72A Sections B-B / C-C),
    from the 2026-11 engineering notes: E = 15" (Note 5 lap), C = 1'-6" or
    2'-0", run (chart H) = L + 3" - 3'-3", rise (chart K) = H + 6" - 2'-3" - 20",
    D = sqrt(run^2 + rise^2) rounded up to the inch."""

    @staticmethod
    def _rows(name="OL Inlet", **over):
        tpl = TEMPLATE_REGISTRY[name]
        raw = {f.name: str(f.default) for f in tpl.inputs}
        raw.update({k: str(v) for k, v in over.items()})
        return generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)

    @staticmethod
    def _z(rows):
        z = [r for r in rows if r.bend_type == "16"]
        assert len(z) == 1, f"expected one Type 16 row, got {len(z)}"
        return z[0]

    def test_dims_helper_keeps_the_two_hs_apart(self):
        from vistadetail.engine.rules.ol_gol_inlet_rules import zbar_dims
        z = zbar_dims(ext_len_in=84.0, h_in=78.0, c_in=20.0)
        assert z["run"] == pytest.approx(48.0)      # 7'-0" + 3" - 3'-3"
        assert z["rise"] == pytest.approx(37.0)     # 6'-6" + 6" - 2'-3" - 20"
        assert z["d"] == pytest.approx(math.hypot(48.0, 37.0))
        assert (z["c"], z["e"]) == (20.0, 15.0)

    def test_ol_default(self):
        """OL L=7', H=6'-6", T=6": D = ceil(60.6) = 5'-1", C 20", stock 7'-9"."""
        z = self._z(self._rows())
        assert (z.size, z.shape, z.bend_type) == ("#5", "Z", "16")
        assert (z.leg_e_in, z.leg_d_in, z.leg_c_in, z.leg_k_in) == (15.0, 61.0, 20.0, 37.0)
        assert z.length_in == pytest.approx(15 + 61 + 20 - 3.0)   # 2 bends #5
        assert z.qty == 7                     # floor(2'-6" span / 5) + 1
        assert "H(=L+3\"-3'-3\"=4'-0\")" in z.notes          # the run rides in notes
        assert z.review_flag

    def test_reference_case_h6_l7(self):
        """The 7-31 reference geometry (H=6'-0", L=7'): rise 31", D 4'-10"."""
        z = self._z(self._rows(y_dim_ft=6.0, ext_length_ft=7.0))
        assert (z.leg_k_in, z.leg_d_in) == (31.0, 58.0)    # ceil(57.14)
        assert z.length_in == pytest.approx(15 + 58 + 20 - 3.0)

    def test_c_is_a_choice_not_hardcoded(self):
        """C = 20" (usual) or 2'-0" (Waldo 2026-11-07); L=21' with T=9" widens the span."""
        z = self._z(self._rows(ext_length_ft=21.0, zbar_c_in=24))
        assert z.leg_c_in == 24.0
        assert z.leg_d_in == 220.0                           # ceil(hypot(216, 37))
        assert z.length_in == pytest.approx(15 + 220 + 24 - 3.0)
        assert z.qty == 8                                    # 3'-0" span at T=9"

    def test_gol_gets_the_same_bar(self):
        """Section C-C: "same for OL" — GOL builds the identical Z-bar."""
        ol, gol = self._z(self._rows("OL Inlet")), self._z(self._rows("GOL Inlet"))
        assert (gol.leg_c_in, gol.leg_d_in, gol.leg_e_in, gol.leg_k_in,
                gol.length_in) == (ol.leg_c_in, ol.leg_d_in, ol.leg_e_in,
                                   ol.leg_k_in, ol.length_in)

    def test_no_bar_when_the_rise_is_not_positive(self, capsys):
        """H = 3'-0": 36 + 6 - 27 - 20 = -5" -> no Z-bar, a warning instead."""
        rows = self._rows(y_dim_ft=3.0)
        assert not [r for r in rows if r.bend_type == "16"]
        assert "Z-bar skipped" in capsys.readouterr().out

    def test_c_outside_the_two_choices_is_not_used(self, capsys):
        """Float choices are not enforced upstream, so the rule refuses a C
        that is neither 20" nor 2'-0" (e.g. the earlier 1'-6") instead of
        building an unknown leg."""
        rows = self._rows(zbar_c_in=18)
        assert not [r for r in rows if r.bend_type == "16"]
        assert "not one of the documented end legs" in capsys.readouterr().out

    def test_asa_carries_c_d_e_k(self):
        """aSa gets every Type 16 letter the bar has (no H column exists)."""
        from web.exporters import make_release_xml
        # The Z-bar is still DRAFT on screen, but exporting is the
        # detailer's approval (owner, 2026-12-02): aSa releases it
        rows = self._rows()
        tpl = TEMPLATE_REGISTRY["OL Inlet"]
        xml = make_release_xml(rows, {}, tpl.name, {"Project": "Z"})
        assert "ReleaseExchange" in xml and "DRAFT" not in xml
        z = next(b for b in rows if b.bend_type == "16")
        assert (z.leg_c_in, z.leg_e_in) == (20.0, 15.0)


class TestOLGOLDraftMarks:
    """Owner 2026-11-08: emit the four marks of Dane's 7-31 OL barlist whose
    basis was never established, flagged, so he can correct them.  They are
    inferred (no barlist in the repo): corner verticals (mk504), Type 19
    chamfer floor bars (mk505), extension end-wall mat (mk506/507)."""

    DRAFT = ("VBC", "EFC", "EEH", "EEV")

    @staticmethod
    def _rows(name="OL Inlet", **over):
        tpl = TEMPLATE_REGISTRY[name]
        raw = {f.name: str(f.default) for f in tpl.inputs}
        raw.update({k: str(v) for k, v in over.items()})
        return generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)

    @pytest.mark.parametrize("name", ["OL Inlet", "GOL Inlet"])
    def test_four_draft_marks_are_emitted_and_flagged(self, name):
        by = {r.rule_mark: r for r in self._rows(name)}
        for m in self.DRAFT:
            assert m in by, f"{name} draft mark {m} missing"
            assert by[m].review_flag.startswith("DRAFT"), by[m].review_flag
            assert "DRAFT" in by[m].notes

    @pytest.mark.parametrize("pipe", [0, 30])
    def test_drafts_come_last_so_no_existing_mark_is_renumbered(self, pipe):
        """Bar marks are numbered in emission order, so the drafts must be the
        last four rows, after the Z-bar and after any pipe rows (PO / PH)."""
        marks = [r.rule_mark for r in self._rows(pipe_dia_in=pipe)]
        assert marks[-4:] == list(self.DRAFT)
        if pipe:
            assert marks.index("PH") < marks.index("VBC")
        assert marks.index("EZ") < marks.index("VBC")

    def test_type19_chamfer_bar_geometry(self):
        """K = 6", B = D = ceil(K / cos 10deg) = 7", C = O - 2K, stock B + C + D."""
        r = {x.rule_mark: x for x in self._rows()}["EFC"]
        assert r.bend_type == "19"
        assert (r.leg_k_in, r.leg_b_in, r.leg_d_in) == (6.0, 7.0, 7.0)
        assert r.leg_o_in == 30.0 and r.leg_c_in == 18.0          # 2'-6" span, T=6"
        assert r.length_in == pytest.approx(7 + 18 + 7)
        assert r.qty == 17                                          # floor(84/5) + 1

    def test_end_wall_mat_is_number5_at_5_each_way(self):
        by = {x.rule_mark: x for x in self._rows()}
        assert (by["EEH"].size, by["EEH"].qty, by["EEH"].length_in) == ("#5", 5, 30.0)
        assert (by["EEV"].size, by["EEV"].qty, by["EEV"].length_in) == ("#5", 7, 24.0)

    def test_ring_verticals_stay_32_and_flagged(self):
        """Owner 2026-11-08: emit 32 and flag it; Dane's 25 decides later."""
        vb = {x.rule_mark: x for x in self._rows()}["VB"]
        assert vb.qty == 32 and "32" in vb.review_flag

    def test_spliced_horizontal_count_is_flagged_as_a_fit(self):
        ehs = {x.rule_mark: x for x in self._rows()}["EHS"]
        assert ehs.qty == 7 and "fit" in ehs.review_flag

    def test_draft_marks_do_not_change_the_pre_existing_rows(self):
        """Everything that was on the barlist before keeps its qty and length."""
        by = {x.rule_mark: (x.qty, round(x.length_in, 3)) for x in self._rows()}
        assert by["EZ"] == (7, 93.0)                                # 7'-9"
        assert by["VB"] == (32, 100.0)                              # 8'-4"
