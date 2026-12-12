"""GDO / GO / OS Inlet Top (DRAFT): a whole unit's wall cage on an existing box.

No barlist exists for any of these tops. Each template runs the whole unit's
own wall rule over the top's height and interior, drops the bottom mat, and
flags every row DRAFT. Values here are synthetic.
"""
import contextlib
import io

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import is_draft_row
from vistadetail.engine.templates import TEMPLATE_REGISTRY

# label -> (whole unit, how to give the whole unit the same wall height)
UNITS = {
    "GDO": ("GDO Inlet", lambda h: {"y_dim_ft": h}),
    "GO":  ("GO Inlet",  lambda h: {"y_dim_ft": h}),
    # the OS cage is H + rim + slab; box_height_ft sets the cage directly
    "OS":  ("OS Inlet",  lambda h: {"y_dim_ft": h, "box_height_ft": h}),
}
LABELS = sorted(UNITS)
HORIZ = ("HWT", "HWB", "HLT", "HLB")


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
def test_no_bottom_mat_and_every_row_is_draft(label):
    bars, _ = _top(label, vert_lap_in=12)
    assert set(bars) == {"VB", *HORIZ}
    for m, b in bars.items():
        assert is_draft_row(b), m


@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize("h_ft", [2.0, 3.5, 6.5])
def test_horizontals_equal_the_whole_unit_at_the_plan_interior(label, h_ft):
    """Same interior, same wall height, H >= 2'-0": the top's horizontals are
    the whole unit's rows, bar for bar. Nothing was re-derived."""
    name, same_height = UNITS[label]
    top, _ = _top(label, wall_height_ft=h_ft)
    unit, _ = _run(name, **same_height(h_ft))
    for m in HORIZ:
        assert _bar(top[m]) == _bar(unit[m]), m


def test_whole_units_are_untouched():
    """Nominal whole units still print their reference rows, not drafts."""
    gdo, _ = _run("GDO Inlet")
    assert (gdo["BM1"].qty, gdo["BM2"].qty, gdo["VB"].qty) == (11, 16, 37)
    assert gdo["VB"].length_in == 94.0     # 6'-11" leg + 1'-0" foot - 1" bend (#4)
    assert (gdo["HWT"].qty, gdo["HWB"].qty) == (8, 20)
    go, _ = _run("GO Inlet")
    assert (go["VB"].qty, go["HWT"].qty, go["HWB"].qty) == (29, 8, 14)
    os_, _ = _run("OS Inlet")
    assert os_["VB"].leg_c_in == 87.0      # 7'-3" leg
    assert os_["HWB"].qty == 18
    for unit in (gdo, go, os_):
        assert not any(is_draft_row(b) for b in unit.values())


@pytest.mark.parametrize("label", LABELS)
def test_interior_is_editable(label):
    """interior + 2T - 6", the whole-unit length form, on the entered interior."""
    bars, log = _top(label, int_width_ft=4.5, int_length_ft=3.25,
                     wall_thick_in=6, wall_height_ft=3.0)
    # body of the U; 1'-0" tails relabel it to type 17 (C = body)
    assert bars["HWT"].leg_c_in == 60.0     # 54 + 12 - 6
    assert bars["HLT"].leg_c_in == 45.0     # 39 + 12 - 6
    assert bars["HWT"].length_in == 81.0    # 60 + 2 x 12 - 3" (2 bends, #5)
    assert "interior; the grate / cover and frame fit is not checked" in log


@pytest.mark.parametrize("label", LABELS)
def test_plan_interior_raises_no_interior_warning(label):
    _, log = _top(label)
    assert "fit is not checked" not in log
    assert "is a DRAFT" in log


@pytest.mark.parametrize("label", LABELS)
def test_short_top_clamps_the_band_to_the_wall(label):
    """Under 2'-0" there is no room for the plan's 2'-0" band: one course per
    full 6" of wall, no below-top tier; the bar itself is the whole unit's."""
    short, _ = _top(label, wall_height_ft=14 / 12)
    full, _ = _top(label, wall_height_ft=2.0)
    assert short["HWT"].qty == 4 and short["HLT"].qty == 4    # 2 courses x 2 walls
    assert "HWB" not in short and "HLB" not in short
    assert "clamped" in short["HWT"].review_flag
    assert "top 2ft" not in short["HWT"].notes and "under 2ft" in short["HWT"].notes
    assert "top 2ft" in full["HWT"].notes
    for m in ("HWT", "HLT"):
        assert _bar(short[m])[2:] == _bar(full[m])[2:]
        assert short[m].size == full[m].size


@pytest.mark.parametrize("label", LABELS)
def test_verticals_default_to_the_g2_top_lap(label):
    """No lap entered: the G2 Inlet Top's grate-side vertical, straight
    H + 1'-0" (owner, 2026-11-22: build the tops like the G2 top)."""
    bars, log = _top(label, wall_height_ft=2.0)
    vb = bars["VB"]
    assert vb.shape == "Str" and vb.length_in == 24.0 + 12.0
    assert is_draft_row(vb) and "G2 Inlet Top" in vb.review_flag
    assert "NOT generated" not in log


@pytest.mark.parametrize("label", LABELS)
def test_verticals_with_an_entered_lap(label):
    bars, _ = _top(label, int_width_ft=4.5, int_length_ft=3.25,
                   wall_height_ft=14 / 12, vert_lap_in=12)
    vb = bars["VB"]
    assert vb.size == "#4" and vb.shape == "Str"
    assert vb.qty == 37                    # round(2 x (60 + 45) / 6) + 2
    assert vb.length_in == 26.0            # 14" + 12" entered lap


@pytest.mark.parametrize("label", LABELS)
def test_vertical_count_rule_is_the_whole_units(label):
    top, _ = _top(label, vert_lap_in=12)
    unit, _ = _run(UNITS[label][0])
    assert top["VB"].qty == unit["VB"].qty


@pytest.mark.parametrize("label", LABELS)
def test_quantities_scale_with_number_of_tops(label):
    one, _ = _top(label, vert_lap_in=12)
    three, _ = _top(label, vert_lap_in=12, num_structures=3)
    for m, b in one.items():
        assert three[m].qty == 3 * b.qty, m


@pytest.mark.parametrize("label", LABELS)
def test_drafts_can_be_approved(label):
    from api.main import _approval_blockers
    t = TEMPLATE_REGISTRY[f"{label} Inlet Top"]
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(t, t.input_defaults(), ReasoningLogger(sheet=None),
                                call_ai=False)
    assert any(is_draft_row(b) for b in bars)
    assert _approval_blockers(bars) == ""          # owner 2026-12-02: approving is the sign-off
