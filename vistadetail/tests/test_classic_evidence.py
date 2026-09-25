"""Source binding and evidence tests use an isolated existing-history database."""
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from api import classic_evidence as bank, db, history, main
from api.serializers import bar_row_to_dict
from vistadetail.engine.schema import BarRow


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)


@pytest.fixture
def source():
    bars = [BarRow(mark="S500", size="#5", qty=12, length_in=63, source_rule="test_rule"),
            BarRow(mark="U501", size="#5", qty=2, length_in=80, shape="U", bend_type="2",
                   leg_a_in=12, leg_b_in=40, leg_c_in=12, source_rule="test_rule")]
    source = bank.snapshot(None, "Flat Slab", {"thickness": 4}, bars)
    rows = [{**bar_row_to_dict(b), "source_row_id": rid} for rid, b in zip(source["rows"], bars)]
    return source, rows


def resolve(source, rows):
    return bank.resolve(None, source["template"], source["inputs"], source["id"],
                        source["source_input_revision"], rows)


def test_no_edit_is_engine_and_no_fake_event(source):
    s, rows = source
    bars, export = resolve(s, rows)
    assert all(r["trust_state"] == "ENGINE_GENERATED" for r in export["rows"])
    assert not bank.read(None, kind="correction")
    assert not bank.read(None, kind="confirmation")
    assert [b.mark for b in resolve(s, None)[0]] == [b.mark for b in bars]


def test_quantity_original_delta_binding_idempotency_and_no_gold(source):
    s, rows = source
    rows[0]["qty"] = 14
    rows[0]["trust_state"] = "ENGINE_GENERATED"  # ignored client claim
    for _ in range(3):
        bars, evidence = resolve(s, rows)
        assert bars[0].qty == 14
        assert bars[0].source_rule == "test_rule"
        assert bars[0].trust_state == "HUMAN_EDITED"
        assert evidence["rows"][0]["trust_state"] == "HUMAN_EDITED"
    corrections = bank.read(None, kind="correction")
    assert len(corrections) == 1
    event = corrections[0]
    assert event["original_row"]["qty"] == 12
    assert event["corrected_row"]["qty"] == 14
    assert event["changed_fields"] == ["qty"]
    assert event["source_run_id"] == s["id"]
    assert event["source_input_revision"] == s["source_input_revision"]
    assert event["source_row_id"] == rows[0]["source_row_id"]
    assert event["engine_version"] == s["engine_version"]
    assert event["timestamp"] and event["provenance"]["actor_id"] is None
    assert event["gold"] is False and event["review_state"] == "UNREVIEWED"
    assert bank.read(None, s["id"])[0]["rows"][rows[0]["source_row_id"]]["qty"] == 12


def test_dimension_text_and_numeric_changes_preserve_original(source):
    s, rows = source
    rows[1]["edit_fields"] = {"a": "1'-2\"", "length": "7'-0\""}
    bars, _ = resolve(s, rows)
    assert bars[1].leg_a_in == 14 and bars[1].length_in == 84
    ev = bank.read(None, kind="correction")[0]
    assert ev["original_row"]["leg_a_in"] == 12
    assert ev["original_row"]["length_in"] == 80
    assert set(ev["changed_fields"]) == {"leg_a_in", "length_in"}


@pytest.mark.parametrize("field,value", [
    ("qty", 1.5), ("qty", 0), ("qty", True), ("qty", "oops"),
    ("qty", "NaN"), ("qty", float("inf")), ("qty", float("nan")),
    ("length_in", float("inf")), ("length_in", float("nan")),
    ("length_in", -1), ("length_in", None), ("length_in", "broken"),
    ("size", "#99"), ("mark", ""), ("mark", "bad\x00mark"),
    ("shape", "<svg>"), ("notes", "bad\rrecord"),
    ("legs", {"a": {"in": float("nan")}}), ("legs", {"oops": 1}),
    ("edit_fields", {"a": "oops"}), ("edit_fields", {"length": "1'-0 1/0\""}),
    ("edit_fields", {"spacing": "oops"}),
    ("source_rule", "gold_override"), ("review_flag", "forged"),
    ("spacing", "not a supported row field"),
    ("qty", 9007199254740992), ("notes", "bad\ud800text"),
])
def test_malformed_edits_reject_whole_batch_without_capture(source, field, value):
    s, rows = source
    rows[0]["qty"] = 14
    rows[1][field] = value
    with pytest.raises((ValueError, TypeError)):
        resolve(s, rows)
    assert not bank.read(None, kind="correction")


