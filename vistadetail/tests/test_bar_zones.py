"""Guards on the diagram bar-tag zone tables (web/bar_zones.py).

The whole point of naming zones instead of hand-placing coordinates was that a
wrong entry should be catchable. Nothing here checks that a bar is on the RIGHT
wall -- only the plan sheet settles that -- but these do catch the failure modes
that would otherwise be silent: a renamed rule, a renamed rule_mark, a zone name
with no label, and a bar assigned to a zone its own drawing never registers.

See docs/diagram_bar_tags.md.
"""
from __future__ import annotations

import io
import contextlib

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web.bar_zones import BAR_ZONES, ZONE_LABELS, zone_for

# Templates whose bars vary by a discriminator input, so one default barlist
# would only exercise a slice of the table.
VARIANTS: dict[str, list[dict]] = {
    "G Inlet": [{"inlet_type": t} for t in ("G1", "G3", "G4", "G5", "G6")],
    # H 4'-12' Case 1 runs the shop-sheet rules; a 14' wall with e-bars on
    # still exercises the table model; 4' splits zone 1 / 2 sizes and 12'
    # brings the 4th spreader.
    "Retaining Wall Type 1": [{}, {"design_h_ft": "4"}, {"design_h_ft": "12"},
                              {"design_h_ft": "14", "e_bars": "yes"}],
    # A/B/C share one rule family, D and E each have their own, so all three
    # have to render or two thirds of the table goes unchecked.
    "Box Culvert Wingwall": [{"wingwall_type": t} for t in ("A", "B", "C", "D", "E")] + [
        # Type E at the table's top: the most step-cut groups each family
        # reaches (11 k/e, 10 V/n; 10 m for a multiple box).
        {"wingwall_type": "E", "wall_height_ft": 14.0, "wall_length_ft": 24.0},
        {"wingwall_type": "E", "wall_height_ft": 14.0, "wall_length_ft": 20.0},
        {"wingwall_type": "E", "wall_height_ft": 14.0, "wall_length_ft": 20.0,
         "box_config": "Multiple"}],
    # Pipe bars only exist once a pipe is asked for, so the default barlist
    # never exercised them and PB1/PB2 sat undeclared.
    "G2 Inlet": [{}, {"num_pipes": 1}],
    "G2 Expanded Inlet": [{}, {"num_pipes": 1}],
    # The OL pipe-opening bars (PO/PH) only exist once a pipe diameter is set.
    "OL Inlet": [{}, {"pipe_dia_in": 30}],
    "GOL Inlet": [{}, {"pipe_dia_in": 30}],
    # X == Y merges the X/Y horizontals into H1/H3; a non-square box (Ds 8 J
    # plan, 5'-8" x 6'-1") is what emits H2/H4.
    "G2 Expanded Inlet Top": [{}, {"y_dim_ft": 73 / 12}],
    # The lateral bars (JX1 note-12 bars, JPH hoops) only exist once a side
    # pipe is asked for, so the default barlist never emitted them and the
    # pipe_opening_lateral zones read as stale.
    "Junction Structure": [{}, {"side_pipe_dia_in": "24"}],
    # The DRAFT tops emit their vertical row only once a lap into the
    # existing box is entered (never assumed).
    "GO Inlet Top":  [{}, {"vert_lap_in": 24}],
    "GDO Inlet Top": [{}, {"vert_lap_in": 24}],
    "OS Inlet Top":  [{}, {"vert_lap_in": 24}],
    **{f"{g} Inlet Top": [{}, {"vert_lap_in": 24}]
       for g in ("G1", "G3", "G5", "G6", "GT1", "GT2", "GT3", "GT4", "OL", "GOL")},
}


def _defaults(template) -> dict:
    return {f.name: f.default for f in template.inputs if f.default is not None}


def _bars(template_name: str, extra: dict | None = None):
    template = TEMPLATE_REGISTRY[template_name]
    raw = _defaults(template)
    raw.update(extra or {})
    log = ReasoningLogger(sheet=None)
    with contextlib.redirect_stdout(io.StringIO()), \
         contextlib.redirect_stderr(io.StringIO()):
        return generate_barlist(template, raw, log, call_ai=False), raw


def _all_bars(template_name: str):
    """Every bar the template can produce across its variants."""
    out = []
    for extra in VARIANTS.get(template_name, [{}]):
        bars, _ = _bars(template_name, extra)
        out.extend(bars)
    return out


@pytest.mark.parametrize("template_name", sorted(BAR_ZONES))
def test_every_key_matches_a_real_bar(template_name):
    """A stale (source_rule, rule_mark) key is the silent failure this design
    exists to prevent: the tag just stops appearing, with nothing to notice."""
    real = {(b.source_rule, b.rule_mark) for b in _all_bars(template_name)}
    stale = sorted(k for k in BAR_ZONES[template_name] if k not in real)
    assert not stale, f"{template_name}: keys match no bar the engine emits: {stale}"


@pytest.mark.parametrize("template_name", sorted(BAR_ZONES))
def test_every_zone_name_is_in_the_vocabulary(template_name):
    """Zone names are shared across templates on purpose. One that is not in
    ZONE_LABELS is either a typo or a name that skipped the vocabulary."""
    for key, entry in BAR_ZONES[template_name].items():
        if entry is None:
            continue                      # declared untagged on purpose
        views = [None] + ([v for v in entry if v != "*"] if isinstance(entry, dict) else [])
        for view in views:
            name, note = zone_for(template_name, *key, view=view)
            if name is None:
                continue                  # untagged on this view, on purpose
            assert name in ZONE_LABELS, f"{template_name} {key}: unknown zone {name!r}"
            assert note, f"{template_name} {key}: empty note"


