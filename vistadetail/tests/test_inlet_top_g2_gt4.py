"""GT4 Inlet Top (DRAFT) on the G2 Inlet Top pattern (2026-11-22).

Source: the G2 Inlet Top (straight grate-side verticals H + 1'-0", horizontals
with 1'-0" legs EE) applied to the whole-unit GT4 wall schedule (D72D).
The D72D plan closes the opening with the grate or cover frame, so there
is no deck: no A/B bars, right angles or hoops.  Synthetic default inputs.
"""
from vistadetail.tests._inlet_top_g2_pattern import (
    check_full_draft_barlist, check_horizontals_g2_form,
    check_vertical_follows_height_and_lap, run)

LABEL = "GT4"


def test_full_draft_barlist_at_the_defaults():
    # interior 3'-0" x 6'-4 3/4", T 8": bars 3'-10" x 7'-3", round(2 x (46 + 87) / 6) + 2 = 46
    check_full_draft_barlist(LABEL, "HW HL CV CL VB W6".split(), ("#5", 46))


def test_horizontals_have_one_foot_legs_each_end():
    check_horizontals_g2_form(LABEL)


def test_vertical_is_top_height_plus_the_lap():
    check_vertical_follows_height_and_lap(LABEL)


def test_log_names_the_plan_sheet_for_no_deck():
    _, _, log = run(LABEL)
    assert "D72D plan Type GT4" in log
