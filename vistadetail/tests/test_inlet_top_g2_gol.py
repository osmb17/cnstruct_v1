"""GOL Inlet Top (DRAFT) on the G2 Inlet Top pattern (2026-11-22).

Source: the G2 Inlet Top (straight grate-side verticals H + 1'-0", horizontals
with 1'-0" legs EE) applied to the whole-unit GOL wall schedule (D72A).
The D72A plan closes the opening with the grate or cover frame, so there
is no deck: no A/B bars, right angles or hoops.  Synthetic default inputs.
"""
from vistadetail.tests._inlet_top_g2_pattern import (
    check_full_draft_barlist, check_horizontals_g2_form,
    check_vertical_follows_height_and_lap, run)

LABEL = "GOL"


def test_full_draft_barlist_at_the_defaults():
    # box interior = D72A: 4'-6" across x 2'-11 3/8" (owner 2026-11-26), T 6":
    # bars 5'-0" x 3'-6", round(2 x (60 + 42) / 8) + 2 = 28 (Table C #5 @8)
    check_full_draft_barlist(LABEL, "HWT HWB HLT HLB VB".split(), ("#5", 28))


def test_horizontals_have_one_foot_legs_each_end():
    check_horizontals_g2_form(LABEL)


def test_vertical_is_top_height_plus_the_lap():
    check_vertical_follows_height_and_lap(LABEL)


def test_log_names_the_plan_sheet_for_no_deck():
    _, _, log = run(LABEL)
    assert "D72A plan Type GOL" in log
