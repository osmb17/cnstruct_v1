"""G5 Inlet Top (DRAFT) on the G2 Inlet Top pattern (2026-11-22).

Source: the G2 Inlet Top (straight grate-side verticals H + 1'-0", horizontals
with 1'-0" legs EE) applied to the whole-unit G5 wall schedule (D72B).
The D72B plan closes the opening with the grate or cover frame, so there
is no deck: no A/B bars, right angles or hoops.  Synthetic default inputs.
"""
from vistadetail.tests._inlet_top_g2_pattern import (
    check_full_draft_barlist, check_horizontals_g2_form,
    check_vertical_follows_height_and_lap, run)

LABEL = "G5"


def test_full_draft_barlist_at_the_defaults():
    # interior 2'-0" x 3'-0", T 6": bars 2'-6" x 3'-6", round(2 x (30 + 42) / 6) + 2 = 26
    # CH + CS: the curb bar and the curved offset dowel (owner 2026-11-25)
    by = check_full_draft_barlist(LABEL, "TW TL HW HL VB CH CS".split(), ("#3", 26))
    cs = by["CS"]
    assert (cs.size, cs.bend_type, cs.leg_a_in, cs.leg_b_in, cs.leg_c_in, cs.leg_d_in) == \
        ("#3", "0", 30.0, 6.0, 1.5, 6.0)


def test_horizontals_have_one_foot_legs_each_end():
    check_horizontals_g2_form(LABEL)


def test_vertical_is_top_height_plus_the_lap():
    check_vertical_follows_height_and_lap(LABEL)


def test_log_names_the_plan_sheet_for_no_deck():
    _, _, log = run(LABEL)
    assert "D72B plan Type G5" in log
