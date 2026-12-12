"""
Every Postgres statement in api/db.py must pass exactly as many parameters as
it has %s placeholders.

Why this file exists: the plan-year column was threaded into the orders INSERT
by adding the column and the placeholder but NOT the value. SQLite (api/history.py)
got its value, so every local test and a full 28-template submit sweep passed —
while production 500'd on every order, because only the server talks to Postgres.
Nothing in the suite touched db.py's SQL, so nothing caught it.

These tests run db.py's real code against a fake connection that applies
psycopg2's own rule (placeholder count == parameter count). No database needed,
so they run everywhere the rest of the suite does.
"""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from api import db  # noqa: E402


class _FakeCursor:
    """Records statements and enforces the placeholder/parameter contract."""

    rowcount = 1          # writers branch on it; 1 = "the row was there"

    def __init__(self, calls):
        self._calls = calls
        self._result = None

    def execute(self, sql, params=None):
        placeholders = sql.count("%s")
        supplied = 0 if params is None else len(params)
        assert placeholders == supplied, (
            f"{placeholders} placeholders but {supplied} parameters:\n{sql.strip()}")
        self._calls.append((sql, params))
        # Shape a plausible row for the few writers that read one back.
        self._result = (1,) if "RETURNING" in sql.upper() else None
        if "SELECT structure_instance_id" in sql:
            self._result = ("si_origin",)

    def fetchone(self):
        return self._result

    def fetchall(self):
        return []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeConn:
    def __init__(self, calls):
        self._calls = calls

    def cursor(self):
        return _FakeCursor(self._calls)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture()
def calls(monkeypatch):
    """Point db.py's connection helper at the fake, and pretend a DB exists."""
    from contextlib import contextmanager
    recorded: list = []

    @contextmanager
    def _fake_conn():
        yield _FakeConn(recorded)

    monkeypatch.setattr(db, "_conn", _fake_conn)
    monkeypatch.setattr(db, "HAS_DB", True)
    return recorded


ORDER = {
    "template": "G Inlet",
    "inputs": {"inlet_type": "G1", "y_dim_ft": 6.5},
    "contact_name": "Sam Rios",
    "company": "Rios Concrete",
    "email": "sam@rios.example",
    "phone": "555-0100",
    "project": "SR-99 offramp",
    "notes": "call first",
    "needed_by": "2026-08-15",
    "caltrans_year": "2025",
    "link_label": "Rios Concrete",
    "total_weight_lb": 2768.7,
    "total_bars": 294,
    "mark_count": 11,
}


class TestOrderStatements:
    def test_save_order_binds_every_column(self, calls):
        db.save_order("user_1", ORDER)
        sql, params = calls[-1]
        # Named columns must all be bound — the exact failure that shipped.
        columns = sql.split("(", 1)[1].split(")", 1)[0]
        assert len(params) == sql.count("%s") == len(
            [c for c in columns.split(",") if c.strip()])

    def test_save_order_actually_stores_the_plan_year(self, calls):
        """Column present but value dropped is the bug this file exists for."""
        db.save_order("user_1", ORDER)
        _sql, params = calls[-1]
        assert ORDER["caltrans_year"] in params
        assert ORDER["link_label"] in params
        assert ORDER["needed_by"] in params

    def test_order_reads_and_updates(self, calls):
        db.list_orders("user_1")
        db.load_order("user_1", 1)
        db.set_order_status("user_1", 1, "quoted")
        db.delete_order("user_1", 1)
        assert calls, "no statements recorded"

    def test_order_files(self, calls):
        db.save_order_files("user_1", 1, [
            {"filename": "plan.pdf", "content_type": "application/pdf",
             "data": b"%PDF-1.4 x"}])
        db.list_order_files("user_1", 1)
        db.load_order_file("user_1", 1)
        assert calls

    def test_order_links(self, calls):
        db.list_order_links("user_1")
        db.create_order_link("user_1", "tok", "Rios Concrete")
        db.find_order_link("tok")
        db.delete_order_link("user_1", 1)
        assert calls


