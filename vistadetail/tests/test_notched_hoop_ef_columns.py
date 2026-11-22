"""Notched hoops (T14) print their E and F legs; other barlists are unchanged.

Dane 2026-11-21: the notched hoop "need[s] input E and F", shown "only when
it's for that bend". The T14 row already carried E and F (and aSa exported
them); the barlist on screen, PDF and XLSX dropped them. Headwall and wingwall
rows carry E/F for internal geometry and must stay as they print today.
"""
import contextlib
import io

import pytest
from openpyxl import load_workbook

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web.exporters import make_xlsx
from web.shapes import ef_legs


def _bars(name, **over):
    t = TEMPLATE_REGISTRY[name]
    raw = t.input_defaults()
    raw.update(over)
    with contextlib.redirect_stdout(io.StringIO()):
        return generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)


def _xlsx_header(bars, name):
    ws = load_workbook(io.BytesIO(make_xlsx(bars, name))).active
    return [c.value for c in ws[4] if c.value]


def _hp2(bars):
    return next(b for b in bars if (b.shape or "") == "T14")


def test_expanded_top_has_a_notched_hoop_with_e_and_f():
    hp2 = _hp2(_bars("G2 Expanded Inlet Top"))
    assert hp2.leg_e_in and hp2.leg_f_in


def test_xlsx_prints_e_and_f_between_d_and_g_for_a_notched_hoop():
    bars = _bars("G2 Expanded Inlet Top")
    head = _xlsx_header(bars, "G2 Expanded Inlet Top")
    assert "E" in head and "F" in head
    assert head.index("D") < head.index("E") < head.index("F") < head.index("G")


@pytest.mark.parametrize("name", ["Straight Headwall", "Box Culvert Wingwall", "G2 Inlet", "OS Inlet"])
def test_no_e_or_f_column_without_a_notched_hoop(name):
    bars = _bars(name)
    assert ef_legs(bars) == []
    head = _xlsx_header(bars, name)
    assert "E" not in head and "F" not in head


def test_headwall_rows_keep_their_e_and_f_off_the_list():
    """The headwall rows do carry E/F internally; the gate is the bend, not the value."""
    bars = _bars("Straight Headwall")
    assert any(b.leg_e_in for b in bars)
    assert ef_legs(bars) == []


def test_pdf_table_carries_e_and_f_for_a_notched_hoop(monkeypatch):
    from reportlab.platypus import Table
    from web import pdf_gen
    tables = []
    real = Table.__init__

    def spy(self, data, *a, **k):
        tables.append(data)
        real(self, data, *a, **k)

    monkeypatch.setattr(Table, "__init__", spy)
    bars = _bars("G2 Expanded Inlet Top")
    pdf_gen.make_pdf(bars, "G2 Expanded Inlet Top")

    def head_text(row):
        return [getattr(c, "text", None) for c in row]

    heads = [head_text(t[0]) for t in tables if t and "MARK" in str(head_text(t[0]))]
    assert heads, "barlist table not found"
    h = heads[0]
    assert h.index("D") < h.index("E") < h.index("F") < h.index("G")


def test_cut_length_and_legs_do_not_move():
    hp2 = _hp2(_bars("G2 Expanded Inlet Top"))
    assert (hp2.leg_b_in, hp2.leg_d_in, hp2.leg_f_in, hp2.leg_g_in) == (4.0, 8.0, 6.0, 5.0)
