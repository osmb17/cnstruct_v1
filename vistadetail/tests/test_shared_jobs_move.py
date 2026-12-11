"""tools/shared_jobs_move.py: what moving staff jobs to the shared owner would do.

Only the pure planner is exercised (no database). Synthetic ids and names.
"""
from __future__ import annotations

from tools.shared_jobs_move import plan

OWNER = "staff:vista"
STAFF = ["u_a", "u_b"]


def test_two_people_holding_the_same_job_blocks_the_move():
    p = plan(STAFF, OWNER,
             rosters=[("u_a", "Sample Rd", "T-1"), ("u_b", "Sample Rd", "T-1"), ("u_a", "Other", "T-2")],
             review_keys=[], counts={"runs": {"u_a": 3, "u_b": 1}})
    assert p["blocked"] is True
    assert p["roster_conflicts"] == [{"project": "Sample Rd", "job_number": "T-1", "owners": ["u_a", "u_b"]}]


def test_a_roster_already_under_the_shared_owner_is_a_conflict_too():
    p = plan(STAFF, OWNER, rosters=[("u_a", "Sample Rd", "T-1"), (OWNER, "Sample Rd", "T-1")],
             review_keys=[], counts={})
    assert p["blocked"] and p["roster_conflicts"][0]["owners"] == ["staff:vista", "u_a"]


def test_a_shared_review_session_key_blocks_the_move():
    p = plan(STAFF, OWNER, rosters=[], review_keys=[("u_a", "s1"), ("u_b", "s1"), ("u_b", "s2")], counts={})
    assert p["blocked"] and p["review_conflicts"] == [{"session_key": "s1", "owners": ["u_a", "u_b"]}]


def test_customers_are_never_moved():
    p = plan(STAFF, OWNER, rosters=[("u_customer", "Sample Rd", "T-1"), ("u_a", "Sample Rd", "T-1")],
             review_keys=[("u_customer", "s1"), ("u_a", "s1")],
             counts={"runs": {"u_a": 2, "u_customer": 9}})
    assert not p["blocked"]
    assert p["moves"] == {"runs": {"u_a": 2}}


def test_separate_jobs_move_cleanly():
    p = plan(STAFF, OWNER, rosters=[("u_a", "Sample Rd", "T-1"), ("u_b", "Other", "T-2")],
             review_keys=[("u_a", "s1"), ("u_b", "s2")],
             counts={"runs": {"u_a": 2, "u_b": 1}, "reviews": {"u_a": 1}, "job_rosters": {}, "classic_evidence": {}})
    assert not p["blocked"] and not p["nothing_to_do"]
    assert p["moves"]["runs"] == {"u_a": 2, "u_b": 1}


def test_nothing_to_do():
    assert plan(STAFF, OWNER, [], [], {"runs": {}})["nothing_to_do"] is True
