"""
Phase 1A — persistent detailer-reviewed barlist state.

Engine result -> detailer-approved result -> export. Generate's immutable
`source` evidence is never touched; Review & Correct -> Done writes a separate
append-only `approved` record and points the saved structure (runs row) at it.
Reopening restores the approved rows only while they still belong to the
structure's current engine run, inputs and engine; otherwise the engine result
is shown with a reason, never old corrections silently re-applied.

Runs through the real API (TestClient) on an isolated SQLite store.
"""
from __future__ import annotations

import csv
import io

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from fastapi.testclient import TestClient  # noqa: E402

from api import classic_evidence, db, history, main  # noqa: E402

TEMPLATE = "G2 Expanded Inlet Top"
INPUTS = {"total_height_ft": "8'-0\""}
JOB = {"Project": "Demo 1A", "Job #": "9001", "Detailer": "Dane"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    return TestClient(main.app)


def _generate(client, inputs=INPUTS):
    r = client.post("/api/generate", json={"template": TEMPLATE, "inputs": inputs})
    assert r.status_code == 200, r.text
    return r.json()


def _autosave(client, run, inputs=INPUTS):
    """What the app does after every Generate."""
    r = client.post("/api/history", json={
        "template": TEMPLATE, "inputs": inputs, "job_info": JOB,
        "mark_count": run["mark_count"], "total_bars": run["total_bars"],
        "total_weight_lb": run["total_weight_lb"], "source_run_id": run["source_run_id"]})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _approve(client, run, bars, inputs=INPUTS, review_id=None, expect=200):
    r = client.post("/api/history/approve", json={
        "template": TEMPLATE, "inputs": inputs, "job_info": JOB, "bars": bars,
        "edited_by": "Dane", "source_run_id": run["source_run_id"],
        "source_input_revision": run["source_input_revision"], "review_id": review_id,
        "mark_count": run["mark_count"], "total_bars": run["total_bars"],
        "total_weight_lb": run["total_weight_lb"]})
    assert r.status_code == expect, r.text
    return r.json()


def _reopen(client, run_id):
    r = client.get(f"/api/history/{run_id}")
    assert r.status_code == 200, r.text
    return r.json()


def _bar(bars, mark):
    return next(b for b in bars if b["mark"] == mark)


def _engine_release_that_changes_g2(monkeypatch):
    """A new engine whose G2 barlist differs. A fingerprint change alone no
    longer invalidates: the approved run is re-made on the new engine and is
    only carried forward if identical (test_classic_revalidation.py)."""
    from vistadetail.engine import calculator
    real = calculator.generate_barlist

    def changed(template, params_raw, log, **kw):
        bars = real(template, params_raw, log, **kw)
        bars[0].qty += 1
        return bars
    monkeypatch.setattr(classic_evidence, "engine_version", lambda: "newer-engine")
    monkeypatch.setattr(calculator, "generate_barlist", changed)


@pytest.fixture()
def run(client):
    return _generate(client)


# ── A-D: what survives a save/reopen ─────────────────────────────────────────

def test_a_no_edits_reopens_engine_result_with_no_approval(client, run):
    rid = _autosave(client, run)
    saved = _reopen(client, rid)
    assert saved["approved"] is None
    assert saved["source_run_id"] == run["source_run_id"]
    assert saved["inputs"] == INPUTS


def test_b_edited_row_survives_exactly(client, run):
    rid = _autosave(client, run)
    bars = [dict(b) for b in run["bars"]]
    _bar(bars, "501")["qty"] = 57
    out = _approve(client, run, bars)
    assert out["id"] == rid                                   # same saved structure
    ap = _reopen(client, rid)["approved"]
    assert ap["status"] == "current"
    assert ap["rows"] == bars                                 # exactly what Dane approved
    assert ap["source_run_id"] == run["source_run_id"]
    assert ap["approved_by"] == "Dane"
    origin = {s["source_row_id"]: s["value_origin"] for s in
              classic_evidence.read(None, out["approved_id"], "approved")[0]["row_states"]}
    assert origin[_bar(bars, "501")["source_row_id"]] == "HUMAN_EDITED"
    assert origin[_bar(bars, "S500")["source_row_id"]] == "ENGINE_GENERATED"


def test_c_added_row_survives(client, run):
    rid = _autosave(client, run)
    added = {**run["bars"][0], "mark": "X1", "qty": 4, "source_row_id": None,
             "source_rule": "", "rule_mark": "", "review_flag": ""}
    bars = [dict(b) for b in run["bars"]] + [added]
    out = _approve(client, run, bars)
    rows = _reopen(client, rid)["approved"]["rows"]
    assert rows[-1]["mark"] == "X1" and rows[-1]["qty"] == 4
    states = classic_evidence.read(None, out["approved_id"], "approved")[0]["row_states"]
    assert states[-1]["value_origin"] == "HUMAN_ADDED"


def test_d_deleted_row_stays_deleted(client, run):
    rid = _autosave(client, run)
    gone = _bar(run["bars"], "S500")
    bars = [dict(b) for b in run["bars"] if b["mark"] != "S500"]
    out = _approve(client, run, bars)
    rows = _reopen(client, rid)["approved"]["rows"]
    assert "S500" not in [b["mark"] for b in rows]
    rec = classic_evidence.read(None, out["approved_id"], "approved")[0]
    assert rec["removed_source_row_ids"] == [gone["source_row_id"]]


# ── provenance: engine result and review history stay separate ──────────────

def test_engine_result_and_review_session_are_not_mutated(client, run):
    _autosave(client, run)
    review = client.post("/api/reviews", json={
        "session_key": f"classic:{run['source_run_id']}", "source_run_id": run["source_run_id"],
        "source": "classic", "template": TEMPLATE, "job_info": JOB, "inputs": INPUTS,
        "row_count": len(run["bars"]), "rows": [{"mark": "501", "status": "edited", "note": "",
            "original": {"qty": "50"}, "corrected": {"qty": "57"},
            "source_row_id": _bar(run["bars"], "501")["source_row_id"]}]}).json()["id"]
    before = client.get(f"/api/reviews/{review}").json()["rows"]
    bars = [dict(b) for b in run["bars"]]
    _bar(bars, "501")["qty"] = 57
    _approve(client, run, bars, review_id=review)
    [source] = classic_evidence.read(None, run["source_run_id"], "source")
    assert source["rows"][_bar(bars, "501")["source_row_id"]]["qty"] == 50   # engine untouched (Dane 2026-11-25 count)
    assert client.get(f"/api/reviews/{review}").json()["rows"] == before     # diffs untouched


# ── E: export of the restored rows ───────────────────────────────────────────

def test_e_export_of_restored_rows_equals_approved_rows(client, run):
    rid = _autosave(client, run)
    bars = [dict(b) for b in run["bars"] if b["mark"] != "S500"]
    _bar(bars, "501")["qty"] = 57
    _approve(client, run, bars)
    ap = _reopen(client, rid)["approved"]
    body = {"template": TEMPLATE, "inputs": INPUTS, "job_info": JOB, "bars": ap["rows"],
            "edited_by": "Dane", "source_run_id": ap["source_run_id"],
            "source_input_revision": ap["source_input_revision"]}
    pdf = client.post("/api/export/pdf", json=body)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    [export] = [e for e in classic_evidence.read(None, kind="export")
                if e.get("media_type") == "application/pdf"]
    exported = [(s["final_row"]["mark"], s["final_row"]["qty"]) for s in export["rows"]]
    assert exported == [(b["mark"], b["qty"]) for b in ap["rows"]]
    rows = list(csv.reader(io.StringIO(client.post("/api/export/csv", json=body).text)))
    qty = rows[0].index(next(h for h in rows[0] if h.lower().startswith("qty")))
    assert {r[0]: r[qty] for r in rows[1:] if r}["501"] == "57"


# ── G: regenerate supersedes; stale states are never presented as current ───

def test_g_regenerate_supersedes_approval_and_keeps_new_engine_run(client, run):
    rid = _autosave(client, run)
    bars = [dict(b) for b in run["bars"]]
    _bar(bars, "501")["qty"] = 57
    out = _approve(client, run, bars)
    again = _generate(client)                                 # same inputs, new engine run
    assert again["source_run_id"] != run["source_run_id"]
    _autosave(client, again)
    saved = _reopen(client, rid)
    assert saved["source_run_id"] == again["source_run_id"]   # new engine run is current
    assert saved["approved"]["status"] == "superseded"
    assert "rows" not in saved["approved"]                    # not presented as current
    assert classic_evidence.read(None, out["approved_id"], "approved")   # history kept
    assert classic_evidence.read(None, again["source_run_id"], "source")  # engine kept


def test_inputs_changed_is_not_restored(client, run):
    rid = _autosave(client, run)
    bars = [dict(b) for b in run["bars"]]
    _bar(bars, "501")["qty"] = 57
    _approve(client, run, bars)
    history.save_run(TEMPLATE, {"total_height_ft": "9'-0\""}, JOB, 1, 1, 1.0)   # no engine run id
    ap = _reopen(client, rid)["approved"]
    assert ap["status"] == "inputs_changed" and "rows" not in ap


def test_engine_change_is_not_restored(client, run, monkeypatch):
    rid = _autosave(client, run)
    bars = [dict(b) for b in run["bars"]]
    _bar(bars, "501")["qty"] = 57
    _approve(client, run, bars)
    _engine_release_that_changes_g2(monkeypatch)
    ap = _reopen(client, rid)["approved"]
    assert ap["status"] == "engine_changed" and "rows" not in ap


# ── H: the export guards apply to approval too, and still apply to export ───

def test_h_stale_inputs_and_engine_are_refused(client, run, monkeypatch):
    _autosave(client, run)
    bars = [dict(b) for b in run["bars"]]
    _approve(client, run, bars, inputs={"total_height_ft": "9'-0\""}, expect=422)   # stale inputs
    body = {"template": TEMPLATE, "inputs": {"total_height_ft": "9'-0\""}, "job_info": JOB,
            "bars": bars, "source_run_id": run["source_run_id"],
            "source_input_revision": run["source_input_revision"]}
    assert client.post("/api/export/pdf", json=body).status_code == 422
    _engine_release_that_changes_g2(monkeypatch)
    _approve(client, run, bars, expect=422)                                       # engine changed
    body["inputs"] = INPUTS
    assert client.post("/api/export/pdf", json=body).status_code == 422


def test_source_owned_fields_cannot_be_approved_over(client, run):
    _autosave(client, run)
    bars = [dict(b) for b in run["bars"]]
    bars[0]["rule_mark"] = "ZZ"
    _approve(client, run, bars, expect=422)


def test_legacy_saved_run_without_columns_still_opens(client, run):
    rid = history.save_run(TEMPLATE, INPUTS, JOB, 1, 1, 1.0)                     # old client
    saved = _reopen(client, rid)
    assert saved["approved"] is None and saved["source_run_id"] is None
