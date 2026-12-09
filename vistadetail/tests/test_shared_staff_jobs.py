"""
One job, one record (owner decision 2026-12-09).

Staff listed in CNSTRUCT_SHARED_JOB_STAFF_IDS file their saved structures,
reviews, job rosters and Classic evidence under ONE owner (db.STAFF_OWNER), so
two staff never hold two copies of the same job. Everyone else, and everyone
while the variable is unset, keeps their own private jobs exactly as before.

The Postgres statements run against a fake connection that records the bound
parameters (the same approach as test_db_sql_params.py), so no database is
needed. Every name here is synthetic.
"""
from __future__ import annotations

from contextlib import contextmanager

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from api import classic_evidence, db, job_units  # noqa: E402

STAFF_A, STAFF_B, CUSTOMER = "user_staff_a", "user_staff_b", "user_customer"


class _Cursor:
    rowcount = 1

    def __init__(self, calls):
        self._calls, self._result = calls, None

    def execute(self, sql, params=None):
        assert sql.count("%s") == (0 if params is None else len(params)), sql
        self._calls.append((sql, params))
        self._result = (1,) if "RETURNING" in sql.upper() else None

    def fetchone(self):
        return self._result

    def fetchall(self):
        return []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Conn:
    def __init__(self, calls):
        self._calls = calls

    def cursor(self):
        return _Cursor(self._calls)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture()
def calls(monkeypatch):
    recorded: list = []

    @contextmanager
    def _fake():
        yield _Conn(recorded)

    monkeypatch.setattr(db, "_conn", _fake)
    monkeypatch.setattr(db, "HAS_DB", True)
    return recorded


@pytest.fixture()
def shared(monkeypatch):
    monkeypatch.setenv("CNSTRUCT_SHARED_JOB_STAFF_IDS", f"{STAFF_A}, {STAFF_B}")


def _owner_params(calls):
    """Every owner id a statement was bound with (the clerk_user_id slot)."""
    return {p for _, params in calls for p in (params or ()) if isinstance(p, str)
            and p in {STAFF_A, STAFF_B, CUSTOMER, db.STAFF_OWNER}}


# ── who a caller's jobs are filed under ──────────────────────────────────────

def test_off_by_default_everyone_keeps_their_own_jobs(monkeypatch):
    monkeypatch.delenv("CNSTRUCT_SHARED_JOB_STAFF_IDS", raising=False)
    assert db.scope_owner(STAFF_A) == STAFF_A
    assert db.scope_owner(CUSTOMER) == CUSTOMER
    assert db.scope_owner(None) is None


def test_listed_staff_share_one_owner_and_customers_do_not(shared):
    assert db.scope_owner(STAFF_A) == db.scope_owner(STAFF_B) == db.STAFF_OWNER
    assert db.scope_owner(CUSTOMER) == CUSTOMER
    assert db.scope_owner("") == ""


# ── saved structures ─────────────────────────────────────────────────────────

def test_two_staff_read_the_same_jobs(calls, shared):
    db.list_runs(STAFF_A)
    db.list_runs(STAFF_B)
    db.load_run(STAFF_B, 7)
    assert _owner_params(calls) == {db.STAFF_OWNER}


def test_a_customer_only_ever_reads_their_own_jobs(calls, shared):
    db.list_runs(CUSTOMER)
    db.load_run(CUSTOMER, 7)
    assert _owner_params(calls) == {CUSTOMER}


def test_every_run_writer_uses_the_shared_owner(calls, shared):
    db.set_approved(STAFF_A, 1, "ap_1")
    db.set_structure_meta(STAFF_B, 1, "Unit A", "", "")
    db.assign_job(STAFF_A, 1, "Sample Rd", "T-1")
    db.duplicate_run(STAFF_B, 1)
    db.delete_run(STAFF_A, 1)
    assert _owner_params(calls) == {db.STAFF_OWNER}


def test_a_save_files_the_job_under_staff_and_keeps_the_person(calls, shared):
    db.save_run(STAFF_B, "Straight Headwall", {"H": 6}, {"Project": "Sample Rd", "Job #": "T-1"},
                3, 10, 100.0)
    insert_sql, params = calls[-1]
    assert insert_sql.lstrip().startswith("INSERT INTO runs")
    assert params[0] == db.STAFF_OWNER          # clerk_user_id: the shared job
    assert params[5] == STAFF_B                 # saved_by: the real person
    assert STAFF_A not in params