@pytest.mark.parametrize("template_name", sorted(BAR_ZONES))
def test_mapped_bars_have_their_zone_in_the_drawing(template_name):
    """A bar assigned to a zone its own view never registers renders no tag.
    That is a legal state in general, but not for a template we have converted."""
    from web import diagram_gen

    for extra in VARIANTS.get(template_name, [{}]):
        bars, raw = _bars(template_name, extra)
        with contextlib.redirect_stdout(io.StringIO()), \
             contextlib.redirect_stderr(io.StringIO()):
            png = diagram_gen.get_diagram_live(template_name, raw)
            zones = dict(diagram_gen.take_zones())
            # The app tags whichever gallery page is on screen, so a zone only
            # has to exist on ONE of the template's views -- a pipe bar belongs
            # on the section that cuts the pipe, not on a plan that draws none.
            plan = diagram_gen.get_plan_view_live(template_name, raw)
            if plan:
                zones.update(diagram_gen.take_zones())
            for _label, _png, _hs, zs in \
                    diagram_gen.get_section_views_live(template_name, raw):
                zones.update(zs)
        # Not every template has a 2D detail -- GT3/GT4 start at the plan --
        # so what matters is that SOME view rendered and carried zones. A
        # template whose every row is declared None (NO VISIBLE REINFORCEMENT
        # = NO BAR MARK, e.g. the GT inlets) legitimately registers none.
        all_off = all(zone_for(template_name, b.source_rule, b.rule_mark)[0] is None
                      for b in bars)
        assert zones or all_off, (
            f"{template_name} {extra}: no view registered any zones "
            f"(2D rendered: {bool(png)})")

        for bar in bars:
            name, _ = zone_for(template_name, bar.source_rule, bar.rule_mark)
            if name is None:
                continue        # unmapped is allowed; partial coverage ships
            assert name in zones, (
                f"{template_name} {extra}: {bar.source_rule}/{bar.rule_mark} "
                f"wants zone {name!r}, which this drawing does not register"
            )


@pytest.mark.parametrize("template_name", sorted(BAR_ZONES))
def test_converted_templates_declare_every_bar(template_name):
    """Every bar a converted template emits must appear in its table, even if the
    entry is None. An absent key means a rule grew a row nobody declared; a None
    entry means someone decided it has no home in this view. The difference is
    the point -- otherwise an oversight is indistinguishable from a decision."""
    table = BAR_ZONES[template_name]
    for extra in VARIANTS.get(template_name, [{}]):
        bars, _ = _bars(template_name, extra)
        undeclared = sorted(
            (b.source_rule, b.rule_mark) for b in bars
            if (b.source_rule, b.rule_mark) not in table
        )
        assert not undeclared, (
            f"{template_name} {extra}: bars with no BAR_ZONES entry: {undeclared}. "
            f"Map them to a zone, or to None if this view cannot show them."
        )


def test_zone_coordinates_are_normalised():
    """Zones are 0..1 of the saved PNG, like hotspots. A value outside that range
    means the tight-bbox correction drifted and every leader points off-drawing."""
    from web import diagram_gen

    bars, raw = _bars("G2 Inlet")
    with contextlib.redirect_stdout(io.StringIO()), \
         contextlib.redirect_stderr(io.StringIO()):
        diagram_gen.get_diagram_live("G2 Inlet", raw)
    zones = diagram_gen.take_zones()
    assert zones
    for name, pt in zones.items():
        assert 0.0 <= pt["x"] <= 1.0, f"{name}: x={pt['x']} outside the drawing"
        assert 0.0 <= pt["y"] <= 1.0, f"{name}: y={pt['y']} outside the drawing"

def test_iso_does_not_inherit_the_previous_view_s_zones():
    """The iso must clear the zone buffer before it renders.

    It did not, and take_zones() only copies rather than clearing, so an iso
    that registered no zones of its own was handed whatever the last flat view
    left behind -- anchors in a completely different frame, which put every tag
    on that isometric somewhere meaningless. The wingwall iso shipped that way
    and looked fully tagged while pointing at nothing.
    """
    from web import diagram_gen, iso_dispatch

    for template_name in sorted(iso_dispatch._DISPATCH):
        for extra in VARIANTS.get(template_name, [{}]):
            raw = _defaults(TEMPLATE_REGISTRY[template_name])
            raw.update(extra)
            with contextlib.redirect_stdout(io.StringIO()), \
                 contextlib.redirect_stderr(io.StringIO()):
                iso_dispatch.get_iso_live(template_name, raw)
                alone = dict(diagram_gen.take_zones())
                # now the sequence the API actually runs
                diagram_gen.get_diagram_live(template_name, raw)
                diagram_gen.take_zones()
                diagram_gen.get_plan_view_live(template_name, raw)
                diagram_gen.take_zones()
                diagram_gen.get_section_views_live(template_name, raw)
                iso_dispatch.get_iso_live(template_name, raw)
                after = dict(diagram_gen.take_zones())
            assert after == alone, (
                f"{template_name} {extra}: iso zones differ depending on what "
                f"rendered before it. Extra: {sorted(set(after) - set(alone))}"
            )
