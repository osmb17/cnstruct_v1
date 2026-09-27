"""
Tests for the classic feedback flywheel (api/feedback.py + store plumbing).

Classic "Review & correct" corrections flatten into the same correction/bug
shapes the CnstructPRO backend serves, so the Weekly Feedback Review and Bug
List panels can triage both sources. Triage state lives inside each review
row's JSON (no schema change); a re-save must carry it over instead of wiping
the week's curation.
"""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from api import feedback  # noqa: E402
from api.main import ReviewRowIn, SaveReviewRequest, _review_to_store  # noqa: E402


def _sample_review(rid: int = 7, **overrides) -> dict:
    req = SaveReviewRequest(
        source="classic",
        template="Straight Headwall",
        job_info={"Project": "SM3273", "Job #": "42"},
        overall_note="checked against Dane's 7-14 barlist",
        row_count=12,
        rows=[
            ReviewRowIn(
                mark="CB", status="edited", note="outside face leg is T+4",
                original={"mark": "CB", "qty": "12", "c": "1'-0\"", "notes": "old"},
                corrected={"mark": "CB", "qty": "12", "c": "1'-2\"", "notes": "new"},
            ),
            ReviewRowIn(mark="X1", status="added", original=None,
                        corrected={"mark": "X1", "size": "#4", "qty": "4"}),
            ReviewRowIn(mark="VW", status="deleted", corrected=None,
                        original={"mark": "VW", "size": "#5", "qty": "9"}),
        ],
    )
    review = _review_to_store(req)
    review.update({"id": rid, "created_at": "2026-07-20 10:00"}, **overrides)
    return review


class TestFlatten:
    def test_rows_become_corrections(self):
        corrections, job_feedback = feedback.flatten_reviews([_sample_review()])
        assert [c["row_idx"] for c in corrections] == [0, 1, 2]
        assert all(c["job_id"] == "classic-7" for c in corrections)
        assert all(c["curation_status"] == "pending" for c in corrections)
        # Edited rows report only the changed fields, in grid order.
        edited = corrections[0]
        assert edited["field"] == "c, notes"
        assert edited["old_value"] == 'c=1\'-0", notes=old'
        assert edited["new_value"] == 'c=1\'-2", notes=new'
        assert edited["note"] == "outside face leg is T+4"
        # Added/deleted rows summarize the whole bar on one side.
        assert corrections[1]["field"] == "added row"
        assert corrections[1]["old_value"] == ""
        assert "mark=X1" in corrections[1]["new_value"]
        assert corrections[2]["field"] == "deleted row"
        assert corrections[2]["new_value"] == ""
        # The review-level note surfaces as job feedback for the group banner.
        assert job_feedback == [{
            "job_id": "classic-7",
            "comment": "checked against Dane's 7-14 barlist",
            "low_confidence": False,
        }]

    def test_job_label_and_ids(self):
        corrections, _ = feedback.flatten_reviews([_sample_review()])
        assert corrections[0]["filename"] == "Straight Headwall · SM3273 · #42"
        assert feedback.parse_classic_job_id("classic-7") == 7
        assert feedback.parse_classic_job_id("CN_20260714_x") is None
        assert feedback.parse_classic_job_id("classic-notanum") is None


class TestTriage:
    def test_triage_and_bug_lifecycle(self):
        review = _sample_review()
        rows = review["rows"]
        assert feedback.apply_triage(rows, 0, "bug")
        assert feedback.apply_triage(rows, 1, "gold")
        assert not feedback.apply_triage(rows, 99, "gold")  # bad index → no-op
        with pytest.raises(ValueError):
            feedback.apply_triage(rows, 0, "meh")

        corrections, _ = feedback.flatten_reviews([review])
        assert [c["curation_status"] for c in corrections] == ["bug", "gold", "pending"]

        # Bug list: only the bug row, open by default.
        bugs = feedback.flatten_bugs([review])
        assert len(bugs) == 1 and bugs[0]["status"] == "open"

        # Resolve with a note; the filter views split open/resolved.
        assert feedback.apply_bug_status(rows, 0, "resolved", "fixed in headwall_rules")
        bugs = feedback.flatten_bugs([review])
        assert bugs[0]["status"] == "resolved"
        assert bugs[0]["resolution"] == "fixed in headwall_rules"
        assert bugs[0]["resolved_at"]
        assert feedback.flatten_bugs([review], "open") == []
        # Reopen clears the resolution.
        assert feedback.apply_bug_status(rows, 0, "open")
        assert feedback.flatten_bugs([review])[0]["resolution"] == ""
        # Non-bug rows can't take a bug status (they left the list).
        assert not feedback.apply_bug_status(rows, 1, "resolved")

    def test_carry_curation_on_resave(self):
        old = _sample_review()["rows"]
        feedback.apply_triage(old, 0, "bug")
        feedback.apply_triage(old, 1, "gold")
        # Re-save drafts: same CB edit (reworded), the added row, plus a new one.
        new = [
            {"mark": "CB", "status": "edited", "original": {"c": "1'-0\""},
             "corrected": {"c": "1'-2\""}, "note": "reworded"},
            {"mark": "X1", "status": "added", "original": None, "corrected": {"mark": "X1"}},
            {"mark": "ZZ", "status": "edited", "original": {"qty": "1"},
             "corrected": {"qty": "2"}, "note": ""},
        ]
        carried = feedback.carry_curation(old, new)
        assert carried[0]["curation"]["status"] == "bug"
        assert carried[1]["curation"]["status"] == "gold"
        assert "curation" not in carried[2]  # new correction starts pending


class TestSqliteFlywheelStore:
    @pytest.fixture()
    def store(self, tmp_path, monkeypatch):
        from api import history
        monkeypatch.setattr(history, "_DB_PATH", tmp_path / "test_history.db")
        return history

    def test_full_list_triage_write_and_carry(self, store):
        review = _sample_review()
        review.pop("id"), review.pop("created_at")
        rid = store.save_review(review)

        full = store.list_reviews_full()
        assert len(full) == 1 and full[0]["id"] == rid
        assert len(full[0]["rows"]) == 3

        # Triage → write rows back → visible on the next full read.
        rows = full[0]["rows"]
        assert feedback.apply_triage(rows, 0, "bug")
        assert store.update_review_rows(rid, rows)
        again = store.list_reviews_full()[0]["rows"]
        assert again[0]["curation"]["status"] == "bug"

        # A re-save through the normal save path keeps the triage (carry-over).
        resave = _sample_review()
        resave.pop("id"), resave.pop("created_at")
        assert store.save_review(resave, review_id=rid) == rid
        kept = store.list_reviews_full()[0]["rows"]
        assert kept[0]["curation"]["status"] == "bug"
        assert store.update_review_rows(9999, rows) is False
