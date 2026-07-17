"""
defaults.py -- Smart defaults layer for CNSTRUCT 1.0.

PRIMARY_INPUTS:   all fields shown inline in the input panel (no Advanced expander).
                  Every template lists its complete set of inputs here.
DIAGRAM_LABELS:   human label for each field shown on the diagram.
"""

from __future__ import annotations

# -- All inputs shown inline per template (no Advanced expander) ---------------

PRIMARY_INPUTS: dict[str, list[str]] = {
    "G1 Inlet":              ["x_dim_ft", "y_dim_ft",
                              "wall_thick_in", "grate_type", "num_structures"],
    "G2 Inlet":              ["x_dim_ft", "wall_thick_in", "wall_height_ft",
                              "grate_type", "num_structures"],
    "G3 Inlet":              ["x_dim_ft", "y_dim_ft",
                              "wall_thick_in", "grate_type", "num_structures"],
    "G4 Inlet":              ["x_dim_ft", "y_dim_ft",
                              "wall_thick_in", "grate_type", "num_structures"],
    "G5 Inlet":              ["x_dim_ft", "y_dim_ft",
                              "wall_thick_in", "grate_type", "num_structures"],
    "G6 Inlet":              ["x_dim_ft", "y_dim_ft",
                              "wall_thick_in", "grate_type", "num_structures"],
    "G2 Expanded Inlet":     ["x_dim_ft", "y_dim_ft", "y_expanded_ft",
                              "wall_height_ft", "wall_thick_in",
                              "grate_type", "num_structures"],
    "G2 Inlet Top":          ["x_dim_ft", "wall_thick_in", "y_dim_ft",
                              "wall_height_ft", "grate_type", "num_structures"],
    "G2 Expanded Inlet Top": ["x_dim_ft", "y_dim_ft", "y_expanded_ft", "wall_thick_in",
                              "wall_height_ft", "grate_type", "num_structures"],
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
                              "loading_case"],
    "Box Culvert":           ["span_ft", "height_ft", "barrel_length_ft", "max_earth_cover_ft"],
    "Double Box Culvert":    ["span_ft", "height_ft", "max_earth_cover_ft",
                              "barrel_length_ft"],
    "Flat Slab":             ["slab_length_ft", "slab_width_ft", "slab_thickness_in",
                              "bar_size", "spacing_in", "cover_in"],
    "Circular Cage":         ["hole_diameter_ft", "cage_depth_ft",
                              "top_clear_in", "bot_clear_in",
                              "vert_bar_size", "vert_count",
                              "transverse_type", "ring_bar_size", "ring_spacing_in",
                              "brace_count"],
    "Rectangular Cage":      ["section_width_in", "section_depth_in", "cage_length_ft",
                              "long_bar_size", "long_count",
                              "tie_bar_size", "tie_spacing_in",
                              "cover_in", "tie_ear_in",
                              "has_confinement_zone"],
    "Concrete Pipe Collar":  ["collar_length_ft", "collar_width_ft",
                              "bar_size", "spacing_in", "cover_in"],
    "Slab on Grade":         ["slab_length_ft", "slab_width_ft", "slab_thickness_in",
                              "bar_size", "spacing_in", "cover_in",
                              "has_edge_beam", "edge_bar_size", "edge_bars_per_side"],
    "Pipe Encasement":       ["encasement_length_ft", "encasement_width_in",
                              "encasement_height_in",
                              "hoop_bar_size", "hoop_spacing_in",
                              "long_bar_size", "n_long_bars", "cover_in"],
    "Fuel Foundation":       ["fdn_length_ft", "fdn_width_ft", "fdn_thickness_in",
                              "bar_size", "spacing_in", "cover_in",
                              "has_top_mat", "top_bar_size", "top_spacing_in"],
    "Dual Slab":             ["slab_a_length_ft", "slab_a_width_ft",
                              "slab_a_bar_size", "slab_a_spacing_in",
                              "slab_b_length_ft", "slab_b_width_ft",
                              "slab_b_bar_size", "slab_b_spacing_in", "cover_in"],
    "Junction Structure":    ["d1_in", "d2_in", "span_ft", "length_ft", "hb_ft",
                              "max_earth_cover_ft", "has_manhole",
                              "side_pipe_dia_in",
                              "use_custom_params",
                              "num_structures"],
    "Retaining Wall Type 1": ["design_h_ft", "wall_length_ft",
                              "wall_case", "shear_key"],
    "Caltrans Headwall":     ["pipe_dia_in", "wall_width_ft",
                              "wall_type", "loading_case"],
    "L Headwall":            ["loading_case", "wall_width_ft", "l2_ft",
                              "wall_height_ft", "pipe_qty", "pipe_dia_in"],
    "Box Culvert Wingwall":  ["wingwall_type", "load_case", "wall_height_ft",
                              "wall_length_ft", "box_config", "box_span_ft", "box_height_ft",
                              "max_earth_cover_ft", "num_structures"],
}


