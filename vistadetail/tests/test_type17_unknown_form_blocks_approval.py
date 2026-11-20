"""
Owner decision 2026-11-06: a bend type 17 row whose shape names neither form
(L or U) blocks approval (Review & Correct -> Done). Its B / C / D cannot be read
without the form, so it must not be released on a review flag alone.

Every other review flag stays advisory, and export is never blocked: the flag
rides on the exported row. Nothing here changes a row.

Runs through the real API (TestClient) on an isolated SQLite store.
"""
from __future__ import annotations

import csv
import io

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from fastapi.testclient import TestClient  # noqa: E402

from api import classic_evidence, db, history, main  # noqa: E402

TEMPLATE = "G2 Expanded Inlet Top"     # its engine rows include type 17 L bars (H1, H3)
INPUTS = {"total_height_ft": "8'-0\""}
JOB = {"Project": "T17 approval gate", "Job #": "9017", "Detailer": "Dane"}
NO_LEGS = {x: {"in": None, "fmt": ""} for x in "abcdefgokjr"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    return TestClient(main.app)


@pytest.fixture()
def run(client):
    r = client.post("/api/generate", json={"template": TEMPLATE, "inputs": INPUTS})
    assert r.status_code == 200, r.text
    return r.json()


def _autosave(client, run):
    r = client.post("/api/history", json={
        "template": TEMPLATE, "inputs": INPUTS, "job_info": JOB,
        "mark_count": run["mark_count"], "total_bars": run["total_bars"],
        "total_weight_lb": run["total_weight_lb"], "source_run_id": run["source_run_id"]})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _body(run, bars):
    return {"template": TEMPLATE, "inputs": INPUTS, "job_info": JOB, "bars": bars,
            "edited_by": "Dane", "source_run_id": run["source_run_id"],
            "source_input_revision": run["source_input_revision"]}


def _approve(client, run, bars):
    return client.post("/api/history/approve", json={
        **_body(run, bars), "mark_count": run["mark_count"],
        "total_bars": run["total_bars"], "total_weight_lb": run["total_weight_lb"]})


def _added_t17(run, shape, mark="X17"):
    """A detailer-added bend type 17 row with B and C filled."""
    row = {k: v for k, v in run["bars"][0].items() if k not in ("shape_uri", "edit_fields")}
    legs = {**NO_LEGS, "b": {"in": 12.0, "fmt": ""}, "c": {"in": 30.0, "fmt": ""}}
    return {**row, "legs": legs, "mark": mark, "qty": 4, "shape": shape, "bend_type": "17",
            "source_row_id": None, "source_rule": "", "rule_mark": "", "review_flag": ""}


def _approvals():
    return classic_evidence.read(None, kind="approved")


@pytest.mark.parametrize("shape", ["Str", "Hook", "C"])
def test_unknown_form_type17_row_blocks_approval(client, run, shape):
    rid = _autosave(client, run)
    bars = [dict(b) for b in run["bars"]] + [_added_t17(run, shape)]
    r = _approve(client, run, bars)
    assert r.status_code == 422, r.text
    assert "Approval blocked" in r.json()["detail"] and "X17" in r.json()["detail"]
    # Nothing was approved or recorded, and the saved structure is not marked approved.
    assert _approvals() == []
    saved = client.get(f"/api/history/{rid}").json()
    assert not saved.get("approved")


def test_block_names_every_unknown_form_mark(client, run):
    bars = [dict(b) for b in run["bars"]] + [_added_t17(run, "Str", "X1"), _added_t17(run, "Hook", "X2")]
    detail = _approve(client, run, bars).json()["detail"]
    assert "X1, X2" in detail


def test_l_and_u_type17_rows_still_approve(client, run):
    _autosave(client, run)
    u = _added_t17(run, "U", "XU")
    u["legs"] = {**u["legs"], "d": {"in": 12.0, "fmt": ""}}
    bars = [dict(b) for b in run["bars"]] + [_added_t17(run, "L", "XL"), u]
    r = _approve(client, run, bars)
    assert r.status_code == 200, r.text
    assert len(_approvals()) == 1


def test_engine_rows_with_type17_approve_unchanged(client, run):
    # The engine's own type 17 bars are shape L or U, so approval is untouched.
    assert any(b["bend_type"] == "17" for b in run["bars"])
    _autosave(client, run)
    assert _approve(client, run, [dict(b) for b in run["bars"]]).status_code == 200


def test_fixing_the_shape_unblocks_approval(client, run):
    _autosave(client, run)
    bars = [dict(b) for b in run["bars"]]
    assert _approve(client, run, bars + [_added_t17(run, "Str")]).status_code == 422
    assert _approve(client, run, bars + [_added_t17(run, "L")]).status_code == 200


def test_other_review_flags_stay_advisory(client, run):
    # A user-added L row is still flagged "row added by user" but approves.
    _autosave(client, run)
    bars = [dict(b) for b in run["bars"]] + [_added_t17(run, "L")]
    assert _approve(client, run, bars).status_code == 200


def test_export_is_not_blocked_and_carries_the_flag(client, run):
    bars = [dict(b) for b in run["bars"]] + [_added_t17(run, "Str")]
    r = client.post("/api/export/csv", json=_body(run, bars))
    assert r.status_code == 200, r.text
    rows = list(csv.reader(io.StringIO(r.text)))
    flag = rows[0].index("Review Flag")
    x17 = next(row for row in rows[1:] if row and row[0] == "X17")
    assert "bend type 17 form unknown" in x17[flag]
    assert x17[rows[0].index("Shape")] == "Str"            # flag only: nothing moved
