"""
RULE_REGISTRY — maps rule function name strings to callables.

Add every new rule function here. The calculator looks up rules by name
so templates stay decoupled from imports.
"""

from vistadetail.engine.rules.inlet_wall_rules import (
    rule_g2_inlet_geometry,
    rule_corner_L_bars,
    rule_horizontal_bars_EF,
    rule_validate_max_spacing_ACI,
    rule_validate_min_cover,
    rule_vertical_bars_EF,
    # Vista Excel-matched G2 Inlet rules
    rule_g2_geometry,
    rule_g2_bottom_mat,
    rule_g2_horizontals,
    rule_g2_verticals,
    rule_g2_ab_bars,
    rule_g2_right_angle,
    rule_g2_hoops,
    rule_g2_pipe_bars,
    # G2 Expanded Inlet rules (Dane 31-sheet gold, 2026-07-26)
    rule_g2exp_geometry,
    rule_g2exp_bottom_mat,
    rule_g2exp_horizontals,
    rule_g2exp_verticals,
    rule_g2exp_ab_bars,
    rule_g2exp_right_angle,
    rule_g2exp_hoops,
    rule_g2exp_pipe_bars,
    # Vista Excel-matched G2 Inlet Top rules
    rule_g2top_geometry,
    rule_g2top_verticals,
    rule_g2top_right_angle,
    # Vista Excel-matched G2 Expanded Inlet Top rules
    rule_g2exptop_geometry,
    rule_g2exptop_right_angle,
    rule_g2exptop_verticals,
)
from vistadetail.engine.rules.headwall_rules import (
    rule_hw_d_bars,
    rule_hw_trans_footing,
    rule_hw_long_invert,
    rule_hw_pipe_hoops,
    rule_hw_pipe_opening,
    rule_hw_long_wall,
    rule_hw_top_wall,
    rule_hw_vert_wall,
    rule_hw_c_bars,
    rule_hw_spreaders,
    rule_hw_standees,
    rule_validate_headwall,
)
from vistadetail.engine.rules.l_headwall_rules import (
    rule_lhw_long_invert,
    rule_lhw_tf_bars,
    rule_lhw_d_bars,
    rule_lhw_vw_bars,
    rule_lhw_cb_bars,
    rule_lhw_lw_bars,
    rule_lhw_tw_bars,
    rule_lhw_ws_bars,
    rule_lhw_st_bars,
    rule_lhw_addl_verts,
    rule_lhw_addl_horiz,
    rule_lhw_diags,
    rule_lhw_corners,
)
from vistadetail.engine.rules.box_culvert_rules import (
    rule_bc_a_bars,
    rule_bc_b_bars,
    rule_bc_e_bars,
    rule_bc_i_bars,
    rule_bc_hoops,
    rule_bc_f_bars,
    rule_bc_h_bars,
    rule_bc_haunch_bars,
    rule_bc_notch_bars,
    rule_bc_roof_long_bars,
    rule_bc_well_spreaders,
    rule_bc_validate,
)
from vistadetail.engine.rules.flat_slab_rules import (
    rule_slab_long_bars,
    rule_slab_short_bars,
    rule_validate_flat_slab,
)
from vistadetail.engine.rules.cage_rules import (
    rule_cage_verticals,
    rule_cage_hoops_standard,
    rule_cage_rack_braces,
    rule_validate_cage,
)
from vistadetail.engine.rules.rectangular_cage_rules import (
    rule_rect_cage_longs,
    rule_rect_cage_ties,
    rule_rect_cage_braces,
    rule_validate_rect_cage,
)
from vistadetail.engine.rules.collar_rules import (
    rule_collar_long_bars,
    rule_collar_short_bars,
    rule_validate_collar,
)
from vistadetail.engine.rules.slab_on_grade_rules import (
    rule_sog_long_bars,
    rule_sog_short_bars,
    rule_sog_edge_bars,
    rule_sog_standees,
    rule_validate_sog,
)
from vistadetail.engine.rules.pipe_encasement_rules import (
    rule_encasement_hoops,
    rule_encasement_longitudinals,
    rule_validate_pipe_encasement,
)
from vistadetail.engine.rules.fuel_foundation_rules import (
    rule_fuel_bottom_long,
    rule_fuel_bottom_short,
    rule_fuel_top_long,
    rule_fuel_top_short,
    rule_validate_fuel_foundation,
)
from vistadetail.engine.rules.dual_slab_rules import (
    rule_dual_slab_A_long,
    rule_dual_slab_A_short,
    rule_dual_slab_B_long,
    rule_dual_slab_B_short,
    rule_validate_dual_slab,
)
from vistadetail.engine.rules.inlet_top_rules import (
    rule_inlet_top_long_bars,
    rule_inlet_top_short_bars,
    rule_validate_inlet_top,
)
from vistadetail.engine.rules.junction_structure_rules import (
    rule_junc_a_bars,
    rule_junc_e_bars,
    rule_junc_b_bars,
    rule_junc_add_bars,
    rule_junc_lateral_stirrups,
    rule_junc_slab_longs,
    rule_junc_wall_horiz,
    rule_junc_hoops,
    rule_junc_standees,
    rule_junc_spreaders,
    rule_validate_junction,
    rule_junc_main_pipe_bars,
    rule_junc_right_angle_bars,
)
from vistadetail.engine.rules.caltrans_ret_wall_rules import (
    rule_ct_rw_stem_vert,
    rule_ct_rw_stem_horiz,
    rule_ct_rw_toe_heel,
    rule_ct_rw_dowels,
    rule_ct_rw_shear_key,
    rule_ct_rw_e_bars,
    rule_ct_rw_sheet_wall,
    rule_ct_rw_sheet_footing,
    rule_ct_rw_sheet_supports,
    rule_validate_ct_rw,
)
from vistadetail.engine.rules.wingwall_rules import (
    rule_ww_validate,
    rule_ww_geometry,
    rule_ww_abc_footing_transverse,
    rule_ww_abc_verticals,
    rule_ww_abc_footing_long,
    rule_ww_abc_distribution,
    rule_ww_abc_standees,
    rule_ww_abc_spreaders,
    rule_ww_abc_stirrups,
    rule_ww_type_d,
    rule_ww_type_e,
    rule_ww_de_common,
)
from vistadetail.engine.rules.double_box_culvert_rules import (
    rule_dbc_validate,
    rule_dbc_geometry,
    rule_dbc_a_bars,
    rule_dbc_b_bars,
    rule_dbc_e_bars,
    rule_dbc_f_bars,
    rule_dbc_h_bars,
    rule_dbc_i_bars,
)
from vistadetail.engine.rules.g_type_inlet_rules import (
    # G1
    rule_g1_geometry, rule_g1_wall_bars,
    rule_g1_bottom_mat, rule_g1_validate,
    # G3
    rule_g3_geometry, rule_g3_wall_bars,
    rule_g3_bottom_mat, rule_g3_validate,
    # G4
    rule_g4_geometry, rule_g4_wall_bars, rule_g4_top_slab,
    rule_g4_bottom_mat, rule_g4_hoops, rule_g4_validate,
    # G5
    rule_g5_geometry, rule_g5_wall_bars,
    rule_g5_bottom_mat, rule_g5_validate,
    # G6
    rule_g6_geometry, rule_g6_wall_bars, rule_g6_top_slab,
    rule_g6_bottom_mat, rule_g6_hoops, rule_g6_validate,
    # Merged "G Inlet" family dispatcher (runs the picked type's own sequence)
    rule_g_inlet,
)
from vistadetail.engine.rules.gt_inlet_rules import (
    # GT1
    rule_gt1_validate, rule_gt1_geometry, rule_gt1_bottom_mat,
    rule_gt1_wall_bars, rule_gt1_curb,
    # GT2
    rule_gt2_validate, rule_gt2_geometry, rule_gt2_bottom_mat,
    rule_gt2_wall_bars, rule_gt2_curb,
    # GT3
    rule_gt3_validate, rule_gt3_geometry, rule_gt3_bottom_mat,
    rule_gt3_wall_bars, rule_gt3_curb,
    rule_gt4_validate, rule_gt4_geometry, rule_gt4_bottom_mat,
    rule_gt4_wall_bars, rule_gt4_curb,
)
from vistadetail.engine.rules.go_inlet_rules import (
    # GO
    rule_go_validate, rule_go_geometry, rule_go_bottom_mat,
    rule_go_verticals, rule_go_horizontals,
    # GDO
    rule_gdo_validate, rule_gdo_geometry, rule_gdo_bottom_mat,
    rule_gdo_verticals, rule_gdo_horizontals,
)
from vistadetail.engine.rules.inlet_top_draft_rules import TOP_RULES
from vistadetail.engine.rules.os_inlet_rules import (
    rule_os_validate, rule_os_geometry, rule_os_bottom_mat,
    rule_os_verticals, rule_os_horizontals,
)
from vistadetail.engine.rules.ol_gol_inlet_rules import (
    rule_ol_validate, rule_ol_geometry, rule_ol_box_bars, rule_ol_ext_bars,
    rule_gol_validate, rule_gol_geometry, rule_gol_box_bars, rule_gol_ext_bars,
    rule_ol_pipe_bars, rule_gol_pipe_bars,
)

