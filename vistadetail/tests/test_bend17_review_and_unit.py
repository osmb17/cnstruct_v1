"""Follow-ups to bend type 17 + Unit (2026-10-24).

* U-bars the type 17 relabel leaves alone on purpose get a review reason,
  never a guessed bend type: mixed tails (one under 1'-0", one at or over)
  and the G Inlet G4/G6 wall U-bars whose second tail is written in C.
* Flags only: every template's marks, sizes, quantities, cut lengths, shapes,
  bend types, legs, notes and weight match a run with the flags switched off.
* Unit prints as one readable line in PDF, XLSX, plain XML and aSa; a control
  character no longer breaks the XLSX / XML / aSa writers.
"""
from __future__ import annotations

import contextlib
import io
import os
import xml.etree.ElementTree as ET

import pytest

from vistadetail.engine import calculator
from vistadetail.engine import bend_types as bt
from vistadetail.engine.bend_types import MIXED_TAIL_REVIEW, dane_bend_type_review
from vistadetail.engine.calculator import barlist_total_weight_lb, generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow
from vistadetail.engine.templates import TEMPLATE_REGISTRY, alias_seed_inputs, resolve_template
from web.job_meta import clean_unit, export_job_info


def _u(**kw) -> BarRow:
    base = dict(mark="X", size="#4", qty=1, length_in=50.0, shape="U", bend_type="2")
    base.update(kw)
    return BarRow(**base)


def _rows(name: str, **inputs) -> list[BarRow]:
    tpl = resolve_template(name)
    raw = alias_seed_inputs(name, dict(tpl.input_defaults(), **inputs))
    with contextlib.redirect_stdout(io.StringIO()):
        return generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)


# ── the review reasons ──────────────────────────────────────────────────────

@pytest.mark.parametrize("a,g", [(36.0, 6.0), (6.0, 36.0), (11.99, 12.0), (12.0, 11.0)])
def test_mixed_tail_u_is_flagged(a, g):
    assert dane_bend_type_review(_u(leg_a_in=a, leg_b_in=6.0, leg_g_in=g)) == MIXED_TAIL_REVIEW


@pytest.mark.parametrize("a,g", [(6.0, 6.0), (11.0, 8.0), (12.0, 12.0), (24.0, 40.0)])
def test_both_short_or_both_long_is_not_flagged(a, g):
    """Both short stays type 2 per Dane; both long is relabelled to 17."""
    assert dane_bend_type_review(_u(leg_a_in=a, leg_b_in=30.0, leg_g_in=g)) is None


def test_untyped_mixed_u_is_flagged_too():
    assert dane_bend_type_review(_u(bend_type="", leg_a_in=36.0, leg_b_in=6.0, leg_g_in=6.0)) \
        == MIXED_TAIL_REVIEW


def test_abc_u_is_flagged_and_names_the_length_convention_only_when_true():
    flat = dane_bend_type_review(_u(bend_type="", leg_a_in=12.0, leg_b_in=29.75, leg_c_in=12.0,
                                    length_in=53.75))
    assert "column C" in flat and "no bend deduction" in flat
    deducted = dane_bend_type_review(_u(bend_type="", leg_a_in=12.0, leg_b_in=29.75, leg_c_in=12.0,
                                        length_in=51.75))
    assert "column C" in deducted and "deduction" not in deducted


@pytest.mark.parametrize("kw", [
    dict(bend_type="17", leg_b_in=12.0, leg_c_in=30.0, leg_d_in=12.0),            # already 17
    dict(shape="L", bend_type="1", leg_a_in=81.0, leg_b_in=12.0),                  # L-bar
    dict(shape="L", bend_type="8", leg_a_in=24.0, leg_b_in=24.0),                  # type 8 L
    dict(shape="C", bend_type="1", leg_a_in=8.0, leg_b_in=107.0, leg_j_in=6.0),    # hooked type 1
    dict(bend_type="2", leg_a_in=6.0, leg_b_in=6.0, leg_g_in=36.0, leg_j_in=3.0),  # not a plain U
    dict(shape="Str", bend_type="", leg_a_in=None),
])
def test_other_bars_get_no_reason(kw):
    assert dane_bend_type_review(_u(**kw)) is None


# ── what the engine does with them ──────────────────────────────────────────

