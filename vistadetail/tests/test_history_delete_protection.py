"""
Saved structures with a detailer approval cannot be deleted -- by anyone.

* A draft (never approved) deletes as before.
* A structure with an approval -- current, out of date (waiting for
  re-approval) or whose approval record is missing -- is refused with 409 on
  DELETE /api/history/{id}, the one endpoint behind Saved Jobs, the job
  workspace panel and direct API calls. Nothing is deleted.
* There is no admin override yet: an allowlisted admin id, a token role claim,
  an allowlisted email or anything the browser sends changes nothing.
* The other endpoints that touch a saved structure cannot remove its approval:
  saving over it keeps the approval pointer (it reads out of date, still
  protected), label edits and review deletion leave it, and a duplicate is a
  draft without the approval.
* GET /api/jobs/package reports which structures are locked.

Runs through the real API on an isolated SQLite store; the Postgres branch of
the guard is checked with a stubbed db module.
"""
from __future__ import annotations

import sqlite3

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from fastapi import Request  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api import auth, db, history, main  # noqa: E402

TEMPLATE = "Straight Headwall"
JOB = {"Project": "Synthetic Delete Job", "Job #": "T-200", "Detailer": "QA"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    monkeypatch.setattr(auth, "ADMIN_IDS", set())
    monkeypatch.setattr(auth, "ADMIN_EMAILS", set())
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def _generate(client, inputs=None):
    r = client.post("/api/generate", json={"template": TEMPLATE, "inputs": inputs or {}})
    assert r.status_code == 200, r.text
    return r.json()


def _save(client, run, inputs=None, run_id=None):
    body = {"template": TEMPLATE, "inputs": inputs or {}, "job_info": JOB,
            "mark_count": run["mark_count"], "total_bars": run["total_bars"],
            "total_weight_lb": run["total_weight_lb"], "source_run_id": run["source_run_id"]}
    if run_id is not None:
        body["run_id"] = run_id
    r = client.post("/api/history", json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _approve(client, run, run_id):
    body = {"template": TEMPLATE, "inputs": {}, "job_info": JOB, "bars": run["bars"],
            "edited_by": "QA", "source_run_id": run["source_run_id"],
            "source_input_revision": run["source_input_revision"],
            "mark_count": run["mark_count"], "total_bars": run["total_bars"],
            "total_weight_lb": run["total_weight_lb"], "run_id": run_id}
    r = client.post("/api/history/approve", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _ids(tmp_path):
    with sqlite3.connect(tmp_path / "history.db") as conn:
        return [r[0] for r in conn.execute("SELECT id FROM runs ORDER BY id")]


def _as_user(user_id, *, role_admin=False, email=None):
    """Stand in for a verified Clerk session (what require_user stores)."""
    def fake(request: Request):
        request.state.clerk_user_id = user_id
        request.state.clerk_admin = role_admin
        request.state.clerk_email = email
        return user_id
    main.app.dependency_overrides[auth.require_user] = fake


def _approved_structure(client):
    run = _generate(client)
    rid = _save(client, run)
    _approve(client, run, rid)
    assert client.get(f"/api/history/{rid}").json()["approved"]["status"] == "current"
    return rid


def test_draft_is_deleted(client, tmp_path):
    rid = _save(client, _generate(client))
    r = client.delete(f"/api/history/{rid}")
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert rid not in _ids(tmp_path)


def test_approved_structure_is_refused_and_kept(client, tmp_path):
    rid = _approved_structure(client)
    r = client.delete(f"/api/history/{rid}")
    assert r.status_code == 409
    assert "approved barlist" in r.json()["detail"]
    assert rid in _ids(tmp_path)


def test_structure_waiting_for_reapproval_is_refused(client, tmp_path):
    rid = _approved_structure(client)
    _save(client, _generate(client, {"wall_height_ft": 9}), inputs={"wall_height_ft": 9}, run_id=rid)
    status = client.get(f"/api/history/{rid}").json()["approved"]["status"]
    assert status != "current"                       # approval is out of date
    assert client.delete(f"/api/history/{rid}").status_code == 409
    assert rid in _ids(tmp_path)


def test_approval_with_a_missing_record_still_protects(client, tmp_path):
    rid = _save(client, _generate(client))
    history.set_approved(rid, "approved-record-that-does-not-exist")
    assert client.get(f"/api/history/{rid}").json()["approved"]["status"] == "missing"
    assert client.delete(f"/api/history/{rid}").status_code == 409
    assert rid in _ids(tmp_path)


def test_token_role_claim_and_allowlisted_email_are_not_admin(client, tmp_path, monkeypatch):
    rid = _approved_structure(client)
    monkeypatch.setattr(auth, "ADMIN_EMAILS", {"boss@example.com"})
    _as_user("user_ordinary", role_admin=True, email="boss@example.com")
    assert client.delete(f"/api/history/{rid}").status_code == 409
    assert rid in _ids(tmp_path)


def test_client_supplied_admin_flags_are_ignored(client, tmp_path):
    rid = _approved_structure(client)
    _as_user("user_ordinary")
    r = client.request("DELETE", f"/api/history/{rid}?admin=true&force=true",
                       headers={"X-Admin": "true", "X-CNSTRUCT-Admin": "1"}, json={"admin": True})
    assert r.status_code == 409
    assert rid in _ids(tmp_path)


def test_even_an_allowlisted_admin_cannot_delete_an_approved_structure(client, tmp_path, monkeypatch):
    rid = _approved_structure(client)
    monkeypatch.setattr(auth, "ADMIN_IDS", {"user_admin"})
    _as_user("user_admin", role_admin=True)
    assert client.delete(f"/api/history/{rid}").status_code == 409
    assert rid in _ids(tmp_path)


def test_with_auth_disabled_nobody_is_admin(client, tmp_path, monkeypatch):
    rid = _approved_structure(client)
    monkeypatch.setattr(auth, "ADMIN_IDS", {"", "None"})
    assert client.delete(f"/api/history/{rid}").status_code == 409   # user is None locally
    assert rid in _ids(tmp_path)


def _approved_id(tmp_path, rid):
    with sqlite3.connect(tmp_path / "history.db") as conn:
        return conn.execute("SELECT approved_id FROM runs WHERE id = ?", (rid,)).fetchone()[0]


def test_saving_over_an_approved_structure_keeps_it_protected(client, tmp_path):
    rid = _approved_structure(client)
    before = _approved_id(tmp_path, rid)
    _save(client, _generate(client, {"wall_height_ft": 9}), inputs={"wall_height_ft": 9}, run_id=rid)
    assert _approved_id(tmp_path, rid) == before            # pointer kept, record append-only
    assert client.delete(f"/api/history/{rid}").status_code == 409


def test_label_edit_and_review_delete_leave_the_approval(client, tmp_path):
    rid = _approved_structure(client)
    before = _approved_id(tmp_path, rid)
    r = client.patch(f"/api/history/{rid}/meta", json={"structure_label": "North", "bid_item": "7", "sub_code": "A"})
    assert r.status_code == 200, r.text
    client.delete("/api/reviews/1")                          # a review delete never touches runs
    assert _approved_id(tmp_path, rid) == before
    assert client.get(f"/api/history/{rid}").json()["approved"]["status"] == "current"
    assert client.delete(f"/api/history/{rid}").status_code == 409


def test_a_duplicate_is_a_deletable_draft_and_the_original_stays_locked(client, tmp_path):
    rid = _approved_structure(client)
    dup = client.post(f"/api/history/{rid}/duplicate").json()["id"]
    assert _approved_id(tmp_path, dup) is None
    assert client.delete(f"/api/history/{dup}").status_code == 200
    assert client.delete(f"/api/history/{rid}").status_code == 409
    assert rid in _ids(tmp_path) and dup not in _ids(tmp_path)


def test_job_listing_reports_which_structures_are_locked(client):
    approved = _approved_structure(client)
    draft = client.post(f"/api/history/{approved}/duplicate").json()["id"]   # copies inputs, no approval
    listed = client.get("/api/jobs/package", params={"project": JOB["Project"], "job_number": JOB["Job #"]}).json()
    flags = {s["run_id"]: s["delete_protected"] for s in listed["structures"]}
    assert flags[approved] is True
    assert flags[draft] is False


def test_postgres_path_checks_the_callers_own_row_before_deleting(client, monkeypatch):
    calls = []
    monkeypatch.setattr(db, "HAS_DB", True)
    monkeypatch.setattr(db, "load_run", lambda user, run_id: calls.append(("load", user, run_id))
                        or {"id": run_id, "approved_id": "appr-1"})
    monkeypatch.setattr(db, "delete_run", lambda user, run_id: calls.append(("delete", user, run_id)))
    _as_user("user_pg")
    assert client.delete("/api/history/42").status_code == 409
    assert calls == [("load", "user_pg", 42)]

    monkeypatch.setattr(db, "load_run", lambda user, run_id: {"id": run_id, "approved_id": None})
    assert client.delete("/api/history/43").status_code == 200
    assert calls[-1] == ("delete", "user_pg", 43)


def test_missing_run_keeps_the_old_no_op_delete(client):
    assert client.delete("/api/history/999999").status_code == 200


# ── Race: approval landing between the endpoint's check and the DELETE ──────
# The endpoint's load-then-check is only the friendly early answer; the DELETE
# statement itself refuses approved rows, so a stale check can't lose one.

def test_stale_check_cannot_delete_a_structure_approved_in_between(client, tmp_path, monkeypatch):
    run = _generate(client)
    rid = _save(client, run)
    real_load = history.load_run

    def stale_load(run_id):
        snapshot = real_load(run_id)              # the endpoint sees a draft...
        history.set_approved(run_id, "appr-race")  # ...then approval commits
        return snapshot

    monkeypatch.setattr(history, "load_run", stale_load)
    r = client.delete(f"/api/history/{rid}")
    monkeypatch.setattr(history, "load_run", real_load)
    assert r.status_code == 409
    assert rid in _ids(tmp_path)


def test_concurrent_approve_and_delete_never_lose_an_approved_row(client, tmp_path):
    import threading
    for _ in range(5):
        rid = _save(client, _generate(client))
        barrier = threading.Barrier(2)
        results = {}

        def approve():
            barrier.wait()
            history.set_approved(rid, "appr-thread")

        def delete():
            barrier.wait()
            results["deleted"] = history.delete_run(rid)

        ts = [threading.Thread(target=approve), threading.Thread(target=delete)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        # Either the delete won (row gone, never approved) or the approval
        # won (row kept). An approved row is never removed.
        if results["deleted"]:
            assert rid not in _ids(tmp_path)
        else:
            assert rid in _ids(tmp_path)
            assert history.load_run(rid)["approved_id"] == "appr-thread"


def test_store_delete_refuses_approved_rows_directly(client, tmp_path):
    rid = _approved_structure(client)
    assert history.delete_run(rid) is False
    assert rid in _ids(tmp_path)
    draft = client.post(f"/api/history/{rid}/duplicate").json()["id"]   # no approval
    assert history.delete_run(draft) is True
    assert draft not in _ids(tmp_path)


def test_postgres_delete_statement_carries_the_approval_condition(monkeypatch):
    seen = []

    class Cur:
        rowcount = 0
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, sql, params=None): seen.append((sql, params))

    class Conn:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def cursor(self): return Cur()

    monkeypatch.setattr(db, "_conn", lambda: Conn())
    assert db.delete_run("user_1", 7) is False
    sql, params = seen[-1]
    assert "approved_id" in sql and "clerk_user_id" in sql
    assert params == (7, "user_1")


def test_postgres_path_refuses_when_the_atomic_delete_finds_an_approval(client, monkeypatch):
    state = {"approved_id": None}
    monkeypatch.setattr(db, "HAS_DB", True)
    monkeypatch.setattr(db, "load_run", lambda user, run_id: {"id": run_id, **state})

    def delete(user, run_id):
        state["approved_id"] = "appr-late"    # approved after the check
        return False
    monkeypatch.setattr(db, "delete_run", delete)
    _as_user("user_pg")
    assert client.delete("/api/history/44").status_code == 409


# ── ported from 859e533 (PR #10 reference, 2026-11-06) ──────────────────────

def test_stale_draft_read_cannot_delete_an_approved_row(client, tmp_path, monkeypatch):
    # Both reads miss the approval (a stale snapshot). The guarded DELETE still
    # refuses the row, and the API must say so (409), never "ok" for a row that
    # is still there.
    rid = _approved_structure(client)
    real_load = history.load_run
    monkeypatch.setattr(history, "load_run",
                        lambda run_id: {**(real_load(run_id) or {}), "approved_id": None})
    assert client.delete(f"/api/history/{rid}").status_code == 409
    monkeypatch.setattr(history, "load_run", real_load)
    assert rid in _ids(tmp_path)


def test_other_users_cannot_delete_and_missing_rows_stay_no_ops(client, monkeypatch):
    # The stale-read 409 applies only to a row the caller can still see: another
    # user's row (invisible to them) and a missing row keep the old 200 no-op.
    monkeypatch.setattr(db, "HAS_DB", True)
    monkeypatch.setattr(db, "load_run", lambda user, run_id: None)
    monkeypatch.setattr(db, "delete_run", lambda user, run_id: False)
    _as_user("intruder")
    assert client.delete("/api/history/45").status_code == 200
