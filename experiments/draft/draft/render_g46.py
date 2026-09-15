"""G4/G6 envelope reviews pending supported slab and bar placement geometry.

The legacy engine defines outside L/W and grate-to-flowline H. It does not
provide a complete curb/deck/slab profile. No thickness or steel is inferred.
"""
from .review_sheet import envelope


def render_section(g, bars):
    return envelope(f"{g.inlet_type} · FLOWLINE TO GRATE ENVELOPE",
                    g.exterior_width, g.height_in,
                    horizontal_label="W exterior", vertical_label="H")


def render_plan(g, bars):
    return envelope(f"{g.inlet_type} · EXTERIOR PLAN ENVELOPE",
                    g.exterior_length, g.exterior_width,
                    horizontal_label="L1 exterior", vertical_label="W exterior")
