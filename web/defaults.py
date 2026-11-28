"""
defaults.py -- Smart defaults layer for CNSTRUCT 1.0.

PRIMARY_INPUTS:   all fields shown inline in the input panel (no Advanced expander).
                  Every template lists its complete set of inputs here.
DIAGRAM_LABELS:   human label for each field shown on the diagram.
"""

from __future__ import annotations

# -- All inputs shown inline per template (no Advanced expander) ---------------

PRIMARY_INPUTS: dict[str, list[str]] = {
    # One entry for the whole G family; x_dim_ft/grate_type are asked only for
    # G4/G6 (the frontend layout hides them otherwise) but stay inline, never
    # buried in an Advanced expander.
    "G Inlet":               ["inlet_type", "y_dim_ft", "wall_thick_in",
                              "x_dim_ft", "grate_type", "num_structures"],
    "G2 Inlet":              ["x_dim_ft", "wall_thick_in", "wall_height_ft",
                              "grate_type", "num_structures"],
    "GT1 Inlet":             ["y_dim_ft", "wall_thick_in", "num_structures"],
    "GT2 Inlet":             ["y_dim_ft", "wall_thick_in", "num_structures"],
    "GT3 Inlet":             ["y_dim_ft", "wall_thick_in", "num_structures"],
    "GT4 Inlet":             ["y_dim_ft", "wall_thick_in", "num_structures"],
    "GO Inlet":              ["y_dim_ft", "wall_thick_in", "int_width_ft", "int_length_ft", "num_structures"],
    "GDO Inlet":             ["y_dim_ft", "wall_thick_in", "int_width_ft", "int_length_ft", "num_structures"],
    "GDO Inlet Top":         ["int_width_ft", "int_length_ft", "wall_thick_in",
                              "wall_height_ft", "vert_lap_in", "num_structures"],
    "GO Inlet Top":          ["int_width_ft", "int_length_ft", "wall_thick_in",
                              "wall_height_ft", "vert_lap_in", "num_structures"],
    "OS Inlet Top":          ["int_width_ft", "int_length_ft", "wall_thick_in",
                              "wall_height_ft", "vert_lap_in", "num_structures"],
    "G1 Inlet Top":           ["int_width_ft", "int_length_ft", "wall_thick_in",
                              "wall_height_ft", "vert_lap_in", "num_structures"],
    "G3 Inlet Top":           ["int_width_ft", "int_length_ft", "wall_thick_in",
                              "wall_height_ft", "vert_lap_in", "num_structures"],
    "G5 Inlet Top":           ["int_width_ft", "int_length_ft", "wall_thick_in",
                              "wall_height_ft", "vert_lap_in", "num_structures"],
    "G6 Inlet Top":           ["int_width_ft", "int_length_ft", "wall_thick_in",
                              "wall_height_ft", "vert_lap_in", "num_structures"],
    "GT1 Inlet Top":          ["int_width_ft", "int_length_ft", "wall_thick_in",
                              "wall_height_ft", "vert_lap_in", "num_structures"],
    "GT2 Inlet Top":          ["int_width_ft", "int_length_ft", "wall_thick_in",
                              "wall_height_ft", "vert_lap_in", "num_structures"],
    "GT3 Inlet Top":          ["int_width_ft", "int_length_ft", "wall_thick_in",
                              "wall_height_ft", "vert_lap_in", "num_structures"],
    "GT4 Inlet Top":          ["int_width_ft", "int_length_ft", "wall_thick_in",
                              "wall_height_ft", "vert_lap_in", "num_structures"],
    "OL Inlet Top":           ["int_width_ft", "int_length_ft", "wall_thick_in",
                              "wall_height_ft", "vert_lap_in", "num_structures"],
    "GOL Inlet Top":          ["int_width_ft", "int_length_ft", "wall_thick_in",
                              "wall_height_ft", "vert_lap_in", "num_structures"],
    # box_height_ft is deliberately NOT inline for the OS: the cage is derived
    # from H (H + 4" rim + 10" min slab, D72A Section A-A) and the field is
    # only an override for a thicker-than-minimum slab, so it lives in Advanced.
    "OS Inlet":              ["y_dim_ft", "wall_thick_in", "num_structures"],
    "OL Inlet":              ["ext_length_ft", "y_dim_ft", "box_height_ft",
                              "ext_depth_in", "wall_thick_in", "num_structures"],
    "GOL Inlet":             ["ext_length_ft", "y_dim_ft", "box_height_ft",
                              "ext_depth_in", "wall_thick_in", "num_structures"],
    "G2 Expanded Inlet":     ["x_dim_ft", "y_dim_ft", "y_expanded_ft",
                              "num_pipes", "pipe_wall",
                              "wall_height_ft", "wall_thick_in",
                              "grate_type", "num_structures"],
    "G2 Inlet Top":          ["x_dim_ft", "wall_thick_in", "y_dim_ft",
                              "wall_height_ft", "total_height_ft", "grate_type", "num_structures"],
    "G2 Expanded Inlet Top": ["x_dim_ft", "y_dim_ft", "wall_thick_in",
                              "wall_height_ft", "total_height_ft", "grate_type", "num_structures"],
    "Straight Headwall":     ["wall_width_ft", "wall_height_ft",
                              "wall_thick_in", "cover_in", "batter_in",
                              "horiz_bar_size", "horiz_spacing_in",
                              "vert_bar_size", "vert_spacing_in",
                              "top_bar_size", "top_spacing_in",
                              "dowel_qty", "dowel_bar_size",
                              "has_c_bars", "c_bar_size", "c_bar_spacing_in",
                              "c_bar_leg_in", "c_bar_radius_in",
                              "has_footing", "footing_width_ft",
                              "fdn_bar_size", "fdn_mat_spacing_in", "fdn_horiz_spacing_in",
                              "has_pipe_opening", "pipe_od_in",
                              "pipe_hoop_size", "pipe_hoop_qty", "pipe_hoop_lap_in",
                              "d_bar_size", "d_bar_spacing_in", "pipe_bar_size",
                              "has_spreaders", "spreader_size",
                              "spreader_body_in", "spreader_leg_in",
                              "spreader_spacing_in", "spreader_vert_spacing_in",
                              "has_standees", "standee_size",
                              "standee_top_in", "standee_leg_in",
                              "standee_base_in", "standee_spacing_in",
                              "loading_case", "num_structures"],
    "Box Culvert":           ["span_ft", "height_ft", "barrel_length_ft",
                              "max_earth_cover_ft", "b_bar_roof_tail",
                              "num_structures"],
    "Double Box Culvert":    ["span_ft", "height_ft", "max_earth_cover_ft",
                              "barrel_length_ft", "num_structures"],
    "Flat Slab":             ["slab_length_ft", "slab_width_ft", "slab_thickness_in",
                              "bar_size", "spacing_in", "cover_in", "mats"],
    # Trimmed to what a pier sheet actually prints (Waldo, 2026-08-22): the
    # MS-26108 gate-post sheet gives diameter, depth, vert count + size, ring
    # size, and the ring schedule -- nothing else.  Clearances, cover, spiral
    # turns and the four brace fields keep their defaults in Advanced.
    # 2026-10-24 (Dane demo): the clearances, rings/spiral and brace shape
    # come back out of Advanced into an "Additional Configuration" group
    # (DISPLAY_GROUPS below). Cover, pitch, spiral turns, the legacy tight-zone
    # pair and the brace count/legs/step stay in Advanced with their defaults.
    "Circular Cage":         ["description",
                              "hole_diameter_ft", "cage_depth_ft",
                              "vert_bar_size", "vert_count",
                              "ring_bar_size", "ring_schedule",
                              "top_clear_in", "bot_clear_in",
                              "transverse_type", "brace_type"],
    "Rectangular Cage":      ["section_width_in", "section_depth_in", "cage_length_ft",
                              "long_bar_size", "long_count",
                              "tie_bar_size", "tie_spacing_in",
                              "cover_in", "tie_ear_in", "tie_bend_type",
                              "brace_count", "brace_type", "brace_step_factor",
                              "has_confinement_zone"],
    "Concrete Pipe Collar":  ["collar_length_ft", "collar_width_ft",
                              "bar_size", "spacing_in", "cover_in"],
    "Rectangular Concrete Collar (Draft)": [
                              "collar_width_ft", "collar_height_ft", "collar_length_ft",
                              "pipe_od_in", "bar_size", "spacing_in", "long_spacing_in", "cover_in",
                              "end_cover_in", "inner_layer", "wall_min_in",
                              "pipe_clear_in", "end_bars_per_end"],
    "Slab on Grade":         ["structure_family",
                              "slab_length_ft", "slab_width_ft", "slab_thickness_in",
                              "bar_size", "spacing_in", "cover_in", "mats",
                              "mat_ends", "hooked_edge_depth_in",
                              "has_edge_beam", "edge_bar_size", "edge_bars_per_side"],
    "Pipe Encasement":       ["encasement_length_ft", "encasement_width_in",
                              "encasement_height_in",
                              "hoop_bar_size", "hoop_spacing_in",
                              "long_bar_size", "n_long_bars", "cover_in"],
    "Junction Structure":    ["d1_in", "d2_in", "span_ft", "length_ft", "hb_ft",
                              "max_earth_cover_ft", "has_manhole",
                              "side_pipe_dia_in", "lateral_offset_c_in",
                              "lateral_fl_below_deck_in",
                              "use_custom_params",
                              "num_structures"],
    "Retaining Wall Type 1": ["design_h_ft", "wall_length_ft",
                              "wall_case", "shear_key", "e_bars"],
    "Caltrans Headwall":     ["pipe_dia_in", "wall_width_ft",
                              "wall_type", "loading_case"],
    "L Headwall":            ["loading_case", "wall_width_ft", "l2_ft",
                              "wall_height_ft", "pipe_qty", "pipe_dia_in",
                              "num_structures"],
    "Box Culvert Wingwall":  ["wingwall_type", "load_case", "wall_height_ft",
                              "wall_length_ft", "box_config", "box_span_ft", "box_height_ft",
                              "max_earth_cover_ft", "num_structures"],
}


