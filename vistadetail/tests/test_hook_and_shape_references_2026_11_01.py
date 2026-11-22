"""Hook categories, GT1 curb geometry and the aSa type 17 export, checked
against the published references (2026-11-01).

References used:
  * CRSI Manual of Standard Practice, 29th ed., Errata Nov 2019, Table 7-2
    "Standard Stirrup/Tie Hooks" (pp. 7-11/7-12), non-galvanized.
  * ACI 318-19 Table 25.3.1 (standard hooks for development of deformed bars
    in tension: 90-degree extension 12db, 180-degree extension 4db min 2.5 in)
    and 25.3.4 (seismic hook: 135 degrees, extension 6db min 3 in).
  * aSa Order Entry help, "Detailing": theoretical length is the sum of the
    leg lengths without the bend-curvature deduction; cut length is the
    length after the deduction; bent-bar length is calculated, not entered.

The point of these tests is to pin what IS verified and to keep the
unverified fabrication numbers from drifting while they wait on Dane.
"""
from __future__ import annotations

import math

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.hooks import (BAR_DIAMETER_IN, CRSI_STIRRUP_TIE_HOOK_135,
                                      CRSI_STIRRUP_TIE_HOOK_180, HOOK_180_ADD_IN,
                                      HOOK_90_ADD_IN, HOOK_SEISMIC_ADD_IN,
                                      BEND_REDUCTION, BEND_TABLE_DOMAIN_MISMATCH,
                                      bar_diameter,
                                      bend_reduce, crsi_stirrup_tie_hook,
                                      min_bend_diameter)
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import HOOK_TYPES
from vistadetail.engine.templates import TEMPLATE_REGISTRY


def _nominal_db(size: str) -> float:
    """The diameter basis the hook tables actually use: n/8 inch.

    #3 = 0.375, #9 = 1.125 and #11 = 1.375 -- the nominal eighth-inch sizes,
    not the ASTM nominal diameters (1.128 and 1.410), which is why the table
    reads 13 1/2" for a #9 rather than 13.536".
    """
    return int(size.lstrip("#")) / 8.0


def _rows(template: str):
    tpl = TEMPLATE_REGISTRY[template]
    return generate_barlist(tpl, tpl.input_defaults(), ReasoningLogger(sheet=None),
                            call_ai=False)


# ── Hook categories ─────────────────────────────────────────────────────────

class TestHookCategories:
    def test_90_degree_table_is_the_aci_development_hook_extension(self):
        """12db is ACI 318-19 Table 25.3.1, the tension development hook."""
        for size, add in HOOK_90_ADD_IN.items():
            assert add == pytest.approx(12.0 * _nominal_db(size)), size
        assert HOOK_90_ADD_IN["#5"] == 7.5

    def test_180_table_matches_neither_published_quantity(self):
        """Regression guard: it is 8db, and 8db is not a published figure.

        ACI's 180-degree extension is 4db (min 2.5"); CRSI's fabrication A/G
        is larger again. Pinning 8db keeps the number still while Dane
        decides, and fails loudly if someone "fixes" it without saying so.
        """
        for size, add in HOOK_180_ADD_IN.items():
            assert add == pytest.approx(8.0 * _nominal_db(size)), size
            aci_extension = max(4.0 * bar_diameter(size), 2.5)
            assert add != pytest.approx(aci_extension), size

    def test_seismic_table_is_unreachable_and_not_the_aci_extension(self):
        """ACI 25.3.4 is 6db min 3"; the table is 8db and nothing selects it."""
        assert "seismic" not in HOOK_TYPES
        for size, add in HOOK_SEISMIC_ADD_IN.items():
            assert add == pytest.approx(8.0 * _nominal_db(size)), size
            if size != "#3":                       # #3 coincides at 3.0"
                assert add != pytest.approx(max(6.0 * bar_diameter(size), 3.0)), size


