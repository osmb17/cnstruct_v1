"""G1 / G3 / G5 / G6 / GT1-GT4 / OL / GOL Inlet Top (DRAFT), 2026-11-20.

Same builder as the GDO/GO/OS tops: each runs the whole unit's own wall
rule over the top's height and interior, no bottom mat, every row DRAFT,
verticals the G2 top's straight H + 1'-0" (2026-11-22). Values here are synthetic.
"""
import contextlib
import io

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import is_draft_row
from vistadetail.engine.templates import TEMPLATE_REGISTRY

# label -> (whole unit, inputs that give it the same wall height), its horizontal marks
UNITS = {
    "G1":  ("G Inlet", lambda h: {"inlet_type": "G1", "y_dim_ft": h}, ("TW", "TL", "HW", "HL")),
    "G3":  ("G Inlet", lambda h: {"inlet_type": "G3", "y_dim_ft": h}, ("TW", "TL", "HW", "HL")),
    "G5":  ("G Inlet", lambda h: {"inlet_type": "G5", "y_dim_ft": h}, ("TW", "TL", "HW", "HL")),
    "G6":  ("G Inlet", lambda h: {"inlet_type": "G6", "y_dim_ft": h, "x_dim_ft": 4.0}, ("TW", "TL", "HW", "HL")),
    "GT1": ("GT1 Inlet", lambda h: {"y_dim_ft": h}, ("HW", "HL")),
    "GT2": ("GT2 Inlet", lambda h: {"y_dim_ft": h}, ("HW", "HL")),
    "GT3": ("GT3 Inlet", lambda h: {"y_dim_ft": h}, ("HW", "HL")),
    "GT4": ("GT4 Inlet", lambda h: {"y_dim_ft": h}, ("HW", "HL")),
    # the OL cage follows H, the GOL cage the box height; give both the same
    "OL":  ("OL Inlet", lambda h: {"y_dim_ft": h, "box_height_ft": h}, ("HWT", "HWB", "HLT", "HLB")),
    "GOL": ("GOL Inlet", lambda h: {"y_dim_ft": h, "box_height_ft": h}, ("HWT", "HWB", "HLT", "HLB")),
}
LABELS = sorted(UNITS)
from vistadetail.engine.rules.inlet_top_draft_rules import APPROVED_TOPS  # noqa: E402
BAND_UNITS = ["G1", "G3", "G5", "G6", "OL", "GOL"]   # the others are one tier


def _run(name, **over):
    t = TEMPLATE_REGISTRY[name]
    raw = t.input_defaults()
    raw.update(over)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
    return {b.rule_mark: b for b in bars}, out.getvalue()


def _top(label, **over):
    return _run(f"{label} Inlet Top", **over)


def _bar(b):
    return (b.size, b.qty, b.length_in, b.shape, b.bend_type,
            b.leg_a_in, b.leg_b_in, b.leg_c_in, b.leg_d_in, b.leg_g_in)


@pytest.mark.parametrize("label", LABELS)
def test_registered_next_to_the_whole_unit(label):
    assert f"{label} Inlet Top" in TEMPLATE_REGISTRY
    assert UNITS[label][0] in TEMPLATE_REGISTRY


@pytest.mark.parametrize("label", LABELS)
def test_no_mat_no_slab_and_every_row_is_draft(label):
    bars, _ = _top(label, vert_lap_in=12)
    horiz = set(UNITS[label][2])
    assert horiz <= set(bars) and "VB" in bars
    assert not {"BM1", "BM2", "A", "B", "HP"} & set(bars)
    for m, b in bars.items():
        # owner 2026-11-26: G-inlet tops approved -> no DRAFT rows
        assert is_draft_row(b) == (label not in APPROVED_TOPS), m


@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize("h_ft", [2.0, 3.5, 6.5])
def test_horizontals_equal_the_whole_unit_at_the_plan_interior(label, h_ft):
    """Same interior, same wall height, H >= 2'-0": the top's horizontals are
    the whole unit's rows, bar for bar. Nothing was re-derived."""
    name, same_height, horiz = UNITS[label]
    top, _ = _top(label, wall_height_ft=h_ft)
    unit, _ = _run(name, **same_height(h_ft))
    for m in horiz:
        if label == "G6":
            # owner 2026-11-25: the top's U body is rounded UP to the inch
            # (2'-5 3/4" -> 2'-6"); everything but the length / body matches
            t, u = _bar(top[m]), _bar(unit[m])
            assert (t[0], t[1], t[3], t[4]) == (u[0], u[1], u[3], u[4]), m
            assert 0 <= t[2] - u[2] < 1.0, m
            continue
        assert _bar(top[m]) == _bar(unit[m]), m