@pytest.mark.parametrize("inlet,size,marks,bodies", [
    ("G4", "#5", ("500", "501"), (29.75, 42.0)),
    ("G6", "#4", ("400", "401"), (29.75, 42.0)),
])
def test_g4_g6_wall_u_bars_are_type_17_with_the_bend_deduction(inlet, size, marks, bodies):
    """Dane 2026-11-25 (G4): "type 17 for one foot and above" -- the G4/G6
    wall U-bars deduct their bends like G1 and relabel to 17 (B/D = 1'-0"
    tails, C = body).  They used to stay off 17 with the tail in column C."""
    from vistadetail.engine.hooks import bend_reduce
    by_mark = {b.mark: b for b in _rows("G Inlet", inlet_type=inlet)}
    for m, body in zip(marks, bodies):
        b = by_mark[m]
        assert (b.size, b.shape, b.bend_type) == (size, "U", "17")
        assert (b.leg_b_in, b.leg_c_in, b.leg_d_in) == (12.0, body, 12.0)
        assert b.length_in == pytest.approx(body + 24.0 - bend_reduce("shape_2", size))
        assert "column C" not in (b.review_flag or "")


def test_g1_wall_u_bars_still_relabel_to_17_unflagged():
    by_mark = {b.mark: b for b in _rows("G Inlet", inlet_type="G1")}
    b = by_mark["400"]
    assert (b.bend_type, b.leg_b_in, b.leg_c_in, b.leg_d_in, b.length_in) == ("17", 12.0, 30.0, 12.0, 52.0)
    assert "column C" not in (b.review_flag or "") and MIXED_TAIL_REVIEW not in (b.review_flag or "")


def test_gt1_curb_u_is_flagged_and_stays_type_2():
    curb = next(b for b in _rows("GT1 Inlet") if b.source_rule == "rule_gt1_curb")
    assert (curb.bend_type, curb.leg_a_in, curb.leg_b_in, curb.leg_g_in) == ("2", 36.0, 6.0, 6.0)
    assert MIXED_TAIL_REVIEW in curb.review_flag


def test_flag_is_added_once_and_keeps_existing_reasons():
    b = _u(leg_a_in=36.0, leg_b_in=6.0, leg_g_in=6.0, review_flag="earlier reason")
    calculator._apply_dane_bend_types([b], ReasoningLogger(sheet=None))
    calculator._apply_dane_bend_types([b], ReasoningLogger(sheet=None))
    assert b.review_flag == f"earlier reason | {MIXED_TAIL_REVIEW}"


# ── nothing but the flag moves, in any template ────────────────────────────

def _cases():
    for name, tpl in TEMPLATE_REGISTRY.items():
        base = tpl.input_defaults()
        yield name, base
        for f in tpl.inputs:
            for choice in (f.choices or [])[:6]:
                if str(base.get(f.name)) != choice:
                    yield name, dict(base, **{f.name: choice})


_FIELDS = ("mark", "size", "qty", "length_in", "shape", "bend_type", "leg_a_in", "leg_b_in",
           "leg_c_in", "leg_d_in", "leg_e_in", "leg_f_in", "leg_g_in", "leg_j_in", "leg_k_in",
           "leg_o_in", "leg_r_in", "notes", "source_rule")


def _run(name, raw):
    tpl = TEMPLATE_REGISTRY[name]
    with contextlib.redirect_stdout(io.StringIO()):
        return generate_barlist(tpl, dict(raw), ReasoningLogger(sheet=None), call_ai=False)


def test_every_template_identical_apart_from_the_new_flags(monkeypatch):
    with_flags = []
    for name, raw in _cases():
        try:
            with_flags.append((name, raw, _run(name, raw)))
        except Exception:                                   # invalid choice combos
            with_flags.append((name, raw, None))
    monkeypatch.setattr(calculator, "dane_bend_type_review", lambda bar: None)
    flagged_rows = 0
    for name, raw, bars in with_flags:
        if bars is None:
            continue
        plain = _run(name, raw)
        assert len(bars) == len(plain), name
        assert barlist_total_weight_lb(bars) == barlist_total_weight_lb(plain), name
        for b, p in zip(bars, plain):
            assert tuple(getattr(b, k) for k in _FIELDS) == tuple(getattr(p, k) for k in _FIELDS), (name, b.mark)
            if b.review_flag != p.review_flag:
                assert b.review_flag.startswith(p.review_flag or "")
                flagged_rows += 1
    assert flagged_rows > 0


