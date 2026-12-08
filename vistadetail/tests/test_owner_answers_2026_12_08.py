"""Owner decisions of 2026-12-08 (rule review answers).

1. A corner L with no leg entered is length 0 and flagged DRAFT.
3. Right-angle mat / edge bars are type 17, never type 8.
5. Feet typed as a rounded decimal (5.667) never change a count.
8. G2 V1 takes the 90-degree bend deduction on all four G2 templates.
9. The G2 Expanded Top rounds B bars up (the expanded box keeps ROUND).
10. G6 keeps D72G Table C's 6" wall; G4 stays at a 9" minimum.
12. Wingwall 10-ft panels round up to the next whole panel.
"""

import io
import contextlib

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.hooks import bend_reduce
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.rules.wingwall_rules import _panels
from vistadetail.engine.schema import is_draft_row, snap_feet
from vistadetail.engine.templates import TEMPLATE_REGISTRY as T


def _gen(name, inputs=None):
    with contextlib.redirect_stdout(io.StringIO()):
        return generate_barlist(T[name], inputs or {}, ReasoningLogger(sheet=None), call_ai=False)


def _rows(rows, mark):
    return [b for b in rows if (b.rule_mark or b.mark) == mark]


# 1 + 3
def test_corner_l_without_leg_is_draft_and_never_type_8():
    g4 = _rows(_gen("Slab on Grade", {"has_edge_beam": "yes",
                                      "edge_fab_form": "straight + corner L"}), "G4")
    assert len(g4) == 1
    assert g4[0].length_in == 0 and g4[0].bend_type != "8"
    assert is_draft_row(g4[0]) and "corner L leg length not entered" in g4[0].review_flag


def test_corner_l_with_leg_is_type_17():
    (g4,) = _rows(_gen("Slab on Grade", {"has_edge_beam": "yes", "edge_return_in": 24.0,
                                         "edge_fab_form": "straight + corner L"}), "G4")
    assert (g4.bend_type, g4.leg_b_in, g4.leg_c_in) == ("17", 24.0, 24.0)
    assert g4.length_in == 48 - bend_reduce("shape_1", "#4")


# 5
@pytest.mark.parametrize("typed, inches", [(5.667, 68.0), (5.917, 71.0), (10.167, 122.0),
                                           (5.666, 68.0), (7.0, 84.0)])
def test_typed_feet_snap_to_the_sixteenth(typed, inches):
    assert snap_feet(typed) * 12 == inches


def test_real_off_grid_feet_are_left_alone():
    assert snap_feet(5.6) == 5.6          # 67.2", 0.0125" from the nearest 1/16 mark


def test_g2_default_counts_do_not_move_from_float_noise():
    rows = _gen("G2 Inlet")
    assert _rows(rows, "A1")[0].qty == 6  # was 7 from 68.004"


# 8
@pytest.mark.parametrize("name", ["G2 Inlet", "G2 Inlet Top",
                                  "G2 Expanded Inlet", "G2 Expanded Inlet Top"])
def test_g2_v1_takes_the_bend_deduction(name):
    (v1,) = _rows(_gen(name), "V1")
    legs = sum(x for x in (v1.leg_a_in, v1.leg_b_in, v1.leg_c_in) if x)
    assert v1.length_in == pytest.approx(legs - bend_reduce("shape_1", v1.size))


# 9
def test_expanded_top_b_rounds_up():
    # Y = 6'-0": E = 13", 13/6 = 2.17 -> 3 over the notch (ROUND gave 2)
    (b1,) = _rows(_gen("G2 Expanded Inlet Top", {"y_dim_ft": 6.0}), "B1")
    assert b1.qty == 8


# 10
def test_g6_keeps_the_6_inch_wall_g4_stays_9():
    from vistadetail.engine.rules import RULE_REGISTRY as R
    for inlet, expected in (("G6", 6.0), ("G4", 9.0)):
        p = T["G Inlet"].parse_and_validate({"inlet_type": inlet, "wall_thick_in": 6})
        with contextlib.redirect_stdout(io.StringIO()):
            R[f"rule_{inlet.lower()}_geometry"](p, ReasoningLogger(sheet=None))
        assert p.t_in == expected


# 12
@pytest.mark.parametrize("length_ft, panels", [(10, 1), (10.2, 2), (12, 2), (15, 2), (25, 3),
                                               (35, 4), (45, 5), (5, 1)])
def test_wingwall_panels_round_up(length_ft, panels):
    assert _panels(length_ft) == panels
