"""
Classic Review & Correct → persisted correction session → Weekly Review.

A correction is the difference between Vista's generated row and the
detailer's accepted row. Save changes, Export reviewed CSV and Done all
upsert ONE stored review per engine run (session_key = classic:<run id>), the
store Weekly Review reads (/api/feedback/corrections). The engine's own rows
stay immutable in classic_evidence, and nothing here is promoted to gold.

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
JOB = {"Project": "Demo 1234", "Job #": "7788"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    return TestClient(main.app)


@pytest.fixture()
def run(client):
    """A generated engine run, as the Classic app receives it."""
    r = client.post("/api/generate", json={"template": TEMPLATE, "inputs": INPUTS})
    assert r.status_code == 200, r.text
    return r.json()


def _fields(bar: dict) -> dict[str, str]:
    """The review grid's view of a bar (desktop ReviewTable.barToFields)."""
    legs = bar["legs"]
    return {"mark": bar["mark"], "size": bar["size"], "qty": str(bar["qty"]),
            "length": bar["length"], "shape": bar["shape"],
            "bend": bar["bend_type"] or bar["bend_num"] or "",
            **{k: (legs.get(k) or {}).get("fmt") or "" for k in "abcdgjko"},
            "notes": bar["notes"]}


def _bar(run, mark):
    return next(b for b in run["bars"] if b["mark"] == mark)


def _edited_row(run, mark, note="", **changes):
    bar = _bar(run, mark)
    original = _fields(bar)
    return {"mark": mark, "status": "edited", "note": note, "original": original,
            "corrected": {**original, **changes}, "source_row_id": bar["source_row_id"]}


def _save(client, run, rows, note="", review_id=None):
    r = client.post("/api/reviews", json={
        "id": review_id, "session_key": f"classic:{run['source_run_id']}",
        "source_run_id": run["source_run_id"], "source": "classic", "template": TEMPLATE,
        "job_info": JOB, "inputs": INPUTS, "overall_note": note,
        "row_count": len(run["bars"]), "rows": rows})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _weekly(client):
    r = client.get("/api/feedback/corrections")
    assert r.status_code == 200, r.text
    return r.json()["corrections"]


def _export(client, run, bars):
    r = client.post("/api/export/csv", json={
        "template": TEMPLATE, "inputs": INPUTS, "job_info": JOB, "bars": bars,
        "edited_by": "detailer", "source_run_id": run["source_run_id"],
        "source_input_revision": run["source_input_revision"]})
    assert r.status_code == 200, r.text
    return list(csv.reader(io.StringIO(r.text)))


# ── one correction event ─────────────────────────────────────────────────────

def test_field_edit_reaches_weekly_review_with_vista_and_detailer_values(client, run):
    _save(client, run, [_edited_row(run, "501", note="field count", qty="57")])
    [item] = _weekly(client)
    assert item["job_id"].startswith("classic-")
    assert item["filename"] == f"{TEMPLATE} · Demo 1234 · #7788"  # job / structure
    assert item["mark"] == "501"
    assert item["status"] == "edited"
    assert item["changes"] == [{"field": "qty", "label": "Quantity", "vista": "50", "detailer": "57"}]
    assert item["note"] == "field count"
    assert item["created_at"]                                       # timestamp
    assert item["curation_status"] == "pending"                     # awaiting review, not gold
    assert item["source_run_id"] == run["source_run_id"]
    assert item["source_row_id"] == _bar(run, "501")["source_row_id"]


def test_unchanged_rows_create_no_correction(client, run):
    # The client only sends touched rows; an empty session stores nothing useful.
    _save(client, run, [])
    assert _weekly(client) == []


def test_multiple_fields_one_bar_one_item(client, run):
    _save(client, run, [_edited_row(run, "S500", size="#6", length="6'-7\"")])
    [item] = _weekly(client)
    assert [(c["label"], c["vista"], c["detailer"]) for c in item["changes"]] == [
        ("Size", "#5", "#6"), ("Length", "6'-5\"", "6'-7\"")]


def test_added_and_deleted_bars(client, run):
    gone = _fields(_bar(run, "S500"))
    _save(client, run, [
        {"mark": "X1", "status": "added", "note": "", "original": None,
         "corrected": {"mark": "X1", "size": "#4", "qty": "4", "length": "3'-0\"", "shape": "Str"}},
        {"mark": "S500", "status": "deleted", "note": "", "original": gone, "corrected": None,
         "source_row_id": _bar(run, "S500")["source_row_id"]},
    ])
    items = {i["status"]: i for i in _weekly(client)}
    assert items["added"]["mark"] == "X1" and items["added"]["field"] == "added row"
    assert {c["label"]: c["detailer"] for c in items["added"]["changes"]}["Size"] == "#4"
    assert items["deleted"]["mark"] == "S500" and items["deleted"]["field"] == "deleted row"
    assert {c["label"]: c["vista"] for c in items["deleted"]["changes"]}["Quantity"] == "15"


