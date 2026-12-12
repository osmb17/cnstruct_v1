"""The second batch of DRAFT top pages (G1/G3/G5/G6, GT1-GT4, OL, GOL; 2026-11-20).

Same rule as the GDO/GO/OS pages: the sheets draw no separate top, so each
top page is the whole unit's own section stopped at the top of the existing
box, H read from the top's own height, no slab, mat or floor tags. The whole
units' pages are unchanged (top mode is opt-in). The G6 plan also gets the
"No Pipe" page the other G plans already had.
"""
from __future__ import annotations

import contextlib
import io

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web import bar_zones, diagram_gallery

# top, its page, (whole unit, inputs), upper-wall zone, vertical zone, rows tagged with a lap entered
_TOPS = [
    ("G1 Inlet Top", "Section A-A (D72B)", ("G Inlet", {"inlet_type": "G1"}), "wall_upper", "wall_perimeter", 3),
    ("G3 Inlet Top", "Section B-B (D72B)", ("G Inlet", {"inlet_type": "G3"}), "wall_upper", "wall_perimeter", 3),
    # G5: TL, HL, VB + the curb bar CH and the offset dowel CS (owner 2026-11-25)
    ("G5 Inlet Top", "Section D-D (D72B)", ("G Inlet", {"inlet_type": "G5"}), "wall_upper", "wall_perimeter", 5),
    # G6: TL, HL, VB (the G1/G3/G5 wall pattern since 2026-11-25)
    ("G6 Inlet Top", "Section E-E (D72B)", ("G Inlet", {"inlet_type": "G6"}), "wall_upper", "wall_right", 3),
    ("GT1 Inlet Top", "Section B-B (D72D)", ("GT1 Inlet", {}), "wall_horiz", "wall_vert", 4),   # HL VB CV CL
    ("GT2 Inlet Top", "Section C-C (D72D)", ("GT2 Inlet", {}), "wall_horiz", "wall_vert", 4),
    ("GT3 Inlet Top", "Section D-D (D72D)", ("GT3 Inlet", {}), "wall_horiz", "wall_vert", 4),   # CV straight (G2 top lap)
    ("GT4 Inlet Top", "Section E-E (D72D)", ("GT4 Inlet", {}), "wall_horiz", "wall_vert", 4),
    ("OL Inlet Top", "Section D-D (D72A)", ("OL Inlet", {}), "wall_upper", "wall_perimeter", 3),
    ("GOL Inlet Top", "Section C-C (D72A)", ("GOL Inlet", {}), "wall_upper", "wall_perimeter", 3),
]
_IDS = [t[0] for t in _TOPS]


def _gallery(name, **over):
    t = TEMPLATE_REGISTRY[name]
    raw = t.input_defaults()
    raw.update(over)
    with contextlib.redirect_stdout(io.StringIO()):
        return diagram_gallery.render_gallery(name, diagram_gallery.add_diagram_annotations(raw))


def _section(name, view, **over):
    return next(v for v in _gallery(name, **over) if v["name"] == view)


@pytest.mark.parametrize("name, view, whole, upper, vert, n", _TOPS, ids=_IDS)
def test_the_top_page_is_the_whole_units_section_stopped_at_the_box(name, view, whole, upper, vert, n):
    v = _section(name, view)
    assert v["png"]
    assert upper in v["zones"] and vert in v["zones"]
    assert not {"floor", "floor_across"} & set(v["zones"])
    assert any(h["field"] == "wall_height_ft" for h in v["hotspots"])
    assert not any(h["field"] == "y_dim_ft" for h in v["hotspots"])


@pytest.mark.parametrize("name, view, whole, upper, vert, n", _TOPS, ids=_IDS)
def test_a_short_top_still_draws_and_tags(name, view, whole, upper, vert, n):
    for h in (2.0, 1.0, 6.0):
        v = _section(name, view, wall_height_ft=h)
        assert v["png"] and upper in v["zones"] and vert in v["zones"], h


@pytest.mark.parametrize("name, view, whole, upper, vert, n", _TOPS, ids=_IDS)
def test_every_top_row_has_a_tag_target_on_its_page(name, view, whole, upper, vert, n):
    t = TEMPLATE_REGISTRY[name]
    raw = t.input_defaults()
    raw["vert_lap_in"] = 24
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
    zones = set(_section(name, view, vert_lap_in=24)["zones"])
    tagged = 0
    for b in bars:
        z = bar_zones.zone_for(name, b.source_rule, b.rule_mark, view)
        if z[0] is None:
            continue
        assert z[0] in zones, (b.rule_mark, z)
        tagged += 1
    assert tagged == n


@pytest.mark.parametrize("name, view, whole, upper, vert, n", _TOPS, ids=_IDS)
def test_the_whole_unit_page_is_unchanged(name, view, whole, upper, vert, n):
    """Top mode is opt-in: the whole unit still draws its slab, mat and
    floor tags, and reads H from its own field."""
    wname, over = whole
    v = _section(wname, view, **over)
    assert {"floor", "floor_across"} <= set(v["zones"])
    assert any(h["field"] == "y_dim_ft" for h in v["hotspots"])


def test_the_g6_plan_has_its_no_pipe_page():
    names = [v["name"] for v in _gallery("G Inlet", inlet_type="G6")]
    assert "Standard Plan (D72B)" in names
    assert "Standard Plan, No Pipe (D72B)" in names
    assert names.index("Standard Plan, No Pipe (D72B)") < names.index("Section E-E (D72B)")
