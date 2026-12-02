"""DRAFT / NEEDS ENGINEERING REVIEW gate (owner, 2026-11-08).

Rows whose review flag starts with "DRAFT" carry unverified engineering. The
app warns on screen and they cannot be approved, but an export prints and
releases them plainly: exporting is the detailer's approval (owner, 2026-12-02).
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


def test_asa_release_sends_draft_rows_like_any_other():
    from web.exporters import make_release_xml
    t = TEMPLATE_REGISTRY["OL Inlet"]
    ol = _bars("OL Inlet")
    assert any(is_draft_row(b) for b in ol)
    xml = make_release_xml(ol, t.input_defaults(), t.name)
    assert "ReleaseExchange" in xml and "DRAFT" not in xml


def test_asa_release_still_refuses_a_withheld_cut_length():
    from web.exporters import ReleaseWithheldError, make_release_xml
    t = TEMPLATE_REGISTRY["OL Inlet"]
    ol = _bars("OL Inlet")
    ol[0].length_in = 0.0                                    # a withheld cut length
    with pytest.raises(ReleaseWithheldError, match="cut length withheld"):
        make_release_xml(ol, t.input_defaults(), t.name)


def test_pdf_prints_draft_rows_without_warnings():
    pypdf = pytest.importorskip("pypdf")
    from web.pdf_gen import make_pdf
    t = TEMPLATE_REGISTRY["OL Inlet"]
    pdf = make_pdf(_bars("OL Inlet"), t.name, {"Project": "p"}, t.input_defaults(), t)
    text = "".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(pdf)).pages)
    assert "NOT FOR FABRICATION" not in text
    assert "(DRAFT)" not in text


def test_export_note_drops_the_draft_tag():
    from web.pdf_shopdrawings import export_note
    assert export_note('verts #5 @6" oc, straight (DRAFT)') == 'verts #5 @6" oc, straight'
    assert export_note("curb longitudinals (DRAFT)") == "curb longitudinals"
    assert export_note('floor Z-bar #5 @5" oc, end-on (DRAFT)') == 'floor Z-bar #5 @5" oc, end-on'
    assert export_note("Z-bar per engine, DRAFT") == "Z-bar per engine"
    assert export_note("horiz #5 @6oc") == "horiz #5 @6oc"
    from vistadetail.engine.schema import export_text
    assert export_text("2 total, same bar as the ring verticals - DRAFT") == "2 total, same bar as the ring verticals"
    assert export_text("T-section, top-down") == "T-section, top-down"
