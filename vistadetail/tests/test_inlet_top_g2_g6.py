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
    # legacy interior 2'-11 3/4" x 4'-0", bars interior - 6": (floor(29.75/12)+1) x 2 + (floor(42/12)+1) x 2 = 14 @12
    check_full_draft_barlist(LABEL, "W1 W2 VB".split(), ("#4", 14))


def test_horizontals_have_one_foot_legs_each_end():
    check_horizontals_g2_form(LABEL)


def test_vertical_is_top_height_plus_the_lap():
    check_vertical_follows_height_and_lap(LABEL)


def test_log_names_the_plan_sheet_for_no_deck():
    _, _, log = run(LABEL)
    assert "D72B plan Type G6" in log


def test_g6_wall_u_bars_keep_the_whole_units_bend_type():
    """G4/G6 wall U-bars stay off type 17 on purpose (CLAUDE.md, 2026-10-30)."""
    _, by, _ = run(LABEL)
    assert {by["W1"].bend_type, by["W2"].bend_type} == {""}
