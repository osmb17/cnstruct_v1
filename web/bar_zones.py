"""
bar_zones.py -- which zone of the drawing each bar occupies.

The companion to zone() in diagram_gen.py. A diagram registers named points as it
draws them; this module says which bars belong to which name. The app joins the
two into a leader tag: a label carrying one bar's qty/size/length, pointing at the
spot that bar sits.

Deliberately parallel to web/defaults.py PRIMARY_INPUTS -- view metadata about
engine output, living in web/, keyed by template name, with the engine unaware.

Keys are (source_rule, rule_mark). NOT `mark`: _apply_numeric_marks assigns that
positionally (first #5 bent bar -> "500"), so it shifts whenever a bar above it
changes size or order. A zone keyed on mark would silently re-point at the wrong
steel and the drawing would still look right. See docs/diagram_bar_tags.md.

A bar with no entry gets no tag. That is a normal state, not an error: partial
coverage ships fine, and a view that registers none of the named zones simply
carries no tags.
"""
from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# Zone vocabulary
# ---------------------------------------------------------------------------
# Names are shared ACROSS templates on purpose -- reuse across views is the whole
# reason zones are named rather than placed. Add deliberately; a name used by one
# template only is a hint it should be more general.
ZONE_LABELS: dict[str, str] = {
    # walls, in plan
    "wall_left":        "left wall",
    "wall_right":       "right wall",
    "wall_top":         "top wall",
    "wall_bottom":      "bottom wall",
    "wall_grate_side":  "grate-side wall",
    # walls, in section or elevation
    "wall_near":        "near wall",
    "wall_far":         "far wall",
    # slabs
    "floor":            "bottom slab",
    "deck":             "top slab",
    # inlet interior
    "gutter":           "over the gutter",
    "grate_level":      "at grate level",
    # details
    "corner_outside":   "outside corner",
    "corner_inside":    "inside corner",
    "pipe_opening":     "at the pipe opening",
    "haunch":           "haunch",
    # retaining wall / headwall stem + footing
    "stem_face_earth":  "stem, earth face",
    "stem_face_air":    "stem, exposed face",
    "footing_toe":      "footing toe",
    "footing_heel":     "footing heel",
}

# ---------------------------------------------------------------------------
# Bar -> zone
# ---------------------------------------------------------------------------
# Value is a zone name, or (zone_name, note) to override the default label when
# the bar deserves a more specific phrase than the zone's generic one.
#
# ASSUMPTION markers flag placements not yet confirmed against the plan sheet.
# They tag correctly but may be pointing at the wrong wall; see
# docs/diagram_bar_tags.md "Where the plan sheets come in".
BAR_ZONES: dict[str, dict[tuple[str, str], Any]] = {
    "G2 Inlet": {
        ("rule_g2_hoops",       "HP1"): ("grate_level", "HP1 hoops, grate level"),
        ("rule_g2_horizontals", "H1"):  ("wall_left",
                                         "wall horiz (Y), top 2'-0\" zone"),
        ("rule_g2_horizontals", "H2"):  ("wall_top",
                                         "wall horiz (X), top 2'-0\" zone"),
        ("rule_g2_horizontals", "H3"):  ("wall_left",
                                         "wall horiz (Y), 1'-0\" hook EE"),
        ("rule_g2_horizontals", "H4"):  ("wall_top", "wall horiz (X)"),
        # ASSUMPTION: V1 on the three deck-support walls, V2 on the grate side.
        # V2's count comes from (Y_bar + 2*grate_ded + 4)/5 = 20, roughly double
        # what one wall holds at 5" oc, so the split may be wrong. D72B settles it.
        ("rule_g2_verticals",   "V1"):  ("wall_bottom",
                                         "deck-support verts @5\" oc"),
        ("rule_g2_verticals",   "V2"):  ("wall_grate_side",
                                         "grate-side verts @5\" oc"),
        ("rule_g2_ab_bars",     "A1"):  ("gutter", "A bars over the gutter"),
        ("rule_g2_ab_bars",     "B1"):  ("gutter", "B bars over the gutter"),
        ("rule_g2_right_angle", "RA1"): ("corner_outside",
                                         "outside right angle @6\" oc"),
        ("rule_g2_bottom_mat",  "BM1"): ("floor", "Y bottom mat @5\" oc"),
        ("rule_g2_bottom_mat",  "BM2"): ("floor", "X bottom mat @5\" oc"),
    },
}


def zone_for(template_name: str, source_rule: str, rule_mark: str):
    """(zone_name, note) for one bar, or (None, "") when it has no zone."""
    entry = BAR_ZONES.get(template_name, {}).get((source_rule, rule_mark))
    if entry is None:
        return None, ""
    if isinstance(entry, tuple):
        name, note = entry
        return name, note
    return entry, ZONE_LABELS.get(entry, entry)


def zone_map(template_name: str) -> dict[str, list]:
    """The template's bar->zone table, flattened for JSON.

    Key is "source_rule|rule_mark" because JSON has no tuple keys. The client
    joins it against the barlist it already holds, so the diagram endpoint never
    has to re-run the engine just to label a drawing.
    """
    out: dict[str, list] = {}
    for (rule, mark) in BAR_ZONES.get(template_name, {}):
        name, note = zone_for(template_name, rule, mark)
        if name:
            out[f"{rule}|{mark}"] = [name, note]
    return out
