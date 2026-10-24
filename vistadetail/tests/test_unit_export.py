"""Unit on the exports: job_info["Unit"] sits beside Project and Job #.

PDF header and shop-sheet subtitle read Project · Unit · Job #; every export
is named <Job#>_<Unit>_<Template>.<ext>, leaving out an empty part and keeping
the old <Template>_barlist.<ext> when neither is given.
"""
from __future__ import annotations

import io
import xml.etree.ElementTree as ET

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")
pypdf = pytest.importorskip("pypdf", reason="pypdf not installed")

from fastapi.testclient import TestClient  # noqa: E402

from api import db, history, main  # noqa: E402
from api.main import _safe_filename  # noqa: E402

JOB = {"Project": "Hwy 99", "Unit": "Unit 3", "Job #": "1679817", "Detailer": "QA"}


@pytest.mark.parametrize("ji,ext,suffix,want", [
    ({"Job #": "1679817", "Unit": "Unit 3"}, "pdf", "barlist", "1679817_Unit_3_G2_Inlet.pdf"),
    ({"Job #": "1679817", "Unit": ""}, "pdf", "barlist", "1679817_G2_Inlet.pdf"),
    ({"Unit": "G2-1"}, "xlsx", "barlist", "G2-1_G2_Inlet.xlsx"),
    ({}, "csv", "barlist", "G2_Inlet_barlist.csv"),
    (None, "pdf", "barlist", "G2_Inlet_barlist.pdf"),
    ({}, "csv", "cutplan", "G2_Inlet_cutplan.csv"),
    ({"Job #": "SM3274"}, "xml", "asa_release", "SM3274_G2_Inlet_asa_release.xml"),
    ({"Job #": '12/34"\r\n', "Unit": "A\\B"}, "pdf", "barlist", "12_34_A_B_G2_Inlet.pdf"),
])
def test_filename(ji, ext, suffix, want):
    assert _safe_filename("G2 Inlet", ext, ji, suffix=suffix) == want


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def _export(client, fmt, job_info):
    r = client.post(f"/api/export/{fmt}",
                    json={"template": "G Inlet", "inputs": {}, "job_info": job_info, "call_ai": False})
    assert r.status_code == 200, r.text
    return r


def _disposition_name(r) -> str:
    return r.headers["content-disposition"].split('filename="', 1)[1].rstrip('"')


def test_pdf_header_and_shop_subtitle_carry_unit(client):
    r = _export(client, "pdf", JOB)
    assert _disposition_name(r) == "1679817_Unit_3_G_Inlet.pdf"
    pages = [p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(r.content)).pages]
    assert "Unit" in pages[0] and "Unit 3" in pages[0]
    # Shop sheets: Template · Project · Unit · Job #
    assert any("Hwy 99  ·  Unit 3  ·  1679817" in t for t in pages[1:]), "shop subtitle"


def test_pdf_without_unit_keeps_old_header_and_name(client):
    r = _export(client, "pdf", {"Project": "Hwy 99"})
    assert _disposition_name(r) == "G_Inlet_barlist.pdf"
    first = pypdf.PdfReader(io.BytesIO(r.content)).pages[0].extract_text() or ""
    assert "Unit" not in first


@pytest.mark.parametrize("fmt,want", [
    ("csv", "1679817_Unit_3_G_Inlet.csv"),
    ("xlsx", "1679817_Unit_3_G_Inlet.xlsx"),
    ("xml", "1679817_Unit_3_G_Inlet.xml"),
    ("xml-asa", "1679817_Unit_3_G_Inlet_asa_release.xml"),
])
def test_other_exports_named_by_job_and_unit(client, fmt, want):
    assert _disposition_name(_export(client, fmt, JOB)) == want


def test_xml_xlsx_and_asa_carry_unit(client):
    import openpyxl

    root = ET.fromstring(_export(client, "xml", JOB).content)
    assert root.find("job").get("unit") == "Unit 3"

    ws = openpyxl.load_workbook(io.BytesIO(_export(client, "xlsx", JOB).content)).active
    cells = [c.value for row in ws.iter_rows(min_row=1, max_row=3) for c in row]
    assert "Unit" in cells and "Unit 3" in cells

    asa = ET.fromstring(_export(client, "xml-asa", JOB).content)
    ns = {"a": "http://www.rebarsoftware.com/xml"}
    assert asa.findtext(".//a:Structure", namespaces=ns) == "Unit 3"
