"""
Tests for the correction-review store (api/main.py + api/history.py).

Reviews record Dane's barlist corrections as (original, corrected, note) pairs,
for both classic engine runs and PRO extractions. The payload normalizer must
reject unknown sources/statuses, and the SQLite store must round-trip a review
(insert, list, load, update-in-place, delete) without touching the user's real
history.db (the tests point _DB_PATH at a temp file).
"""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from api.main import ReviewRowIn, SaveReviewRequest, _review_to_store  # noqa: E402
from fastapi import HTTPException  # noqa: E402


def _sample_request(**overrides) -> SaveReviewRequest:
    base = dict(
        source="classic",
        template="Straight Headwall",
        job_info={"Project": "SM3273", "Job #": "42", "Detailer": ""},
        inputs={"h_ft": 5.0},
        overall_note="checked against Dane's 7-14 barlist",
        row_count=12,
        rows=[
            ReviewRowIn(
                mark="CB",
                status="edited",
                note="outside face leg is T+4, not T+2",
                original={"qty": "12", "c": "1'-0\""},
                corrected={"qty": "12", "c": "1'-2\""},
            ),
            ReviewRowIn(mark="X1", status="added", original=None,
                        corrected={"size": "#4", "qty": "4", "length": "3'-0\""}),
        ],
    )
    base.update(overrides)
    return SaveReviewRequest(**base)


class TestReviewToStore:
    def test_normalizes_and_counts(self):
        review = _review_to_store(_sample_request())
        assert review["source"] == "classic"
        assert review["template"] == "Straight Headwall"
        # Blank job_info values are dropped, filled ones kept.
        assert review["job_info"] == {"Project": "SM3273", "Job #": "42"}
        assert review["row_count"] == 12
        assert len(review["rows"]) == 2
        assert review["rows"][0]["note"].startswith("outside face")
        assert review["rows"][1]["original"] is None

    def test_rejects_unknown_source(self):
        with pytest.raises(HTTPException) as exc:
            _review_to_store(_sample_request(source="excel"))
        assert exc.value.status_code == 422

    def test_rejects_unknown_row_status(self):
        req = _sample_request()
        req.rows[0].status = "tweaked"
        with pytest.raises(HTTPException) as exc:
            _review_to_store(req)
        assert exc.value.status_code == 422

    def test_rejects_oversized_review(self):
        req = _sample_request()
        req.rows = [ReviewRowIn(mark=str(i)) for i in range(501)]
        with pytest.raises(HTTPException) as exc:
            _review_to_store(req)
        assert exc.value.status_code == 422


class TestSqliteReviewStore:
    @pytest.fixture()
    def store(self, tmp_path, monkeypatch):
        from api import history
        monkeypatch.setattr(history, "_DB_PATH", tmp_path / "test_history.db")
        return history

    def test_roundtrip_insert_list_load_delete(self, store):
        review = _review_to_store(_sample_request())
        rid = store.save_review(review)

        entries = store.list_reviews()
        assert len(entries) == 1
        assert entries[0]["id"] == rid
        assert entries[0]["template"] == "Straight Headwall"
        assert entries[0]["correction_count"] == 2
        assert entries[0]["row_count"] == 12

        loaded = store.load_review(rid)
        assert loaded is not None
        assert loaded["job_info"]["Project"] == "SM3273"
        assert loaded["inputs"] == {"h_ft": 5.0}
        assert loaded["rows"][0]["corrected"]["c"] == "1'-2\""
        assert loaded["rows"][1]["status"] == "added"

        store.delete_review(rid)
        assert store.load_review(rid) is None
        assert store.list_reviews() == []

    def test_resave_with_id_updates_in_place(self, store):
        rid = store.save_review(_review_to_store(_sample_request()))
        updated = _review_to_store(_sample_request(overall_note="second pass"))
        updated["rows"] = updated["rows"][:1]
        assert store.save_review(updated, review_id=rid) == rid

        entries = store.list_reviews()
        assert len(entries) == 1
        assert entries[0]["overall_note"] == "second pass"
        assert entries[0]["correction_count"] == 1

    def test_resave_with_stale_id_inserts_fresh(self, store):
        review = _review_to_store(_sample_request())
        rid = store.save_review(review, review_id=999)  # no such row -> insert
        assert rid != 999
        assert store.load_review(rid) is not None

    def test_pro_review_stores_job_reference(self, store):
        req = _sample_request(source="pro", template="bid_set_04.pdf",
                              pro_job_id="CN_20260717_abc", inputs={})
        rid = store.save_review(_review_to_store(req))
        loaded = store.load_review(rid)
        assert loaded["source"] == "pro"
        assert loaded["pro_job_id"] == "CN_20260717_abc"