@pytest.mark.parametrize("edit", [
    {"bend_type": "unknown-chart"},
    {"shape": "L", "bend_type": ""},
])
def test_unrecognized_bend_type_exports_with_review_flag(source, edit):
    s, rows = source
    rows[1].update(edit)
    bars, _ = resolve(s, rows)
    assert "review required" in bars[1].review_flag
    assert bank.read(None, kind="correction")


def test_input_change_and_other_run_reject_old_edits(source):
    s, rows = source
    rows[0]["qty"] = 14
    with pytest.raises(ValueError, match="Stale"):
        bank.resolve(None, s["template"], {"thickness": 8}, s["id"], s["source_input_revision"], rows)
    b = bank.snapshot(None, s["template"], s["inputs"], [BarRow(**r) for r in s["rows"].values()])
    bars, evidence = resolve(b, rows)  # rows from another run export as user-added rows
    assert [r["value_origin"] for r in evidence["rows"]] == ["HUMAN_ADDED", "HUMAN_ADDED"]
    assert len(evidence["removed_source_row_ids"]) == 2


@pytest.mark.parametrize("action,count,added,removed", [
    ("drop", 1, 0, 1), ("duplicate", 2, 1, 1), ("foreign", 2, 1, 1), ("empty", 0, 0, 2),
    ("new", 3, 1, 0),
])
def test_added_or_removed_rows_still_export(source, action, count, added, removed):
    s, rows = source
    if action == "drop": rows.pop()
    if action == "duplicate": rows[1] = deepcopy(rows[0])
    if action == "foreign": rows[0]["source_row_id"] = "other-run-row"
    if action == "empty": rows = []
    if action == "new":
        extra = deepcopy(rows[0]); extra.pop("source_row_id"); extra["mark"] = "S599"
        rows.append(extra)
    bars, evidence = resolve(s, rows)
    assert len(bars) == count
    added_rows = [r for r in evidence["rows"] if r["value_origin"] == "HUMAN_ADDED"]
    assert len(added_rows) == added
    assert all("added by user" in r["final_row"]["review_flag"] for r in added_rows)
    assert len(evidence["removed_source_row_ids"]) == removed
    assert len({r["source_row_id"] for r in evidence["rows"]}) == count


def test_reorder_stays_attached_to_same_source(source):
    s, rows = source
    rid = rows[0]["source_row_id"]
    rows[0]["qty"] = 14
    bars, evidence = resolve(s, list(reversed(rows)))
    assert bars[1].qty == 14 and bars[1].mark == "S500"
    assert evidence["rows"][1]["source_row_id"] == rid


def test_confirmation_is_explicit_independent_and_version_specific(source):
    s, rows = source
    bank.confirm(None, s["id"], rows[0]["source_row_id"])
    assert not bank.read(None, kind="correction")
    assert resolve(s, rows)[1]["rows"][0]["trust_state"] == "HUMAN_CONFIRMED"
    rows[0]["qty"] = 14
    _, e = resolve(s, rows)
    assert e["rows"][0]["trust_state"] == "HUMAN_EDITED"
    correction_id = e["rows"][0]["correction_id"]
    assert len(bank.candidates(None, False)) == 1
    bank.confirm(None, s["id"], rows[0]["source_row_id"], correction_id)
    assert resolve(s, rows)[1]["rows"][0]["trust_state"] == "HUMAN_CONFIRMED"
    assert bank.candidates(None, True)[0]["candidate_state"] == "REGRESSION_CANDIDATE"
    assert bank.candidates(None, True)[0]["gold"] is False
    rows[0]["qty"] = 15
    assert resolve(s, rows)[1]["rows"][0]["trust_state"] == "HUMAN_EDITED"


