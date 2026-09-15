"""G3/G5 curb-specific engine contracts for the isolated SVG work."""
from __future__ import annotations

from experiments.draft.draft.g35_curb import CURB_RISE, contract
from experiments.draft.draft import g35_curb
from experiments.draft.render_g1 import bars_for, inputs


def _bars(inlet_type):
    raw = inputs({"inlet_type": inlet_type})
    return bars_for(raw)


def test_g3_curb_is_a_distinct_tall_vertical_and_horizontal_family():
    c = contract("G3", _bars("G3"))
    assert c.rise_in == CURB_RISE
    assert c.curb_marks == ("VC", "CH")


def test_g5_curb_uses_splice_dowels_not_g3_tall_verticals():
    c = contract("G5", _bars("G5"))
    assert c.curb_marks == ("CH", "CS")
    assert "VC" not in c.curb_marks


def test_curb_only_marks_have_physical_section_geometry():
    for inlet_type, marks in (("G3", {"VC", "CH"}), ("G5", {"CS", "CH"})):
        raw = inputs({"inlet_type": inlet_type})
        g = g35_curb.build(bars_for(raw), raw)
        from experiments.draft.draft.review_sheet import schedule
        from experiments.draft.draft import render_g1
        assert g.review_only
        assert not g.aa_bars and not g.plan_bars
        for mark in marks:
            assert f'<td>{mark}</td>' in schedule(g.engine_bars)
        for svg in (render_g1.render_aa(g), render_g1.render_plan(g)):
            assert "CURB UNRESOLVED" in svg
            assert 'id="bar-' not in svg and 'id="leader-' not in svg