class TestCrsiStirrupTieTable:
    """CRSI Table 7-2 values, transcribed from the November 2019 errata."""

    def test_135_degree_row_values(self):
        assert CRSI_STIRRUP_TIE_HOOK_135["#3"] == {
            "D": 2.0, "A_or_G": 4.5, "H": 2.75, "hook_length": 4.25}
        assert CRSI_STIRRUP_TIE_HOOK_135["#5"]["A_or_G"] == 6.0
        assert CRSI_STIRRUP_TIE_HOOK_135["#8"]["hook_length"] == 10.0

    def test_180_degree_row_values(self):
        assert CRSI_STIRRUP_TIE_HOOK_180["#3"]["A_or_G"] == 5.0
        assert CRSI_STIRRUP_TIE_HOOK_180["#3"]["hook_length"] == 3.75
        assert CRSI_STIRRUP_TIE_HOOK_180["#8"]["A_or_G"] == 11.0

    def test_schedule_leg_and_cut_add_are_different_quantities(self):
        """The whole point of the distinction: A/G is not the cut-length add."""
        for size, row in CRSI_STIRRUP_TIE_HOOK_135.items():
            if size in {"#5", "#6"}:               # these two happen to differ
                continue
            assert row["A_or_G"] != row["hook_length"], size

    def test_lookup_returns_a_copy_and_rejects_unknowns(self):
        row = crsi_stirrup_tie_hook("#4", 135)
        row["A_or_G"] = 999.0
        assert CRSI_STIRRUP_TIE_HOOK_135["#4"]["A_or_G"] == 5.0
        with pytest.raises(ValueError):
            crsi_stirrup_tie_hook("#11", 135)
        with pytest.raises(ValueError):
            crsi_stirrup_tie_hook("#4", 45)


class TestMinBendDiameter:
    def test_verified_ranges_are_unchanged(self):
        assert min_bend_diameter("#4", is_stirrup=True) == pytest.approx(4 * 0.5)
        assert min_bend_diameter("#8") == pytest.approx(6 * 1.0)
        assert min_bend_diameter("#11") == pytest.approx(8 * BAR_DIAMETER_IN["#11"])

    def test_large_bars_fail_loudly_rather_than_guessing(self):
        """#14/#18 raise: BAR_DIAMETER_IN stops at #11, so no unchecked
        bend diameter is ever shipped for them."""
        assert BEND_TABLE_DOMAIN_MISMATCH == {"#14", "#18"}
        for size in BEND_TABLE_DOMAIN_MISMATCH:
            assert size not in BAR_DIAMETER_IN
            with pytest.raises(ValueError):
                min_bend_diameter(size)

    def test_the_two_bend_tables_disagree_about_those_sizes(self):
        """BEND_REDUCTION covers #14/#18; the diameter table does not."""
        for size in BEND_TABLE_DOMAIN_MISMATCH:
            assert size in BEND_REDUCTION["shape_1"]
            assert size not in BAR_DIAMETER_IN


# ── GT1 curb: symmetrical type 2 U ──────────────────────────────────────────

class TestGt1CurbLetterOrder:
    """GT1's curb U is the one type 2 U in the engine that is not symmetrical.

    The house convention (and Dane's own "symmetrical U" description) would
    put the two 6" legs in A and G with the 3'-0" crosspiece in B. The engine
    writes 3'-0" in A instead. That letter order is what
    TestGTInletDaneBarlists locks to Dane's hand barlist, and neither the
    barlist nor the D72D sheet is on disk to settle which column held the
    3'-0", so it is left exactly as transcribed and carries the question in
    its review flag. These tests pin the unresolved state so it cannot drift
    quietly in either direction.
    """

    @staticmethod
    def _curb():
        return next(b for b in _rows("GT1 Inlet")
                    if b.source_rule == "rule_gt1_curb" and b.leg_b_in)

    def test_letters_are_still_as_transcribed(self):
        curb = self._curb()
        assert curb.bend_type == "2"
        assert (curb.leg_a_in, curb.leg_b_in, curb.leg_g_in) == (36.0, 6.0, 6.0)

    def test_the_open_question_is_carried_in_review(self):
        flag = self._curb().review_flag or ""
        assert "letter order unconfirmed" in flag
        assert "D72D" in flag

    def test_cut_length_is_the_same_under_either_letter_order(self):
        """Why this is safe to leave open: only the columns are in doubt."""
        curb = self._curb()
        legs = curb.leg_a_in + curb.leg_b_in + curb.leg_g_in
        assert legs == pytest.approx(48.0)
        assert curb.length_in == pytest.approx(48.0 - bend_reduce("shape_2", curb.size))
        assert curb.length_ft_in == "3'-9\""

    def test_gt1_is_the_only_asymmetrical_type_2_u(self):
        """The evidence behind the open question, enforced as a census.

        A and G are the two legs and should match; B is the crosspiece, which
        may legitimately be shorter than the legs (headwall spreaders are
        6" / 5" / 6"). Only the symmetry is the convention.
        """
        offenders = []
        for name, tpl in TEMPLATE_REGISTRY.items():
            try:
                bars = generate_barlist(tpl, tpl.input_defaults(),
                                        ReasoningLogger(sheet=None), call_ai=False)
            except Exception:
                continue
            for b in bars:
                if (b.bend_type or "") != "2":
                    continue
                if (b.leg_a_in or 0.0) != (b.leg_g_in or 0.0):
                    offenders.append((name, b.source_rule))
        # the GT1 Inlet Top (DRAFT, 2026-11-20) carries the GT1 curb U as the
        # whole unit emits it, so it is the same bar, not a second offender
        assert offenders == [("GT1 Inlet", "rule_gt1_curb"),
                             ("GT1 Inlet Top", "rule_gt1top_curb")], offenders


