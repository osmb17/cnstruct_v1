"""G6 Inlet Top (DRAFT) on the G2 Inlet Top pattern (2026-11-22).

Source: the G2 Inlet Top (straight grate-side verticals H + 1'-0", horizontals
with 1'-0" legs EE) applied to the whole-unit G6 wall schedule (D72B).
The D72B plan closes the opening with the grate or cover frame, so there
is no deck: no A/B bars, right angles or hoops.  Synthetic default inputs.
"""
from vistadetail.tests._inlet_top_g2_pattern import (
    check_full_draft_barlist, check_horizontals_g2_form,
    check_vertical_follows_height_and_lap, run)

LABEL = "G6"


def test_full_draft_barlist_at_the_defaults():
    # owner 2026-11-25: #4 @ 6 top 2', #3 @ 6 below, verts #3 @ 6; legacy
    # interior 2'-11 3/4" x 4'-0", U body interior - 6" up to the inch = 2'-6" x 3'-6":
    # round(2 x (30 + 42) / 6) + 2 = 26
    by = check_full_draft_barlist(LABEL, "TW TL HW HL VB CS".split(), ("#3", 26))
    assert by["TW"].size == "#4" and by["HW"].size == "#3"
    # the notched bar: the G5 offset dowel with a 2'-0" tail (owner 2026-11-25)
    cs = by["CS"]
    assert (cs.size, cs.bend_type, cs.leg_a_in, cs.leg_b_in, cs.leg_c_in, cs.leg_d_in) == \
        ("#3", "0", 24.0, 6.0, 1.5, 6.0)


def test_horizontals_have_one_foot_legs_each_end():
    check_horizontals_g2_form(LABEL)


def test_vertical_is_top_height_plus_the_lap():
    check_vertical_follows_height_and_lap(LABEL)


def test_log_names_the_plan_sheet_for_no_deck():
    _, _, log = run(LABEL)
    assert "D72B plan Type G6" in log


def test_g6_u_bar_body_is_2_6_and_type_17():
    """Owner 2026-11-25: "make it 2-6 for the U-bar"; Dane: type 17 for 1'-0"
    tails and above."""
    _, by, _ = run(LABEL)
    tw = by["TW"]
    assert tw.bend_type == "17" and tw.leg_c_in == 30.0 and (tw.leg_b_in, tw.leg_d_in) == (12.0, 12.0)