# ── one session, no duplicates ───────────────────────────────────────────────

def test_repeated_save_and_refresh_resave_do_not_duplicate(client, run):
    rows = [_edited_row(run, "501", qty="57")]
    first = _save(client, run, rows)
    assert _save(client, run, rows, review_id=first) == first       # Save again
    assert _save(client, run, rows) == first                        # after a refresh: no id
    assert len(history.list_reviews()) == 1
    assert len(_weekly(client)) == 1


def test_later_save_in_same_session_updates_not_appends(client, run):
    first = _save(client, run, [_edited_row(run, "501", qty="57")])
    again = _save(client, run, [_edited_row(run, "501", qty="58"),
                                _edited_row(run, "S500", size="#6")])
    assert again == first
    items = _weekly(client)
    assert len(items) == 2
    assert {i["mark"]: i["changes"][0]["detailer"] for i in items} == {"501": "58", "S500": "#6"}


def test_triage_survives_resave_and_nothing_is_auto_promoted(client, run):
    rid = _save(client, run, [_edited_row(run, "501", qty="57")])
    [item] = _weekly(client)
    assert item["curation_status"] == "pending"
    client.post("/api/feedback/corrections/triage", json={
        "items": [{"job_id": f"classic-{rid}", "row_idx": 0}], "status": "bug"})
    _save(client, run, [_edited_row(run, "501", qty="57")])        # Export / Done re-save
    [item] = _weekly(client)
    assert item["curation_status"] == "bug"


def test_separate_engine_runs_are_separate_sessions(client, run):
    other = client.post("/api/generate", json={"template": TEMPLATE, "inputs": INPUTS}).json()
    assert other["source_run_id"] != run["source_run_id"]
    a = _save(client, run, [_edited_row(run, "501", qty="57")])
    b = _save(client, other, [_edited_row(other, "501", qty="60")])
    assert a != b
    assert len(_weekly(client)) == 2


def test_saved_correction_survives_reload(client, run):
    rid = _save(client, run, [_edited_row(run, "501", qty="57")])
    fresh = TestClient(main.app)                                    # new client, same store
    loaded = fresh.get(f"/api/reviews/{rid}").json()
    assert loaded["rows"][0]["original"]["qty"] == "50"
    assert loaded["rows"][0]["corrected"]["qty"] == "57"
    assert [i["mark"] for i in _weekly(fresh)] == ["501"]


# ── export ───────────────────────────────────────────────────────────────────

def test_export_contains_corrected_value_and_engine_original_is_preserved(client, run):
    bars = [dict(b) for b in run["bars"]]
    edited = next(b for b in bars if b["mark"] == "501")
    edited["qty"] = 57
    rows = _export(client, run, bars)
    qty_col = rows[0].index(next(h for h in rows[0] if h.lower().startswith("qty")))
    mark_col = 0
    exported = {r[mark_col]: r[qty_col] for r in rows[1:] if r}
    assert exported["501"] == "57"
    # Vista's prediction is untouched in the immutable engine evidence…
    [source] = classic_evidence.read(None, run["source_run_id"], "source")
    orig = source["rows"][edited["source_row_id"]]
    assert orig["qty"] == 50
    # …and the export's correction event is evidence awaiting review, not gold.
    [event] = classic_evidence.read(None, kind="correction")
    assert (event["original_row"]["qty"], event["corrected_row"]["qty"]) == (50, 57)
    assert event["review_state"] == "UNREVIEWED" and event["gold"] is False


def test_export_twice_records_one_correction_event(client, run):
    bars = [dict(b) for b in run["bars"]]
    next(b for b in bars if b["mark"] == "501")["qty"] = 57
    _export(client, run, bars)
    _export(client, run, bars)
    assert len(classic_evidence.read(None, kind="correction")) == 1


def test_no_edit_export_creates_no_correction(client, run):
    _export(client, run, [dict(b) for b in run["bars"]])
    assert classic_evidence.read(None, kind="correction") == []
    assert _weekly(client) == []


def test_export_with_added_and_deleted_bars_is_allowed(client, run):
    bars = [dict(b) for b in run["bars"] if b["mark"] != "S500"]
    added = {**bars[0], "mark": "X1", "qty": 4, "source_row_id": None, "source_rule": "",
             "rule_mark": "", "review_flag": ""}
    rows = _export(client, run, bars + [added])
    marks = [r[0] for r in rows[1:] if r]
    assert "X1" in marks and "S500" not in marks
