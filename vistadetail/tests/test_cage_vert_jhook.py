"""Circular Cage: 180-degree J-hook at the bottom of the verticals.

Representation only, never fabrication-ready (until Dane confirms the 180° bend
deduction and the single-hook shape convention):
  * opt-in (default 'None'): existing jobs and golds are unchanged;
  * the hooked bar, its qty and its known straight body B are kept;
  * a drawn hook leg is recorded as A; an undrawn one is left blank (never 5/7/9");
  * the cut length is WITHHELD on both paths and no customer-facing output shows it
    as a length (no 0'-0", no numeric 0) or releases it to the shop;
  * no bend type is claimed (chart Type 1 is a two-hook bar) and the thumbnail is a
    labelled review glyph, not an L or the Type 1 drawing.
"""
from __future__ import annotations

import io
from xml.etree import ElementTree as ET

import pytest

from api.serializers import _review_glyph_uri, bar_row_from_dict, bar_row_to_dict, bar_shape_svg_uri
from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import LENGTH_WITHHELD_TEXT, BarRow
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web.exporters import ReleaseWithheldError, make_release_xml, make_xlsx, make_xml

POLE = {"cage_depth_ft": 4.0, "hole_diameter_ft": 2.0, "vert_bar_size": "#5", "vert_count": 4,
        "bot_clear_in": 3, "cover_in": 3, "transverse_type": "T13 Rings", "ring_bar_size": "#3",
        "ring_spacing_in": 12}
JHOOK = {"vert_hook": "180 J-hook bottom"}


def _rows(**kw):
    t = next(t for t in TEMPLATE_REGISTRY.values() if t.name == "Circular Cage")
    return generate_barlist(t, {**POLE, **kw}, ReasoningLogger(None))


def _vert(rows):
    (v,) = [b for b in rows if b.source_rule == "rule_cage_verticals"]
    return v


# ── engine row ────────────────────────────────────────────────────────────────

def test_default_is_still_straight():
    v = _vert(_rows())
    assert (v.shape, v.bend_type, v.length_in, v.leg_a_in, v.review_flag) == ("Str", "", 42.0, None, "")
    assert not v.length_withheld and v.length_ft_in == "3'-6\""


def test_jhook_leaves_other_bars_and_counts_untouched():
    key = lambda rows: [(b.mark, b.size, b.qty, b.length_in) for b in rows if b.source_rule != "rule_cage_verticals"]
    assert key(_rows(**JHOOK)) == key(_rows())
    assert _vert(_rows(**JHOOK, vert_count=6)).qty == 6


def test_standard_jhook_without_drawn_leg_is_unresolved_and_withholds_cut():
    v = _vert(_rows(**JHOOK))
    assert (v.shape, v.qty, v.size) == ("Hook", 4, "#5")      # hooked bar preserved
    assert v.bend_type == ""                                    # Type 1 (two-hook) not claimed
    assert v.leg_b_in == 42.0 and v.leg_a_in is None            # body kept, no assumed leg
    assert v.length_withheld and v.length_in == 0.0
    for part in ("hook dimension not on the drawing", "cut length withheld", "Type 1", "Review required"):
        assert part in v.review_flag


@pytest.mark.parametrize("leg", [5, 7, 9])
def test_drawn_leg_is_recorded_but_cut_still_withheld(leg):
    v = _vert(_rows(**JHOOK, vert_hook_leg_in=leg))
    assert (v.leg_a_in, v.leg_b_in, v.bend_type) == (leg, 42.0, "")
    assert "drawing" in v.notes
    assert v.length_withheld                                    # deduction/shape unconfirmed
    assert "cut length withheld" in v.review_flag
    assert "hook dimension not on the drawing" not in v.review_flag


# ── customer-facing outputs never show the withheld length as a length ───────

@pytest.fixture()
def held_rows():
    return _rows(**JHOOK)


