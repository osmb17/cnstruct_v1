"""
CL-54: GO and OL Inlet rows carried review_flag=None.

`BarRow.review_flag` is text ("" = nothing to review). The GO horizontals
(GDO-only flag) and the OL box bars (verified OL, no plan-derived flag) wrote
None instead of "", and the strict row parser behind approve and validated
export refuses non-text, so both templates returned 422 at their defaults.

These tests pin the contract at both ends: the engine never emits a non-text
text field for any registered template, and every template's default run can
be approved, reopened and exported through the real API with its warnings
intact.
"""
from __future__ import annotations

import csv
import io

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from fastapi.testclient import TestClient  # noqa: E402

from api import classic_evidence, db, history, main  # noqa: E402
from vistadetail.engine.calculator import generate_barlist  # noqa: E402
from vistadetail.engine.reasoning_logger import ReasoningLogger  # noqa: E402
from vistadetail.engine.templates import TEMPLATE_REGISTRY  # noqa: E402

# Every BarRow field the approve/export parser requires to be text.
TEXT_FIELDS = ("mark", "size", "shape", "bend_type", "notes", "ref",
               "review_flag", "source_rule", "rule_mark")
JOB = {"Project": "CL-54", "Job #": "54", "Detailer": "Dane"}


def _defaults(template):
    return {f.name: f.default for f in template.inputs}


def _variants(template):
    """Defaults, then each non-default choice of each choice field."""
    base = _defaults(template)
    yield base
    for f in template.inputs:
        for choice in f.choices or []:
            if choice != f.default:
                yield {**base, f.name: choice}


@pytest.mark.parametrize("name", sorted(TEMPLATE_REGISTRY))
def test_engine_rows_have_text_fields_for_every_choice(name):
    template = TEMPLATE_REGISTRY[name]
    for inputs in _variants(template):
        params = main._build_params(template, inputs)
        bars = generate_barlist(template, params, ReasoningLogger(None), call_ai=False)
        bad = [(b.mark, f) for b in bars for f in TEXT_FIELDS if not isinstance(getattr(b, f), str)]
        assert not bad, f"{name} {inputs}: non-text fields {bad}"


def test_go_and_ol_absent_flags_are_empty_and_real_flags_stay():
    """The fix only turns 'no flag' into ''; real warnings are untouched."""
    def flags(name):
        t = TEMPLATE_REGISTRY[name]
        bars = generate_barlist(t, main._build_params(t, _defaults(t)), ReasoningLogger(None), call_ai=False)
        return {b.mark: b.review_flag for b in bars}

    go, gdo, ol, gol = flags("GO Inlet"), flags("GDO Inlet"), flags("OL Inlet"), flags("GOL Inlet")
    assert go["401"] == go["402"] == ""                       # GO: no GDO note
    assert gdo["401"] and gdo["402"]                          # GDO keeps its note
    # OL's own 6 flags kept, plus the Type 16 floor Z-bar (flagged pending Dane)
    # and the four DRAFT marks (owner 2026-11-08), every one flagged
    assert sum(1 for f in ol.values() if f) == 11
    assert all(f == "" for m, f in ol.items() if m in {"S500", "S501", "500", "501", "401", "402"})
    assert all(gol.values())                                  # GOL stays plan-derived


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    return TestClient(main.app)


@pytest.mark.parametrize("name", sorted(TEMPLATE_REGISTRY))
def test_default_run_approves_reopens_and_exports(client, name):
    inputs = _defaults(TEMPLATE_REGISTRY[name])
    run = client.post("/api/generate", json={"template": name, "inputs": inputs})
    assert run.status_code == 200, run.text
    run = run.json()
    rid = client.post("/api/history", json={
        "template": name, "inputs": inputs, "job_info": JOB,
        "mark_count": run["mark_count"], "total_bars": run["total_bars"],
        "total_weight_lb": run["total_weight_lb"], "source_run_id": run["source_run_id"]}).json()["id"]
    body = {"template": name, "inputs": inputs, "job_info": JOB, "bars": run["bars"],
            "edited_by": "Dane", "source_run_id": run["source_run_id"],
            "source_input_revision": run["source_input_revision"]}

    exported = client.post("/api/export/csv", json=body)
    assert exported.status_code == 200, exported.text
    if any(str(b.get("review_flag") or "").lstrip().upper().startswith("DRAFT") for b in run["bars"]):
        blocked = client.post("/api/history/approve", json={
            **body, "review_id": None, "mark_count": run["mark_count"],
            "total_bars": run["total_bars"], "total_weight_lb": run["total_weight_lb"]})
        assert blocked.status_code == 422 and "DRAFT" in blocked.text, blocked.text
        return
    approved = client.post("/api/history/approve", json={
        **body, "review_id": None, "mark_count": run["mark_count"],
        "total_bars": run["total_bars"], "total_weight_lb": run["total_weight_lb"]})
    assert approved.status_code == 200, approved.text

    ap = client.get(f"/api/history/{rid}").json()["approved"]
    assert ap["status"] == "current"
    keep = ("mark", "size", "qty", "length_in", "shape", "bend_type", "legs", "notes", "review_flag")
    assert [{k: b[k] for k in keep} for b in ap["rows"]] == [{k: b[k] for k in keep} for b in run["bars"]]

    # Approving an unchanged run records no corrections: nothing was "edited".
    assert not [c for c in classic_evidence.read(None, kind="correction")
                if c["source_run_id"] == run["source_run_id"]]

    again = client.post("/api/export/csv", json={**body, "bars": ap["rows"],
                        "source_run_id": ap["source_run_id"],
                        "source_input_revision": ap["source_input_revision"]})
    assert again.status_code == 200, again.text
    rows = list(csv.reader(io.StringIO(again.text)))
    assert len([r for r in rows[1:] if r]) >= len(run["bars"])


def test_client_still_cannot_clear_an_engine_flag(client):
    """The flag stays source-owned: '' from the client never wipes a warning."""
    name = "GDO Inlet"
    inputs = _defaults(TEMPLATE_REGISTRY[name])
    run = client.post("/api/generate", json={"template": name, "inputs": inputs}).json()
    bars = [dict(b) for b in run["bars"]]
    flagged = next(b for b in bars if b["review_flag"])
    flagged["review_flag"] = ""
    r = client.post("/api/export/csv", json={
        "template": name, "inputs": inputs, "job_info": JOB, "bars": bars,
        "edited_by": "Dane", "source_run_id": run["source_run_id"],
        "source_input_revision": run["source_input_revision"]})
    assert r.status_code == 422 and "source-owned" in r.text
