"""The DRAFT tops' section pages (GDO / GO / OS Inlet Top, 2026-11-20).

D72A and D72E draw no separate top: the top is the upper band of the whole
unit's own section. So each top page is that section stopped at the top of
the existing box -- same sheet linework, same wall tags, H read from the top's
own height -- with the slab, mat, outlet and floor tags left off.
"""
from __future__ import annotations

import contextlib
import io

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web import bar_zones, diagram_gallery, diagram_gen as dg


_TOPS = [
    ("OS Inlet Top", "Section A-A (D72A)", "OS Inlet", "wall_perimeter"),
    ("GO Inlet Top", "Section A-A (D72E)", "GO Inlet", "wall_far"),
    ("GDO Inlet Top", "Section B-B (D72E)", "GDO Inlet", "wall_far"),
]


def _gallery(name, **over):
    t = TEMPLATE_REGISTRY[name]
    raw = t.input_defaults()
    raw.update(over)
    with contextlib.redirect_stdout(io.StringIO()):
        return diagram_gallery.render_gallery(name, diagram_gallery.add_diagram_annotations(raw))


def _section(name, view, **over):
    return next(v for v in _gallery(name, **over) if v["name"] == view)


@pytest.mark.parametrize("name, view, whole, vert_zone", _TOPS)
def test_the_top_page_is_the_whole_units_section_stopped_at_the_box(name, view, whole, vert_zone):
    v = _section(name, view)
    assert v["png"]
    # the wall tags the whole unit's page carries, no slab or floor tag
    assert "wall_upper" in v["zones"] and vert_zone in v["zones"]
    assert not {"floor", "floor_across"} & set(v["zones"])
    # H is the top's own height
    assert any(h["field"] == "wall_height_ft" for h in v["hotspots"])
    assert not any(h["field"] == "y_dim_ft" for h in v["hotspots"])


@pytest.mark.parametrize("name, view, whole, vert_zone", _TOPS)
def test_a_top_that_is_only_the_band_still_draws_and_tags(name, view, whole, vert_zone):
    v = _section(name, view, wall_height_ft=2.0)
    assert v["png"] and "wall_upper" in v["zones"] and vert_zone in v["zones"]
    short = _section(name, view, wall_height_ft=1.0)        # under the band: drawn at 2'-0", printed 1'-0"
    assert short["png"]


@pytest.mark.parametrize("name, view, whole, vert_zone", _TOPS)
def test_every_top_row_has_a_tag_target_on_its_page(name, view, whole, vert_zone):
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
    assert tagged == 3                                      # HLT, HLB, VB; the width-wall rows are not in the page


@pytest.mark.parametrize("name, view, whole, vert_zone", _TOPS)
def test_the_whole_unit_page_is_unchanged(name, view, whole, vert_zone):
    """The top mode is opt-in: the whole unit still draws its slab, mat and
    floor tags, and reads H from its own field."""
    v = _section(whole, view)
    assert {"floor", "floor_across"} <= set(v["zones"])
    assert any(h["field"] == "y_dim_ft" for h in v["hotspots"])
