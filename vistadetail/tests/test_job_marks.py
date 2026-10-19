"""Job-wide bar numbering for whole-job packages (vistadetail/engine/job_marks.py)."""
from __future__ import annotations

from dataclasses import asdict

import pytest

from vistadetail.engine.job_marks import (
    MAX_PER_SERIES, SUPPORTED_SIZES, JobMarkError, assign_job_marks, decode_mark, mark_for,
    verify_unambiguous,
)
from vistadetail.engine.schema import BarRow


def _bar(size, shape="Str", mark="X", qty=1, length=60.0):
    return BarRow(mark=mark, size=size, qty=qty, length_in=length, shape=shape)


def test_classic_convention_below_100():
    assert mark_for(4, False, 0) == "400"
    assert mark_for(4, False, 99) == "499"
    assert mark_for(6, True, 1) == "S601"
    assert mark_for(10, False, 5) == "1005"


def test_99_to_100_transition_uses_the_extended_form_without_colliding():
    assert mark_for(4, False, 99) == "499"
    assert mark_for(4, False, 100) == "4100"         # not "500", which is the first #5 bar
    assert mark_for(5, False, 0) == "500"
    assert mark_for(4, True, 100) == "S4100"
    assert mark_for(5, False, 143) == "5143"          # the form seen in Vista's aSa releases
    assert mark_for(10, False, 100) == "10100"


def test_every_issuable_mark_is_unique_and_decodes_to_one_slot():
    seen = {}
    for straight in (False, True):
        for size in SUPPORTED_SIZES:
            for n in range(MAX_PER_SERIES + 1):
                m = mark_for(size, straight, n)
                assert m not in seen, (m, seen.get(m), (straight, size, n))
                seen[m] = (straight, size, n)
                assert decode_mark(m) == [(straight, size, n)], m
    assert len(seen) == 2 * len(SUPPORTED_SIZES) * (MAX_PER_SERIES + 1)


def test_straight_and_bent_series_never_share_a_mark():
    bent = {mark_for(s, False, n) for s in SUPPORTED_SIZES for n in range(300)}
    straight = {mark_for(s, True, n) for s in SUPPORTED_SIZES for n in range(300)}
    assert not bent & straight


def test_counters_continue_across_structures_in_package_order():
    a = [_bar("#4", "U"), _bar("#4"), _bar("#5", "L")]
    b = [_bar("#4", "U"), _bar("#4"), _bar("#4")]
    rows, mapping = assign_job_marks([("si_a", a), ("si_b", b)])
    assert [r.mark for r in rows[0]] == ["400", "S400", "500"]
    assert [r.mark for r in rows[1]] == ["401", "S401", "S402"]
    assert [(m.structure_instance_id, m.original_mark, m.exported_mark) for m in mapping] == [
        ("si_a", "X", "400"), ("si_a", "X", "S400"), ("si_a", "X", "500"),
        ("si_b", "X", "401"), ("si_b", "X", "S401"), ("si_b", "X", "S402")]


def test_rows_are_copies_and_only_the_mark_changes():
    a = [_bar("#6", "U", mark="H1", qty=7, length=81.5)]
    before = [asdict(x) for x in a]
    rows, _ = assign_job_marks([("si_a", a)])
    assert [asdict(x) for x in a] == before                     # input untouched
    out = asdict(rows[0][0])
    assert out.pop("mark") == "600"
    before[0].pop("mark")
    assert out == before[0]


def test_large_job_crosses_100_without_duplicates():
    a = [_bar("#4", "U") for _ in range(150)]
    b = [_bar("#5", "U") for _ in range(10)]
    rows, mapping = assign_job_marks([("si_a", a), ("si_b", b)])
    marks = [m.exported_mark for m in mapping]
    assert len(set(marks)) == len(marks)
    assert rows[0][99].mark == "499" and rows[0][100].mark == "4100" and rows[0][149].mark == "4149"
    assert rows[1][0].mark == "500"
    verify_unambiguous(marks)


def test_blocks_instead_of_guessing():
    with pytest.raises(JobMarkError):
        assign_job_marks([("si_a", [_bar("#2")])])                  # unsupported size
    with pytest.raises(JobMarkError):
        assign_job_marks([("si_a", [_bar("N/A")])])                 # not a #N size
    with pytest.raises(JobMarkError):
        assign_job_marks([("si_a", [_bar("#4")]), ("si_a", [_bar("#4")])])   # same instance twice
    with pytest.raises(JobMarkError):
        mark_for(4, False, MAX_PER_SERIES + 1)
    with pytest.raises(JobMarkError):
        verify_unambiguous(["400", "400"])