class TestEveryOtherWriter:
    """The same contract across the rest of db.py, so this can't recur."""

    def test_runs_and_reviews_and_plans(self, calls):
        db.save_run("user_1", "G Inlet", {"y_dim_ft": 6.5},
                    {"Project": "P", "Job #": "1", "Detailer": "D"}, 6, 95, 210.0)
        db.list_runs("user_1")
        db.load_run("user_1", 1)
        db.save_run("user_1", "G Inlet", {}, {"Project": "P", "Job #": "1"}, 1, 1, 1.0, run_id=1)
        db.set_structure_meta("user_1", 1, "HW-1", "045", "B")
        db.assign_job("user_1", 1, "P", "1")
        db.duplicate_run("user_1", 1)
        db.delete_run("user_1", 1)
        # Every structure-instance statement is scoped to the caller.
        for sql, params in calls:
            if "runs" in sql and ("UPDATE" in sql or "SELECT" in sql) and "clerk_user_id" not in sql:
                raise AssertionError(f"runs statement not scoped to the user:\n{sql}")

        review = {"source": "classic", "template": "G Inlet",
                  "job_info": {"Project": "P", "Job #": "1", "Detailer": "D"},
                  "inputs": {}, "pro_job_id": "", "overall_note": "note",
                  "row_count": 3, "rows": [{"mark": "VB"}]}
        db.save_review("user_1", review)
        db.list_reviews("user_1")
        db.load_review("user_1", 1)
        db.update_review_rows("user_1", 1, [{"mark": "VB"}])
        db.delete_review("user_1", 1)

        db.set_plan("user_1", "pro")
        db.get_plan("user_1")
        db.get_subscription("user_1")
        db.set_subscription_by_customer("cus_1", "pro", "active")
        assert calls

    def test_schema_bootstrap_and_probe(self, calls):
        db.init_db()          # CREATE/ALTER pass — no bound parameters at all
        db.ping()
        assert calls

    def test_feedback_flywheel_read(self, calls):
        db.list_reviews_full("user_1")
        assert calls

    def test_model_share(self, calls):
        """Owned by the parallel 3D/AR session, but it writes through db.py too."""
        db.save_model_share("tok", "G Inlet", {"inlet_type": "G1"}, 86400)
        db.get_model_share("tok", 86400)
        assert calls

    def test_profile_statements(self, calls):
        from api import profile
        if hasattr(profile, "_db_set"):
            profile._db_set("user_1", {k: "" for k in profile.FIELDS})
        if hasattr(profile, "_db_get"):
            profile._db_get("user_1")


class TestErrorsStayVisibleCrossOrigin:
    """A 500 must carry CORS headers or the browser hides the real message.

    Starlette's ServerErrorMiddleware sits outside every middleware the app
    registers, so a crash it handles ships without Access-Control-Allow-Origin
    and Safari replaces the body with a bare "Load failed". That is what hid a
    broken orders INSERT for two days: the server said exactly what was wrong
    and the browser threw it away.
    """

    def _client(self):
        from fastapi.testclient import TestClient
        import api.main as main
        return TestClient(main.app, raise_server_exceptions=False), main

    def test_unhandled_error_still_gets_cors_headers(self, monkeypatch):
        client, main = self._client()

        def boom(*_a, **_kw):
            raise RuntimeError("simulated driver error")

        monkeypatch.setattr(main, "_generate_bars", boom)
        r = client.post("/api/generate",
                        json={"template": "G Inlet", "inputs": {"inlet_type": "G1"}},
                        headers={"Origin": "http://localhost:5173"})
        assert r.status_code == 500
        assert r.headers.get("access-control-allow-origin") == "http://localhost:5173", (
            "500 shipped without CORS — the browser will show 'Load failed' "
            "instead of the error")
        assert r.json().get("detail"), "500 must carry a human-readable detail"

    def test_normal_responses_are_untouched(self):
        client, _main = self._client()
        r = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        assert r.status_code == 200
        assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


