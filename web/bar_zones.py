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
    "wall_short":       "short walls",
    "wall_long":        "long walls",
    "wall_perimeter":   "all four walls",
    # GT box sections (D72D): the grate-side (far) wall's steel, and the curb
    "wall_vert":        "far wall, vertical bar line",
    "wall_horiz":       "far wall, horizontals end-on",
    "curb_bar":         "curb bar",
    "curb_long":        "curb longitudinals, end-on",
    "wall_upper":       "wall, top 2'-0\" zone",
    "wall_lower":       "wall, below the top 2'-0\"",
    "wall_left_lower":  "left wall, below the top 2'-0\"",
    "wall_face_in":     "wall, inside face",
    "wall_face_out":    "wall, outside face",
    "wall_mid":         "between the wall faces",
    "wall_center":      "center wall",
    # walls, in section or elevation
    "wall_near":        "near wall",
    "wall_far":         "far wall",
    # slabs
    "floor":            "bottom slab",
    "floor_across":     "bottom mat, the bars lying in the cut",
    "ext_floor_slope":  "extension floor, sloped (Type 16 Z-bar)",
    "ext_floor_dots":   "extension floor, bars end-on",
    "ext_wall_dots":    "extension walls, longitudinals end-on",
    "ext_u_bar":        "extension channel U-bar line",
    "deck":             "top slab",
    "deck_soffit":      "top slab, soffit",
    # A slab course on a section is a row of dots with the in-plane bar drawn
    # through them, so it carries TWO targets. On a cut taken ALONG the length
    # (junction A-A) the 'a' bars cross the cut and are the DOTS (_bar), and
    # the slab longitudinals run in the page and are the LINE through them
    # (_long); a cut taken across the span reverses that. Outer = the course
    # nearest the outside face (top of the roof, bottom of the invert).
    "deck_outer_bar":   "roof, outer course, the bar in the cut",
    "deck_outer_bar_2": "roof, outer course, the bar in the cut (second place)",
    "deck_outer_long":  "roof, outer course, longitudinal",
    "deck_f_long":      "roof, long f-bar, top line",
    "deck_i":           "roof, i-bars, lower row",
    "floor_i":          "invert, i-bars, lower row",
    "deck_outer_long_2": "roof, outer course, longitudinal (second place)",
    "deck_inner_bar":   "roof, inner course, the bar in the cut",
    "deck_inner_bar_2": "roof, inner course, the bar in the cut (second place)",
    "deck_inner_long":  "roof, inner course, longitudinal",
    "deck_inner_long_2": "roof, inner course, longitudinal (second place)",
    "floor_outer_bar":  "invert, outer course, the bar in the cut",
    "floor_outer_long": "invert, outer course, longitudinal",
    "floor_inner_bar":  "invert, inner course, the bar in the cut",
    "floor_inner_long": "invert, inner course, longitudinal",
    # inlet interior
    "gutter":           "over the gutter",
    "grate_level":      "at grate level",
    "expanded_strip":   "expanded strip",
    # details
    "corner_outside":   "outside corner",
    "curb":             "in the curb",
    "curb_splice":      "the curb splice dowel",
    "corner_inside":    "inside corner",
    "pipe_opening":     "at the pipe opening",
    "pipe_opening_2":   "at the second pipe opening",
    "pipe_opening_lateral": "at the lateral pipe opening",
    "lateral_stirrup":  "stirrup above/below the lateral opening",
    "lateral_add_bar":  "additional bar beside the lateral opening",
    "manhole":          "at the manhole",
    "manhole_add":      "additional bars beside the manhole",
    "haunch":           "haunch",
    "cutoff_wall":      "at the cutoff wall",
    "wall_slope":       "along the sloped top",
    "parapet":          "parapet / top hoops",
    # retaining wall / headwall stem + footing
    "stem_face_earth":  "stem, earth face",
    "stem_face_air":    "stem, exposed face",
    "stem_upper":       "stem, upper zone",
    "stem_lower":       "stem, lower zone",
    "stem_base":        "stem/footing junction",
    "stem_top":         "top of wall",
    "stem_top_upper":   "top zone, upper bars in the hoop",
    "stem_top_lower":   "top zone, lower bars in the hoop",
    "wall_vert_endon":  "wall verticals, end-on in a plan cut",
    "wall_horiz_line":  "wall horizontals, in a plan cut",
    "wall_face":        "wall face, in elevation",
    "wall_leg_1":       "L1 leg",
    "wall_leg_2":       "L2 leg",
    "wall_leg_1_top":   "L1 leg, top of wall",
    "wall_leg_2_top":   "L2 leg, top of wall",
    "footing_toe":      "footing toe",
    "footing_heel":     "footing heel",
    "grid_vert":        "mat verticals, in elevation",
    "cutoff_hoop":      "cutoff wall hoop",
    "grid_horiz":       "mat horizontals, in elevation",
    # D85 Type E: one anchor per step-cut group (out/in face, h/v, group j)
    **{f"e_{f}_{d}{j}": f"Type E {f}side face, {'horizontal' if d == 'h' else 'vertical'} group {j}"
       for f in ("out", "in") for d in ("h", "v") for j in range(1, 13)},
    # flat mats and cages (field-practice templates, 2026-11-11)
    "mat_long":         "mat bars along the length",
    "mat_short":        "mat bars across the width",
    "cage_vert":        "cage verticals / longs",
    "cage_tie":         "cage rings / stirrups",
    "cage_brace":       "cage rack braces",
}

# ---------------------------------------------------------------------------
# Bar -> zone
# ---------------------------------------------------------------------------
# Value is a zone name, or (zone_name, note) to override the default label when
# the bar deserves a more specific phrase than the zone's generic one.
#
# A value of None means DELIBERATELY untagged: the bar is real but has no home
# in this view (a wall-end bar has no end to point at in a section). Recorded so
# it reads as a decision rather than an oversight, and so the coverage test can
# tell the two apart.
#
# ASSUMPTION markers flag placements not yet confirmed against the plan sheet.
# They tag correctly but may be pointing at the wrong wall; see
# docs/diagram_bar_tags.md "Where the plan sheets come in".
# The D91A cuts that draw the slabs as dotted courses (see the roof/invert
# course vocabulary above). The plan and the iso are not in this set.
_JUNC_SECTIONS = ("Section A-A (D91A)", "Section A-A Collar (D91A)",
                  "Section C-C (D91A)", "Section C-C Optional (D91A)",
                  "Section D-D (D91A)")

# The D72B plan sheets of the G inlets (with and without the pipe).
_G_PLAN_VIEWS = ("Standard Plan (D72B)", "Standard Plan, No Pipe (D72B)")

# Every GT view name, all OFF: the three original GT views draw no
# reinforcement. The per-type box sections (B-B / C-C / D-D / E-E, D72D,
# 2026-11-08) do, and each row opts in on its own section below. HW (the
# width-wall horizontals) runs parallel to those cuts and stays off.
_GT_VIEWS = ("2D Detail", "Standard Plan (D72D)", "Section A-A (D72D)")
_GT_OFF = {"*": None, **{v: None for v in _GT_VIEWS}}

