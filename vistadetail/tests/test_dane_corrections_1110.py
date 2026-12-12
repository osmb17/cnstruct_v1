"""Dane's engineering corrections, 2026-11-10.

1. G2 horizontals are U-bars with 1'-0" legs, Type 2 or 17, never Type 1.
2. G2 Tops: H-H on both, G-G on the Expanded Top only. F-F: none on the plain
   Top; back on the Expanded Top 2026-11-30 (owner: export every cut the plan marks).
3. OL/GOL Type 16 Z-bar: H and K are real columns that reach every output.
4. Junction right angles are never Type 8 (Type 17 by the 10-23 rule;
   17 vs 2 stays flagged while Dane reviews the rest of the barlist).
5. D80 invert: T1, H and T3 labels read horizontally.
"""
import contextlib
import io
import math
import re

import matplotlib
import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import is_draft_row
from vistadetail.engine.templates import TEMPLATE_REGISTRY


def _bars(name, **over):
    t = TEMPLATE_REGISTRY[name]
    raw = t.input_defaults()
    raw.update(over)
    with contextlib.redirect_stdout(io.StringIO()):
        return generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)


# -- 1. G2 horizontals --------------------------------------------------------

G2_FAMILY = ["G2 Inlet", "G2 Expanded Inlet", "G2 Inlet Top", "G2 Expanded Inlet Top"]


@pytest.mark.parametrize("name", G2_FAMILY)
@pytest.mark.parametrize("h_ft", [4.0, 6.5, 9.0])
def test_g2_horizontals_are_u_bars_with_one_foot_legs(name, h_ft):
    field = "total_height_ft" if "Top" in name else "wall_height_ft"
    over = {field: h_ft} if field in TEMPLATE_REGISTRY[name].input_defaults() else {}
    rows = [b for b in _bars(name, **over) if b.source_rule.endswith("_horizontals")]
    assert rows, name
    for b in rows:
        assert b.shape == "U", (b.mark, b.shape)
        assert str(b.bend_type) in {"2", "17"}, (b.mark, b.bend_type)
        assert str(b.bend_type) != "1"
        if str(b.bend_type) == "17":
            legs = (b.leg_b_in, b.leg_d_in)
        else:
            legs = (b.leg_a_in, b.leg_g_in)
        assert legs == (12.0, 12.0), (b.mark, legs)


def test_g2_horizontals_reach_asa_as_type_17_with_one_foot_legs():
    from web.exporters import make_release_xml
    t = TEMPLATE_REGISTRY["G2 Inlet"]
    bars = _bars("G2 Inlet")
    xml = make_release_xml(bars, t.input_defaults(), t.name)
    horz = [b for b in bars if b.source_rule == "rule_g2_horizontals"]
    items = re.findall(r"<Item>.*?</Item>", xml, re.S)
    for b in horz:
        hit = [i for i in items if f"<LineRemark>{b.notes}</LineRemark>" in i]
        assert hit, b.mark
        assert "<BendID>17</BendID>" in hit[0]
        assert re.search(r"<DimID>B</DimID>\s*<Length>1-0</Length>", hit[0])
        assert re.search(r"<DimID>D</DimID>\s*<Length>1-0</Length>", hit[0])


# -- 2. G2 Top views ------------------------------------------------------------

def _views(name):
    from web import diagram_gen
    return [n for n, _fn in diagram_gen._SECTION_VIEW_FN[name]]


def test_g2_top_views():
    plain, exp = _views("G2 Inlet Top"), _views("G2 Expanded Inlet Top")
    assert "Section H-H (D72B)" in plain and "Section H-H (D72B)" in exp
    assert "Section G-G (D72B)" in exp and "Section G-G (D72B)" not in plain
    assert not any("F-F" in v for v in plain)
    # the approved C-C pages are untouched
    assert plain == ["Section C-C (D72B)", "Section H-H (D72B)"]
    assert exp == ["Section C-C (D72B)", "Section H-H (D72B)", "Section G-G (D72B)",
                   "Section F-F (D72B)"]


def test_h_h_page_is_the_same_drawing_on_both_tops():
    """Preserve the approved H-H: the Top pages run the very renderer the
    G2 Inlet H-H runs."""
    from web import diagram_gen
    fns = {n: dict(diagram_gen._SECTION_VIEW_FN[n])["Section H-H (D72B)"]
           for n in ("G2 Inlet", "G2 Inlet Top")}
    assert fns["G2 Inlet"] is fns["G2 Inlet Top"] is diagram_gen._sect_hh_sheet   # D72B replay, 2026-11-14


def test_g2_expanded_inlet_keeps_its_f_f():
    assert "Section F-F (D72B)" in _views("G2 Expanded Inlet")


def test_f_f_sheet_in_the_expanded_top_pdf_gallery():
    from web.diagram_gallery import render_gallery
    t = TEMPLATE_REGISTRY["G2 Expanded Inlet Top"]
    names = [v["name"] for v in render_gallery(t.name, t.input_defaults())]
    # owner 2026-11-30: the export prints every cut the standard plan marks
    for cut in ("C-C", "H-H", "G-G", "F-F"):
        assert f"Section {cut} (D72B)" in names


