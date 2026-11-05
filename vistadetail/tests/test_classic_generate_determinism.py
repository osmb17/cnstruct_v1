"""
Classic smoke test: /api/generate is deterministic.

Two Generate calls with identical inputs must return the same barlist rows
(marks, sizes, quantities, lengths) and totals. Only the per-run evidence
identifier may differ. Asserts existing behaviour; no engine values are pinned.
"""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from fastapi.testclient import TestClient  # noqa: E402

from api import db, history, main  # noqa: E402

TEMPLATE = "G2 Expanded Inlet Top"
INPUTS = {"total_height_ft": "8'-0\""}
ENGINEERING_FIELDS = ("mark", "size", "qty", "length_in", "shape", "bend_type")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    return TestClient(main.app)


def _generate(client):
    r = client.post("/api/generate", json={"template": TEMPLATE, "inputs": INPUTS})
    assert r.status_code == 200, r.text
    return r.json()


def _rows(run):
    return [tuple(b[f] for f in ENGINEERING_FIELDS) for b in run["bars"]]


def test_generate_twice_returns_identical_engineering_rows_and_totals(client):
    first, second = _generate(client), _generate(client)
    assert first["bars"], "expected a non-empty barlist"
    assert _rows(first) == _rows(second)
    for key in ("mark_count", "total_bars", "total_weight_lb"):
        assert first[key] == second[key]


def test_each_generate_gets_a_fresh_run_id_and_row_ids_are_unique(client):
    first, second = _generate(client), _generate(client)
    assert first["source_run_id"] != second["source_run_id"]
    ids = [b["source_row_id"] for b in first["bars"]]
    assert all(ids) and len(set(ids)) == len(ids)