# ── Unit text ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw,want", [
    ("Unit 3", "Unit 3"),
    ("  Unit\r\n3\tBldg  A ", "Unit 3 Bldg A"),
    ("Pier #4 / Bldg-A (East), Lvl 2: \"N\" & 'S'", "Pier #4 / Bldg-A (East), Lvl 2: \"N\" & 'S'"),
    ("Café 2", "Café 2"),
    ("Café 2", "Café 2"),                 # decomposed accent -> composed
    ("x\x07y\x00z\x7f\x85w", "x y z w"),
    ("a b c", "a b c"),
    ("\r\n\t", ""),
    (None, ""),
])
def test_clean_unit(raw, want):
    assert clean_unit(raw) == want


def test_export_job_info_only_touches_unit():
    ji = {"Project": " Hwy 99 ", "Job #": "7788", "Unit": "U\n3"}
    out = export_job_info(ji)
    assert out == {"Project": " Hwy 99 ", "Job #": "7788", "Unit": "U 3"}
    assert ji["Unit"] == "U\n3"                                   # caller's dict untouched
    assert "Unit" not in export_job_info({"Project": "P"})


@pytest.fixture(scope="module")
def client():
    os.environ.pop("CLERK_DOMAIN", None)
    from fastapi.testclient import TestClient
    from api.main import app
    return TestClient(app)


DIRTY = "Unit 3\x07\r\nBldg\tA"


def _export(client, fmt, unit=DIRTY, **ji):
    r = client.post(f"/api/export/{fmt}", json={"template": "G Inlet", "inputs": {},
                                                 "job_info": {"Project": "Hwy 99", "Job #": "7788",
                                                              "Unit": unit, **ji}})
    assert r.status_code == 200, (fmt, r.text[:200])
    return r


def test_pdf_header_and_shop_subtitle_print_one_line(client):
    from pypdf import PdfReader
    pdf = PdfReader(io.BytesIO(_export(client, "pdf").content))
    first = pdf.pages[0].extract_text()
    assert "Unit 3 Bldg A" in first
    assert any("Hwy 99  ·  Unit 3 Bldg A  ·  7788" in p.extract_text() for p in pdf.pages[1:])


def test_xlsx_writes_the_clean_unit(client):
    import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(_export(client, "xlsx").content)).active
    cells = [c.value for row in ws.iter_rows(min_row=1, max_row=3) for c in row]
    assert "Unit 3 Bldg A" in cells and "Hwy 99" in cells and "7788" in cells


def test_plain_xml_is_well_formed_with_the_clean_unit(client):
    job = ET.fromstring(_export(client, "xml").content).find("job")
    assert job.get("unit") == "Unit 3 Bldg A" and job.get("project") == "Hwy 99"


def _asa(content: bytes) -> ET.Element:
    return ET.fromstring(content.decode().replace(' xmlns="http://www.rebarsoftware.com/xml"', "").encode())


def test_asa_structure_is_the_clean_unit_and_numbers_are_untouched(client):
    dirty = _asa(_export(client, "xml-asa").content)
    plain = _asa(_export(client, "xml-asa", unit="Unit 3 Bldg A").content)
    assert dirty.findtext(".//Structure") == "Unit 3 Bldg A"
    for tag in ("JobID", "Description", "BarWgt", "TotalWgt"):
        assert dirty.findtext(f".//{tag}") == plain.findtext(f".//{tag}")
    assert [ET.tostring(i) for i in dirty.iter("Item")] == [ET.tostring(i) for i in plain.iter("Item")]


def test_an_explicit_structure_still_wins_over_unit(client):
    root = _asa(_export(client, "xml-asa", Structure="S-12").content)
    assert root.findtext(".//Structure") == "S-12"


def test_unit_that_cleans_to_nothing_is_left_out(client):
    from pypdf import PdfReader
    import re
    first = PdfReader(io.BytesIO(_export(client, "pdf", unit="\r\n").content)).pages[0].extract_text()
    assert not re.search(r"\bUnit\b", first)                       # no empty "Unit" label
    assert "Job # 7788" in first
    assert _asa(_export(client, "xml-asa", unit="\r\n").content).findtext(".//Structure") in (None, "")
    assert _export(client, "pdf", unit="\r\n").headers["content-disposition"].endswith('7788_G_Inlet.pdf"')


def test_filename_pattern_is_unchanged(client):
    assert _export(client, "pdf", unit="Unit 3").headers["content-disposition"] \
        == 'attachment; filename="7788_Unit_3_G_Inlet.pdf"'