# -- 3. Type 16 H and K ----------------------------------------------------------

@pytest.mark.parametrize("name,lengths", [("OL Inlet", ["7", "10", "14", "21"]),
                                          ("GOL Inlet", ["7", "10"])])
def test_z_bar_carries_h_and_k_from_the_unchanged_formulas(name, lengths):
    from vistadetail.engine.hooks import bend_reduce
    from vistadetail.engine.rules.ol_gol_inlet_rules import zbar_dims
    for L in lengths:
        raw = TEMPLATE_REGISTRY[name].input_defaults()
        ez = [b for b in _bars(name, ext_length_ft=L) if b.rule_mark == "EZ"][0]
        z = zbar_dims(float(L) * 12.0, float(raw["y_dim_ft"]) * 12.0, ez.leg_c_in)
        assert ez.bend_type == "16"
        assert ez.leg_h_in == pytest.approx(z["run"])
        assert ez.leg_k_in == pytest.approx(z["rise"])
        # cut length did not move: E + ceil(D) + C - two bends
        assert ez.length_in == pytest.approx(
            z["e"] + math.ceil(z["d"]) + ez.leg_c_in - bend_reduce("shape_2", ez.size))
        assert is_draft_row(ez)              # the DRAFT gate is untouched


def test_h_reaches_the_api_payload_and_the_asa_mapping():
    from api.serializers import bar_row_to_dict as bar_to_dict
    from web.exporters import make_release_xml, _ASA_LEGS
    bars = _bars("OL Inlet")
    ez = [b for b in bars if b.rule_mark == "EZ"][0]
    d = bar_to_dict(ez)
    assert d["legs"]["h"]["fmt"] == "4'-0\"" and d["legs"]["k"]["fmt"] == "3'-1\""
    assert ("H", "leg_h_in") in _ASA_LEGS
    # aSa refuses DRAFT rows outright; check the mapping on a cleared copy
    import copy
    clear = copy.copy(ez)
    clear.review_flag = ""
    t = TEMPLATE_REGISTRY["OL Inlet"]
    xml = make_release_xml([clear], t.input_defaults(), t.name)
    assert re.search(r"<DimID>H</DimID>\s*<Length>4-0</Length>", xml)
    assert re.search(r"<DimID>K</DimID>\s*<Length>3-1</Length>", xml)


def test_h_is_a_bend_chart_letter_for_type_16_only_where_populated():
    from vistadetail.engine.bend_types import BARROW_LEG_LETTERS, validate_bar_row_dims
    assert BARROW_LEG_LETTERS["leg_h_in"] == "H"
    ez = [b for b in _bars("OL Inlet") if b.rule_mark == "EZ"][0]
    populated = {k: getattr(ez, k) for k in BARROW_LEG_LETTERS}
    assert not validate_bar_row_dims("16", populated)


def test_csv_row_shape_is_unchanged():
    """H is UI/PDF/aSa only, like E/F/R: the CSV/Excel row keeps its columns."""
    from vistadetail.engine.schema import BarRow
    plain = BarRow(mark="X", size="#5", qty=1, length_in=12)
    withh = BarRow(mark="X", size="#5", qty=1, length_in=12, leg_h_in=30.0)
    assert len(plain.to_row()) == len(withh.to_row())


# -- 4. Junction right angles --------------------------------------------------

@pytest.mark.parametrize("manhole", ["yes", "no"])
def test_junction_has_no_type_8(manhole):
    bars = _bars("Junction Structure", has_manhole=manhole)
    assert not [b.mark for b in bars if str(b.bend_type) == "8"]
    ra = [b for b in bars if b.rule_mark in ("JD1R", "JD2R")]
    assert ra
    for b in ra:
        assert (b.bend_type, b.leg_b_in, b.leg_c_in, b.leg_d_in) == ("17", 24.0, 24.0, None)
        assert b.length_in == pytest.approx(47.0)          # 3'-11", unchanged
        assert "17 vs 2" in b.review_flag
        assert not is_draft_row(b)                          # advisory, not a gate


# -- 5. D80 invert labels -------------------------------------------------------

def test_d80_invert_t1_h_t3_read_horizontally(monkeypatch):
    from matplotlib.axes import Axes
    from web import diagram_gen
    seen = {}
    orig = Axes.text

    def spy(self, x, y, s, *a, **k):
        for lead in ("T1 =", "H =", "T3 ="):
            if str(s).startswith(lead):
                seen[lead] = k.get("rotation", 0)
        return orig(self, x, y, s, *a, **k)

    monkeypatch.setattr(Axes, "text", spy)
    params = TEMPLATE_REGISTRY["Box Culvert"].input_defaults()
    monkeypatch.setattr(diagram_gen, "_LIVE_PARAMS", params)
    assert diagram_gen._sect_box_culvert_invert() is not None
    diagram_gen.take_hotspots(); diagram_gen.take_zones()
    assert set(seen) == {"T1 =", "H =", "T3 ="}
    assert all(r in (0, None) for r in seen.values()), seen