def test_csv_and_review_grid_show_withheld_label(held_rows):
    v = _vert(held_rows)
    assert v.to_row()[3] == LENGTH_WITHHELD_TEXT                # CSV / XLSX row
    d = bar_row_to_dict(v)
    assert d["length"] == LENGTH_WITHHELD_TEXT                  # UI barlist + review grid
    assert "0'-0" not in d["length"]


def test_xml_has_no_numeric_length_for_withheld_row(held_rows):
    root = ET.fromstring(make_xml(held_rows, "Circular Cage"))
    el = next(e for e in root.iter("bar") if e.get("mark") == _vert(held_rows).mark)
    assert el.get("length") == LENGTH_WITHHELD_TEXT and el.get("length_withheld") == "true"
    assert el.get("length_in") is None
    assert all(e.get("length_in") for e in root.iter("bar") if e is not el)   # others unchanged


def test_xlsx_shows_label_not_zero(held_rows):
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(make_xlsx(held_rows, "Circular Cage"))).active
    cells = [str(c.value) for row in ws.iter_rows() for c in row if c.value is not None]
    assert LENGTH_WITHHELD_TEXT in cells
    assert not any(c.startswith("0'-0") for c in cells)


def test_pdf_shows_label_and_flags_incomplete_takeoff(held_rows):
    from pypdf import PdfReader
    from web.pdf_gen import make_pdf
    pdf = make_pdf(held_rows, "Circular Cage")
    text = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)
    assert "WITHHELD" in text and "Incomplete" in text
    assert "0'-0\"" not in text


def test_release_xml_refuses_withheld_rows_by_mark(held_rows):
    with pytest.raises(ReleaseWithheldError, match=rf"review required.*mark {_vert(held_rows).mark}"):
        make_release_xml(held_rows, None, "Circular Cage")
    make_release_xml(_rows(), None, "Circular Cage")            # default cage still releases


# ── thumbnail ─────────────────────────────────────────────────────────────────

def test_thumbnail_is_review_glyph_not_L_or_type1(held_rows):
    v = _vert(held_rows)
    uri = bar_row_to_dict(v)["shape_uri"]
    assert uri == _review_glyph_uri()
    assert uri != bar_shape_svg_uri("Hook", "", "", "1")       # not the Type 1 two-hook PNG
    assert uri != bar_shape_svg_uri("Hook", "", "", "")        # not the 90° L fallback
    assert bar_row_to_dict(_vert(_rows()))["shape_uri"] != uri  # straight verts unaffected


# ── edited-row export ─────────────────────────────────────────────────────────

def test_edited_export_gives_explicit_review_message(held_rows):
    d = bar_row_to_dict(_vert(held_rows))
    with pytest.raises(ValueError, match="cut length withheld, review required") as e:
        bar_row_from_dict(d)
    assert "must be finite and positive" not in str(e.value)
    echoed = {**d, "edit_fields": {"length": LENGTH_WITHHELD_TEXT}}   # grid echoes the label back
    with pytest.raises(ValueError, match="cut length withheld, review required"):
        bar_row_from_dict(echoed)


def test_reviewer_entered_length_resolves_the_row(held_rows):
    d = bar_row_to_dict(_vert(held_rows))
    bar = bar_row_from_dict({**d, "edit_fields": {"length": "5-6"}})
    assert bar.length_in == 66 and not bar.length_withheld


def test_withheld_property_is_generic():
    assert BarRow(mark="X", size="#4", qty=1, length_in=0.0).length_ft_in == LENGTH_WITHHELD_TEXT
    assert BarRow(mark="X", size="#4", qty=1, length_in=12.0).length_ft_in == "1'-0\""


# ── assistant (Ask Ray) regenerate diff ───────────────────────────────────────

def test_assistant_diff_never_reports_withheld_length_as_zero():
    from web.assistant import barlist_diff
    diff = barlist_diff(_rows(), _rows(**JHOOK))
    text = repr(diff)
    assert "0'-0" not in text and "length_in': 0.0" not in text