def test_gates_cannot_be_bypassed_by_edits(source):
    s, rows = source
    rows[0]["length_in"] = 800
    rows[1]["legs"]["r"]["in"] = 1
    bars, _ = resolve(s, rows)
    assert "mill stock" in bars[0].review_flag
    assert "bend-dim mismatch" in bars[1].review_flag


def test_corrupt_entries_are_skipped_and_legacy_bank_untouched(source):
    s, rows = source
    review_id = history.save_review({"source": "classic", "rows": [{"mark": "old", "note": "legacy"}]})
    before = history.load_review(review_id)
    with history._connect() as conn:
        for i, raw in enumerate(["{broken", "[]", '{"schema_version":1,"id":"bad2","kind":"correction"}']):
            conn.execute("INSERT INTO classic_evidence VALUES (?,?,?,?)", (f"bad{i}", "local", "correction", raw))
    rows[0]["qty"] = 14
    resolve(s, rows)
    assert len(bank.candidates(None)) == 1
    assert history.load_review(review_id) == before
    with history._connect() as conn:
        assert conn.execute("SELECT count(*) FROM classic_evidence WHERE id LIKE 'bad%'").fetchone()[0] == 3


def test_owner_isolation(source):
    s, rows = source
    assert not bank.read("someone-else", s["id"])
    with pytest.raises(ValueError, match="unavailable"):
        bank.resolve("someone-else", s["template"], s["inputs"], s["id"], s["source_input_revision"], rows)


def test_real_api_generation_export_evidence_and_candidates():
    client = TestClient(main.app)
    req = {"template": "Flat Slab", "inputs": {}}
    generated = client.post("/api/generate", json=req)
    assert generated.status_code == 200, generated.text
    data = generated.json()
    data["bars"][0]["qty"] += 1
    request = {**req, "bars": data["bars"], "source_run_id": data["source_run_id"],
               "source_input_revision": data["source_input_revision"]}
    for _ in range(2):
        response = client.post("/api/export/csv", json=request)
        assert response.status_code == 200, response.text
        record = client.get('/api/classic/evidence/' + response.headers['X-CNSTRUCT-Evidence-ID']).json()
        assert record["rows"][0]["trust_state"] == "HUMAN_EDITED"
        assert record["artifact_sha256"]
    candidates = client.get('/api/classic/candidates?reviewed=false').json()["candidates"]
    assert len(candidates) == 1
    confirm = client.post('/api/classic/confirmations', json={"source_run_id": data["source_run_id"],
        "source_row_id": data["bars"][0]["source_row_id"], "correction_id": candidates[0]["id"]})
    assert confirm.status_code == 200
    assert len(client.get('/api/classic/candidates?reviewed=true').json()["candidates"]) == 1
    request.pop("source_run_id")
    assert client.post('/api/export/csv', json=request).status_code == 422


@pytest.mark.parametrize("route", ["csv", "pdf", "xml", "xml-asa", "xlsx", "cutplan"])
def test_every_classic_row_export_rejects_unbound_rows(route, source):
    _, rows = source
    response = TestClient(main.app).post(f"/api/export/{route}", json={"template": "Flat Slab", "bars": rows})
    assert response.status_code == 422, response.text


def test_failed_writer_does_not_record_successful_export(source, monkeypatch):
    s, rows = source
    rows[0]["qty"] += 1
    def broken_writer(*args):
        raise RuntimeError("writer failure")
    monkeypatch.setattr(main, "barlist_to_rows", broken_writer)
    response = TestClient(main.app, raise_server_exceptions=False).post('/api/export/csv', json={
        "template": s["template"], "inputs": s["inputs"], "bars": rows,
        "source_run_id": s["id"], "source_input_revision": s["source_input_revision"]})
    assert response.status_code == 500
    assert len(bank.read(None, kind="correction")) == 1
    assert not bank.read(None, kind="export")


