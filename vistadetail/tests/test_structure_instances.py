"""
Stage A of the whole-job export: stable structure-instance identity.

* Rows saved before the feature get a deterministic instance id; nothing is
  merged, moved or duplicated, and the legacy (template, project, job #)
  upsert behaves exactly as before.
* A job can hold several instances of one template, but only by an explicit
  "add another instance"; saves then target the instance the workspace came
  from, and an ambiguous save is refused (409), never guessed.
* Labels / bid item / sub code are display data: editing them never touches
  inputs, approval or identity.

Runs through the real API on an isolated SQLite store; Postgres statements are
covered by test_db_sql_params.py.
"""
from __future__ import annotations

import sqlite3

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from fastapi.testclient import TestClient  # noqa: E402

from api import db, history, main  # noqa: E402

TEMPLATE = "Straight Headwall"
JOB = {"Project": "Synthetic Job A", "Job #": "T-100", "Detailer": "QA"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    return TestClient(main.app)


def _generate(client, inputs=None, template=TEMPLATE):
    r = client.post("/api/generate", json={"template": template, "inputs": inputs or {}})
    assert r.status_code == 200, r.text
    return r.json()


def _save(client, run, inputs=None, run_id=None, template=TEMPLATE, job=JOB, expect=200):
    body = {"template": template, "inputs": inputs or {}, "job_info": job,
            "mark_count": run["mark_count"], "total_bars": run["total_bars"],
            "total_weight_lb": run["total_weight_lb"], "source_run_id": run["source_run_id"]}
    if run_id is not None:
        body["run_id"] = run_id
    r = client.post("/api/history", json=body)
    assert r.status_code == expect, r.text
    return r.json().get("id")


def _approve(client, run, run_id=None, inputs=None, expect=200):
    body = {"template": TEMPLATE, "inputs": inputs or {}, "job_info": JOB, "bars": run["bars"],
            "edited_by": "QA", "source_run_id": run["source_run_id"],
            "source_input_revision": run["source_input_revision"],
            "mark_count": run["mark_count"], "total_bars": run["total_bars"],
            "total_weight_lb": run["total_weight_lb"]}
    if run_id is not None:
        body["run_id"] = run_id
    r = client.post("/api/history/approve", json=body)
    assert r.status_code == expect, r.text
    return r.json()


def _rows(tmp_path):
    with sqlite3.connect(tmp_path / "history.db") as conn:
        return conn.execute("SELECT id, template, project, job_number, structure_instance_id, "
                            "duplicated_from, approved_id FROM runs ORDER BY id").fetchall()


def test_legacy_rows_get_deterministic_ids_and_are_not_merged(tmp_path, monkeypatch):
    path = tmp_path / "history.db"
    monkeypatch.setattr(history, "_DB_PATH", path)
    # A pre-feature store: the old runs columns only, two rows that share a key
    # through a retired alias (exactly what the legacy upsert tolerated).
    with sqlite3.connect(path) as conn:
        conn.execute("""CREATE TABLE runs (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT,
            template TEXT, project TEXT, job_number TEXT, detailer TEXT, inputs_json TEXT,
            mark_count INTEGER, total_bars INTEGER, total_weight_lb REAL,
            source_run_id TEXT, approved_id TEXT)""")
        for tpl in ("Wingwall", "Box Culvert Wingwall"):
            conn.execute("INSERT INTO runs (created_at, template, project, job_number, detailer, "
                         "inputs_json, mark_count, total_bars, total_weight_lb) "
                         "VALUES ('2026-01-01 00:00', ?, 'Old', '1', 'D', '{}', 1, 1, 1.0)", (tpl,))
    runs = history.list_runs()
    assert sorted(r["structure_instance_id"] for r in runs) == ["si-legacy-1", "si-legacy-2"]
    history.list_runs()                                     # re-running the backfill is a no-op
    assert sorted(r["structure_instance_id"] for r in history.list_runs()) == ["si-legacy-1", "si-legacy-2"]
    # The legacy upsert still updates the newest match, exactly as before.
    rid = history.save_run("Box Culvert Wingwall", {"x": 1}, {"Project": "Old", "Job #": "1"}, 1, 1, 1.0,
                           match_templates=["Box Culvert Wingwall", "Wingwall"])
    assert rid == 2 and len(history.list_runs()) == 2


def test_single_instance_jobs_keep_the_legacy_upsert(client, tmp_path):
    run = _generate(client)
    a = _save(client, run)
    b = _save(client, run, run_id=999)        # run_id is not consulted for a single instance
    assert a == b
    (row,) = _rows(tmp_path)
    assert row[4].startswith("si_") and row[5] is None


def test_duplicate_templates_coexist_and_saves_target_their_instance(client, tmp_path):
    run = _generate(client)
    first = _save(client, run)
    r = client.post(f"/api/history/{first}/duplicate")
    assert r.status_code == 200, r.text
    second = r.json()["id"]
    rows = _rows(tmp_path)
    assert len(rows) == 2
    ids = {row[0]: row for row in rows}
    assert ids[second][5] == ids[first][4]                  # duplicated_from = origin instance
    assert ids[second][4] != ids[first][4]
    assert ids[second][6] is None                           # no approval copied

    # An ambiguous save is refused rather than landing on either instance.
    _save(client, run, expect=409)
    # Each workspace saves to the instance it came from.
    run2 = _generate(client, {"wall_height_ft": 6})
    assert _save(client, run2, {"wall_height_ft": 6}, run_id=second) == second
    first_run = client.get(f"/api/history/{first}").json()
    second_run = client.get(f"/api/history/{second}").json()
    assert first_run["inputs"] == {} and second_run["inputs"] == {"wall_height_ft": 6}
    assert len(_rows(tmp_path)) == 2


def test_approval_attaches_to_the_named_instance_only(client, tmp_path):
    run = _generate(client)
    first = _save(client, run)
    second = client.post(f"/api/history/{first}/duplicate").json()["id"]
    _approve(client, run, expect=409)                      # ambiguous: no approval recorded
    assert all(row[6] is None for row in _rows(tmp_path))
    out = _approve(client, run, run_id=second)
    assert out["id"] == second
    rows = {row[0]: row for row in _rows(tmp_path)}
    assert rows[second][6] == out["approved_id"] and rows[first][6] is None
    assert client.get(f"/api/history/{second}").json()["approved"]["status"] == "current"
    assert client.get(f"/api/history/{first}").json()["approved"] is None


def test_labels_are_display_data_not_identity(client, tmp_path):
    run = _generate(client)
    rid = _save(client, run)
    approved = _approve(client, run)["approved_id"]
    before = _rows(tmp_path)
    r = client.patch(f"/api/history/{rid}/meta",
                     json={"structure_label": "HW-1 north", "bid_item": "045", "sub_code": "B"})
    assert r.status_code == 200, r.text
    after = _rows(tmp_path)
    assert before == after                                  # id, key, instance, approval untouched
    loaded = client.get(f"/api/history/{rid}").json()
    assert (loaded["structure_label"], loaded["bid_item"], loaded["sub_code"]) == ("HW-1 north", "045", "B")
    assert loaded["approved"]["approved_id"] == approved
    # Saving again never clears the labels.
    _save(client, run)
    assert client.get(f"/api/history/{rid}").json()["structure_label"] == "HW-1 north"
    assert client.patch("/api/history/424242/meta", json={}).status_code == 404
    assert client.post("/api/history/424242/duplicate").status_code == 404


def test_pick_saved_row_rules():
    assert db.pick_saved_row([], None) is None
    assert db.pick_saved_row([(5, None), (3, None)], 3) == 5          # legacy: newest wins
    assert db.pick_saved_row([(5, "si_a"), (3, None)], 3) == 3
    with pytest.raises(db.AmbiguousStructure):
        db.pick_saved_row([(5, "si_a"), (3, None)], None)
    with pytest.raises(db.AmbiguousStructure):
        db.pick_saved_row([(5, "si_a"), (3, None)], 7)


# ── Atomic "Save as a new instance" ───────────────────────────────────────────

def _save_new(client, run, origin, inputs=None, job=JOB, expect=200):
    body = {"template": TEMPLATE, "inputs": inputs or {}, "job_info": job,
            "mark_count": run["mark_count"], "total_bars": run["total_bars"],
            "total_weight_lb": run["total_weight_lb"], "source_run_id": run["source_run_id"],
            "new_instance_from": origin}
    r = client.post("/api/history", json=body)
    assert r.status_code == expect, r.text
    return r.json().get("id")


def test_new_instance_is_created_and_filled_in_one_write(client, tmp_path):
    run = _generate(client)
    first = _save(client, run)
    second = _save(client, run)
    assert first == second
    dup = client.post(f"/api/history/{first}/duplicate").json()["id"]   # job is now ambiguous
    _save(client, run, expect=409)
    approved = _approve(client, run, run_id=first)["approved_id"]
    before = {r[0]: r for r in _rows(tmp_path)}

    run2 = _generate(client, {"wall_height_ft": 6})
    new = _save_new(client, run2, first, {"wall_height_ft": 6})
    rows = {r[0]: r for r in _rows(tmp_path)}
    assert new not in before and len(rows) == len(before) + 1
    assert rows[new][5] == before[first][4]                  # duplicated_from = origin instance
    assert rows[new][4] not in {r[4] for r in before.values()}
    assert rows[new][6] is None                              # approval is not inherited
    assert client.get(f"/api/history/{new}").json()["inputs"] == {"wall_height_ft": 6}
    # Existing instances (and the approved one) are byte-for-byte untouched.
    for rid, row in before.items():
        assert rows[rid] == row
    assert rows[first][6] == approved
    assert client.get(f"/api/history/{first}").json()["approved"]["status"] == "current"
    assert dup in rows


def test_new_instance_conflicts_write_nothing(client, tmp_path):
    run = _generate(client)
    first = _save(client, run)
    before = _rows(tmp_path)
    _save_new(client, run, 424242, expect=409)                                  # unknown origin
    _save_new(client, run, first, job={**JOB, "Job #": "OTHER"}, expect=409)    # origin in another job
    assert _rows(tmp_path) == before


def test_failure_during_input_persistence_leaves_no_structure(client, tmp_path, monkeypatch):
    run = _generate(client)
    first = _save(client, run)
    before = _rows(tmp_path)

    class _Boom(sqlite3.Connection):
        def execute(self, sql, *a):
            if sql.lstrip().upper().startswith("INSERT INTO RUNS"):
                super().execute(sql, *a)                 # the row is written ...
                raise sqlite3.OperationalError("disk I/O error")   # ... then the save fails
            return super().execute(sql, *a)

    real = sqlite3.connect
    monkeypatch.setattr(history.sqlite3, "connect",
                        lambda path, *a, **k: real(path, *a, factory=_Boom, **k))
    with pytest.raises(sqlite3.OperationalError):
        history.save_run(TEMPLATE, {"x": 1}, JOB, 1, 1, 1.0, new_instance_from=first)
    monkeypatch.setattr(history.sqlite3, "connect", real)
    assert _rows(tmp_path) == before                         # rolled back: no orphan structure


def test_legacy_single_instance_save_is_unchanged(client, tmp_path):
    run = _generate(client)
    a = _save(client, run)
    assert _save(client, run, {"wall_height_ft": 6}) == a
    assert len(_rows(tmp_path)) == 1


NO_JOB = {"Project": "", "Job #": "", "Detailer": ""}


def test_assign_job_names_unnamed_structures_and_keeps_approval(client, tmp_path):
    run = _generate(client)
    rid = _save(client, run, job=NO_JOB)
    body = {"template": TEMPLATE, "inputs": {}, "job_info": NO_JOB, "bars": run["bars"],
            "edited_by": "QA", "source_run_id": run["source_run_id"],
            "source_input_revision": run["source_input_revision"],
            "mark_count": run["mark_count"], "total_bars": run["total_bars"],
            "total_weight_lb": run["total_weight_lb"], "run_id": rid}
    assert client.post("/api/history/approve", json=body).status_code == 200
    r = client.post("/api/history/assign-job",
                    json={"run_ids": [rid], "project": " North\tlot ", "job_number": "J-7"})
    assert r.status_code == 200, r.text
    assert r.json()["project"] == "North lot"               # one clean line
    loaded = client.get(f"/api/history/{rid}").json()
    assert (loaded["job_info"]["Project"], loaded["job_info"]["Job #"]) == ("North lot", "J-7")
    assert loaded["approved"]["status"] == "current"        # naming never touches the approval


def test_assign_job_never_moves_a_named_structure(client, tmp_path):
    run = _generate(client)
    named = _save(client, run)                              # JOB: already in a job
    unnamed = _save(client, _generate(client, {"wall_height_ft": 5}), job=NO_JOB,
                    inputs={"wall_height_ft": 5})
    before = _rows(tmp_path)
    r = client.post("/api/history/assign-job",
                    json={"run_ids": [unnamed, named], "project": "Elsewhere"})
    assert r.status_code == 409, r.text
    assert _rows(tmp_path) == before                        # all or nothing: the unnamed one is untouched too


def test_assign_job_needs_a_name_and_real_runs(client):
    rid = _save(client, _generate(client), job=NO_JOB)
    assert client.post("/api/history/assign-job",
                       json={"run_ids": [rid], "project": "  ", "job_number": ""}).status_code == 422
    assert client.post("/api/history/assign-job",
                       json={"run_ids": [rid, rid], "project": "P"}).status_code == 422
    assert client.post("/api/history/assign-job",
                       json={"run_ids": [424242], "project": "P"}).status_code == 404
