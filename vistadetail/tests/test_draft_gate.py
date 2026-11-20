"""DRAFT / NEEDS ENGINEERING REVIEW gate (owner, 2026-11-08).

Rows whose review flag starts with "DRAFT" carry unverified engineering. They
are shown and exported to PDF with a banner, but never approved or released
to the shop (aSa) as fabrication data.
"""
import contextlib
import io

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, is_draft_row
from vistadetail.engine.templates import TEMPLATE_REGISTRY


def _bars(name, **over):
    t = TEMPLATE_REGISTRY[name]
    raw = t.input_defaults()
    raw.update(over)
    with contextlib.redirect_stdout(io.StringIO()):
        return generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)


def test_is_draft_row():
    assert is_draft_row(BarRow(mark="X", size="#5", qty=1, length_in=12, review_flag="DRAFT - x"))
    assert is_draft_row(BarRow(mark="X", size="#5", qty=1, length_in=12, review_flag="  draft rect collar"))
    assert not is_draft_row(BarRow(mark="X", size="#5", qty=1, length_in=12, review_flag="verify count"))
    assert not is_draft_row(BarRow(mark="X", size="#5", qty=1, length_in=12))


@pytest.mark.parametrize("name", ["OL Inlet", "GOL Inlet"])
def test_ol_gol_z_bar_and_inferred_rows_are_draft(name):
    marks = {b.rule_mark for b in _bars(name) if is_draft_row(b)}
    assert {"EZ", "VBC", "EFC", "EEH", "EEV"} <= marks


def test_verified_ol_box_rows_are_not_draft():
    rows = {b.rule_mark: b for b in _bars("OL Inlet")}
    for m in ("BM1", "BM2", "VB", "HLT", "HLB"):
        assert not is_draft_row(rows[m]), m


def test_templates_without_draft_work_have_no_draft_rows():
    for name in ("Box Culvert", "G2 Inlet", "Straight Headwall", "OS Inlet"):
        assert not [b.mark for b in _bars(name) if is_draft_row(b)], name


def test_approval_is_blocked_by_draft_rows_only():
    from api.main import _approval_blockers
    ol = _bars("OL Inlet")
    msg = _approval_blockers(ol)
    assert msg.startswith("Approval blocked: DRAFT row(s)")
    clean = [b for b in ol if not is_draft_row(b)]
    assert _approval_blockers(clean) == ""


def test_asa_release_refuses_draft_rows():
    from web.exporters import ReleaseWithheldError, make_release_xml
    t = TEMPLATE_REGISTRY["OL Inlet"]
    ol = _bars("OL Inlet")
    with pytest.raises(ReleaseWithheldError, match="DRAFT rows"):
        make_release_xml(ol, t.input_defaults(), t.name)
    xml = make_release_xml([b for b in ol if not is_draft_row(b)], t.input_defaults(), t.name)
    assert "ReleaseExchange" in xml or "<" in xml


def test_pdf_carries_the_not_for_fabrication_banner():
    pypdf = pytest.importorskip("pypdf")
    from web.pdf_gen import make_pdf
    t = TEMPLATE_REGISTRY["OL Inlet"]
    pdf = make_pdf(_bars("OL Inlet"), t.name, {"Project": "p"}, t.input_defaults(), t)
    text = pypdf.PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
    assert "NOT FOR FABRICATION" in text
