"""GDO Inlet Top (DRAFT) on the G2 Inlet Top pattern (2026-11-22).

Source: the G2 Inlet Top (straight grate-side verticals H + 1'-0", horizontals
with 1'-0" legs EE) applied to the whole-unit GDO wall schedule (D72E).
The D72E plan closes the opening with the grate or cover frame, so there
is no deck: no A/B bars, right angles or hoops.  Synthetic default inputs.
"""
from vistadetail.tests._inlet_top_g2_pattern import (
    check_full_draft_barlist, check_horizontals_g2_form,
    check_vertical_follows_height_and_lap, run)

LABEL = "GDO"


def test_full_draft_barlist_at_the_defaults():
    # interior 4'-9" x 2'-11 3/8", T 6": bars 5'-3" x 3'-6", round(2 x (63 + 42) / 6) + 2 = 37
    check_full_draft_barlist(LABEL, "HWT HWB HLT HLB VB".split(), ("#4", 37))


def test_horizontals_have_one_foot_legs_each_end():
    check_horizontals_g2_form(LABEL)


def test_vertical_is_top_height_plus_the_lap():
    check_vertical_follows_height_and_lap(LABEL)


def test_log_names_the_plan_sheet_for_no_deck():
    _, _, log = run(LABEL)
    assert "D72E plan Type GDO" in log