# -- Diagram axis labels -------------------------------------------------------
DIAGRAM_LABELS: dict[str, dict[str, str]] = {
    "G1 Inlet":              {"x_dim_ft": "L1", "y_dim_ft": "H"},
    "G2 Inlet":              {"x_dim_ft": "X_ext", "wall_thick_in": "T"},
    "G3 Inlet":              {"x_dim_ft": "L1", "y_dim_ft": "H"},
    "G4 Inlet":              {"x_dim_ft": "L1", "y_dim_ft": "H"},
    "G5 Inlet":              {"x_dim_ft": "L1", "y_dim_ft": "H"},
    "G6 Inlet":              {"x_dim_ft": "L1", "y_dim_ft": "H"},
    "G2 Expanded Inlet":     {"x_dim_ft": "X", "y_dim_ft": "Y", "y_expanded_ft": "Y_exp", "wall_thick_in": "T"},
    "G2 Inlet Top":          {"x_dim_ft": "X", "y_dim_ft": "Y", "wall_thick_in": "T", "wall_height_ft": "H"},
    "G2 Expanded Inlet Top": {"x_dim_ft": "X", "y_dim_ft": "Y", "y_expanded_ft": "Y_exp", "wall_thick_in": "T", "wall_height_ft": "H"},
    "Straight Headwall":     {"wall_width_ft": "W", "wall_height_ft": "H", "wall_thick_in": "T"},
    "Box Culvert":           {"span_ft": "S", "height_ft": "H", "barrel_length_ft": "L"},
    "Flat Slab":             {"slab_length_ft": "L", "slab_width_ft": "W", "slab_thickness_in": "T"},
    "Circular Cage":         {"hole_diameter_ft": "phi", "cage_depth_ft": "D"},
    "Concrete Pipe Collar":  {"collar_length_ft": "L", "collar_width_ft": "W"},
    "Slab on Grade":         {"slab_length_ft": "L", "slab_width_ft": "W", "slab_thickness_in": "T"},
    "Pipe Encasement":       {"encasement_length_ft": "L", "encasement_width_in": "W", "encasement_height_in": "H"},
    "Fuel Foundation":       {"fdn_length_ft": "L", "fdn_width_ft": "W", "fdn_thickness_in": "T"},
    "Dual Slab":             {"slab_a_length_ft": "A-L", "slab_a_width_ft": "A-W",
                              "slab_b_length_ft": "B-L", "slab_b_width_ft": "B-W"},
    "Junction Structure":    {"span_ft": "Span", "length_ft": "Length", "hb_ft": "HB"},
    "Retaining Wall Type 1": {"design_h_ft": "H", "wall_length_ft": "L"},
    "Caltrans Headwall":     {"pipe_dia_in": "D", "wall_width_ft": "W"},
    "L Headwall":            {"wall_width_ft": "W", "wall_height_ft": "H"},
    "Box Culvert Wingwall":  {"wall_height_ft": "H", "wall_length_ft": "LOW"},
}


def get_primary_inputs(template) -> list:
    """Return the subset of template.inputs that are 'primary' (shown by default)."""
    primary_names = set(PRIMARY_INPUTS.get(template.name, []))
    return [f for f in template.inputs if f.name in primary_names]


def get_secondary_inputs(template) -> list:
    """Return the subset of template.inputs that are NOT primary (shown in Advanced)."""
    primary_names = set(PRIMARY_INPUTS.get(template.name, []))
    return [f for f in template.inputs if f.name not in primary_names]