@pytest.mark.parametrize("label", LABELS)
def test_vertical_count_rule_is_the_whole_units(label):
    top, _ = _top(label, vert_lap_in=12, wall_height_ft=6.5)
    name, same_height, _h = UNITS[label]
    unit, _ = _run(name, **same_height(6.5))
    if label == "G6":
        assert top["VB"].qty == unit["V1"].qty + unit["V2"].qty
    elif label == "G3":
        # the whole unit splits the ring into VB (not curb side, n - 4) and
        # VC (curb side); a top has no curb, so it carries the full ring
        assert top["VB"].qty == unit["VB"].qty + 4
    else:
        assert top["VB"].qty == unit["VB"].qty
    assert top["VB"].shape == "Str"
    assert top["VB"].length_in == 78.0 + 12.0


@pytest.mark.parametrize("label", LABELS)
def test_verticals_default_to_the_g2_top_lap(label):
    """No lap entered: the G2 Inlet Top's grate-side vertical, straight
    H + 1'-0" (owner, 2026-11-22: build the tops like the G2 top)."""
    bars, log = _top(label, wall_height_ft=2.0)
    vb = bars["VB"]
    assert vb.shape == "Str" and vb.length_in == 24.0 + 12.0
    if label in APPROVED_TOPS:      # owner 2026-11-26: approved, no flag
        assert not is_draft_row(vb) and not vb.review_flag
    else:
        assert is_draft_row(vb) and "G2 Inlet Top" in vb.review_flag
    assert "NOT generated" not in log


@pytest.mark.parametrize("label", BAND_UNITS)
def test_short_top_clamps_the_band_to_the_wall(label):
    """Under 2'-0" there is no room for the plan's 2'-0" band: the band rows
    at the whole unit's own count form over the courses that fit, no
    below-top tier."""
    short, _ = _top(label, wall_height_ft=14 / 12)
    full, _ = _top(label, wall_height_ft=2.0)
    band = [m for m in UNITS[label][2] if m.startswith("T") or m.endswith("T")]
    below = [m for m in UNITS[label][2] if m not in band]
    for m in band:
        assert m in short and "clamped" in short[m].review_flag
        assert _bar(short[m])[2:] == _bar(full[m])[2:]
        assert short[m].qty == (3 if label in ("OL", "GOL") else 4)   # 2 courses: c + 1 / c x 2
    for m in below:
        assert m not in short


@pytest.mark.parametrize("label", ["GT1", "GT2", "GT3", "GT4"])
def test_single_tier_units_are_not_clamped(label):
    short, log = _top(label, wall_height_ft=1.0)
    assert "clamped" not in log
    for m in UNITS[label][2]:
        assert m in short


def test_gt_tops_carry_the_curb_rows_the_whole_unit_emits():
    for label, marks in (("GT1", {"CV", "CL"}), ("GT2", {"CV", "CL"}), ("GT4", {"CV", "CL"})):
        bars, _ = _top(label)
        assert marks <= set(bars), label
        unit, _ = _run(f"{label} Inlet", y_dim_ft=2.0)
        for m in marks:
            assert _bar(bars[m]) == _bar(unit[m]), (label, m)
            assert is_draft_row(bars[m])
    # GT3's curb vertical is a full-height extended wall vertical (H + 9" leg,
    # 1'-0" foot into the slab): on a top the foot becomes the lap, straight
    bars, log = _top("GT3", wall_height_ft=2.0)
    unit, _ = _run("GT3 Inlet", y_dim_ft=2.0)
    cv = bars["CV"]
    assert cv.shape == "Str" and cv.bend_type == "" and cv.length_in == 33.0 + 12.0
    assert cv.qty == unit["CV"].qty          # the whole unit leg is H + 9" = 2'-9"
    assert is_draft_row(cv) and "NOT generated" not in log


@pytest.mark.parametrize("label", LABELS)
def test_quantities_scale_with_number_of_tops(label):
    one, _ = _top(label, vert_lap_in=12)
    three, _ = _top(label, vert_lap_in=12, num_structures=3)
    for m, b in one.items():
        assert three[m].qty == 3 * b.qty, m


def test_whole_units_are_untouched():
    g1, _ = _run("G Inlet", inlet_type="G1")
    assert (g1["TW"].qty, g1["HL"].qty, g1["VB"].qty) == (8, 22, 26)
    gt1, _ = _run("GT1 Inlet")
    assert (gt1["VB"].qty, gt1["HW"].qty, gt1["CV"].qty) == (40, 30, 50)
    ol, _ = _run("OL Inlet")
    assert (ol["HWT"].qty, ol["VB"].qty) == (5, 32)
    for unit in (g1, gt1):
        assert not any(is_draft_row(b) for b in unit.values())


@pytest.mark.parametrize("label", LABELS)
def test_drafts_cannot_be_approved(label):
    from api.main import _approval_blockers
    t = TEMPLATE_REGISTRY[f"{label} Inlet Top"]
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(t, t.input_defaults(), ReasoningLogger(sheet=None),
                                call_ai=False)
    blockers = _approval_blockers(bars) or ""
    if label in APPROVED_TOPS:      # owner 2026-11-26: G-inlet tops approved
        assert "DRAFT" not in blockers
    else:
        assert blockers.startswith("Approval blocked: DRAFT row(s)")