class TestAtomicNewInstance:
    def test_postgres_new_instance_is_one_insert_in_one_transaction(self, calls):
        db.save_run("user_1", "G Inlet", {"y": 1}, {"Project": "P", "Job #": "1"}, 1, 1, 1.0,
                    new_instance_from=3)
        inserts = [s for s, _p in calls if s.lstrip().upper().startswith("INSERT INTO RUNS")]
        assert len(inserts) == 1                               # no create-then-update pair
        assert not any("UPDATE runs" in s for s, _p in calls)
        assert all("clerk_user_id" in s for s, _p in calls if "runs" in s)


@pytest.fixture()
def json_adapter(monkeypatch):
    """save_run imports psycopg2.extras.Json lazily. Where psycopg2 is not
    installed (some local venvs), stand in a minimal Json so the Unit SQL is
    still checked; with psycopg2 present the real one is used."""
    import sys
    import types
    try:
        import psycopg2.extras  # noqa: F401
    except ImportError:
        fake = types.ModuleType("psycopg2.extras")
        fake.Json = lambda obj: obj
        pkg = types.ModuleType("psycopg2")
        pkg.extras = fake
        monkeypatch.setitem(sys.modules, "psycopg2", pkg)
        monkeypatch.setitem(sys.modules, "psycopg2.extras", fake)


def _runs_writes(calls, verb):
    return [(s, p) for s, p in calls if s.lstrip().upper().startswith(verb)
            and " runs" in s]


class TestRunUnit:
    """Unit typed with a job is a column on runs (written, copied, read back)."""

    JOB = {"Project": "P", "Job #": "1", "Detailer": "D", "Unit": "Unit 3"}

    def test_bootstrap_adds_the_unit_column(self, calls):
        db.init_db()
        assert any('ALTER TABLE runs ADD COLUMN IF NOT EXISTS "unit" TEXT' in s
                   for s, _p in calls)

    def test_insert_binds_the_unit(self, calls, json_adapter):
        db.save_run("user_1", "G Inlet", {}, self.JOB, 1, 1, 1.0)
        sql, params = _runs_writes(calls, "INSERT")[-1]
        assert "unit" in sql.split("VALUES")[0]
        assert "Unit 3" in params

    def test_new_instance_insert_binds_the_unit(self, calls, json_adapter):
        db.save_run("user_1", "G Inlet", {}, self.JOB, 1, 1, 1.0, new_instance_from=3)
        sql, params = _runs_writes(calls, "INSERT")[-1]
        assert "unit" in sql.split("VALUES")[0]
        assert "Unit 3" in params

    def test_update_sets_the_unit_and_keeps_it_when_absent(self, calls, json_adapter,
                                                           monkeypatch):
        monkeypatch.setattr(_FakeCursor, "fetchall", lambda self: [(7, None)])
        db.save_run("user_1", "G Inlet", {}, self.JOB, 1, 1, 1.0)
        sql, params = _runs_writes(calls, "UPDATE")[-1]
        # unit is the last SET placeholder, just before WHERE id / clerk_user_id.
        assert sql.split("WHERE")[0].rstrip().endswith("unit = COALESCE(%s, unit)")
        assert params[-3:] == ("Unit 3", 7, "user_1")
        # A save without a Unit key binds NULL, so COALESCE keeps the stored one.
        db.save_run("user_1", "G Inlet", {}, {"Project": "P", "Job #": "1"}, 1, 1, 1.0)
        _sql, params = _runs_writes(calls, "UPDATE")[-1]
        assert params[-3:] == (None, 7, "user_1")

    def test_duplicate_copies_the_unit(self, calls):
        db.duplicate_run("user_1", 1)
        sql, _params = _runs_writes(calls, "INSERT")[-1]
        insert_cols, select = sql.split("SELECT", 1)
        assert "unit" in insert_cols
        assert select.split("FROM")[0].rstrip().endswith("unit")

    def test_loaders_return_the_unit(self, calls, monkeypatch):
        row = (1, "2026-11-07 10:00", "G Inlet", "P", "1", "D", {}, 1, 1, 1.0,
               "run_1", None, "si_1", "", "", "", None, "Unit 3", "user_1")
        monkeypatch.setattr(_FakeCursor, "fetchone", lambda self: row)
        assert db.load_run("user_1", 1)["job_info"]["Unit"] == "Unit 3"
        assert db.load_run("user_1", 1)["saved_by"] == "user_1"
        monkeypatch.setattr(_FakeCursor, "fetchone", lambda self: row[:17] + (None, ""))
        assert db.load_run("user_1", 1)["job_info"]["Unit"] == ""
        assert db.load_run("user_1", 1)["saved_by"] == ""

        listed = (1, "2026-11-07 10:00", "G Inlet", "P", "1", "D", 1, 1, 1.0,
                  "si_1", "", "", "", None, "Unit 3", "user_1")
        monkeypatch.setattr(_FakeCursor, "fetchall", lambda self: [listed])
        assert db.list_runs("user_1")[0]["unit"] == "Unit 3"
        assert db.list_runs("user_1")[0]["saved_by"] == "user_1"
        sql = [s for s, _p in calls if "FROM runs WHERE clerk_user_id" in s][-1]
        assert "COALESCE(unit, '')" in sql


