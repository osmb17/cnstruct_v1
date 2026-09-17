"""Preserve transcription; reject invalid numeric payloads before writers run."""
import pytest
from fastapi.testclient import TestClient

from api.main import app


@pytest.fixture
def client(monkeypatch, tmp_path):
    from api import history, db
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    return TestClient(app)


def payload(**changes):
    row = dict(mark="S-1", size="#5", qty=6, length="8-9", shape="U",
               bend_type="2", leg_a="0-10", leg_b="8-0",
               ref="Sheet S3, schedule row 7", notes="transcribed schedule")
    row.update(changes)
    return {"bars": [row], "title": "Schedule transcription"}


@pytest.mark.parametrize("changes", [
    {"length": "nan"}, {"length": "inf"}, {"length": "1e309"},
    {"length": "4'-0 1/0\""},
    {"leg_a": "nan"}, {"leg_a": "inf"}, {"leg_a": "-2"},
    {"leg_a": "not a dimension"}, {"leg_a": "4'-0 1/0\""},
])
def test_invalid_explicit_dimensions_reject_request(client, changes):
    response = client.post("/api/export_bars/csv", json=payload(**changes))
    assert response.status_code == 400
    assert "S-1" in response.json()["detail"]


def test_valid_schedule_transcription_does_not_call_engine(client, monkeypatch):
    import api.main as api
    monkeypatch.setattr(api, "generate_barlist", lambda *a, **kw: pytest.fail("engine called"))
    response = client.post("/api/export_bars/csv", json=payload())
    assert response.status_code == 200
    assert "S-1" in response.text
    assert "Sheet S3, schedule row 7" in response.text
    assert "transcribed schedule" in response.text


def test_one_bad_row_rejects_entire_export(client):
    data = payload()
    data["bars"].append({**data["bars"][0], "mark": "BAD", "leg_b": "oops"})
    response = client.post("/api/export_bars/csv", json=data)
    assert response.status_code == 400
    assert "BAD" in response.json()["detail"]


@pytest.mark.parametrize("route", ["/api/generate", "/api/export/csv"])
def test_malformed_gold_is_a_client_error_at_generation_and_export(client, monkeypatch, tmp_path, route):
    from vistadetail.engine import gold_overrides as gold
    monkeypatch.setattr(gold, "_OVERRIDES_DIR", tmp_path)
    gold.override_path("Flat Slab").write_text("Mark,Size,Qty,Length\nM,#99,2,48\n")
    response = client.post(route, json={"template": "Flat Slab", "inputs": {}, "call_ai": False})
    assert response.status_code == 422
    assert "Invalid gold override" in response.json()["detail"]


def test_gold_csv_export_preserves_origin_and_transcribed_mark(client, monkeypatch, tmp_path):
    from vistadetail.engine import gold_overrides as gold
    monkeypatch.setattr(gold, "_OVERRIDES_DIR", tmp_path)
    gold.override_path("Flat Slab").write_text("Mark,Size,Qty,Length,Ref\nMANUAL,#5,2,48,S3/D2\n")
    response = client.post("/api/export/csv", json={"template": "Flat Slab", "inputs": {}, "call_ai": False})
    assert response.status_code == 200
    assert "MANUAL" in response.text
    assert "S3/D2" in response.text
    assert "GOLD OVERRIDE" in response.text
    assert "sha256:" in response.text
