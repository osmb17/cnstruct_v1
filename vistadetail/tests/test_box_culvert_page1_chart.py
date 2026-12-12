"""Box culvert page-1 section chart (Dane 2026-06-08, backlog CL-31).

Page 1 of the PDF prints the D80/D81 row a detailer checks against the plan:
roof T1, wall T2, invert T3 and the b-bar B leg(s). The values come from the
same lookups the bar rules use, so the chart can never drift from the barlist.
"""
from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient

from api import db, history, main
from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.rules.box_culvert_rules import _D80, d80_section_summary
from vistadetail.engine.rules.double_box_culvert_rules import (
    _D81_TABLE, d81_section_summary)
from vistadetail.engine.templates import TEMPLATE_REGISTRY


def _defaults(name):
    return {f.name: f.default for f in TEMPLATE_REGISTRY[name].inputs}


def _params(name, **over):
    raw = {**_defaults(name), **over}
    return TEMPLATE_REGISTRY[name].parse_and_validate(raw)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    return TestClient(main.app)


def _page1_text(client, name, **over):
    from pypdf import PdfReader
    r = client.post("/api/export/pdf", json={
        "template": name, "inputs": {**_defaults(name), **over},
        "job_info": {"Project": "CL-31"}})
    assert r.status_code == 200, r.text
    return PdfReader(io.BytesIO(r.content)).pages[0].extract_text()


def test_d80_summary_is_the_table_row():
    p = _params("Box Culvert", span_ft="8", height_ft=6.0, max_earth_cover_ft="10")
    row = _D80[(8, 6, 10)]
    assert d80_section_summary(p) == [
        ("Roof T1", row["T1"]), ("Wall T2", row["T2"]),
        ("Invert T3", row["T3"]), ("B (b-bar leg)", row["B"])]


def test_d80_b_matches_the_barlist_b_bar_leg():
    """The chart's B is the leg the wall b-bars are actually cut to."""
    name = "Box Culvert"
    raw = {k: str(v) for k, v in _defaults(name).items()}
    bars = generate_barlist(TEMPLATE_REGISTRY[name], raw,
                            ReasoningLogger(sheet=None), call_ai=False)
    b_bar = next(b for b in bars if b.source_rule == "rule_bc_b_bars")
    b_chart = dict(d80_section_summary(_params(name)))["B (b-bar leg)"]
    assert b_chart in (b_bar.leg_a_in, b_bar.leg_b_in, b_bar.leg_d_in)


def test_d80_summary_follows_cover():
    """Max earth cover picks a different D80 row (10' vs 20')."""
    lo = dict(d80_section_summary(_params("Box Culvert", max_earth_cover_ft="10")))
    hi = dict(d80_section_summary(_params("Box Culvert", max_earth_cover_ft="20")))
    assert lo != hi


def test_d81_summary_has_both_b_legs():
    p = _params("Double Box Culvert")
    got = dict(d81_section_summary(p))
    row = _D81_TABLE[(int(p.span_ft), float(p.height_ft), int(p.max_earth_cover_ft))]
    assert got == {"Roof T1": row["T1"], "Wall T2": row["T2"],
                   "Invert T3": row["T3"], "B outer wall": row["B_in"],
                   "B center wall": row["Bm_in"]}


@pytest.mark.parametrize("name, labels", [
    ("Box Culvert", ["ROOF T1", "WALL T2", "INVERT T3", "B (B-BAR LEG)"]),
    ("Double Box Culvert", ["ROOF T1", "WALL T2", "INVERT T3",
                            "B OUTER WALL", "B CENTER WALL"]),
])
def test_pdf_page1_no_longer_prints_the_chart(client, name, labels):
    """The chart left page 1 with the rest of the dimensions section on
    2026-11-20 (Dane: everything between the title and the bar table; the
    owner applied it to every structure, this chart included). The lookups
    above still pin its values for the app and the bar rules."""
    head = _page1_text(client, name).partition("MARK")[0]
    for label in labels:
        assert label not in head, f"{name}: {label} still on page 1"


def test_other_templates_get_no_chart(client):
    assert "ROOF T1" not in _page1_text(client, "Straight Headwall")


def test_box_selection_popup_has_no_weight_row(client):
    """Dane 06-05 (CL-32): the D80 selection popup drops the weight row; the
    plan values a detailer picks by stay."""
    r = client.get("/api/standard-table/Box Culvert")
    assert r.status_code == 200, r.text
    table = r.json()["table"]
    keys = [row["key"] for row in table["rows"]]
    assert "lblf" not in keys and "Weight" not in [row["label"] for row in table["rows"]]
    assert keys == ["T1", "T2", "T3", "a", "b", "e", "B"]
    assert all("lblf" not in c["values"] for c in table["columns"])