# -- Diagram axis labels -------------------------------------------------------
DIAGRAM_LABELS: dict[str, dict[str, str]] = {
    "G1 Inlet":              {"y_dim_ft": "H", "wall_thick_in": "T"},
    "G2 Inlet":              {"x_dim_ft": "X_ext", "wall_thick_in": "T"},
    "G3 Inlet":              {"y_dim_ft": "H", "wall_thick_in": "T"},
    "G4 Inlet":              {"x_dim_ft": "L1", "y_dim_ft": "H"},
    "G5 Inlet":              {"y_dim_ft": "H", "wall_thick_in": "T"},
    "G6 Inlet":              {"x_dim_ft": "L1", "y_dim_ft": "H"},
    "GT1 Inlet":             {"y_dim_ft": "H", "wall_thick_in": "T"},
    "GT2 Inlet":             {"y_dim_ft": "H", "wall_thick_in": "T"},
    "GT3 Inlet":             {"y_dim_ft": "H", "wall_thick_in": "T"},
    "GT4 Inlet":             {"y_dim_ft": "H", "wall_thick_in": "T"},
    "GO Inlet":              {"y_dim_ft": "H", "wall_thick_in": "T"},
    "GDO Inlet":             {"y_dim_ft": "H", "wall_thick_in": "T"},
    "GDO Inlet Top":         {"wall_height_ft": "H", "wall_thick_in": "T"},
    "GO Inlet Top":          {"wall_height_ft": "H", "wall_thick_in": "T"},
    "OS Inlet Top":          {"wall_height_ft": "H", "wall_thick_in": "T"},
    "G1 Inlet Top":           {"wall_height_ft": "H", "wall_thick_in": "T"},
    "G3 Inlet Top":           {"wall_height_ft": "H", "wall_thick_in": "T"},
    "G5 Inlet Top":           {"wall_height_ft": "H", "wall_thick_in": "T"},
    "G6 Inlet Top":           {"wall_height_ft": "H", "wall_thick_in": "T"},
    "GT1 Inlet Top":          {"wall_height_ft": "H", "wall_thick_in": "T"},
    "GT2 Inlet Top":          {"wall_height_ft": "H", "wall_thick_in": "T"},
    "GT3 Inlet Top":          {"wall_height_ft": "H", "wall_thick_in": "T"},
    "GT4 Inlet Top":          {"wall_height_ft": "H", "wall_thick_in": "T"},
    "OL Inlet Top":           {"wall_height_ft": "H", "wall_thick_in": "T"},
    "GOL Inlet Top":          {"wall_height_ft": "H", "wall_thick_in": "T"},
    "OS Inlet":              {"y_dim_ft": "H", "box_height_ft": "Box H (override)",
                              "wall_thick_in": "T"},
    "OL Inlet":              {"ext_length_ft": "L", "y_dim_ft": "H",
                              "box_height_ft": "Box H", "wall_thick_in": "T"},
    "GOL Inlet":             {"ext_length_ft": "L", "y_dim_ft": "H",
                              "box_height_ft": "Box H", "wall_thick_in": "T"},
    "G2 Expanded Inlet":     {"x_dim_ft": "X", "y_dim_ft": "Y", "y_expanded_ft": "Y_exp", "wall_thick_in": "T"},
    "G2 Inlet Top":          {"x_dim_ft": "X", "y_dim_ft": "Y", "wall_thick_in": "T", "wall_height_ft": "H", "total_height_ft": "Total H"},
    "G2 Expanded Inlet Top": {"x_dim_ft": "X", "y_dim_ft": "Y", "wall_thick_in": "T", "wall_height_ft": "H", "total_height_ft": "Total H"},
    "Straight Headwall":     {"wall_width_ft": "W", "wall_height_ft": "H", "wall_thick_in": "T"},
    "Box Culvert":           {"span_ft": "S", "height_ft": "H", "barrel_length_ft": "L"},
    "Flat Slab":             {"slab_length_ft": "L", "slab_width_ft": "W", "slab_thickness_in": "T"},
    "Circular Cage":         {"hole_diameter_ft": "phi", "cage_depth_ft": "D"},
    "Concrete Pipe Collar":  {"collar_length_ft": "L", "collar_width_ft": "W"},
    "Rectangular Concrete Collar (Draft)": {"collar_width_ft": "W", "collar_height_ft": "H",
                              "collar_length_ft": "L"},
    "Slab on Grade":         {"slab_length_ft": "L", "slab_width_ft": "W", "slab_thickness_in": "T"},
    "Pipe Encasement":       {"encasement_length_ft": "L", "encasement_width_in": "W", "encasement_height_in": "H"},
    "Junction Structure":    {"span_ft": "Span", "length_ft": "Length", "hb_ft": "HB"},
    "Retaining Wall Type 1": {"design_h_ft": "H", "wall_length_ft": "L"},
    "Caltrans Headwall":     {"pipe_dia_in": "D", "wall_width_ft": "W"},
    "L Headwall":            {"wall_width_ft": "W", "wall_height_ft": "H"},
    "Box Culvert Wingwall":  {"wall_height_ft": "H", "wall_length_ft": "LOW"},
}


# Presentation-only group names the form shows a field under, overriding the
# template's own (engine) group. Read by /api/templates/{name}; no engine use.
DISPLAY_GROUPS: dict[str, dict[str, str]] = {
    "Circular Cage": {
        "top_clear_in":    "Additional Configuration",
        "bot_clear_in":    "Additional Configuration",
        "transverse_type": "Additional Configuration",
        "brace_type":      "Additional Configuration",
    },
}


def get_primary_inputs(template) -> list:
    """Return the subset of template.inputs that are 'primary' (shown by default)."""
    primary_names = set(PRIMARY_INPUTS.get(template.name, []))
    return [f for f in template.inputs if f.name in primary_names]


def get_secondary_inputs(template) -> list:
    """Return the subset of template.inputs that are NOT primary (shown in Advanced)."""
    primary_names = set(PRIMARY_INPUTS.get(template.name, []))
    return [f for f in template.inputs if f.name not in primary_names]