def test_with_sharing_off_a_save_is_still_private_and_records_who(calls, monkeypatch):
    monkeypatch.delenv("CNSTRUCT_SHARED_JOB_STAFF_IDS", raising=False)
    db.save_run(STAFF_A, "Straight Headwall", {}, {"Project": "P", "Job #": "1"}, 0, 0, 0.0)
    _, params = calls[-1]
    assert params[0] == STAFF_A and params[5] == STAFF_A


# ── reviews, rosters, evidence ───────────────────────────────────────────────

def test_reviews_are_shared_too(calls, shared):
    db.list_reviews(STAFF_A)
    db.load_review(STAFF_B, 3)
    db.update_review_rows(STAFF_A, 3, [])
    db.delete_review(STAFF_B, 3)
    assert _owner_params(calls) == {db.STAFF_OWNER}


def test_two_staff_open_one_roster(calls, shared):
    job_units.load(STAFF_A, "Sample Rd", "T-1")
    job_units.load(STAFF_B, "Sample Rd", "T-1")
    job_units.save(STAFF_B, "Sample Rd", "T-1", {}, 0)
    job_units.rename_unit_rows(STAFF_A, "Sample Rd", "T-1", "U1", "U2")
    assert _owner_params(calls) == {db.STAFF_OWNER}


def test_a_customer_roster_stays_theirs(calls, shared):
    job_units.load(CUSTOMER, "Sample Rd", "T-1")
    job_units.save(CUSTOMER, "Sample Rd", "T-1", {}, 0)
    assert _owner_params(calls) == {CUSTOMER}


def test_engine_snapshots_and_approvals_are_filed_under_the_shared_owner(shared):
    assert classic_evidence._store_owner(STAFF_A) == db.STAFF_OWNER
    assert classic_evidence._store_owner(STAFF_B) == db.STAFF_OWNER
    assert classic_evidence._store_owner(CUSTOMER) == CUSTOMER
    assert classic_evidence._store_owner(None) == "local"


# ── where the job came from (roster source) ──────────────────────────────────

def test_the_roster_keeps_the_customer_and_every_request():
    r = job_units.clean_roster({"source": {
        "frontdesk_order_id": "fd_1", "customer": "Sample Builders Inc.",
        "customer_key": "sample builders inc",
        "orders": [{"frontdesk_order_id": "fd_1", "subject": "RFQ cages", "received": "2026-12-01"},
                   {"frontdesk_order_id": "fd_2", "subject": "Re: RFQ cages"},
                   {"frontdesk_order_id": "fd_1", "subject": "same request again"}],
        "attachments": [{"filename": "S-1.pdf", "sha256": "a" * 64, "rev_label": "Rev B"}],
    }})
    src = r["source"]
    assert src["customer"] == "Sample Builders Inc."
    assert [o["frontdesk_order_id"] for o in src["orders"]] == ["fd_1", "fd_2"]
    assert src["orders"][0]["subject"] == "RFQ cages"       # first one wins, never overwritten
    assert src["attachments"][0]["rev_label"] == "Rev B"


def test_an_old_roster_without_the_new_fields_still_reads():
    old = {"version": 1, "units": [], "sections": [],
           "source": {"frontdesk_order_id": "fd_1", "subject": "", "received": "",
                      "attachments": [{"filename": "a.pdf", "sha256": ""}], "note": ""}}
    src = job_units.clean_roster(old)["source"]
    assert src["orders"] == [] and src["customer"] == "" and src["attachments"][0]["rev_label"] == ""


@pytest.mark.parametrize("source, said", [
    ({"orders": "fd_1"}, "source orders must be a list"),
    ({"orders": [{"subject": "no id"}]}, "has no Front Desk order id"),
    ({"orders": [{"frontdesk_order_id": f"fd_{i}"} for i in range(21)]}, "at most 20"),
    ({"customer": "x" * 121}, "customer"),
])
def test_a_bad_source_is_refused_whole(source, said):
    with pytest.raises(job_units.RosterError, match=said):
        job_units.clean_roster({"source": source})