def test_evidence_schema_matches_local_and_hosted():
    assert db.TABLES["classic_evidence"] == history._TABLES["classic_evidence"]


def test_export_records_server_owned_origin_and_preserves_first_provenance(source):
    s, rows = source
    rows[0]["qty"] += 1
    client = TestClient(main.app)
    request = {"template": s["template"], "inputs": s["inputs"], "bars": rows,
               "source_run_id": s["id"], "source_input_revision": s["source_input_revision"],
               "edited_by": "Detailer", "origin": "forged_gold_promotion"}
    response = client.post('/api/export/csv', json=request)
    assert response.status_code == 200, response.text
    first = bank.read(None, kind="correction")
    assert len(first) == 1
    assert first[0]["provenance"] == {
        "actor_id": None, "claimed_editor": "Detailer", "origin": "classic_validated_export"}
    assert first[0]["gold"] is False
    request["edited_by"] = "Later editor"
    response = client.post('/api/export/csv', json=request)
    assert response.status_code == 200, response.text
    assert bank.read(None, kind="correction") == first


@pytest.mark.parametrize("format", ["csv", "pdf", "xml", "xml-asa", "xlsx"])
def test_successful_writers_record_exact_final_rows(format):
    client = TestClient(main.app)
    data = client.post('/api/generate', json={"template": "Flat Slab"}).json()
    data['bars'][0]['qty'] += 1
    req = {"template": "Flat Slab", "bars": data['bars'], "source_run_id": data['source_run_id'],
           "source_input_revision": data['source_input_revision']}
    response = client.post('/api/export/' + format, json=req)
    assert response.status_code == 200, response.text
    record = bank.read(None, response.headers['X-CNSTRUCT-Evidence-ID'])[0]
    assert record['rows'][0]['final_row']['qty'] == data['bars'][0]['qty']
    assert record['rows'][0]['trust_state'] == 'HUMAN_EDITED'
    assert record['rows'][1]['trust_state'] == 'ENGINE_GENERATED'


def test_engine_version_change_requires_new_review(source, monkeypatch):
    s, rows = source
    monkeypatch.setattr(bank, 'engine_version', lambda: 'new-engine')
    with pytest.raises(ValueError, match='version changed'):
        resolve(s, rows)


def test_mark_size_shape_and_notes_are_explicit_human_changes(source):
    s, rows = source
    rows[0].update(mark='S600', size='#6', shape='L', bend_type='1', notes='human spacing note: 6 in')
    bars, _ = resolve(s, rows)
    assert bars[0].mark == 'S600' and bars[0].size == '#6'
    assert bars[0].shape == 'L' and bars[0].length_in == 63  # no guessed formula
    event = bank.read(None, kind='correction')[0]
    assert set(event['changed_fields']) == {'mark', 'size', 'shape', 'bend_type', 'notes'}
    assert event['original_row']['mark'] == 'S500'


def test_corrupt_source_rejects_only_its_dependent_exports(source):
    import json
    s, rows = source
    corrupted = deepcopy(s)
    corrupted['rows'][rows[0]['source_row_id']]['qty'] = 12345
    with history._connect() as conn:
        conn.execute('UPDATE classic_evidence SET payload=? WHERE id=?', (json.dumps(corrupted), s['id']))
    with pytest.raises(ValueError, match='unavailable'):
        resolve(s, rows)
    independent = bank.snapshot(None, 'Flat Slab', {}, [BarRow(mark='M', size='#5', qty=2, length_in=48)])
    assert resolve(independent, None)[0][0].qty == 2


@pytest.mark.parametrize('text,expected', [('5-3', 63), ('5.25', 63), ('63"', 63), ('5\'-3"', 63)])
def test_review_dimension_units(source, text, expected):
    s, rows = source
    rows[0]['edit_fields'] = {'length': text}
    bars, _ = resolve(s, rows)
    assert bars[0].length_in == expected
    assert not bank.read(None, kind='correction')
