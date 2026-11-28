"""GT3 Inlet Top (DRAFT) on the G2 Inlet Top pattern (2026-11-22).

Source: the G2 Inlet Top (straight grate-side verticals H + 1'-0", horizontals
with 1'-0" legs EE) applied to the whole-unit GT3 wall schedule (D72D).
The D72D plan closes the opening with the grate or cover frame, so there
is no deck: no A/B bars, right angles or hoops.  Synthetic default inputs.
"""
from vistadetail.tests._inlet_top_g2_pattern import (
    check_full_draft_barlist, check_horizontals_g2_form,
    check_vertical_follows_height_and_lap, run)

LABEL = "GT3"


def test_full_draft_barlist_at_the_defaults():
    # interior 2'-0" x 6'-4 3/4", T 6": bars 2'-6" x 6'-11", round(2 x (30 + 83) / 6) + 1 = 39 (GT3's own +1)
    check_full_draft_barlist(LABEL, "HW HL CV CL VB W6".split(), ("#5", 39))


def test_horizontals_have_one_foot_legs_each_end():
    check_horizontals_g2_form(LABEL)


def test_vertical_is_top_height_plus_the_lap():
    check_vertical_follows_height_and_lap(LABEL)


def test_log_names_the_plan_sheet_for_no_deck():
    _, _, log = run(LABEL)
    assert "D72D plan Type GT3" in log


def test_curb_vertical_takes_the_lap_instead_of_the_slab_foot():
    """The whole unit's CV is an extended wall vertical, H + 9" with a 1'-0"
    foot into the bottom slab.  A top has no slab: straight, H + 9" + lap."""
    _, by, _ = run(LABEL)
    cv = by["CV"]
    assert (cv.size, cv.shape, cv.bend_type) == ("#5", "Str", "")
    assert cv.qty == 14                      # floor(83 / 6) + 1, the whole unit's form
    assert cv.length_in == 24.0 + 9.0 + 12.0
    _, lap, _ = run(LABEL, vert_lap_in=18)
    assert lap["CV"].length_in == 24.0 + 9.0 + 18.0