BAR_ZONES: dict[str, dict[tuple[str, str], Any]] = {
    "G2 Inlet": {
        ("rule_g2_hoops",       "HP1"): ("grate_level", "HP1 hoops, grate level"),
        # In PLAN the meaningful split is direction: Y bars in the left wall,
        # X bars in the top wall. On Section C-C the cut is through the wall,
        # so the meaningful split is height instead -- Dane's marked-up C-C
        # (2026-08-26) leaders "horz above 2ft MK600" and "horizontal MK500"
        # at two different levels of the same wall. Same bars, different read.
        # H-H reads the same way (Waldo's markup, 2026-09-12): above-2' at the
        # top wall dot, below-2' at the bottom one, and a corner cut cannot
        # tell an X horizontal from a Y one, so both directions go there.
        ("rule_g2_horizontals", "H1"):  {
            "*":                  ("wall_left",
                                   "wall horiz (Y), top 2'-0\" zone"),
            "Section C-C (D72B)": ("wall_upper",
                                   "wall horiz, top 2'-0\" zone @4\" oc"),
            "Section H-H (D72B)": ("wall_upper",
                                   "wall horiz, top 2'-0\" zone @4\" oc"),
        },
        # H-H draws ONE dot column and ONE vertical line, so it cannot show
        # the X family apart from the Y one (or V2 apart from V1). One family
        # per drawn bar: H1/H3/V1 tag there, H2/H4/V2 do not.
        ("rule_g2_horizontals", "H2"):  {
            "*":                  ("wall_top",
                                   "wall horiz (X), top 2'-0\" zone"),
            "Section H-H (D72B)": None,
        },
        ("rule_g2_horizontals", "H3"):  {
            "*":                  ("wall_left",
                                   "wall horiz (Y), 1'-0\" hook EE"),
            "Section C-C (D72B)": ("wall_lower",
                                   "wall horiz below the top 2'-0\", "
                                   "1'-0\" hook EE"),
            "Section H-H (D72B)": ("wall_lower",
                                   "wall horiz below the top 2'-0\", "
                                   "1'-0\" hook EE"),
        },
        ("rule_g2_horizontals", "H4"):  {
            "*":                  ("wall_top", "wall horiz (X)"),
            "Section H-H (D72B)": None,
        },
        # V1/V2 are not "three walls vs one". They partition the bar-line
        # perimeter by what sits above them, which is why V2's count looked
        # twice too big for a single wall:
        #     V1 run = 2*X_bar - 2*grate_ded + Y_bar = 120"
        #     V2 run =   Y_bar + 2*grate_ded         =  96"
        #     sum    = 216" = 2*(X_bar + Y_bar), the full bar line, exactly
        # The grate is grate_ded long and spans the full interior width, so it
        # touches THREE walls: one short wall plus grate_ded of each long wall.
        # That is V2's run, and it takes the H+5" leg with no top bend. V1 is
        # everything the deck covers, and takes H+15" so the top 10" can be
        # field-bent over to carry the deck (Dane, ds400.ex1-ex10).
        # D72B itself does not zone the verticals — it calls for uniform wall
        # reinforcement from Table C — so the split is Dane's fabrication
        # distinction, confirmed here by the run arithmetic rather than by
        # anything drawn on the sheet.
        ("rule_g2_verticals",   "V1"):  ("wall_bottom",
                                         "deck-support verts @5\" oc, H+15\" leg "
                                         "(top 10\" bent over after the 1st pour)"),
        ("rule_g2_verticals",   "V2"):  {
            "*": ("wall_grate_side",
                  "grate-side verts @5\" oc, H+5\" leg, "
                  "wraps the grate on three walls"),
            "Section H-H (D72B)": None,
        },
        ("rule_g2_ab_bars",     "A1"):  ("gutter", "A bars over the gutter"),
        ("rule_g2_ab_bars",     "B1"):  ("deck", "B bars, top mat over the gutter"),
        # Only Section C-C draws a pipe, and it draws exactly one ring, so
        # both pipe bars land there. The plans carry no pipe at all.
        # The ring on C-C is the pipe OPENING, not a bar around it; no sheet
        # draws the pipe-opening steel, so it carries no mark (2026-09-13).
        ("rule_g2_pipe_bars",   "PB1"): None,
        ("rule_g2_pipe_bars",   "PB2"): None,
        ("rule_g2_right_angle", "RA1"): ("corner_outside",
                                         "outside right angle @6\" oc"),
        # C-C's in-page width IS X (T | X interior | T along the bottom), so
        # the X-mat bars (BM2, X - 6" long) lie in the page as the floor LINE
        # and the Y-mat bars (BM1, the 4'-0" ones) cross the cut as the DOTS.
        # The earlier routing had this the other way round (2026-09-13 audit
        # against the engine's own geometry; Waldo's C-C arrows land on dots
        # for both and do not settle it, but the lengths do).
        ("rule_g2_bottom_mat",  "BM1"): ("floor", "Y bottom mat @5\" oc, the 4'-0\" bars"),
        ("rule_g2_bottom_mat",  "BM2"): {
            "*":                  ("floor", "X bottom mat @5\" oc"),
            "Section C-C (D72B)": ("floor_across",
                                   "X bottom mat @5\" oc, lying in the cut"),
        },
    },
    # G1/G3/G4/G5/G6 are one template with an inlet_type selector, so every
    # type's rules live under this single key. They all draw through
    # _diag_g_inlet_plan, which registers one zone set for the whole family.
    #
    # ol_ft runs along x in that renderer, so "2ft walls" / "short walls" are
    # the left and right, "3ft walls" / "long walls" the top and bottom.
    "G Inlet": {
        # -- G1: fixed 3'-0" x 2'-0" interior, no curb ----------------------
        # A-A cuts across the 2' width, so the 2'-6" bars (BM1) lie in the
        # page as the floor line and the 3'-6" ones (BM2) cross it as dots.
        # Waldo's markup leaders them separately; in plan they share the mat.
        # NO VISIBLE REINFORCEMENT = NO BAR MARK (Waldo, 2026-09-19). The
        # D72B plan bases draw concrete outlines, the grate frame band, the
        # grate's own flat bearing bars / cross rods (outlined, with width:
        # casting, not rebar), the "GRATE TYPE 24" text, the opening's
        # construction diagonal and the outlet pipe. No wall bar, no
        # end-on vertical and no floor mat bar is drawn, so every family is
        # OFF on the plan sheets; the sections carry the callouts. A row
        # being valid for the structure does not make it visible in a view.
        ("rule_g1_bottom_mat", "BM1"): {
            "*":                  ("floor", "bottom mat @9\" oc, along the 3' length"),
            "Section A-A (D72B)": ("floor_across",
                                   "bottom mat 2'-6\" @9\" oc, in the page"),
            **{v: None for v in _G_PLAN_VIEWS},
        },
        ("rule_g1_bottom_mat", "BM2"): {
            "*":                  ("floor", "bottom mat @9\" oc, across the 2' width"),
            "Section A-A (D72B)": ("floor", "bottom mat 3'-6\" @9\" oc, end-on"),
            **{v: None for v in _G_PLAN_VIEWS},
        },
        # The 2'-0" walls run PARALLEL to this cut (it crosses the 2' width),
        # so their horizontals are beyond the cut and the sheet draws none:
        # no mark. Only the 3' walls are in section (TL/HL dots).
        ("rule_g1_wall_bars",  "TW"):  {
            "*": ("wall_short", "top 2'-0\" horiz, 2' walls @6\" oc"),
            "Section A-A (D72B)": None,
            **{v: None for v in _G_PLAN_VIEWS}},
        ("rule_g1_wall_bars",  "TL"):  {
            "*": ("wall_upper", "top 2'-0\" horiz, 3' walls @6\" oc"),
            **{v: None for v in _G_PLAN_VIEWS}},
        ("rule_g1_wall_bars",  "HW"):  {
            "*": ("wall_short", "below top 2'-0\", 2' walls @6\" oc"),
            "Section A-A (D72B)": None,
            **{v: None for v in _G_PLAN_VIEWS}},
        ("rule_g1_wall_bars",  "HL"):  {
            "*": ("wall_lower", "horiz below 2'-0\" @6\" oc, 3' walls"),
            **{v: None for v in _G_PLAN_VIEWS}},
        ("rule_g1_wall_bars",  "VB"):  {
            "*": ("wall_perimeter", "verticals all around @6\" oc, 1' foot"),
            **{v: None for v in _G_PLAN_VIEWS}},

        # -- G3: G1 plus a curb, verticals split by curb side ---------------
        # B-B is the same cut as G1's A-A, so the mat splits the same way.
        # PLAN SHEETS: NO VISIBLE REINFORCEMENT = NO BAR MARK (Waldo,
        # 2026-09-19). The G3 plan draws the curb as a face line and a
        # hidden edge, the grate frame band, the grate's own outlined flat
        # bearing bars (casting), the "GRATE TYPE 24" text, the opening's
        # construction diagonal, the outlet pipe and the concrete outlines;
        # no rebar dot or bar line. Every G3 row is OFF on both plan sheets;
        # Section B-B carries the wall, curb and floor callouts.
        ("rule_g3_bottom_mat", "BM1"): {
            "*":                  ("floor", "bottom mat @9\" oc, along the 3' length"),
            "Section B-B (D72B)": ("floor_across",
                                   "bottom mat 2'-6\" @9\" oc, in the page"),
            **{v: None for v in _G_PLAN_VIEWS},
        },
        ("rule_g3_bottom_mat", "BM2"): {
            "*":                  ("floor", "bottom mat @9\" oc, across the 2' width"),
            "Section B-B (D72B)": ("floor", "bottom mat 3'-6\" @9\" oc, end-on"),
            **{v: None for v in _G_PLAN_VIEWS},
        },
        # The 2'-0" walls run PARALLEL to this cut (it crosses the 2' width),
        # so their horizontals are beyond the cut and the sheet draws none:
        # no mark. Only the 3' walls are in section (TL/HL dots).
        ("rule_g3_wall_bars",  "TW"):  {
            "*": ("wall_short", "top 2'-0\" horiz, 2' walls @6\" oc"),
            "Section B-B (D72B)": None,
            **{v: None for v in _G_PLAN_VIEWS}},
        ("rule_g3_wall_bars",  "TL"):  {
            "*": ("wall_upper", "top 2'-0\" horiz, 3' walls @6\" oc"),
            **{v: None for v in _G_PLAN_VIEWS}},
        ("rule_g3_wall_bars",  "HW"):  {
            "*": ("wall_short", "below top 2'-0\", 2' walls @6\" oc"),
            "Section B-B (D72B)": None,
            **{v: None for v in _G_PLAN_VIEWS}},
        ("rule_g3_wall_bars",  "HL"):  {
            "*": ("wall_lower", "horiz below 2'-0\" @6\" oc, 3' walls"),
            **{v: None for v in _G_PLAN_VIEWS}},
        ("rule_g3_wall_bars",  "VB"):  {
            "*": ("wall_perimeter", "verticals @6\" oc, not on the curb side"),
            **{v: None for v in _G_PLAN_VIEWS}},
        # On B-B the curb is the left wall, so the curb-side verticals are
        # that wall's vertical bar and the curb horizontals are the dot up in
        # the curb; two anchors, not one.
        ("rule_g3_wall_bars",  "VC"):  {
            "*":                  ("curb",
                                   "curb-side verts @6\" oc, bevel and cut to fit"),
            "Section B-B (D72B)": ("wall_left",
                                   "curb-side verts @6\" oc, bevel and cut to fit"),
            **{v: None for v in _G_PLAN_VIEWS},
        },
        ("rule_g3_wall_bars",  "CH"):  {
            "*": ("curb", "curb horizontal"),
            **{v: None for v in _G_PLAN_VIEWS}},

        # -- G4: live L1, standard box width, hoops at the grate ------------
        # Section H-H (the G2/G4 sheet) is cut ALONG L1, so the wall it
        # shows is a SHORT wall: its horizontals are the wall's dots and its
        # verticals the outer wall line (the 1' tail turns over the slab).
        # The long walls, and the bottom mat, are not in the cut: no mark.
        # The slab families follow the base's own note, "hoop type A +
        # lower 'A' bars": A bars are the lower dot row, B bars the upper.
        # (PROPOSED 2026-09-19, awaiting Waldo's visual approval.)
        # Section C-C is cut ACROSS the width, so it shows the LONG walls:
        # their horizontals are the wall dots, their verticals the outer
        # wall line; the short-wall families are not in that cut. The mat
        # bar across the width lies in the page (the floor line), the one
        # along L1 crosses it (the floor dots). (PROPOSED 2026-09-19.)
        ("rule_g4_wall_bars",  "W1"):  {
            "*": ("wall_short", "wall horiz short @12\" oc, 1' hook EE"),
            "Section H-H (D72B)": ("wall_upper",
                                   "wall horiz short @12\" oc, 1' hook EE"),
            "Section C-C (D72B)": None},
        ("rule_g4_wall_bars",  "W2"):  {
            "*": ("wall_long", "wall horiz long @12\" oc, 1' hook EE"),
            "Section H-H (D72B)": None,
            "Section C-C (D72B)": ("wall_upper",
                                   "wall horiz long @12\" oc, 1' hook EE")},
        ("rule_g4_wall_bars",  "V1"):  {
            "*": ("wall_short", "wall vert short @12\" oc, 1' tail"),
            "Section H-H (D72B)": ("corner_outside",
                                   "wall vert short @12\" oc, 1' tail"),
            "Section C-C (D72B)": None},
        ("rule_g4_wall_bars",  "V2"):  {
            "*": ("wall_long", "wall vert long @12\" oc, 1' tail"),
            "Section H-H (D72B)": None,
            "Section C-C (D72B)": ("corner_outside",
                                   "wall vert long @12\" oc, 1' tail")},
        ("rule_g4_top_slab",   "A1"):  {
            "*": ("deck", "top slab A bars @5\" oc"),
            "Section H-H (D72B)": ("gutter", "top slab A bars @5\" oc, lower row"),
            "Section C-C (D72B)": ("gutter", "top slab A bars @5\" oc, lower row")},
        ("rule_g4_top_slab",   "B1"):  {
            "*": ("deck", "top slab B bars @5\" oc"),
            "Section H-H (D72B)": ("deck", "top slab B bars @5\" oc, upper row"),
            "Section C-C (D72B)": ("deck", "top slab B bars @5\" oc, upper row")},
        ("rule_g4_bottom_mat", "BM1"): {
            "*": ("floor", "bottom mat W-dir @12\" oc"),
            "Section H-H (D72B)": None,
            "Section C-C (D72B)": ("floor_across",
                                   "bottom mat W-dir @12\" oc, in the page")},
        ("rule_g4_bottom_mat", "BM2"): {
            "*": ("floor", "bottom mat L-dir @12\" oc"),
            "Section H-H (D72B)": None,
            "Section C-C (D72B)": ("floor", "bottom mat L-dir @12\" oc, end-on")},
        ("rule_g4_hoops",      "HP"):  ("grate_level", "#4 hoops @5\" oc"),

        # -- G5: G1 plus a curb, verticals spliced with offset dowels -------
        # D-D is the same cut as G1's A-A, so the mat splits the same way.
        ("rule_g5_bottom_mat", "BM1"): {
            "*":                  ("floor", "bottom mat @9\" oc, along the 3' length"),
            "Section D-D (D72B)": ("floor_across",
                                   "bottom mat 2'-6\" @9\" oc, in the page"),
        },
        ("rule_g5_bottom_mat", "BM2"): {
            "*":                  ("floor", "bottom mat @9\" oc, across the 2' width"),
            "Section D-D (D72B)": ("floor", "bottom mat 3'-6\" @9\" oc, end-on"),
        },
        # The 2'-0" walls run PARALLEL to this cut (it crosses the 2' width),
        # so their horizontals are beyond the cut and the sheet draws none:
        # no mark. Only the 3' walls are in section (TL/HL dots).
        ("rule_g5_wall_bars",  "TW"):  {
            "*": ("wall_short", "top 2'-0\" horiz, 2' walls @6\" oc"),
            "Section D-D (D72B)": None},
        ("rule_g5_wall_bars",  "TL"):  ("wall_upper", "top 2'-0\" horiz, 3' walls @6\" oc"),
        ("rule_g5_wall_bars",  "HW"):  {
            "*": ("wall_short", "below top 2'-0\", 2' walls @6\" oc"),
            "Section D-D (D72B)": None},
        ("rule_g5_wall_bars",  "HL"):  ("wall_lower", "horiz below 2'-0\" @6\" oc, 3' walls"),
        ("rule_g5_wall_bars",  "VB"):  ("wall_perimeter",
                                        "verticals all around @6\" oc, 1' foot"),
        ("rule_g5_wall_bars",  "CH"):  ("curb", "curb horizontal"),
        # The dowel is its own bar on the section -- the diagonal from the
        # wall vertical up into the curb -- so it gets its own anchor there.
        ("rule_g5_wall_bars",  "CS"):  {
            "*":                  ("curb",
                                   "curb splice dowel @6\" oc, offset, to the vertical"),
            "Section D-D (D72B)": ("curb_splice",
                                   "curb splice dowel @6\" oc, offset, to the vertical"),
        },

        # -- G6: G4 in #4, same slope ---------------------------------------
        # Section E-E is cut across the width: the LONG walls are in
        # section (horizontals = wall dots, verticals = wall bar line), the
        # W-dir mat bar lies in the page (floor line) and the L-dir mat is
        # end-on (floor dots). The top slab, hoops and short-wall bars are
        # not drawn on E-E. (PROPOSED 2026-09-19.)
        # 2026-11-25: G6 walls are the G1/G3/G5 pattern (owner + D72B): #4 @ 6
        # top 2'-0" (TW/TL), #3 @ 6 below (HW/HL), verticals #3 @ 6.  On E-E
        # the long walls are in section: TL upper dots, HL lower dots, as G5 D-D.
        ("rule_g6_wall_bars",  "TW"):  {
            "*": ("wall_short", "top 2'-0\" horiz, short walls @6\" oc"),
            "Section E-E (D72B)": None},
        ("rule_g6_wall_bars",  "TL"):  {
            "*": ("wall_long", "top 2'-0\" horiz, long walls @6\" oc"),
            "Section E-E (D72B)": ("wall_upper", "top 2'-0\" horiz, long walls @6\" oc")},
        ("rule_g6_wall_bars",  "HW"):  {
            "*": ("wall_short", "below top 2'-0\", short walls @6\" oc"),
            "Section E-E (D72B)": None},
        ("rule_g6_wall_bars",  "HL"):  {
            "*": ("wall_long", "horiz below 2'-0\" @6\" oc, long walls"),
            "Section E-E (D72B)": ("wall_lower", "horiz below 2'-0\" @6\" oc, long walls")},
        ("rule_g6_wall_bars",  "V1"):  {
            "*": ("wall_short", "wall vert short @6\" oc, 1' tail"),
            "Section E-E (D72B)": None},
        ("rule_g6_wall_bars",  "V2"):  {
            "*": ("wall_long", "wall vert long @6\" oc, 1' tail"),
            "Section E-E (D72B)": ("wall_right", "wall vert long @6\" oc, 1' tail")},
        ("rule_g6_top_slab",   "A1"):  {
            "*": ("deck", "top slab A bars @5\" oc"),
            "Section E-E (D72B)": None},
        ("rule_g6_top_slab",   "B1"):  {
            "*": ("deck", "top slab B bars @5\" oc"),
            "Section E-E (D72B)": None},
        ("rule_g6_bottom_mat", "BM1"): {
            "*": ("floor", "bottom mat W-dir @9\" oc"),
            "Section E-E (D72B)": ("floor_across", "bottom mat W-dir @9\" oc, in the page")},
        ("rule_g6_bottom_mat", "BM2"): {
            "*": ("floor", "bottom mat L-dir @9\" oc"),
            "Section E-E (D72B)": ("floor", "bottom mat L-dir @9\" oc, end-on")},
        ("rule_g6_hoops",      "HP"):  {
            "*": ("grate_level", "#4 hoops @5\" oc"),
            "Section E-E (D72B)": None},
    },
    # Retaining Wall Type 1 (B3-1A/B/C). The view is the real B3-1A section, so
    # zones are calibrated 0..1 image coords rather than drawing units.
    "Retaining Wall Type 1": {
        # Primary tension steel goes on the earth face; the sheet's own front
        # face bars are called out separately by the rule.
        ("rule_ct_rw_stem_vert",  "CW1"):  ("stem_face_earth",
                                            "c-bars, primary verticals @11\" oc, "
                                            "joint to full H"),
        ("rule_ct_rw_stem_vert",  "CW1F"): ("stem_face_air",
                                            "front-face verticals @12\" oc"),
        ("rule_ct_rw_stem_horiz", "CW2"):  ("stem_upper",
                                            "Zone 1 horizontal distribution, EF @18\" oc"),
        ("rule_ct_rw_stem_horiz", "CW3"):  ("stem_lower",
                                            "Zone 2 horizontal distribution, EF @18\" oc"),
        ("rule_ct_rw_toe_heel",   "CW4"):  ("floor",
                                            "footing bottom mat, transverse @12\" oc"),
        ("rule_ct_rw_toe_heel",   "CW4T"): ("footing_toe",
                                            "toe top mat, transverse @12\" oc"),
        ("rule_ct_rw_toe_heel",   "D"):    ("footing_heel",
                                            "d-bars, heel top mat @11\" oc"),
        ("rule_ct_rw_toe_heel",   "CW6"):  ("stem_base",
                                            "footing longitudinal at the stem, Tot 4"),
        ("rule_ct_rw_toe_heel",   "CW6L"): ("floor",
                                            "footing longitudinal @11\" oc, both mats"),
        # B3-1 draws no separate straight stem-footing dowel: the only bar
        # entering the footing from the back face is the hooked one (R = 9"),
        # the c-bar foot. The engine's CW7 is a straight embed + lap bar, so
        # there is no ink to point at; no tag until Dane says which drawn bar
        # it is (QUESTIONS_FOR_DANE RW-D1). Its old tip sat on blank paper.
        ("rule_ct_rw_dowels",     "CW7"):  None,
        # e-bars band the expansion joints and the ends of the wall. A typical
        # section is a cut through the middle of a bay, so there is no end in
        # this view to point at. Untagged on purpose, not missed.
        ("rule_ct_rw_e_bars",     "CW10"): None,
        # Case 1 H 4'-12': Dane's shop-sheet model (same section, same zones).
        ("rule_ct_rw_sheet_wall",     "CW1"):  ("stem_face_earth",
                                                "c-bars Type 13, hooked into the footing"),
        ("rule_ct_rw_sheet_wall",     "CW1F"): ("stem_face_air",
                                                "front verticals #5 @12\" oc"),
        ("rule_ct_rw_sheet_wall",     "CW2"):  ("stem_upper",
                                                "long bars in the wall, EF @18\" oc"),
        ("rule_ct_rw_sheet_wall",     "CW3"):  ("stem_lower",
                                                "long bars in the wall, zone 2, EF @18\" oc"),
        ("rule_ct_rw_sheet_footing",  "D"):    ("footing_heel",
                                                "D-bars, heel top transverse"),
        ("rule_ct_rw_sheet_footing",  "CW4"):  ("floor",
                                                "bottom transverse, straight"),
        ("rule_ct_rw_sheet_footing",  "CW4T"): ("footing_toe",
                                                "toe top transverse"),
        ("rule_ct_rw_sheet_footing",  "CW6L"): ("floor",
                                                "long bars in the footing"),
        # Standees and spreaders are support bars the section does not draw.
        ("rule_ct_rw_sheet_supports", "ST"):   None,
        ("rule_ct_rw_sheet_supports", "SP1"):  None,
        ("rule_ct_rw_sheet_supports", "SP2"):  None,
        ("rule_ct_rw_sheet_supports", "SP3"):  None,
        ("rule_ct_rw_sheet_supports", "SP4"):  None,
    },
    # Straight Headwall (D89A/D89B). One axes holds both the front elevation and
    # the typical section, so bars that read as a run along the wall point at the
    # elevation and bars that read as a dot point at the section. The section
    # zones live in _draw_hw_section, which the L headwall shares.
    "Straight Headwall": {
        ("rule_hw_trans_footing", "TF"): ("floor",
                                          "footing transverse @12\" oc"),
        ("rule_hw_d_bars",        "D1"): ("footing_heel",
                                          "d-bars, footing top transverse @8\" oc"),
        ("rule_hw_long_invert",   "LI"): ("footing_toe",
                                          "footing longitudinal"),
        ("rule_hw_vert_wall",     "VW"): ("stem_face_air",
                                          "wall verticals, front face"),
        ("rule_hw_c_bars",        "CB"): ("stem_face_earth",
                                          "c-bars @12\" oc, U over the wall, R=9\""),
        ("rule_hw_long_wall",     "LW"): ("wall_face",
                                          "wall horizontals, each face"),
        ("rule_hw_top_wall",      "TW"): ("stem_top",
                                          "top of wall, Tot 3"),
        # Waldo's corrected D89 section (2026-09-13): "No call out for
        # standees", and the spreader call-out struck. Neither is drawn.
        ("rule_hw_spreaders",     "WS"): None,
        ("rule_hw_standees",      "ST"): None,
    },
    # L Headwall (D89A/D89B). The figure is two subplots in ONE axes family: a
    # schematic plan on the left and the shared typical section on the right, so
    # both halves' zones land in the same image without any remapping. Bars that
    # run along a leg point at the plan; bars that read as a dot point at the
    # section, which _draw_hw_section already registers.
    "L Headwall": {
        # "Typical Section (D89)" is the SAME frozen base as the straight
        # headwall (2026-09-20, Waldo: the L-shaped drawing is not accurate
        # enough for mark verification). The L rows map onto the approved
        # physical targets: transverse = bottom LINE, d-bars = top LINE,
        # longitudinal = toe DOT, front verts = front LINE, C-bar = back LINE
        # through R=9", L1 horizontals = front-column DOT, L1 top of wall =
        # top DOT. The section is a representative cut through ONE leg, so
        # the L2 rows (S403 / S502), corner bars, spreaders and standees are
        # OFF here. The "*" entries keep the plan view as it was.
        ("rule_lhw_tf_bars",      "TF"):  ("floor",
                                           "footing bottom transverse @12\" oc"),
        ("rule_lhw_d_bars",       "D1"):  ("footing_heel",
                                           "d-bars, footing top transverse @8\" oc"),
        ("rule_lhw_long_invert",  "LI"):  ("footing_toe",
                                           "footing longitudinal, turns the corner"),
        ("rule_lhw_vw_bars",      "VW"):  ("stem_face_air",
                                           "front-face verticals @12\" oc"),
        ("rule_lhw_cb_bars",      "CB"):  ("stem_face_earth",
                                           "back-face C-bars @12\" oc, R=9\""),
        ("rule_lhw_lw_bars",      "LW1"): {
            "*":                      ("wall_leg_1",
                                       "wall horizontals EF @12\" oc, L1 face"),
            "Typical Section (D89)":  ("wall_face",
                                       "wall horiz L1 face @12\" oc"),
        },
        ("rule_lhw_lw_bars",      "LW2"): {
            "*":                      ("wall_leg_2",
                                       "wall horizontals EF @12\" oc, L2 face"),
            "Typical Section (D89)":  None,
        },
        ("rule_lhw_tw_bars",      "TW1"): {
            "*":                      ("wall_leg_1_top",
                                       "top of wall, Tot 3, L1 face"),
            "Typical Section (D89)":  ("stem_top",
                                       "top of wall L1 face, Tot 3"),
        },
        ("rule_lhw_tw_bars",      "TW2"): {
            "*":                      ("wall_leg_2_top",
                                       "top of wall, Tot 3, L2 face"),
            "Typical Section (D89)":  None,
        },
        # Same D89 section as the straight headwall: no spreader or standee
        # call-out (Waldo, 2026-09-13).
        ("rule_lhw_ws_bars",      "WS"):  None,
        ("rule_lhw_st_bars",      "ST"):  None,
        ("rule_lhw_corners",      "CN1"): {
            "*":                      ("corner_inside",
                                       "corner bars, wall horizontals"),
            "Typical Section (D89)":  None,
        },
        ("rule_lhw_corners",      "CN2"): {
            "*":                      ("corner_inside",
                                       "corner bars, top of wall, Tot 3"),
            "Typical Section (D89)":  None,
        },
    },
    # G2 Expanded Inlet (D72B, PLAN EXPANDED TYPE G2 OR G4). The grate sits at
    # one end with an expanded strip above and below it, which is what the
    # "2 strips" bars and the notched T14 hoops are for.
    #
    # Section G-G is the corner cut ALONG L2, so the deck steel on it is the
    # E-strip pair (A2/B2), the hoop on it is the notched one, and the outside
    # right angle on it is RA2. Waldo's G-G markup (2026-09-12) names exactly
    # those. The L1-direction families (A1/B1, RA1, the regular hoop) are not
    # on that cut, so they are routed to None there rather than to the same
    # dots as their L2 twins.
    "G2 Expanded Inlet": {
        ("rule_g2exp_bottom_mat",  "BM1"): ("floor", "Y bottom mat @5\" oc"),
        ("rule_g2exp_bottom_mat",  "BM2"): {
            "*":                  ("floor", "X bottom mat @5\" oc"),
            "Section C-C (D72B)": ("floor_across",
                                   "X bottom mat @5\" oc, lying in the cut"),
        },
        ("rule_g2exp_hoops",       "HP1"): {
            "*":                  ("grate_level",
                                   "regular hoops @5\" oc, S6 bend"),
            "Section F-F (D72B)": None,
            "Section G-G (D72B)": None,
        },
        ("rule_g2exp_hoops",       "HP2"): {
            "*":                  ("expanded_strip",
                                   "notched hoops @5\" oc, T14 bend"),
            "Section C-C (D72B)": None,
            "Section H-H (D72B)": None,
            "Section F-F (D72B)": ("grate_level",
                                   "notched hoops @5\" oc, T14 bend"),
            "Section G-G (D72B)": ("grate_level",
                                   "notched hoops @5\" oc, T14 bend"),
        },
        # The expanded gallery has no pipe-cutting section yet, so these are
        # declared with no home rather than pointed at a ring nothing draws.
        ("rule_g2exp_pipe_bars",   "PB1"): None,
        ("rule_g2exp_pipe_bars",   "PB2"): None,
        ("rule_g2exp_right_angle", "RA1"): {
            "*":                  ("corner_outside",
                                   "outside verts @6\" oc, L1 direction"),
            "Section F-F (D72B)": None,
            "Section G-G (D72B)": None,
        },
        ("rule_g2exp_right_angle", "RA2"): {
            "*":                  ("expanded_strip",
                                   "outside verts @6\" oc, L2 direction, 2 strips"),
            "Section C-C (D72B)": None,
            "Section H-H (D72B)": None,
            "Section F-F (D72B)": ("corner_outside",
                                   "outside right angle @6\" oc"),
            "Section G-G (D72B)": ("corner_outside",
                                   "outside right angle @6\" oc, "
                                   "bent over 2'-1\" in the field"),
        },
        ("rule_g2exp_verticals",   "V1"):  ("wall_bottom",
                                            "verticals @4.5\" oc, H+15\" wall leg"),
        ("rule_g2exp_verticals",   "V2"):  {
            "*":                  ("wall_grate_side",
                                   "grate-side verticals @4.5\" oc, H+5\" leg"),
            "Section H-H (D72B)": None,
            "Section G-G (D72B)": None,
            # F-F draws no straight vertical that is plainly V2, so it carries
            # no mark there for now (Waldo 2026-09-28: take out S500).
            "Section F-F (D72B)": None,
        },
        # On G-G the wall reads by height, not direction: above-2' at the top
        # dot, below-2' at the bottom one, both X and Y.
        ("rule_g2exp_horizontals", "H1"):  {
            "*":                  ("wall_right",
                                   "Y horizontals @4\" oc, 1'-0\" legs EE"),
            "Section C-C (D72B)": ("wall_upper",
                                   "horizontals, top 2'-0\" @4\" oc"),
            "Section H-H (D72B)": ("wall_upper",
                                   "horizontals, top 2'-0\" @4\" oc"),
            "Section G-G (D72B)": None,
        },
        ("rule_g2exp_horizontals", "H2"):  {
            "*":                  ("wall_top",
                                   "X horizontals @4\" oc, 1'-0\" legs EE"),
            "Section C-C (D72B)": None,
            "Section H-H (D72B)": None,
            "Section F-F (D72B)": ("wall_upper",
                                   "X horizontals, top 2'-0\" @4\" oc"),
            "Section G-G (D72B)": ("wall_upper",
                                   "horizontals, top 2'-0\" @4\" oc"),
        },
        ("rule_g2exp_horizontals", "H3"):  {
            "*":                  ("wall_right",
                                   "Y horizontals below 2'-0\" @5\" oc"),
            "Section C-C (D72B)": ("wall_lower",
                                   "horizontals below 2'-0\" @5\" oc"),
            "Section H-H (D72B)": ("wall_lower",
                                   "horizontals below 2'-0\" @5\" oc"),
            "Section F-F (D72B)": ("wall_lower",
                                   "Y horizontals below 2'-0\" @5\" oc"),
            "Section G-G (D72B)": ("wall_lower",
                                   "horizontals below 2'-0\" @5\" oc"),
        },
        ("rule_g2exp_horizontals", "H4"):  {
            "*":                  ("wall_top",
                                   "X horizontals below 2'-0\" @5\" oc"),
            "Section C-C (D72B)": None,
            "Section H-H (D72B)": None,
            "Section F-F (D72B)": ("wall_left_lower",
                                   "X horizontals below 2'-0\" @5\" oc"),
            "Section G-G (D72B)": None,
        },
        ("rule_g2exp_ab_bars",     "A1"):  {
            "*":                  ("gutter", "A bars @5\" oc over L1"),
            "Section F-F (D72B)": None,
            "Section G-G (D72B)": None,
        },
        ("rule_g2exp_ab_bars",     "B1"):  {
            "*":                  ("deck", "B bars @12\" oc over L1, top mat"),
            "Section F-F (D72B)": None,
            "Section G-G (D72B)": None,
        },
        ("rule_g2exp_ab_bars",     "A2"):  {
            "*":                  ("expanded_strip",
                                   "A bars @5\" oc over E, 2 strips"),
            "Section C-C (D72B)": None,
            "Section H-H (D72B)": None,
            "Section F-F (D72B)": ("gutter", "A bars @5\" oc over E"),
            "Section G-G (D72B)": ("gutter", "A bars @5\" oc over E"),
        },
        ("rule_g2exp_ab_bars",     "B2"):  {
            "*":                  ("expanded_strip",
                                   "B bars @12\" oc over E, 2 strips"),
            "Section C-C (D72B)": None,
            "Section H-H (D72B)": None,
            "Section F-F (D72B)": ("deck", "B bars @12\" oc over E, top mat"),
            "Section G-G (D72B)": ("deck", "B bars @12\" oc over E, top mat"),
        },
    },
    # G2 Inlet Top — the top-slab plan of the same box, so it reuses the G2
    # zone names and a bar keeps its zone across both views. It carries the
    # G2 Inlet's two sections too (2026-09-28) and reads them the way the box
    # does: on C-C / H-H the wall splits by HEIGHT (above-2' at wall_upper,
    # below at wall_lower), and a cut cannot tell an X horizontal from a Y
    # one, so the X pair (H2/H4) carries no mark there. H-H draws one vertical
    # line, so V2 is off it (V1 tags that line), exactly as on G2 Inlet.
    "G2 Inlet Top": {
        ("rule_g2_horizontals",     "H1"):  {
            "*":                  ("wall_left", "Y horiz, top 2'-0\" zone @4\" oc"),
            "Section C-C (D72B)": ("wall_upper", "horizontals, top 2'-0\" @4\" oc"),
            "Section H-H (D72B)": ("wall_upper", "horizontals, top 2'-0\" @4\" oc"),
        },
        ("rule_g2_horizontals",     "H2"):  {
            "*":                  ("wall_top", "X horiz, top 2'-0\" zone @4\" oc"),
            "Section C-C (D72B)": None,
            "Section H-H (D72B)": None,
        },
        ("rule_g2_horizontals",     "H3"):  {
            "*":                  ("wall_left", "Y horiz below 2'-0\" @5\" oc"),
            "Section C-C (D72B)": ("wall_lower", "horizontals below 2'-0\" @5\" oc"),
            "Section H-H (D72B)": ("wall_lower", "horizontals below 2'-0\" @5\" oc"),
        },
        ("rule_g2_horizontals",     "H4"):  {
            "*":                  ("wall_top", "X horiz below 2'-0\" @5\" oc"),
            "Section C-C (D72B)": None,
            "Section H-H (D72B)": None,
        },
        ("rule_g2top_verticals",    "V1"):  ("wall_bottom",
                                             "inside verticals @5\" oc, 10\" tail"),
        ("rule_g2top_verticals",    "V2"):  {
            "*":                  ("wall_grate_side",
                                   "grate-side verticals @5\" oc, straight"),
            "Section H-H (D72B)": None,
        },
        ("rule_g2_ab_bars",         "A1"):  ("gutter", "A bars @5\" oc, 8\" U-tails"),
        ("rule_g2_ab_bars",         "B1"):  ("deck", "B bars @6\" oc, 8\" U-tails, top mat"),
        ("rule_g2top_right_angle",  "RA1"): ("corner_outside",
                                             "outside right angle @6\" oc"),
        ("rule_g2_hoops",           "HP1"): ("grate_level", "hoops @5\" oc, S6 bend"),
    },
    # G2 Expanded Inlet Top — the same box as G2 Expanded Inlet, so it carries
    # the same four sections (2026-09-25) and routes each bar family the way
    # the box table does. Two A/B pairs: A1/B1 span X (the box's A2/B2 run),
    # A2/B2 span Y over the gut (the box's A1/B1 run) — Dane's Ds 8 J sheet.
    "G2 Expanded Inlet Top": {
        ("rule_g2_horizontals",        "H1"):  {
            "*":                  ("wall_right",
                                   "Y horiz, top 2'-0\" zone @4\" oc"),
            "Section C-C (D72B)": ("wall_upper", "horizontals, top 2'-0\" @4\" oc"),
            "Section H-H (D72B)": ("wall_upper", "horizontals, top 2'-0\" @4\" oc"),
            "Section G-G (D72B)": None,
        },
        ("rule_g2_horizontals",        "H2"):  {
            "*":                  ("wall_top", "X horiz, top 2'-0\" zone @4\" oc"),
            "Section C-C (D72B)": None,
            "Section H-H (D72B)": None,
            "Section F-F (D72B)": ("wall_upper", "X horizontals, top 2'-0\" @4\" oc"),
            "Section G-G (D72B)": ("wall_upper", "horizontals, top 2'-0\" @4\" oc"),
        },
        ("rule_g2_horizontals",        "H3"):  {
            "*":                  ("wall_right", "Y horiz below 2'-0\" @5\" oc"),
            "Section C-C (D72B)": ("wall_lower", "horizontals below 2'-0\" @5\" oc"),
            "Section H-H (D72B)": ("wall_lower", "horizontals below 2'-0\" @5\" oc"),
            "Section F-F (D72B)": ("wall_lower", "Y horizontals below 2'-0\" @5\" oc"),
            "Section G-G (D72B)": ("wall_lower", "horizontals below 2'-0\" @5\" oc"),
        },
        ("rule_g2_horizontals",        "H4"):  {
            "*":                  ("wall_top", "X horiz below 2'-0\" @5\" oc"),
            "Section C-C (D72B)": None,
            "Section H-H (D72B)": None,
            "Section F-F (D72B)": ("wall_left_lower", "X horizontals below 2'-0\" @5\" oc"),
            "Section G-G (D72B)": None,
        },
        ("rule_g2exptop_verticals",    "V1"):  ("wall_bottom",
                                                "inside verticals @4.5\" oc, 10\" foot"),
        ("rule_g2exptop_verticals",    "V2"):  {
            "*":                  ("wall_grate_side", "grate verticals @4.5\" oc, straight"),
            "Section H-H (D72B)": None,
            "Section G-G (D72B)": None,
            "Section F-F (D72B)": None,     # S500 off F-F for now (2026-09-28)
        },
        ("rule_g2exp_ab_bars",         "A1"):  {
            "*":                  ("gutter", "A bars @5\" oc, X span, 8\" U-tails"),
            "Section C-C (D72B)": None,
            "Section H-H (D72B)": None,
        },
        ("rule_g2exp_ab_bars",         "B1"):  {
            "*":                  ("deck", "B bars @6\" oc, X span, top mat"),
            "Section C-C (D72B)": None,
            "Section H-H (D72B)": None,
        },
        ("rule_g2exp_ab_bars",         "A2"):  {
            "*":                  ("gutter", "A bars @5\" oc, Y span over L1"),
            "Section F-F (D72B)": None,
            "Section G-G (D72B)": None,
        },
        ("rule_g2exp_ab_bars",         "B2"):  {
            "*":                  ("deck", "B bars @6\" oc, Y span over L1, top mat"),
            "Section F-F (D72B)": None,
            "Section G-G (D72B)": None,
        },
        ("rule_g2exptop_right_angle",  "RA1"): {
            "*":                  ("corner_outside", "outside right angle @6\" oc, L1"),
            "Section F-F (D72B)": None,
            "Section G-G (D72B)": None,
        },
        ("rule_g2exptop_right_angle",  "RA2"): {
            "*":                  ("expanded_strip", "outside right angle @6\" oc, L2"),
            "Section C-C (D72B)": None,
            "Section H-H (D72B)": None,
            "Section F-F (D72B)": ("corner_outside", "outside right angle @6\" oc"),
            "Section G-G (D72B)": ("corner_outside", "outside right angle @6\" oc, L2"),
        },
        ("rule_g2exp_hoops",           "HP1"): {
            "*":                  ("grate_level", "regular hoops @5\" oc, S6 bend"),
            "Section F-F (D72B)": None,
            "Section G-G (D72B)": None,
        },
        ("rule_g2exp_hoops",           "HP2"): {
            "*":                  ("expanded_strip", "notched hoops @5\" oc, T14 bend"),
            "Section C-C (D72B)": None,
            "Section H-H (D72B)": None,
            "Section F-F (D72B)": ("grate_level", "notched hoops @5\" oc, T14 bend"),
            "Section G-G (D72B)": ("grate_level", "notched hoops @5\" oc, T14 bend"),
        },
    },
    # GT1 / GT2 (D72D). Tandem Type 18 grate bays, curb along one long wall.
    # OL runs along x, so "length walls" are top and bottom, "width walls" the
    # left and right — the same convention as the G-family plan.
    "GO Inlet": {
        # PLAN SHEET: NO VISIBLE REINFORCEMENT = NO BAR MARK (2026-09-20).
        # The D72E plan draws concrete outlines, the curb / batter with its
        # dashed hidden edges, the grate frame with the grate's outlined
        # flat bars, the "GRATE TYPE 24" text and the outlet pipe; no
        # rebar, so every row is explicitly OFF there.
        # A-A lies along the width, so the across-the-width bars (BM1) are
        # the floor LINE and the along-the-grate bars (BM2) cross it as dots.
        # PROVENANCE (Dane 2026-09-13 marked A-A): BM1 -> S600 on the floor
        # line (in the page), BM2 -> S601 on a floor dot (end-on); the cut
        # walls' top horizontal 500 -> 501, below-top 401 -> 402 (@9oc).
        ("rule_go_bottom_mat", "BM1"): {"*": ("floor", "bottom mat @4\" oc, across the width"),
                                        "Section A-A (D72E)": ("floor_across",
                                              "bottom mat 3'-2\" @4\" oc, in the page"),
                                        "Standard Plan (D72E)": None},
        ("rule_go_bottom_mat", "BM2"): {"*": ("floor", "bottom mat @4\" oc, along the grate"),
                                        "Section A-A (D72E)": ("floor",
                                              "bottom mat 3'-6\" @4\" oc, end-on"),
                                        "Standard Plan (D72E)": None},
        ("rule_go_verticals",  "VB"):  {"*": ("wall_perimeter",
                                              "verticals all around @6\" oc, 1' foot"),
                                        "Section A-A (D72E)": ("wall_far",
                                              "verticals @6\" oc, 1' foot"),
                                        "Standard Plan (D72E)": None},
        # A-A spans the 2'-8" width, so the two walls it cuts are the
        # grate-direction walls: their horizontals (HLT/HLB) are the dots on
        # this page, above and below the top 2'-0" band, and the width-wall
        # families are not on it. Waldo's corrected A-A (2026-09-13) writes
        # 501/402 on both walls, which is exactly that.
        ("rule_go_horizontals", "HWT"): {"*": ("wall_bottom",
                                              "top 2' horiz #5 @6\" oc, width walls"),
                                        "Section A-A (D72E)": None,
                                        "Standard Plan (D72E)": None},
        ("rule_go_horizontals", "HWB"): {"*": ("wall_top",
                                              "below-top horiz @9\" oc, width walls"),
                                        "Section A-A (D72E)": None,
                                        "Standard Plan (D72E)": None},
        ("rule_go_horizontals", "HLT"): {"*": ("wall_right",
                                              "top 2' horiz #5 @6\" oc, grate-direction walls"),
                                        "Section A-A (D72E)": ("wall_upper",
                                              "top 2' horiz #5 @6\" oc, end walls"),
                                        "Standard Plan (D72E)": None},
        ("rule_go_horizontals", "HLB"): {"*": ("wall_left",
                                              "below-top horiz @9\" oc, grate-direction walls"),
                                        "Section A-A (D72E)": ("wall_lower",
                                              "below-top horiz @9\" oc, end walls"),
                                        "Standard Plan (D72E)": None},
    },
    # OS Inlet (D72A). Section A-A is cut across the 3'-0" width: the cut
    # walls are the 3'-6" (length) walls, so their horizontals (HLT/HLB) are
    # the dots and the width-wall rows (HWT/HWB) are not in the page; the
    # 3'-6" mat bars (BM1) are the in-page floor line, the 4'-0" ones (BM2)
    # its end-on dots. Targets per Waldo, 2026-09-20 (base frozen the same day).
    "OS Inlet": {
        # Standard Plan (D72A): the plan trace draws no reinforcement
        # (cover frame, curb, outlet only), so every row is OFF there and
        # Section A-A carries all seven callouts.
        ("rule_os_bottom_mat",  "BM1"): {"*": ("floor_across", "bottom mat 3'-6\" @6\" oc, in the page"),
                                         "Standard Plan (D72A)": None},
        ("rule_os_bottom_mat",  "BM2"): {"*": ("floor", "bottom mat 4'-0\" @6\" oc, end-on"), "Standard Plan (D72A)": None},
        ("rule_os_verticals",   "VB"):  {"*": ("wall_perimeter", "verts @6\" oc, 1' foot"), "Standard Plan (D72A)": None},
        ("rule_os_horizontals", "HWT"): {"*": None},
        ("rule_os_horizontals", "HWB"): {"*": None},
        ("rule_os_horizontals", "HLT"): {"*": ("wall_upper", "top 2' horiz #5 @6\" oc"), "Standard Plan (D72A)": None},
        ("rule_os_horizontals", "HLB"): {"*": ("wall_lower", "below-top horiz @8\" oc"), "Standard Plan (D72A)": None},
    },
    # OL Inlet (D72A) Section D-D: the OS box cut across the 3'-0" width
    # (docs/ol_gol_inlet_dane_review.md: "dimensionally identical"), so the
    # OS A-A reading carries over row for row: the 3'-6" length-wall
    # horizontals (HLT/HLB) are the wall dots, the width-wall rows are not in
    # the page, BM1 (3'-6") lies in the page, BM2 (4'-0") is end-on. D-D
    # draws the extension opening and the pipes as outline only -- no
    # extension or pipe steel -- so those rows carry no mark on it.
    "OL Inlet": {
        # Section B-B (D72A), TRACED 2026-11-08 (sectionb-bd72a.png): cut along
        # the 3'-6" interior, so the 4'-0" mat (BM2) lies in the page, BM1 is
        # end-on, and the cut walls are the WIDTH walls (HWT/HWB dots). The
        # extension carries the floor Z-bar (bar line) and the channel U-bars
        # (floor dots, end-on). Section F-F (D72A) cuts across the channel:
        # EL on the wall dots, EZ end-on on the floor dots, EU on the U line.
        # Extension top slab / end wall stay untagged on both: sheet vs engine
        # disagree on which carries "#4 @ 10" (see diagram_gen._sect_ol_bb).
        ("rule_ol_box_bars", "BM1"): {"*": ("floor_across", "bottom mat 3'-6\" @5\" oc, in the page"), "Standard Plan (D72A)": None,
                                      "Section B-B (D72A)": ("floor", "bottom mat 3'-6\" @5\" oc, end-on"),
                                      "Section F-F (D72A)": None},
        ("rule_ol_box_bars", "BM2"): {"*": ("floor", "bottom mat 4'-0\" @5\" oc, end-on"), "Standard Plan (D72A)": None,
                                      "Section B-B (D72A)": ("floor_across", "bottom mat 4'-0\" @5\" oc, in the page"),
                                      "Section F-F (D72A)": None},
        ("rule_ol_box_bars", "VB"):  {"*": ("wall_perimeter", "verts @6\" oc, 1' foot"), "Standard Plan (D72A)": None,
                                      "Section F-F (D72A)": None},
        ("rule_ol_box_bars", "HWT"): {"*": None, "Section B-B (D72A)": ("wall_upper", "top 2' horiz #5 @6\" oc")},
        ("rule_ol_box_bars", "HWB"): {"*": None, "Section B-B (D72A)": ("wall_lower", "below-top horiz @6\" oc")},
        ("rule_ol_box_bars", "HLT"): {"*": ("wall_upper", "top 2' horiz #5 @6\" oc"), "Standard Plan (D72A)": None,
                                      "Section B-B (D72A)": None, "Section F-F (D72A)": None},
        ("rule_ol_box_bars", "HLB"): {"*": ("wall_lower", "below-top horiz @6\" oc"), "Standard Plan (D72A)": None,
                                      "Section B-B (D72A)": None, "Section F-F (D72A)": None},
        # DRAFT marks (owner 2026-11-08): no drawn steel to tag until Dane
        # corrects them, so they carry no leader on any section.
        ("rule_ol_pipe_bars", "VBC"): {"*": None},
        ("rule_ol_pipe_bars", "EFC"): {"*": None},
        ("rule_ol_pipe_bars", "EEH"): {"*": None},
        ("rule_ol_pipe_bars", "EEV"): {"*": None},
        ("rule_ol_ext_bars", "EU"):  {"*": None,
                                      "Section B-B (D72A)": ("ext_floor_dots", "channel U-bars #5 @5\" oc, end-on"),
                                      "Section F-F (D72A)": ("ext_u_bar", "channel U-bars #5 @5\" oc")},
        ("rule_ol_ext_bars", "ETL"): {"*": None},
        ("rule_ol_ext_bars", "ETT"): {"*": None},
        ("rule_ol_ext_bars", "EL"):  {"*": None,
                                      "Section F-F (D72A)": ("ext_wall_dots", "ext longitudinals #5 @5\" oc")},
        ("rule_ol_ext_bars", "EHS"): {"*": None},
        # Type 16 floor Z-bar: in the page on B-B, end-on on F-F; D-D does not cut it.
        ("rule_ol_ext_bars", "EZ"):  {"*": None,
                                      "Section B-B (D72A)": ("ext_floor_slope", "floor Z-bar #5 @5\" oc, Type 16"),
                                      "Section F-F (D72A)": ("ext_floor_dots", "floor Z-bar #5 @5\" oc, end-on")},
        ("rule_ol_pipe_bars", "PO"): {"*": None},
        ("rule_ol_pipe_bars", "PH"): {"*": None},
    },
    # GOL Sections C-C / F-F / G-G (D72A), PROVISIONAL 2026-11-08. G-G is the cut ALONG the curb.
    # The engine's "length" is this 2'-11 3/8" grate direction
    # (_GOL_BOX_L_INT), so BM2 (spans length) lies in the page, BM1 crosses
    # it end-on, and the walls cut here are the WIDTH walls (HW* dots). The
    # length walls run parallel to the cut and the extension is not on G-G.
    "GOL Inlet": {
        # Box rows: C-C and G-G both cut parallel to the curb, so they read
        # the box the same way (BM2 in the page, BM1 end-on, WIDTH-wall dots).
        # F-F cuts across the channel only: no box steel on it.
        ("rule_gol_box_bars", "BM1"): {"*": ("floor", "bottom mat @5\" oc, end-on"), "Standard Plan (D72A)": None,
                                       "Section F-F (D72A)": None},
        ("rule_gol_box_bars", "BM2"): {"*": ("floor_across", "bottom mat @5\" oc, in the page"), "Standard Plan (D72A)": None,
                                       "Section F-F (D72A)": None},
        ("rule_gol_box_bars", "VB"):  {"*": ("wall_perimeter", "verts, 1' foot"), "Standard Plan (D72A)": None,
                                       "Section F-F (D72A)": None},
        ("rule_gol_box_bars", "HWT"): {"*": ("wall_upper", "top 2' horiz"), "Standard Plan (D72A)": None,
                                       "Section F-F (D72A)": None},
        ("rule_gol_box_bars", "HWB"): {"*": ("wall_lower", "below-top horiz"), "Standard Plan (D72A)": None,
                                       "Section F-F (D72A)": None},
        ("rule_gol_box_bars", "HLT"): {"*": None},
        ("rule_gol_box_bars", "HLB"): {"*": None},
        # Extension (2026-11-08): the OL reading, cut for cut. C-C carries the
        # Type 16 floor Z-bar in the page and the channel U-bars end-on under
        # it; F-F has the U-bar in the page, the Z-bar end-on and the
        # longitudinals on the wall dots. Top slab (ETL/ETT) and end wall stay
        # untagged: the sheet's "#5 @ 5 EACH WAY" vs the engine's #4 @ 10.
        ("rule_gol_ext_bars", "EU"):  {"*": None,
                                       "Section C-C (D72A)": ("ext_floor_dots", "channel U-bars #5 @5\" oc, end-on"),
                                       "Section F-F (D72A)": ("ext_u_bar", "channel U-bars #5 @5\" oc")},
        ("rule_gol_ext_bars", "ETL"): {"*": None},
        ("rule_gol_ext_bars", "ETT"): {"*": None},
        ("rule_gol_ext_bars", "EL"):  {"*": None,
                                       "Section F-F (D72A)": ("ext_wall_dots", "ext longitudinals #5 @5\" oc")},
        ("rule_gol_ext_bars", "EHS"): {"*": None},
        ("rule_gol_pipe_bars", "PO"): {"*": None},
        ("rule_gol_pipe_bars", "PH"): {"*": None},
        ("rule_gol_ext_bars", "EZ"):  {"*": None,
                                       "Section C-C (D72A)": ("ext_floor_slope", "floor Z-bar #5 @5\" oc, Type 16 (DRAFT)"),
                                       "Section F-F (D72A)": ("ext_floor_dots", "floor Z-bar #5 @5\" oc, end-on (DRAFT)")},
        # the four inferred DRAFT rows: no sheet ink to anchor them
        ("rule_gol_pipe_bars", "VBC"): {"*": None},
        ("rule_gol_pipe_bars", "EFC"): {"*": None},
        ("rule_gol_pipe_bars", "EEH"): {"*": None},
        ("rule_gol_pipe_bars", "EEV"): {"*": None},
    },
    "GDO Inlet": {
        # PLAN SHEET: NO VISIBLE REINFORCEMENT = NO BAR MARK (2026-09-20),
        # same reading as the GO plan: every row explicitly OFF there.
        # B-B's in-page extent is 6" | 4'-9" | 6", so the bars lying in the
        # page are the 5'-3" ones (BM1) and the 3'-6" ones (BM2) cross it as
        # dots. Lengths decide it, whatever the rule notes call the direction.
        ("rule_gdo_bottom_mat", "BM1"): {"*": ("floor", "bottom mat @4\" oc, across the width"),
                                         "Section B-B (D72E)": ("floor_across",
                                               "bottom mat 5'-3\" @4\" oc, in the page"),
                                        "Standard Plan (D72E)": None},
        ("rule_gdo_bottom_mat", "BM2"): {"*": ("floor", "bottom mat @4\" oc, along the grate"),
                                         "Section B-B (D72E)": ("floor",
                                               "bottom mat 3'-6\" @4\" oc, end-on"),
                                        "Standard Plan (D72E)": None},
        ("rule_gdo_verticals",  "VB"):  {"*": ("wall_perimeter",
                                              "verticals all around @6\" oc, 1' foot"),
                                        "Section B-B (D72E)": ("wall_far",
                                              "verticals @6\" oc, 1' foot"),
                                        "Standard Plan (D72E)": None},
        # B-B cuts the two walls at the ends of its 4'-9" extent: the SHORT
        # walls, whose horizontals are the 5'-3" HLT/HLB (a 3'-8" wall plus
        # two 1'-0" hooks), not the 7'-0" HWT/HWB of the 5'-9" walls. Waldo's
        # corrected B-B (2026-09-13) writes 501/402 on both walls: agreed.
        # PROVENANCE, frozen 2026-09-19: Dane's 2026-09-13 marked sheet
        # corrected the older printed identities on this section:
        # BM1 -> S600 (mat in the page), BM2 -> S601 (mat end-on),
        # cut-wall upper horizontal 500 -> 501, below-top 401 -> 402; the
        # verticals stay 400 (one callout, on the right wall's line).
        ("rule_gdo_horizontals", "HWT"): {"*": ("wall_bottom",
                                              "top 2' horiz #5 @6\" oc, width walls"),
                                        "Section B-B (D72E)": None,
                                        "Standard Plan (D72E)": None},
        ("rule_gdo_horizontals", "HWB"): {"*": ("wall_top",
                                              "below-top horiz @6\" oc, width walls"),
                                        "Section B-B (D72E)": None,
                                        "Standard Plan (D72E)": None},
        ("rule_gdo_horizontals", "HLT"): {"*": ("wall_right",
                                              "top 2' horiz #5 @6\" oc, grate-direction walls"),
                                        "Section B-B (D72E)": ("wall_upper",
                                              "top 2' horiz #5 @6\" oc, end walls"),
                                        "Standard Plan (D72E)": None},
        ("rule_gdo_horizontals", "HLB"): {"*": ("wall_left",
                                              "below-top horiz @6\" oc, grate-direction walls"),
                                        "Section B-B (D72E)": ("wall_lower",
                                              "below-top horiz @6\" oc, end walls"),
                                        "Standard Plan (D72E)": None},
    },
    # The DRAFT tops (2026-11-20): each is the whole unit's section stopped
    # at the top of the existing box, so the cut walls read as on the whole
    # unit -- HLT on the band dots, HLB on the below-top dots, VB on the far
    # wall's line (OS: the perimeter line). The width-wall rows are not in
    # the page. There is no mat and no slab on a top.
    "GO Inlet Top": {
        ("rule_gotop_verticals",   "VB"):  {"*": ("wall_far", "verticals @6\" oc, straight (DRAFT)")},
        ("rule_gotop_horizontals", "HWT"): {"*": None},
        ("rule_gotop_horizontals", "HWB"): {"*": None},
        ("rule_gotop_horizontals", "HLT"): {"*": ("wall_upper", "top 2' horiz #5 @6\" oc, end walls")},
        ("rule_gotop_horizontals", "HLB"): {"*": ("wall_lower", "below-top horiz @9\" oc, end walls")},
    },
    "GDO Inlet Top": {
        ("rule_gdotop_verticals",   "VB"):  {"*": ("wall_far", "verticals @6\" oc, straight (DRAFT)")},
        ("rule_gdotop_horizontals", "HWT"): {"*": None},
        ("rule_gdotop_horizontals", "HWB"): {"*": None},
        ("rule_gdotop_horizontals", "HLT"): {"*": ("wall_upper", "top 2' horiz #5 @6\" oc, end walls")},
        ("rule_gdotop_horizontals", "HLB"): {"*": ("wall_lower", "below-top horiz @6\" oc, end walls")},
    },
    "OS Inlet Top": {
        ("rule_ostop_verticals",   "VB"):  {"*": ("wall_perimeter", "verts @6\" oc, straight (DRAFT)")},
        ("rule_ostop_horizontals", "HWT"): {"*": None},
        ("rule_ostop_horizontals", "HWB"): {"*": None},
        ("rule_ostop_horizontals", "HLT"): {"*": ("wall_upper", "top 2' horiz #5 @6\" oc")},
        ("rule_ostop_horizontals", "HLB"): {"*": ("wall_lower", "below-top horiz @8\" oc")},
    },
    # The second batch of DRAFT tops (2026-11-20), read as their whole units'
    # sections: G1/G3/G5 A-A/B-B/D-D cut the 2'-0" width, so the 3' walls
    # are in section (TL on the band dots, HL below, VB on the bar line); the
    # G6 E-E is one tier (W2 on the wall dots, VB on the far wall's line);
    # the GT cuts carry the wall tags on the grate-side wall and the curb
    # rows on the curb; OL D-D is the OS box; GOL C-C reads the width walls.
    # No mat, no slab on a top.
    "G1 Inlet Top": {
        ("rule_g1top_verticals",   "VB"): {"*": ("wall_perimeter", "verts #3 @6\" oc, straight (DRAFT)")},
        ("rule_g1top_horizontals", "TW"): {"*": None},
        ("rule_g1top_horizontals", "TL"): {"*": ("wall_upper", "top 2' horiz #4 @6\" oc, 3' walls")},
        ("rule_g1top_horizontals", "HW"): {"*": None},
        ("rule_g1top_horizontals", "HL"): {"*": ("wall_lower", "below-top horiz #3 @6\" oc, 3' walls")},
    },
    "G3 Inlet Top": {
        ("rule_g3top_verticals",   "VB"): {"*": ("wall_perimeter", "verts #3 @6\" oc, straight (DRAFT)")},
        ("rule_g3top_horizontals", "TW"): {"*": None},
        ("rule_g3top_horizontals", "TL"): {"*": ("wall_upper", "top 2' horiz #4 @6\" oc, 3' walls")},
        ("rule_g3top_horizontals", "HW"): {"*": None},
        ("rule_g3top_horizontals", "HL"): {"*": ("wall_lower", "below-top horiz #3 @6\" oc, 3' walls")},
    },
    "G5 Inlet Top": {
        ("rule_g5top_verticals",   "VB"): {"*": ("wall_perimeter", "verts #3 @6\" oc, straight (DRAFT)")},
        ("rule_g5top_horizontals", "TW"): {"*": None},
        ("rule_g5top_horizontals", "TL"): {"*": ("wall_upper", "top 2' horiz #4 @6\" oc, 3' walls")},
        ("rule_g5top_horizontals", "HW"): {"*": None},
        ("rule_g5top_horizontals", "HL"): {"*": ("wall_lower", "below-top horiz #3 @6\" oc, 3' walls")},
        # owner 2026-11-25: the G5 top carries the curb bar and the offset dowel
        ("rule_g5top_curb",        "CH"): {"*": ("curb", "curb horizontal")},
        ("rule_g5top_curb",        "CS"): {"*": ("curb_splice", "curb splice dowel @6\" oc, offset, to the vertical")},
    },
    "G6 Inlet Top": {
        ("rule_g6top_verticals",   "VB"): {"*": ("wall_right", "verts #3 @6\" oc, straight (DRAFT)")},
        ("rule_g6top_horizontals", "TW"): {"*": None},
        ("rule_g6top_horizontals", "TL"): {"*": ("wall_upper", "top 2' horiz #4 @6\" oc, long walls")},
        ("rule_g6top_horizontals", "HW"): {"*": None},
        ("rule_g6top_horizontals", "HL"): {"*": ("wall_lower", "below-top horiz #3 @6\" oc, long walls")},
        # owner 2026-11-25: the G5's offset dowel with a 2'-0" tail
        # (the G6 E-E cut draws no curb, so the dowel is listed, not tagged)
        ("rule_g6top_curb",        "CS"): {"*": None},
    },
    "GT1 Inlet Top": {
        ("rule_gt1top_verticals",   "VB"): {"*": ("wall_vert", "verts #5 @6\" oc, straight (DRAFT)")},
        ("rule_gt1top_horizontals", "HW"): {"*": None},
        ("rule_gt1top_horizontals", "HL"): {"*": ("wall_horiz", "length-wall horiz #5 @6\" oc")},
        ("rule_gt1top_curb",        "CV"): {"*": ("curb_bar", "curb bar @6\" oc (DRAFT)")},
        ("rule_gt1top_curb",        "CL"): {"*": ("curb_long", "curb longitudinals (DRAFT)")},
        ("rule_gt1top_curb",        "W6"): {"*": None},   # through the W6 web, not on the section
    },
    "GT2 Inlet Top": {
        ("rule_gt2top_verticals",   "VB"): {"*": ("wall_vert", "verts #5 @6\" oc, straight (DRAFT)")},
        ("rule_gt2top_horizontals", "HW"): {"*": None},
        ("rule_gt2top_horizontals", "HL"): {"*": ("wall_horiz", "length-wall horiz #5 @6\" oc")},
        ("rule_gt2top_curb",        "CV"): {"*": ("curb_bar", "curb bar @6\" oc (DRAFT)")},
        ("rule_gt2top_curb",        "CL"): {"*": ("curb_long", "curb longitudinals (DRAFT)")},
        ("rule_gt2top_curb",        "W6"): {"*": None},   # through the W6 web, not on the section
    },
    "GT3 Inlet Top": {
        ("rule_gt3top_verticals",   "VB"): {"*": ("wall_vert", "verts #5 @6\" oc, straight (DRAFT)")},
        ("rule_gt3top_horizontals", "HW"): {"*": None},
        ("rule_gt3top_horizontals", "HL"): {"*": ("wall_horiz", "length-wall horiz #5 @6\" oc")},
        ("rule_gt3top_curb",        "CV"): {"*": ("curb_bar", "curb vert @6\" oc, straight (DRAFT)")},
        ("rule_gt3top_curb",        "CL"): {"*": ("curb_long", "curb longitudinals (DRAFT)")},
        ("rule_gt3top_curb",        "W6"): {"*": None},   # through the W6 web, not on the section
    },
    "GT4 Inlet Top": {
        ("rule_gt4top_verticals",   "VB"): {"*": ("wall_vert", "verts #5 @6\" oc, straight (DRAFT)")},
        ("rule_gt4top_horizontals", "HW"): {"*": None},
        ("rule_gt4top_horizontals", "HL"): {"*": ("wall_horiz", "length-wall horiz #5 @6\" oc")},
        ("rule_gt4top_curb",        "CV"): {"*": ("curb_bar", "curb bar @6\" oc (DRAFT)")},
        ("rule_gt4top_curb",        "CL"): {"*": ("curb_long", "curb longitudinals (DRAFT)")},
        ("rule_gt4top_curb",        "W6"): {"*": None},   # through the W6 web, not on the section
    },
    "OL Inlet Top": {
        ("rule_oltop_verticals",   "VB"):  {"*": ("wall_perimeter", "verts @6\" oc, straight (DRAFT)")},
        ("rule_oltop_horizontals", "HWT"): {"*": None},
        ("rule_oltop_horizontals", "HWB"): {"*": None},
        ("rule_oltop_horizontals", "HLT"): {"*": ("wall_upper", "top 2' horiz #5 @6\" oc")},
        ("rule_oltop_horizontals", "HLB"): {"*": ("wall_lower", "below-top horiz #4 @6\" oc")},
    },
    "GOL Inlet Top": {
        ("rule_goltop_verticals",   "VB"):  {"*": ("wall_perimeter", "verts #5 @8\" oc, straight (DRAFT)")},
        ("rule_goltop_horizontals", "HWT"): {"*": ("wall_upper", "top 2' horiz #5 @6\" oc")},
        ("rule_goltop_horizontals", "HWB"): {"*": ("wall_lower", "below-top horiz #5 @6\" oc")},
        ("rule_goltop_horizontals", "HLT"): {"*": None},
        ("rule_goltop_horizontals", "HLB"): {"*": None},
    },
    # GT1 (D72D), reviewed 2026-09-20: NO VISIBLE REINFORCEMENT = NO BAR
    # MARK. The 2D Detail draws shaded walls, the curb band and the grates;
    # the D72D trace draws the outline, hidden edge, grate frame and text;
    # Section A-A is the grate-seat casting. No view draws a bar, so every
    # row is explicitly None on every view (no fallback).
    "GT1 Inlet": {
        ("rule_gt1_bottom_mat", "BM1"): {**_GT_OFF, "Section B-B (D72D)": ("floor_across", "bottom mat, in the page")},
        ("rule_gt1_bottom_mat", "BM2"): {**_GT_OFF, "Section B-B (D72D)": ("floor", "bottom mat, end-on")},
        ("rule_gt1_wall_bars",  "VB"):  {**_GT_OFF, "Section B-B (D72D)": ("wall_vert", "verts @6\" oc, 1' foot")},
        ("rule_gt1_wall_bars",  "HW"):  _GT_OFF,
        ("rule_gt1_wall_bars", "W6"): _GT_OFF,   # 4-#6 x 4'-0" through the W6 web (Detail B, not drawn)
        ("rule_gt1_wall_bars",  "HL"):  {**_GT_OFF, "Section B-B (D72D)": ("wall_horiz", "length-wall horiz @6\" oc")},
        ("rule_gt1_curb",       "CV"):  {**_GT_OFF, "Section B-B (D72D)": ("curb_bar", "curb bar @6\" oc")},
        ("rule_gt1_curb",       "CL"):  {**_GT_OFF, "Section B-B (D72D)": ("curb_long", "curb longitudinals")},
    },
    # GT2 (D72D), reviewed 2026-09-20 against its own barlist: NO VISIBLE
    # REINFORCEMENT = NO BAR MARK. Its views draw walls, curb, grate frame,
    # bolt holes, hidden edges and text; no bar. Every row explicitly None.
    "GT2 Inlet": {
        ("rule_gt2_bottom_mat", "BM1"): {**_GT_OFF, "Section C-C (D72D)": ("floor_across", "bottom mat, in the page")},
        ("rule_gt2_bottom_mat", "BM2"): {**_GT_OFF, "Section C-C (D72D)": ("floor", "bottom mat, end-on")},
        ("rule_gt2_wall_bars", "VB"): {**_GT_OFF, "Section C-C (D72D)": ("wall_vert", "verts @6\" oc, 1' foot")},
        ("rule_gt2_wall_bars", "HW"): _GT_OFF,
        ("rule_gt2_wall_bars", "W6"): _GT_OFF,   # 4-#6 x 4'-0" through the W6 web (Detail B, not drawn)
        ("rule_gt2_wall_bars", "HL"): {**_GT_OFF, "Section C-C (D72D)": ("wall_horiz", "length-wall horiz @6\" oc")},
        ("rule_gt2_curb", "CV"): {**_GT_OFF, "Section C-C (D72D)": ("curb_bar", "curb bar @6\" oc")},
        ("rule_gt2_curb", "CL"): {**_GT_OFF, "Section C-C (D72D)": ("curb_long", "curb longitudinals")},
    },
    # GT3 (D72D), reviewed 2026-09-20 against its own barlist: NO VISIBLE
    # REINFORCEMENT = NO BAR MARK. Its views draw walls, curb, grate frame,
    # bolt holes, hidden edges and text; no bar. Every row explicitly None.
    "GT3 Inlet": {
        ("rule_gt3_bottom_mat", "BM1"): {**_GT_OFF, "Section D-D (D72D)": ("floor_across", "bottom mat, in the page")},
        ("rule_gt3_bottom_mat", "BM2"): {**_GT_OFF, "Section D-D (D72D)": ("floor", "bottom mat, end-on")},
        ("rule_gt3_wall_bars", "VB"): {**_GT_OFF, "Section D-D (D72D)": ("wall_vert", "verts @6\" oc, 1' foot")},
        ("rule_gt3_wall_bars", "HW"): _GT_OFF,
        ("rule_gt3_wall_bars", "W6"): _GT_OFF,   # 4-#6 x 4'-0" through the W6 web (Detail B, not drawn)
        ("rule_gt3_wall_bars", "HL"): {**_GT_OFF, "Section D-D (D72D)": ("wall_horiz", "length-wall horiz @6\" oc")},
        ("rule_gt3_curb", "CV"): {**_GT_OFF, "Section D-D (D72D)": ("curb_bar", "curb bar @6\" oc")},
        ("rule_gt3_curb", "CL"): {**_GT_OFF, "Section D-D (D72D)": ("curb_long", "curb longitudinals")},
    },
    # GT4 (D72D), reviewed 2026-09-20 against its own barlist: NO VISIBLE
    # REINFORCEMENT = NO BAR MARK. Its views draw walls, curb, grate frame,
    # bolt holes, hidden edges and text; no bar. Every row explicitly None.
    "GT4 Inlet": {
        ("rule_gt4_bottom_mat", "BM1"): {**_GT_OFF, "Section E-E (D72D)": ("floor_across", "bottom mat, in the page")},
        ("rule_gt4_bottom_mat", "BM2"): {**_GT_OFF, "Section E-E (D72D)": ("floor", "bottom mat, end-on")},
        ("rule_gt4_wall_bars", "VB"): {**_GT_OFF, "Section E-E (D72D)": ("wall_vert", "verts @6\" oc, 1' foot")},
        ("rule_gt4_wall_bars", "HW"): _GT_OFF,
        ("rule_gt4_wall_bars", "W6"): _GT_OFF,   # 4-#6 x 4'-0" through the W6 web (Detail B, not drawn)
        ("rule_gt4_wall_bars", "HL"): {**_GT_OFF, "Section E-E (D72D)": ("wall_horiz", "length-wall horiz @6\" oc")},
        ("rule_gt4_curb", "CV"): {**_GT_OFF, "Section E-E (D72D)": ("curb_bar", "curb bar @6\" oc")},
        ("rule_gt4_curb", "CL"): {**_GT_OFF, "Section E-E (D72D)": ("curb_long", "curb longitudinals")},
    },
    # Box Culvert (D80). The view is the real half-section: one wall on the
    # left, roof and invert running right to the cut line.
    "Box Culvert": {
        # The D80 Complete Typical Section (small-span base) draws every family
        # as its own bar, so it takes the course vocabulary; the live 2D
        # "Typical Section" draws no steel and is a NO_MARK view.
        ("rule_bc_a_bars",          "A1"):  {
            "*": ("floor", "invert a-bars @5\" oc"),
            "Complete Typical Section (D80)": ("floor_inner_bar",
                                               "invert a-bars, hooked, upper line")},
        ("rule_bc_a_bars",          "A2"):  {
            "*": ("deck", "roof a-bars @5\" oc"),
            "Complete Typical Section (D80)": ("deck_outer_bar",
                                               "roof a-bars, hooked, top line")},
        # D80 Typical Section: the "b" BARS leader lands on the OUTER curtain of
        # the wall and "e" BARS on the inner one. They went in the other way
        # round on the first pass -- the rule notes name the bar, not the face.
        ("rule_bc_b_bars",          "B1"):  ("wall_face_out",
                                             "b-bars @4.5\" oc, outside face"),
        ("rule_bc_e_bars",          "E1"):  ("wall_face_in",
                                             "vertical e-bars @7.5\" oc, inside face"),
        # Dane (2026-09-13 D80 markup): "wall horiz @12oc", arrows on the
        # wall's dot column (the end-on longitudinals), not on a wall line.
        ("rule_bc_h_bars",          "H1"):  ("wall_perimeter",
                                             "wall horizontals #4 @12\" oc"),
        ("rule_bc_f_bars",          "F1"):  ("deck_soffit",
                                             "roof horizontals #4 @12\" oc"),
        ("rule_bc_i_bars",          "I1"):  {
            "*": ("floor", "invert i-bars"),
            "Complete Typical Section (D80)": ("floor_outer_long",
                                               "invert i-bars @12\" oc")},
        ("rule_bc_roof_long_bars",  "RL1"): {
            "*": ("deck", "roof i-bars"),
            "Complete Typical Section (D80)": ("deck_outer_long",
                                               "roof i-bars @12\" oc")},
        ("rule_bc_well_spreaders",  "WS1"): ("wall_mid",
                                             "wall spreader U-bars, 6\" tails"),
    },
    # Double Box Culvert (D81). One cell of the pair: outer wall left, CENTER
    # wall at the dashed centreline right, which is what separates DB1 from DB2.
    "Double Box Culvert": {
        ("rule_dbc_a_bars", "DA1"): ("floor", "invert a-bars @5.5\" oc"),
        ("rule_dbc_a_bars", "DA2"): ("deck", "roof a-bars @5.5\" oc"),
        ("rule_dbc_b_bars", "DB1"): ("wall_face_out",
                                     "outer wall b-bars @5.5\" oc, outside face"),
        ("rule_dbc_b_bars", "DB2"): ("wall_center", "center wall b-bars @5.5\" oc"),
        ("rule_dbc_e_bars", "DE1"): ("wall_face_in",
                                     "vertical e-bars @9\" oc, inside face"),
        # PROPOSAL 2026-09-19: the f-bars are the LONG "f" line at the top of
        # the roof, not a roof dot; the i-bars are the lower dot rows.
        ("rule_dbc_f_bars", "DF1"): ("deck_f_long",
                                     "long f-bars @5\" oc, roof top line"),
        ("rule_dbc_h_bars", "DH1"): ("wall_perimeter",
                                     "longitudinals @7\" oc, 6 faces"),
        ("rule_dbc_i_bars", "DI1"): ("deck_i", "roof i-bars, both barrels"),
        ("rule_dbc_i_bars", "DI2"): ("floor_i", "invert i-bars, both barrels"),
    },
    # Junction Structure (D91A/D91B). The view is a PLAN, so the roof and invert
    # mats overlay each other and are separated by position, not by depth. D1
    # runs out the top of the box and D2 out the bottom.
    "Junction Structure": {
        # On the D91A sections every slab family gets its OWN target (Waldo's
        # corrected A-A / C-C / D-D, 2026-09-13): the U-bar is the outer
        # course's in-plane line, the straight 'a' the inner course's, and the
        # three longitudinal families are dots in their own course. The plan
        # keeps the shared mesh points.
        ("rule_junc_a_bars",         "JA1S"): {
            "*": None,      # plan: same mesh line as the U-bar, not separable
            **{v: ("deck_inner_bar", "roof 'a' bars @6\" oc, straight, "
                                     "inner course") for v in _JUNC_SECTIONS},
            # A-A: the inner course runs past the manhole on both sides
            "Section A-A (D91A)": [("deck_inner_bar", "roof 'a' bars @6\" oc, straight, inner course"),
                                   ("deck_inner_bar_2", "roof 'a' bars @6\" oc, straight, inner course")]},
        ("rule_junc_a_bars",         "JA1U"): {
            # plan and A-A: called out twice, above and below the manhole /
            # on both roof slabs, as on the corrected sheets
            "*": [("deck_outer_bar", "roof 'a' bars @6\" oc, U-bar"),
                  ("deck_outer_bar_2", "roof 'a' bars @6\" oc, U-bar")],
            **{v: ("deck_outer_bar", "roof 'a' U-bars @6\" oc, outer course")
               for v in _JUNC_SECTIONS},
            "Section A-A (D91A)": [("deck_outer_bar", "roof 'a' U-bars @6\" oc, outer course"),
                                   ("deck_outer_bar_2", "roof 'a' U-bars @6\" oc, outer course")]},
        ("rule_junc_a_bars",         "JA2S"): {
            "*": None,      # plan: the invert is hidden under the roof mat
            **{v: ("floor_inner_bar", "invert 'a' bars @6\" oc, straight, "
                                      "inner course") for v in _JUNC_SECTIONS}},
        ("rule_junc_a_bars",         "JA2U"): {
            "*": None,
            **{v: ("floor_outer_bar", "invert 'a' U-bars @6\" oc, outer course")
               for v in _JUNC_SECTIONS}},
        # Confirmed on D91A Section C-C: 'e' and 'b' are the two curtains of the
        # SAME wall, e on the inner face and b on the outer. They are not bars
        # in two different walls, which is how the rule names read.
        ("rule_junc_e_bars",         "JE1"):  ("wall_face_in",
                                               "wall 'e' bars @6\" oc, inner face"),
        ("rule_junc_b_bars",         "JB1"):  ("wall_face_out",
                                               "wall 'b' bars @6\" oc, outer face"),
        ("rule_junc_slab_longs",     "JD1"):  {
            "*": None,
            **{v: ("floor_inner_long", "invert longitudinals EF @12\" oc")
               for v in _JUNC_SECTIONS},
            # EF: both courses are drawn on A-A, so it is called on both
            "Section A-A (D91A)": [("floor_inner_long", "invert longitudinals EF @12\" oc"),
                                   ("floor_outer_long", "invert longitudinals EF @12\" oc")]},
        ("rule_junc_slab_longs",     "JL1"):  {
            "*": None,      # plan: under the outer course
            **{v: ("deck_inner_long", "roof inner longitudinals @9\" oc")
               for v in _JUNC_SECTIONS},
            # A-A: drawn on both roof slabs, like the outer course
            "Section A-A (D91A)": [("deck_inner_long", "roof inner longitudinals @9\" oc"),
                                   ("deck_inner_long_2", "roof inner longitudinals @9\" oc")]},
        ("rule_junc_slab_longs",     "JL2"):  {
            "*": ("deck_outer_long", "roof outer longitudinals @12\" oc"),
            **{v: ("deck_outer_long", "roof outer longitudinals @12\" oc")
               for v in _JUNC_SECTIONS},
            "Section A-A (D91A)": [("deck_outer_long", "roof outer longitudinals @12\" oc"),
                                   ("deck_outer_long_2", "roof outer longitudinals @12\" oc")]},
        ("rule_junc_wall_horiz",     "JC1"):  {
            "*": ("wall_top", "wall longitudinals @12\" oc EF"),
            "Section E-E (D91A)": None},     # elevation draws no wall longs
        # The heavy dot at each wall end on A-A is the RING; the 'a' bars,
        # right angles and verticals at the opening are not drawn on A-A, so
        # they carry no tag there (they were all stacked on the ring's point).
        ("rule_junc_hoops",          "JD1H"): ("pipe_opening", "D1 opening hoops"),
        ("rule_junc_hoops",          "JD2H"): ("pipe_opening_2", "D2 opening hoops"),
        # "rings" is the customer-facing word for the manhole circles (Waldo,
        # 2026-09-17); display only, the record is still the JMH hoop row.
        ("rule_junc_hoops",          "JMH"):  ("manhole", "manhole rings"),
        # The Note 12 extras beside the manhole are not traced as their own
        # strokes on any sheet yet (the plan's short stubs resolve onto the
        # pipe outline), so they carry no mark anywhere for now.
        ("rule_junc_hoops",          "JME"):  None,
        ("rule_junc_hoops",          "JML"):  None,   # S603 extra roof longs; untagged until placed on the plan
        ("rule_junc_main_pipe_bars", "JD1B"): {
            "*": ("pipe_opening", "'a' bars above and below D1 @6\" oc"),
            "Section A-A (D91A)": None, "Section A-A Collar (D91A)": None},
        ("rule_junc_main_pipe_bars", "JD2B"): {
            "*": ("pipe_opening_2", "'a' bars above and below D2 @6\" oc"),
            "Section A-A (D91A)": None, "Section A-A Collar (D91A)": None},
        # The lateral is a different opening from D1/D2, and a different cut:
        # A-A runs along the main line and never touches it, while B-B and the
        # two C-C pages are the only views that draw it. Its own zone name
        # keeps the D1/D2 hoop tags off those pages.
        # C-C draws the lateral's wall bars as one sloped dot row; the hoop
        # and the stirrups are only distinguishable on E-E, so on C-C the
        # additional bars keep the row and the other two carry no tag.
        # E-E is the one page that draws the lateral family apart: hoop =
        # ring, stirrups = hooked verticals above/below, additional bars =
        # doubled verticals each side. C-C / C-C Optional draw the lateral's
        # wall bars as one sloped row, which the additional bars take.
        ("rule_junc_hoops",          "JPH"):  {
            "*": None,
            "Section E-E (D91A)": ("pipe_opening_lateral", "lateral opening hoop")},
        ("rule_junc_add_bars",       "JX1"):  {
            "*": ("pipe_opening_lateral",
                  "additional bars each side of the lateral opening, Note 12"),
            "Section E-E (D91A)": ("lateral_add_bar",
                                   "additional bars each side of the lateral opening, Note 12")},
        ("rule_junc_lateral_stirrups", "JS1"): {
            "*": None,
            "Section E-E (D91A)": ("lateral_stirrup",
                                   "stirrups above and below the lateral opening @6\" oc")},
        # Right angles and verticals at a D1/D2 opening a foot smaller than
        # the structure (Section D-D). Same openings the JD1B/JD2B bars sit at.
        ("rule_junc_right_angle_bars", "JD1R"): {
            "*": ("pipe_opening", "right angles top and bottom of D1"),
            "Section A-A (D91A)": None, "Section A-A Collar (D91A)": None},
        ("rule_junc_right_angle_bars", "JD1V"): {
            "*": ("pipe_opening", "verticals each side of D1"),
            "Section A-A (D91A)": None, "Section A-A Collar (D91A)": None},
        ("rule_junc_right_angle_bars", "JD2R"): {
            "*": ("pipe_opening_2", "right angles top and bottom of D2"),
            "Section A-A (D91A)": None, "Section A-A Collar (D91A)": None},
        ("rule_junc_right_angle_bars", "JD2V"): {
            "*": ("pipe_opening_2", "verticals each side of D2"),
            "Section A-A (D91A)": None, "Section A-A Collar (D91A)": None},
    },
    # Box Culvert Wingwall (D84/D85). Five types under one template key, and
    # they do not share rules, so the three rule families sit side by side here.
    #
    # A/B/C ARE Retaining Wall Type 1 by load case (D84 Note 1), so they render
    # the B3-1A section and inherit its zones with no renderer work at all.
    # D and E have their own elevations.
    "Box Culvert Wingwall": {
        # -- A / B / C: cantilever stem on a toe/heel footing ----------------
        ("rule_ww_abc_footing_transverse", "D"):    ("footing_heel",
                                                     "footing transverse, top mat @12\" oc"),
        ("rule_ww_abc_footing_transverse", "WF2"):  ("floor",
                                                     "footing transverse, bottom mat @12\" oc"),
        ("rule_ww_abc_footing_transverse", "WF3"):  ("footing_toe",
                                                     "toe top mat, transverse @12\" oc"),
        ("rule_ww_abc_verticals",          "WV1"):  ("stem_face_air",
                                                     "stem verticals, front face @12\" oc"),
        ("rule_ww_abc_verticals",          "WV2"):  ("stem_face_earth",
                                                     "c-bars, back face, full H, Type 13 bend"),
        ("rule_ww_abc_footing_long",       "WFL"):  ("floor", "footing longitudinal"),
        ("rule_ww_abc_distribution",       "WH1"):  ("stem_upper",
                                                     "wall distribution, zones 1 and 2 @18\" oc"),
        ("rule_ww_abc_standees",           "WST"):  ("floor",
                                                     "standees carrying the footing top mat @4' oc"),
        ("rule_ww_abc_spreaders",          "WSP1"): ("wall_mid",
                                                     "wall spreader, 0'-6\" gap"),
        ("rule_ww_abc_spreaders",          "WSP2"): ("wall_mid",
                                                     "wall spreader, 0'-8\" gap"),
        ("rule_ww_abc_spreaders",          "WSP3"): ("wall_mid",
                                                     "wall spreader, 0'-10\" gap"),

        # -- D: full-height rectangle with the box cut through it ------------
        # "*" is the live Type D Elevation. The D85 cuts (2026-11-10) follow
        # the sheet's own leaders: B-B names the hoop, the upper-left dot
        # (2-#5 ADDITIONAL), the lower-left dot (#4 Tot 2) and a base dot
        # (#5 Tot 6); its note sends the wall steel to C-C, where the
        # verticals are the end-on dots and the horizontals the face lines.
        # B-B's base "#4 @ 9" is left untagged: no rule row is that bar
        # unambiguously (WDV's slab lap, or a separate base bar?).
        ("rule_ww_type_d", "WDH"): {
            "*": ("grid_horiz", "#4 @9 horizontals, both faces"),
            "Section B-B (D85)": None,
            "Section C-C (D85)": ("wall_horiz_line", "#4 @9± horizontals, both faces")},
        ("rule_ww_type_d", "WDV"): {
            "*": ("grid_vert", "#4 @9 verticals, both faces, lap into the RCB slab"),
            "Section B-B (D85)": None,
            "Section C-C (D85)": ("wall_vert_endon", "#4 @9± verticals, both faces")},
        ("rule_ww_type_d", "WDB"): {
            "*": ("stem_base", "#5 Tot 6 at the base of the wall"),
            "Section C-C (D85)": None},
        ("rule_ww_type_d", "WDA"): {
            "*": None,   # not drawn on the elevation; tagged on B-B
            "Section B-B (D85)": ("stem_top_upper", "2-#5 additional bars"),
            "Section C-C (D85)": None},
        ("rule_ww_type_d", "WD2"): {
            "*": None,   # not drawn on the elevation; tagged on B-B
            "Section B-B (D85)": ("stem_top_lower", "#4 Tot 2"),
            "Section C-C (D85)": None},
        ("rule_ww_type_d", "WDO"): {
            "*": None,   # not drawn on the elevation; tagged on B-B
            "Section B-B (D85)": ("parapet", "#4 parapet hoops @9, top zone"),
            "Section C-C (D85)": None},

        # -- E: stepped wall, two panels (outside face and inside face) ------
        # The k and V bars are outside-face, the e and n bars inside-face,
        # which is how the rules already name them.
        # One entry per step-cut group, each on its own step (2026-11-11).
        # Suffix j = the engine's group j (longest first); an unsuffixed mark
        # is the single-group case. Notes carry no spacing: k spacing follows
        # the Type E table by H, n/m follow the RCB 'a' bars.
        # Group counts reach 11 (k, e) and 10 (V, n, m) inside the Type E
        # table's range (H <= 14'); test_bar_zones sweeps those extremes.
        **{("rule_ww_type_e", f"{mk}{j}"): (f"{zp}{j}", f"{txt}, group {j}")
           for mk, zp, txt, top in (("WEk", "e_out_h", "'k' bars, step-cut", 11),
                                    ("WEV", "e_out_v", "#4 @12 verticals, step-cut", 10),
                                    ("WEe", "e_in_h", "inside 'b'/'e' bars, step-cut", 11),
                                    ("WEn", "e_in_v", "'n' bars (= RCB 'a'), step-cut", 10),
                                    ("WEm", "e_in_v", "'m' bars (= RCB 'a'), step-cut", 10))
           for j in range(1, top + 1)},
        ("rule_ww_type_e", "WEL"):  ("wall_slope",
                                     "concentrated 'L' bars along the 1.5:1 slope"),
        ("rule_ww_type_e", "WET"):  ("stem_top", "#5 along the top of wall, Tot 2"),
        # D85 Type E End Elevation leaders "#4 HOOPS @ 12 Max" into the CUTOFF
        # WALL at the base, right beside the 2-#4. PARAPET is the band at the
        # top of that same view, so the rule's "hoops" are not parapet hoops --
        # type D's WDO is (its Section B-B is a cut through the parapet).
        ("rule_ww_type_e", "WEO"):  ("cutoff_hoop", "#4 hoops @12 max, at the cutoff"),
        # Multiple box only: "extra #4 @ 12 Tot 3" into the ADJOINING box
        # section. The live drawing is the single-box section, which does not
        # show the adjoining box, so there is nothing to point at.
        ("rule_ww_type_e", "WEX"):  None,
        ("rule_ww_type_e", "WCL"):  ("cutoff_wall", "2-#4 @12 max at the cutoff wall"),

        # -- shared by D and E ----------------------------------------------
        # D85 leaders the 'k' bars only on the Type E longitudinal sections.
        # The Type D cuts draw no cutoff wall (B-B is the wall and base, C-C
        # a plan through the wall), so no k bar is on them: no mark.
        # Untagged everywhere (2026-11-11). D85 leaders the 'k' bars only on
        # the Type E longitudinal sections, and which line in the drawn
        # cutoff block is the k-to-cutoff bar is not identified: its old tip
        # landed on no bar. The Type D drawings show no cutoff wall at all.
        ("rule_ww_de_common", "WCK"): None,
    },
    # -- Field-practice templates (2026-11-11) -------------------------------
    # Each draws its own schematic from the engine's geometry, one view. The
    # tags name what is drawn; nothing here confirms the ASSUMPTION constants
    # behind the counts. Not drawn = no mark: the cage rack braces.
    # Pipe Encasement stays untagged: its drawing shows round dashed hoops and
    # no longitudinals, while the engine bends rectangular hoops (Type T1), so
    # a tag would name a shape the shop is not bending.
    "Concrete Pipe Collar": {
        ("rule_collar_long_bars",  "C1"): ("mat_long",  "long bars @9\" oc, along L"),
        ("rule_collar_short_bars", "C2"): ("mat_short", "short bars @9\" oc, across W"),
    },
    "Flat Slab": {
        ("rule_slab_long_bars",  "S1"): ("mat_long",  "long bars, each way"),
        ("rule_slab_short_bars", "S2"): ("mat_short", "short bars, each way"),
    },
    "Slab on Grade": {
        ("rule_sog_long_bars",  "G1"): ("mat_long",  "long bars, each way"),
        ("rule_sog_short_bars", "G2"): ("mat_short", "short bars, each way"),
    },
    "Circular Cage": {
        ("rule_cage_verticals",      "V1"): ("cage_vert", "cage verticals"),
        ("rule_cage_hoops_standard", "H1"): ("cage_tie",  "rings / spiral"),
        # 2026-11-14: the elevation draws the rack brace as bent (U or Z),
        # so it carries a tag on its top run (owner: "add in visuals for z
        # and u rack braces"). The Rectangular Cage still draws none.
        ("rule_cage_rack_braces",    "B1"): ("cage_brace", "rack braces"),
    },
    "Rectangular Cage": {
        ("rule_rect_cage_longs",  "L1"): ("cage_vert", "cage longs"),
        ("rule_rect_cage_ties",   "T1"): ("cage_tie",  "closed stirrups"),
        ("rule_rect_cage_braces", "B1"): None,
    },
}