class TestUnitScopedSave:
    """A job that declares units saves by unit (api/job_units.py)."""

    JOB = {"Project": "P", "Job #": "1", "Detailer": "D", "Unit": "DI 2"}

    def test_another_units_row_is_never_updated(self, calls, json_adapter, monkeypatch):
        monkeypatch.setattr(_FakeCursor, "fetchall", lambda self: [(7, "si_7", "DI 1")])
        db.save_run("user_1", "G Inlet", {}, self.JOB, 1, 1, 1.0, run_id=7, by_unit=True)
        assert _runs_writes(calls, "UPDATE") == []
        sql, params = _runs_writes(calls, "INSERT")[-1]
        assert "duplicated_from" in sql.split("VALUES")[0]
        assert params[-2:] == ("si_7", "DI 2")

    def test_the_units_own_row_is_updated(self, calls, json_adapter, monkeypatch):
        monkeypatch.setattr(_FakeCursor, "fetchall",
                            lambda self: [(8, "si_8", "DI 2"), (7, "si_7", "DI 1")])
        db.save_run("user_1", "G Inlet", {}, self.JOB, 1, 1, 1.0, by_unit=True)
        assert _runs_writes(calls, "INSERT") == []
        _sql, params = _runs_writes(calls, "UPDATE")[-1]
        assert params[-3:] == ("DI 2", 8, "user_1")

    def test_roster_statements_are_scoped_to_the_owner(self, calls, monkeypatch):
        from api import job_units
        assert job_units.load("user_1", "P", "1") == (job_units.empty_roster(), 0)
        assert job_units.save("user_1", "P", "1", {"units": [{"label": "DI 1"}]}, 0) == 1
        roster_sql = [(s, p) for s, p in calls if "job_rosters" in s]
        assert len(roster_sql) == 3                      # load, lock, insert
        assert all("clerk_user_id" in s and "user_1" in p for s, p in roster_sql)
        with pytest.raises(job_units.StaleRoster):
            job_units.save("user_1", "P", "1", {"units": []}, 4)

    def test_bootstrap_creates_the_roster_table(self, calls):
        db.init_db()
        assert any("CREATE TABLE IF NOT EXISTS job_rosters" in s for s, _p in calls)
        assert any("job_rosters_job_idx" in s for s, _p in calls)
