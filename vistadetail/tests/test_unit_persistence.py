"""
Classic Unit survives save, reopen, approve and duplicate (2026-11-07).

Unit is typed with the job next to Project and Job # and printed on every
export (header, filename). The stores used to keep only Project, Job # and
Detailer, so a reopened structure came back with a blank Unit and its exports
lost it. Runs through the real API (TestClient) on an isolated SQLite store;
the Neon statements are covered in test_db_sql_params.py (TestRunUnit).
"""
from __future__ import annotations

import sqlite3

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from fastapi.testclient import TestClient  # noqa: E402

from api import db, history, main  # noqa: E402

TEMPLATE = "Straight Headwall"
JOB = {"Project": "Ventura Blvd Storm Drain", "Job #": "VSD-2611", "Detailer": "QA",
       "Unit": "Unit 3"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def _generate(client, inputs=None):
    r = client.post("/api/generate", json={"template": TEMPLATE, "inputs": inputs or {}})
    assert r.status_code == 200, r.text
    return r.json()


def _save(client, run, job=JOB, run_id=None):
    body = {"template": TEMPLATE, "inputs": {}, "job_info": job,
            "mark_count": run["mark_count"], "total_bars": run["total_bars"],
            "total_weight_lb": run["total_weight_lb"], "source_run_id": run["source_run_id"]}
    if run_id is not None:
        body["run_id"] = run_id
    r = client.post("/api/history", json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _approve(client, run, job=JOB, run_id=None):
    body = {"template": TEMPLATE, "inputs": {}, "job_info": job, "bars": run["bars"],
            "edited_by": "QA", "source_run_id": run["source_run_id"],
            "source_input_revision": run["source_input_revision"],
            "mark_count": run["mark_count"], "total_bars": run["total_bars"],
            "total_weight_lb": run["total_weight_lb"]}
    if run_id is not None:
        body["run_id"] = run_id
    r = client.post("/api/history/approve", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _reopen(client, run_id):
    r = client.get(f"/api/history/{run_id}")
    assert r.status_code == 200, r.text
    return r.json()


def _listed(client, run_id):
    runs = client.get("/api/history").json()["runs"]
    return next(r for r in runs if r["id"] == run_id)


def test_save_then_reopen_returns_the_unit(client):
    rid = _save(client, _generate(client))
    assert _reopen(client, rid)["job_info"] == JOB
    assert _listed(client, rid)["unit"] == "Unit 3"


def test_resave_updates_the_unit_and_an_empty_unit_clears_it(client):
    run = _generate(client)
    rid = _save(client, run)
    assert _save(client, run, {**JOB, "Unit": "Unit 4"}) == rid      # same upsert key
    assert _reopen(client, rid)["job_info"]["Unit"] == "Unit 4"
    _save(client, run, {**JOB, "Unit": ""})
    assert _reopen(client, rid)["job_info"]["Unit"] == ""


def test_a_save_without_a_unit_key_keeps_the_stored_unit(client):
    run = _generate(client)
    rid = _save(client, run)
    no_unit = {k: v for k, v in JOB.items() if k != "Unit"}
    assert _save(client, run, no_unit) == rid
    assert _reopen(client, rid)["job_info"]["Unit"] == "Unit 3"


def test_unit_is_not_part_of_the_upsert_key(client):
    """Owner decision stands: (template, project, job #). A new Unit on the
    same job updates the saved structure, it does not add a second one."""
    run = _generate(client)
    rid = _save(client, run)
    _save(client, run, {**JOB, "Unit": "Unit 9"})
    assert [r["id"] for r in client.get("/api/history").json()["runs"]] == [rid]


def test_approve_keeps_the_unit(client):
    run = _generate(client)
    rid = _save(client, run)
    out = _approve(client, run, run_id=rid)
    assert out["id"] == rid
    reopened = _reopen(client, rid)
    assert reopened["approved"]["status"] == "current"
    assert reopened["job_info"]["Unit"] == "Unit 3"


def test_approve_writes_the_unit_it_was_sent(client):
    run = _generate(client)
    rid = _save(client, run, {**JOB, "Unit": ""})
    _approve(client, run, run_id=rid)
    assert _reopen(client, rid)["job_info"]["Unit"] == "Unit 3"


def test_duplicate_keeps_the_unit(client):
    rid = _save(client, _generate(client))
    r = client.post(f"/api/history/{rid}/duplicate")
    assert r.status_code == 200, r.text
    dup = r.json()["id"]
    assert dup != rid
    assert _reopen(client, dup)["job_info"]["Unit"] == "Unit 3"
    assert _listed(client, dup)["unit"] == "Unit 3"


def test_new_instance_save_stores_its_unit(client):
    run = _generate(client)
    rid = _save(client, run)
    body = {"template": TEMPLATE, "inputs": {}, "job_info": {**JOB, "Unit": "Unit 5"},
            "mark_count": run["mark_count"], "total_bars": run["total_bars"],
            "total_weight_lb": run["total_weight_lb"], "source_run_id": run["source_run_id"],
            "new_instance_from": rid}
    r = client.post("/api/history", json=body)
    assert r.status_code == 200, r.text
    assert _reopen(client, r.json()["id"])["job_info"]["Unit"] == "Unit 5"
    assert _reopen(client, rid)["job_info"]["Unit"] == "Unit 3"


def test_export_from_a_reopened_structure_carries_the_cleaned_unit(client):
    """Stored as typed; clean_unit still runs on output (header + filename)."""
    raw = "Unit 3\nBldg A"
    rid = _save(client, _generate(client), {**JOB, "Unit": raw})
    reopened = _reopen(client, rid)
    assert reopened["job_info"]["Unit"] == raw
    r = client.post("/api/export/xml", json={"template": TEMPLATE, "inputs": reopened["inputs"],
                                             "job_info": reopened["job_info"]})
    assert r.status_code == 200, r.text
    assert "VSD-2611_Unit_3_Bldg_A_" in r.headers["content-disposition"]
    assert "Unit 3 Bldg A" in r.text
    assert "Unit 3\nBldg A" not in r.text


def test_rows_saved_before_the_column_reopen_with_a_blank_unit(client, tmp_path):
    """An existing history.db gets the column on next use; old rows read ''."""
    path = tmp_path / "history.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE runs (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT,"
                     " template TEXT, project TEXT, job_number TEXT, detailer TEXT,"
                     " inputs_json TEXT, mark_count INTEGER, total_bars INTEGER,"
                     " total_weight_lb REAL)")
        conn.execute("INSERT INTO runs (created_at, template, project, job_number, detailer,"
                     " inputs_json, mark_count, total_bars, total_weight_lb)"
                     " VALUES ('2026-10-01 09:00', ?, 'Old job', '7', 'QA', '{}', 1, 1, 1.0)",
                     (TEMPLATE,))
    reopened = _reopen(client, 1)
    assert reopened["job_info"] == {"Project": "Old job", "Job #": "7", "Detailer": "QA",
                                    "Unit": ""}
    assert _listed(client, 1)["unit"] == ""