# ---------------------------------------------------------------------------
# Where bar marks are allowed at all
# ---------------------------------------------------------------------------
# A leader is only honest on a drawing that DRAWS the bar it points at. The
# overview drawings -- every isometric, and the plan/elevation pages below --
# show concrete, openings, grates, pipes and dimensions with the steel hidden
# inside, so they carry no bar marks: an arrow on a blank face would claim a
# precision the drawing does not have. (Waldo, 2026-09-13: "No lines" across
# the headwall front elevation; "isometric = structure/orientation view".)
# A plan that genuinely draws its mesh (the junction plan) is not listed.
# The per-view decision now lives in web/view_policy.py (one registry keyed by
# template + variant + view, enforced in diagram_gallery.render_gallery for the
# app and the PDF alike). marks_allowed() is kept as a thin shim for callers.


def marks_allowed(template_name: str, kind: str, view_name: str,
                  params: dict | None = None) -> bool:
    """False for a view whose reinforcement is not actually drawn."""
    from web import view_policy
    return view_policy.supports_bar_marks(template_name, view_name, kind, params)


def zone_for(template_name: str, source_rule: str, rule_mark: str,
             view: str | None = None):
    """(zone_name, note) for one bar, or (None, "") when it has no zone.

    An entry may be a dict keyed by gallery view label, with "*" as the
    fallback. A bar can genuinely sit somewhere different depending on which
    cut you are looking at -- the same wall horizontal reads as "left wall" in
    plan and as "above the top 2'-0\"" on a section through the wall.
    """
    all_ = zones_for(template_name, source_rule, rule_mark, view)
    return all_[0] if all_ else (None, "")