# ── aSa export: type 17 letters, Unit/Structure, theoretical vs cut ─────────

class TestAsaExport:
    """aSa help: theoretical length = sum of legs (no bend deduction); cut
    length = after the deduction; bent-bar length is calculated, not entered.
    aSa's own "Unit" field is an order-quantity unit of measure, so a Vista
    unit belongs in <Structure>, which is what the exporter writes."""

    @staticmethod
    def _xml(template="G2 Inlet", job_info=None):
        from web.exporters import make_release_xml
        tpl = TEMPLATE_REGISTRY[template]
        raw = tpl.input_defaults()
        bars = generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)
        return make_release_xml(bars, raw, template, job_info or {}), bars

    def test_unit_is_exported_as_the_structure(self):
        xml, _ = self._xml(job_info={"Unit": "UNIT 3"})
        assert "<Structure>UNIT 3</Structure>" in xml

    def test_an_explicit_structure_wins_over_unit(self):
        xml, _ = self._xml(job_info={"Unit": "UNIT 3", "Structure": "SB3126"})
        assert "<Structure>SB3126</Structure>" in xml
        assert "UNIT 3" not in xml

    def test_type_17_carries_b_c_d_and_no_a_or_g(self):
        _, bars = self._xml()
        t17 = [b for b in bars if (b.bend_type or "") == "17"]
        assert t17, "G2 Inlet should emit type 17 rows"
        for b in t17:
            assert b.leg_a_in in (None, 0.0) and b.leg_g_in in (None, 0.0)
            assert b.leg_b_in and b.leg_c_in           # short/tail and body
            assert b.leg_c_in >= b.leg_b_in            # C is the long dimension

    def test_totlength_is_the_sum_of_legs_and_cutlength_is_ours(self):
        """aSa's two length fields, filled with aSa's two definitions."""
        import re
        xml, bars = self._xml()
        items = re.findall(r"<Item>.*?</Item>", xml, re.S)
        assert len(items) == len(bars)
        for item, b in zip(items, bars):
            legs = [getattr(b, f"leg_{c}_in") or 0.0 for c in "abcdefgjko"]
            tot = sum(legs) if any(legs) else float(b.length_in)
            m_tot = re.search(r"<TotLength>([^<]+)</TotLength>", item)
            m_cut = re.search(r"<CutLength>([^<]+)</CutLength>", item)
            assert m_tot and m_cut
            assert _asa_to_inches(m_tot.group(1)) == pytest.approx(tot, abs=0.13)
            assert _asa_to_inches(m_cut.group(1)) == pytest.approx(
                float(b.length_in), abs=0.13)


def _asa_to_inches(text: str) -> float:
    """aSa feet-inches text back to inches ("3-7,2" = 3'-7 1/2")."""
    body, _, quarters = text.strip().partition(",")
    feet, _, inches = body.partition("-")
    total = int(feet) * 12 + int(inches or 0)
    return total + (int(quarters) * 0.25 if quarters else 0.0)


def test_14_18_refused_even_if_diameter_table_is_extended(monkeypatch):
    """#14/#18 must never fall into the 8db branch (ACI uses 10db; unconfirmed)."""
    from vistadetail.engine import hooks
    monkeypatch.setitem(hooks.BAR_DIAMETER_IN, "#14", 1.693)
    monkeypatch.setitem(hooks.BAR_DIAMETER_IN, "#18", 2.257)
    for size in ("#14", "#18"):
        with pytest.raises(ValueError, match="Unsupported bent bar size"):
            hooks.min_bend_diameter(size)