from vistadetail.engine.rules.catch_basin_rules import (
    rule_cb_floor_mat_transverse,
    rule_cb_floor_mat_longitudinal,
    rule_cb_wall_verticals,
    rule_cb_wall_horizontals,
    rule_cb_shop_extras_stub,
    rule_validate_catch_basin,
)

from vistadetail.engine.rules.rect_collar_rules import (
    rule_rc_outer_u_bars,
    rule_rc_inner_verticals,
    rule_rc_inner_horizontals,
    rule_rc_longitudinals,
    rule_validate_rect_collar,
)

RULE_REGISTRY: dict = {
    # Rectangular Concrete Collar (DRAFT)
    "rule_rc_outer_u_bars":           rule_rc_outer_u_bars,
    "rule_rc_inner_verticals":        rule_rc_inner_verticals,
    "rule_rc_inner_horizontals":      rule_rc_inner_horizontals,
    "rule_rc_longitudinals":          rule_rc_longitudinals,
    "rule_validate_rect_collar":      rule_validate_rect_collar,

    # Catch Basin / Rectangular Utility Vault (DRAFT)
    "rule_cb_floor_mat_transverse":   rule_cb_floor_mat_transverse,
    "rule_cb_floor_mat_longitudinal": rule_cb_floor_mat_longitudinal,
    "rule_cb_wall_verticals":         rule_cb_wall_verticals,
    "rule_cb_wall_horizontals":       rule_cb_wall_horizontals,
    "rule_cb_shop_extras_stub":       rule_cb_shop_extras_stub,
    "rule_validate_catch_basin":      rule_validate_catch_basin,

    # G2 Inlet / G2 Expanded Inlet
    "rule_g2_inlet_geometry":         rule_g2_inlet_geometry,
    "rule_horizontal_bars_EF":       rule_horizontal_bars_EF,
    "rule_vertical_bars_EF":         rule_vertical_bars_EF,
    "rule_corner_L_bars":            rule_corner_L_bars,
    "rule_validate_min_cover":       rule_validate_min_cover,
    "rule_validate_max_spacing_ACI": rule_validate_max_spacing_ACI,
    # G2 Inlet — Vista Excel-matched
    "rule_g2_geometry":              rule_g2_geometry,
    "rule_g2_bottom_mat":            rule_g2_bottom_mat,
    "rule_g2_horizontals":           rule_g2_horizontals,
    "rule_g2_verticals":             rule_g2_verticals,
    "rule_g2_ab_bars":               rule_g2_ab_bars,
    "rule_g2_right_angle":           rule_g2_right_angle,
    "rule_g2_hoops":                 rule_g2_hoops,
    "rule_g2_pipe_bars":             rule_g2_pipe_bars,
    # G2 Expanded Inlet — Dane 31-sheet gold
    "rule_g2exp_geometry":           rule_g2exp_geometry,
    "rule_g2exp_bottom_mat":         rule_g2exp_bottom_mat,
    "rule_g2exp_horizontals":        rule_g2exp_horizontals,
    "rule_g2exp_verticals":          rule_g2exp_verticals,
    "rule_g2exp_ab_bars":            rule_g2exp_ab_bars,
    "rule_g2exp_right_angle":        rule_g2exp_right_angle,
    "rule_g2exp_hoops":              rule_g2exp_hoops,
    "rule_g2exp_pipe_bars":          rule_g2exp_pipe_bars,
    # G2 Inlet Top — Vista Excel-matched
    "rule_g2top_geometry":           rule_g2top_geometry,
    "rule_g2top_verticals":          rule_g2top_verticals,
    "rule_g2top_right_angle":        rule_g2top_right_angle,
    # G2 Expanded Inlet Top — Vista Excel-matched
    "rule_g2exptop_geometry":        rule_g2exptop_geometry,
    "rule_g2exptop_right_angle":     rule_g2exptop_right_angle,
    "rule_g2exptop_verticals":       rule_g2exptop_verticals,
    # Headwall (D89A / D89B)
    "rule_hw_trans_footing":         rule_hw_trans_footing,
    "rule_hw_d_bars":                rule_hw_d_bars,
    "rule_hw_long_invert":           rule_hw_long_invert,
    "rule_hw_pipe_hoops":            rule_hw_pipe_hoops,
    "rule_hw_pipe_opening":          rule_hw_pipe_opening,
    "rule_hw_long_wall":             rule_hw_long_wall,
    "rule_hw_top_wall":              rule_hw_top_wall,
    "rule_hw_vert_wall":             rule_hw_vert_wall,
    "rule_hw_c_bars":                rule_hw_c_bars,
    "rule_hw_spreaders":             rule_hw_spreaders,
    "rule_hw_standees":              rule_hw_standees,
    "rule_validate_headwall":        rule_validate_headwall,
    # L Headwall (both-face rules)
    "rule_lhw_long_invert":          rule_lhw_long_invert,
    "rule_lhw_tf_bars":              rule_lhw_tf_bars,
    "rule_lhw_d_bars":               rule_lhw_d_bars,
    "rule_lhw_vw_bars":              rule_lhw_vw_bars,
    "rule_lhw_cb_bars":              rule_lhw_cb_bars,
    "rule_lhw_lw_bars":              rule_lhw_lw_bars,
    "rule_lhw_tw_bars":              rule_lhw_tw_bars,
    "rule_lhw_ws_bars":              rule_lhw_ws_bars,
    "rule_lhw_st_bars":              rule_lhw_st_bars,
    "rule_lhw_addl_verts":           rule_lhw_addl_verts,
    "rule_lhw_addl_horiz":           rule_lhw_addl_horiz,
    "rule_lhw_diags":                rule_lhw_diags,
    "rule_lhw_corners":              rule_lhw_corners,
    # Double Box Culvert (D81)
    "rule_dbc_validate":             rule_dbc_validate,
    "rule_dbc_geometry":             rule_dbc_geometry,
    "rule_dbc_a_bars":               rule_dbc_a_bars,
    "rule_dbc_b_bars":               rule_dbc_b_bars,
    "rule_dbc_e_bars":               rule_dbc_e_bars,
    "rule_dbc_f_bars":               rule_dbc_f_bars,
    "rule_dbc_h_bars":               rule_dbc_h_bars,
    "rule_dbc_i_bars":               rule_dbc_i_bars,
    # Box Culvert (D80)
    "rule_bc_a_bars":                rule_bc_a_bars,
    "rule_bc_b_bars":                rule_bc_b_bars,
    "rule_bc_e_bars":                rule_bc_e_bars,
    "rule_bc_i_bars":                rule_bc_i_bars,
    "rule_bc_hoops":                 rule_bc_hoops,
    "rule_bc_f_bars":                rule_bc_f_bars,
    "rule_bc_h_bars":                rule_bc_h_bars,
    "rule_bc_haunch_bars":           rule_bc_haunch_bars,
    "rule_bc_notch_bars":            rule_bc_notch_bars,
    "rule_bc_roof_long_bars":        rule_bc_roof_long_bars,
    "rule_bc_well_spreaders":        rule_bc_well_spreaders,
    "rule_bc_validate":              rule_bc_validate,
    # Flat Slab
    "rule_slab_long_bars":           rule_slab_long_bars,
    "rule_slab_short_bars":          rule_slab_short_bars,
    "rule_validate_flat_slab":       rule_validate_flat_slab,
    # Circular Cage
    "rule_cage_verticals":           rule_cage_verticals,
    "rule_cage_hoops_standard":      rule_cage_hoops_standard,
    "rule_cage_rack_braces":         rule_cage_rack_braces,
    "rule_validate_cage":            rule_validate_cage,
    # Rectangular Cage
    "rule_rect_cage_longs":            rule_rect_cage_longs,
    "rule_rect_cage_ties":             rule_rect_cage_ties,
    "rule_rect_cage_braces":           rule_rect_cage_braces,
    "rule_validate_rect_cage":         rule_validate_rect_cage,
    # Concrete Pipe Collar
    "rule_collar_long_bars":         rule_collar_long_bars,
    "rule_collar_short_bars":        rule_collar_short_bars,
    "rule_validate_collar":          rule_validate_collar,
    # Slab on Grade
    "rule_sog_long_bars":            rule_sog_long_bars,
    "rule_sog_short_bars":           rule_sog_short_bars,
    "rule_sog_edge_bars":            rule_sog_edge_bars,
    "rule_sog_standees":             rule_sog_standees,
    "rule_validate_sog":             rule_validate_sog,
    # Pipe Encasement
    "rule_encasement_hoops":           rule_encasement_hoops,
    "rule_encasement_longitudinals":   rule_encasement_longitudinals,
    "rule_validate_pipe_encasement":   rule_validate_pipe_encasement,
    # Fuel Foundation
    "rule_fuel_bottom_long":           rule_fuel_bottom_long,
    "rule_fuel_bottom_short":          rule_fuel_bottom_short,
    "rule_fuel_top_long":              rule_fuel_top_long,
    "rule_fuel_top_short":             rule_fuel_top_short,
    "rule_validate_fuel_foundation":   rule_validate_fuel_foundation,
    # Dual Slab
    "rule_dual_slab_A_long":           rule_dual_slab_A_long,
    "rule_dual_slab_A_short":          rule_dual_slab_A_short,
    "rule_dual_slab_B_long":           rule_dual_slab_B_long,
    "rule_dual_slab_B_short":          rule_dual_slab_B_short,
    "rule_validate_dual_slab":         rule_validate_dual_slab,
    # G2 Inlet Top / G2 Expanded Inlet Top
    "rule_inlet_top_long_bars":      rule_inlet_top_long_bars,
    "rule_inlet_top_short_bars":     rule_inlet_top_short_bars,
    "rule_validate_inlet_top":       rule_validate_inlet_top,
    # Junction Structure (D91A/D91B)
    "rule_junc_a_bars":              rule_junc_a_bars,
    "rule_junc_e_bars":              rule_junc_e_bars,
    "rule_junc_b_bars":              rule_junc_b_bars,
    "rule_junc_add_bars":            rule_junc_add_bars,
    "rule_junc_lateral_stirrups":    rule_junc_lateral_stirrups,
    "rule_junc_slab_longs":          rule_junc_slab_longs,
    "rule_junc_wall_horiz":          rule_junc_wall_horiz,
    "rule_junc_hoops":               rule_junc_hoops,
    "rule_junc_standees":            rule_junc_standees,
    "rule_junc_spreaders":           rule_junc_spreaders,
    "rule_validate_junction":        rule_validate_junction,
    "rule_junc_main_pipe_bars":      rule_junc_main_pipe_bars,
    "rule_junc_right_angle_bars":    rule_junc_right_angle_bars,
    # Caltrans Retaining Wall Type 1
    "rule_ct_rw_stem_vert":          rule_ct_rw_stem_vert,
    "rule_ct_rw_stem_horiz":         rule_ct_rw_stem_horiz,
    "rule_ct_rw_toe_heel":           rule_ct_rw_toe_heel,
    "rule_ct_rw_dowels":             rule_ct_rw_dowels,
    "rule_ct_rw_shear_key":          rule_ct_rw_shear_key,
    "rule_ct_rw_e_bars":             rule_ct_rw_e_bars,
    "rule_ct_rw_sheet_wall":         rule_ct_rw_sheet_wall,
    "rule_ct_rw_sheet_footing":      rule_ct_rw_sheet_footing,
    "rule_ct_rw_sheet_supports":     rule_ct_rw_sheet_supports,
    "rule_validate_ct_rw":           rule_validate_ct_rw,
    # Unified Wingwall (Types A-E). A/B/C = stem + footing only (gold-derived);
    # D/E = D85 slab-founded (unchanged).
    "rule_ww_validate":              rule_ww_validate,
    "rule_ww_geometry":              rule_ww_geometry,
    "rule_ww_abc_footing_transverse": rule_ww_abc_footing_transverse,
    "rule_ww_abc_verticals":         rule_ww_abc_verticals,
    "rule_ww_abc_footing_long":      rule_ww_abc_footing_long,
    "rule_ww_abc_distribution":      rule_ww_abc_distribution,
    "rule_ww_abc_standees":          rule_ww_abc_standees,
    "rule_ww_abc_spreaders":         rule_ww_abc_spreaders,
    "rule_ww_abc_stirrups":          rule_ww_abc_stirrups,
    "rule_ww_type_d":                rule_ww_type_d,
    "rule_ww_type_e":                rule_ww_type_e,
    "rule_ww_de_common":             rule_ww_de_common,
    # G1 Inlet (D72B)
    "rule_g1_validate":              rule_g1_validate,
    "rule_g1_geometry":              rule_g1_geometry,
    "rule_g1_wall_bars":             rule_g1_wall_bars,
    "rule_g1_bottom_mat":            rule_g1_bottom_mat,
    # G3 Inlet (D72B)
    "rule_g3_validate":              rule_g3_validate,
    "rule_g3_geometry":              rule_g3_geometry,
    "rule_g3_wall_bars":             rule_g3_wall_bars,
    "rule_g3_bottom_mat":            rule_g3_bottom_mat,
    # G4 Inlet (D72B)
    "rule_g4_validate":              rule_g4_validate,
    "rule_g4_geometry":              rule_g4_geometry,
    "rule_g4_wall_bars":             rule_g4_wall_bars,
    "rule_g4_top_slab":              rule_g4_top_slab,
    "rule_g4_bottom_mat":            rule_g4_bottom_mat,
    "rule_g4_hoops":                 rule_g4_hoops,
    # G5 Inlet (D72B)
    "rule_g5_validate":              rule_g5_validate,
    "rule_g5_geometry":              rule_g5_geometry,
    "rule_g5_wall_bars":             rule_g5_wall_bars,
    "rule_g5_bottom_mat":            rule_g5_bottom_mat,
    # G6 Inlet (D72B)
    "rule_g6_validate":              rule_g6_validate,
    "rule_g6_geometry":              rule_g6_geometry,
    "rule_g6_wall_bars":             rule_g6_wall_bars,
    "rule_g6_top_slab":              rule_g6_top_slab,
    "rule_g6_bottom_mat":            rule_g6_bottom_mat,
    "rule_g6_hoops":                 rule_g6_hoops,
    # G Inlet — one entry for G1/G3/G4/G5/G6 (dispatches on inlet_type)
    "rule_g_inlet":                  rule_g_inlet,
    # GT1 Inlet (D72D/D73D)
    "rule_gt1_validate":             rule_gt1_validate,
    "rule_gt1_geometry":             rule_gt1_geometry,
    "rule_gt1_bottom_mat":           rule_gt1_bottom_mat,
    "rule_gt1_wall_bars":            rule_gt1_wall_bars,
    "rule_gt1_curb":                 rule_gt1_curb,
    # GT2 Inlet (D72D/D73D)
    "rule_gt2_validate":             rule_gt2_validate,
    "rule_gt2_geometry":             rule_gt2_geometry,
    "rule_gt2_bottom_mat":           rule_gt2_bottom_mat,
    "rule_gt2_wall_bars":            rule_gt2_wall_bars,
    "rule_gt2_curb":                 rule_gt2_curb,
    # GT3 Inlet (D72D/D73D)
    "rule_gt3_validate":             rule_gt3_validate,
    "rule_gt3_geometry":             rule_gt3_geometry,
    "rule_gt3_bottom_mat":           rule_gt3_bottom_mat,
    "rule_gt3_wall_bars":            rule_gt3_wall_bars,
    "rule_gt3_curb":                 rule_gt3_curb,
    # GO Inlet (D72E)
    "rule_go_validate":              rule_go_validate,
    "rule_go_geometry":              rule_go_geometry,
    "rule_go_bottom_mat":            rule_go_bottom_mat,
    "rule_go_verticals":             rule_go_verticals,
    "rule_go_horizontals":           rule_go_horizontals,
    # GDO Inlet (D72E)
    "rule_gdo_validate":             rule_gdo_validate,
    "rule_gdo_geometry":             rule_gdo_geometry,
    "rule_gdo_bottom_mat":           rule_gdo_bottom_mat,
    "rule_gdo_verticals":            rule_gdo_verticals,
    "rule_gdo_horizontals":          rule_gdo_horizontals,
    # GDO / GO / OS Inlet Top — DRAFT, whole-unit wall steel over the top
    **TOP_RULES,
    # OS Inlet (D72A)
    "rule_os_validate":              rule_os_validate,
    "rule_os_geometry":              rule_os_geometry,
    "rule_os_bottom_mat":            rule_os_bottom_mat,
    "rule_os_verticals":             rule_os_verticals,
    "rule_os_horizontals":           rule_os_horizontals,
    # OL / GOL Inlets (D72A) — PLAN-DERIVED
    "rule_ol_validate":              rule_ol_validate,
    "rule_ol_geometry":              rule_ol_geometry,
    "rule_ol_box_bars":              rule_ol_box_bars,
    "rule_ol_ext_bars":              rule_ol_ext_bars,
    "rule_gol_validate":             rule_gol_validate,
    "rule_gol_geometry":             rule_gol_geometry,
    "rule_gol_box_bars":             rule_gol_box_bars,
    "rule_gol_ext_bars":             rule_gol_ext_bars,
    "rule_ol_pipe_bars":             rule_ol_pipe_bars,
    "rule_gol_pipe_bars":            rule_gol_pipe_bars,
    # GT4 Inlet (D72D/D73D, plan-derived pending Dane barlist)
    "rule_gt4_validate":             rule_gt4_validate,
    "rule_gt4_geometry":             rule_gt4_geometry,
    "rule_gt4_bottom_mat":           rule_gt4_bottom_mat,
    "rule_gt4_wall_bars":            rule_gt4_wall_bars,
    "rule_gt4_curb":                 rule_gt4_curb,
}
