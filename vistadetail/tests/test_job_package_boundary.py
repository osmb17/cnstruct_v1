"""
Whole-job export across the 99 -> 100 mark boundary (synthetic job only).

Structure 1 is a Straight Headwall whose approved barlist carries 104 extra
#4 bent rows and 104 extra #4 straight rows (added in Review & Correct), so
both #4 series pass 100 inside it. Structure 2 is a Junction Structure whose
engine #4 rows therefore get extended marks (41xx / S41xx) and are tagged on
its shop sheets. Checks the 499 -> 4100 transition, uniqueness, the S / bent
split, drawing tags against exported marks, and the audit mapping.
"""
from __future__ import annotations

import copy
import io
import json

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")
pypdf = pytest.importorskip("pypdf", reason="pypdf not installed")

from fastapi.testclient import TestClient  # noqa: E402

from api import classic_evidence, db, history, main  # noqa: E402
from vistadetail.engine.job_marks import decode_mark, verify_unambiguous  # noqa: E402

JOB = {"Project": "Synthetic Boundary", "Job #": "T-200", "Detailer": "QA"}
EXTRA = 104


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    return TestClient(main.app)


def _structure(client, template, extra_rows=0):
    r = client.post("/api/generate", json={"template": template, "inputs": {}})
    assert r.status_code == 200, r.text
    run = r.json()
    body = {"template": template, "inputs": {}, "job_info": JOB, "mark_count": run["mark_count"],
            "total_bars": run["total_bars"], "total_weight_lb": run["total_weight_lb"],
            "source_run_id": run["source_run_id"]}
    rid = client.post("/api/history", json=body).json()["id"]
    bars = copy.deepcopy(run["bars"])
    if extra_rows:
        bent = next(b for b in bars if b["size"] == "#4" and b["shape"] != "Str")
        straight = next(b for b in bars if b["size"] == "#4" and b["shape"] == "Str")
        for n in range(extra_rows):
            for proto, tag in ((bent, "B"), (straight, "T")):
                row = copy.deepcopy(proto)
                # As Review & Correct's "+ Add bar" builds them: no engine
                # identity, so no rule to hang a drawing tag on.
                row.pop("source_row_id", None)
                row["source_rule"], row["rule_mark"] = "", ""
                row["mark"], row["qty"] = f"{tag}{n}", 1
                bars.append(row)
    bars = [b for b in bars if not str(b.get("review_flag") or "").lstrip().upper().startswith("DRAFT")]   # DRAFT rows struck (DRAFT gate)
    r = client.post("/api/history/approve", json={
        **body, "bars": bars, "edited_by": "QA", "source_input_revision": run["source_input_revision"]})
    assert r.status_code == 200, r.text
    return rid


@pytest.fixture()
def job(client):
    return [_structure(client, "Straight Headwall", EXTRA), _structure(client, "Junction Structure")]


def _body(order):
    return {"project": JOB["Project"], "job_number": JOB["Job #"], "run_ids": order}


def test_numbering_crosses_100_without_collisions(client, job):
    package = main._build_job_package(main.JobPackageRequest(**_body(job)), None)
    bars = [b for s in package.structures for b in s.bars]
    marks = [b.mark for b in bars]
    assert len(bars) > 2 * EXTRA
    assert len(marks) == len(set(marks))
    verify_unambiguous(marks)

    # Each mark decodes to exactly its bar's size and straight/bent series.
    for b in bars:
        (slot,) = decode_mark(b.mark)
        straight, size, _n = slot
        assert straight == (b.shape == "Str") == b.mark.startswith("S"), b
        assert f"#{size}" == b.size

    # Exact transition, bent and straight, in issue order.
    bent4 = [b.mark for b in bars if b.size == "#4" and b.shape != "Str"]
    str4 = [b.mark for b in bars if b.size == "#4" and b.shape == "Str"]
    assert bent4[:100] == [str(400 + n) for n in range(100)]
    assert bent4[99:101] == ["499", "4100"]
    assert str4[99:101] == ["S499", "S4100"]
    assert all(m == f"4{n}" for n, m in enumerate(bent4) if n >= 100)
    assert all(m == f"S4{n}" for n, m in enumerate(str4) if n >= 100)
    # 4100 never collides with the #5 / #41 space, and the second structure
    # continues the series rather than restarting.
    js = package.structures[1]
    assert all(len(b.mark.lstrip("S")) == 4 for b in js.bars if b.size == "#4")
    assert not {"500", "S500"} & {b.mark for b in package.structures[0].bars if b.size == "#4"}


def test_tags_audit_and_pdf_agree_past_100(client, job, monkeypatch):
    import web.pdf_shopdrawings as shop
    tagged = []
    real = shop.TaggedDiagram

    class Spy(real):
        def __init__(self, png, zones, tags, *a, **k):
            tagged.extend(bar for _zone, bar, _note in tags)
            super().__init__(png, zones, tags, *a, **k)

    monkeypatch.setattr(shop, "TaggedDiagram", Spy)
    approved_before = sorted(json.dumps(r, sort_keys=True) for r in classic_evidence.read(None, kind="approved"))
    r = client.post("/api/export/job-pdf", json=_body(job))
    assert r.status_code == 200, r.text

    package = main._build_job_package(main.JobPackageRequest(**_body(job)), None)
    expected = {(b.source_run_id, b.source_row_id): b.mark
                for s in package.structures for b in s.bars if b.source_row_id}
    assert tagged
    for b in tagged:
        assert b.mark == expected[(b.source_run_id, b.source_row_id)]
    extended = [b.mark for b in tagged if len(b.mark.lstrip("S")) >= 4 and b.size == "#4"]
    assert extended, "the second structure's #4 tags should carry 41xx marks"

    # Audit: one mapping per exported row, in order, original -> exported.
    (rec,) = classic_evidence.read(None, r.headers["X-CNSTRUCT-Evidence-ID"], "job_export")
    for s in package.structures:
        rows = [m for m in rec["mark_map"] if m["structure_instance_id"] == s.structure_instance_id]
        assert [m["row_index"] for m in rows] == list(range(len(s.bars)))
        assert [m["exported_mark"] for m in rows] == [b.mark for b in s.bars]
        assert [m["original_mark"] for m in rows] == s.original_marks
        assert [m["source_row_id"] for m in rows] == [b.source_row_id for b in s.bars]
    hw = package.structures[0]
    by_original = {m["original_mark"]: m["exported_mark"] for m in rec["mark_map"]
                   if m["structure_instance_id"] == hw.structure_instance_id}
    assert by_original["B103"].startswith("4") and by_original["T103"].startswith("S4")
    assert len(rec["mark_map"]) == len({m["exported_mark"] for m in rec["mark_map"]})

    text = "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(r.content)).pages)
    for m in ("499", "4100", "S499", "S4100", *extended[:3]):
        assert m in text, m
    # Approved records are untouched by export.
    assert sorted(json.dumps(x, sort_keys=True) for x in classic_evidence.read(None, kind="approved")) == approved_before