def zones_for(template_name: str, source_rule: str, rule_mark: str,
              view: str | None = None) -> list[tuple[str, str]]:
    """Every (zone_name, note) a bar takes on a view -- usually one, but a
    mark may REPEAT where the same reinforcement is drawn in two places (the
    roof 'a' bars above and below the manhole in plan): an entry value that
    is a list of tuples routes the bar to each of them."""
    # Batch 2: only families evidenced by Diagramcorrection may tag Junction.
    # A zone containing ink alone cannot establish a bar's identity. Keep the
    # unresolved D-D seat and uncorrected lateral/collar details unassigned,
    # including through the API's template-wide fallback map.
    if template_name == "Junction Structure":
        slab = {"JA1S", "JA1U", "JA2S", "JA2U", "JD1", "JL1", "JL2"}
        supported = {
            "Plan & Section": {"JA1U", "JL2", "JMH"},
            "Section A-A (D91A)": slab | {"JD1H", "JD2H", "JMH"},
            "Section C-C (D91A)": slab | {"JE1", "JB1", "JC1"},
            "Section D-D (D91A)": slab,
        }
        if rule_mark not in supported.get(view, set()):
            return []
    table = BAR_ZONES.get(template_name, {})
    key = (source_rule, rule_mark)
    entry = table.get(key)
    if isinstance(entry, dict):
        entry = entry.get(view, entry.get("*"))
    if entry is None:
        return []            # unmapped, or mapped to None on purpose
    if isinstance(entry, list):
        return [tuple(e) for e in entry]
    if isinstance(entry, tuple):
        return [entry]
    return [(entry, ZONE_LABELS.get(entry, entry))]


def zone_map(template_name: str, view: str | None = None) -> dict[str, list]:
    """The template's bar->zone table, flattened for JSON.

    Key is "source_rule|rule_mark" because JSON has no tuple keys. The client
    joins it against the barlist it already holds, so the diagram endpoint never
    has to re-run the engine just to label a drawing.
    """
    out: dict[str, list] = {}
    for (rule, mark) in BAR_ZONES.get(template_name, {}):
        name, note = zone_for(template_name, rule, mark, view)
        if name:
            out[f"{rule}|{mark}"] = [name, note]
    return out


def zone_map_all(template_name: str, view: str | None = None) -> dict[str, list]:
    """Like zone_map, but every (zone, note) a bar takes: {key: [[name, note], ...]}.
    The PDF sheets and the app draw one tag per pair, so a repeated mark
    appears at each place its steel is drawn."""
    out: dict[str, list] = {}
    for (rule, mark) in BAR_ZONES.get(template_name, {}):
        pairs = zones_for(template_name, rule, mark, view)
        if pairs:
            out[f"{rule}|{mark}"] = [[n, t] for n, t in pairs]
    return out
