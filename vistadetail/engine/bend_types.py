"""
bend_types.py — Gold reference for bar bend types and their dimension labels.

Source: Dane Rios (Vista Steel), hand-drawn charts 2026-05-19.
This is the authoritative mapping — never put a dimension in the wrong column.

BarRow column mapping:
  leg_a_in → A    leg_b_in → B    leg_c_in → C
  leg_d_in → D    leg_g_in → G
  (E, F, H, J, K, O, R stored in notes until BarRow gains those columns)

Usage example:
    from vistadetail.engine.bend_types import BEND_TYPE_DIMS
    dims = BEND_TYPE_DIMS["2"]   # → ["A", "B", "G"]

------------------------------------------------------------------------------
OFFICIAL CHART NOTES (Dane Rios, 2026-05-19)
------------------------------------------------------------------------------
 1. All dimensions are out-to-out of bar EXCEPT A and G on standard
    180° and 135° hooks.
 2. J dimensions on 180° hooks: show only where necessary to restrict hook
    size. Otherwise standard hooks apply.
 3. Where J is not shown, J ≤ H on truss bars. Where J can exceed H, show J.
 4. H dimensions of stirrups: show where necessary to fit within concrete.
 5. Where bars require closer fabrication than standard bending tolerances,
    mark the tight dimension with an asterisk (*).
 6. Figures in circles show the bend type number.
 7. For recommended bend diameter D of hooks etc., see ACI standard hooks table.
 8. Types S1–S12 and T1–T14 apply to bar sizes #3–#8 inclusive only.
 9. R (radius dimensions) are to the INSIDE of the bar (types 9, 10, 11, 13).
10. Type 33 does NOT take a bend deduction at slope dimension C.
11. Types 12, 14, 16, 19, 22, 23, 29, 30, 31 calculate bend deduction
    variably between ~46°–48° and 89° (exact angle per fabricator table).
------------------------------------------------------------------------------
"""

from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# VistaSteel bend type chart — types 1–14, 27 (2026-05-19)
# ---------------------------------------------------------------------------
BEND_TYPE_DIMS: dict[str, list[str]] = {
    # ── Types 1–6 (chart 1, 2026-05-19) ────────────────────────────────────
    "1":  ["A", "B", "G", "J"],
    "2":  ["A", "B", "G"],           # U-bar — most common
    "3":  ["A", "B", "C", "D", "E", "F", "G", "H", "J", "O"],
    "4":  ["A", "B", "C", "D", "E", "F", "G", "H", "O"],
    "5":  ["A", "B", "C", "D", "J", "H", "G", "O"],
    "6":  ["A", "B", "C", "D", "G", "H", "O"],

    # ── Types 7–10 (chart 2, 2026-05-19) ───────────────────────────────────
    "7":  ["A", "C", "D", "E", "H", "G", "K", "J", "O"],
    #       Complex multi-segment; two K dimensions (bar dia / hook radius)
    "8":  ["A", "B", "G"],           # Straight bar with angled end hooks
    "9":  ["B", "O", "R", "H"],      # Curved/arc bar: B=arc length, O=chord,
    #                                  R=radius, H=end tail
    "10": ["A", "B", "C", "R", "O"], # D-shape / half-circle hoop:
    #                                  A=left leg, B=arc top, C=right leg,
    #                                  R=radius, O=overall width

    # ── Additional types confirmed by Dane ──────────────────────────────────
    "11": ["A", "B", "C", "D", "R", "J", "O"],
    #       L/hook bar: O=top span, A=inner top hook, J=hook detail,
    #       B=vertical leg, R=bend radius at corner, C=small horiz at bottom,
    #       D=bottom horizontal span. NO G column.
    "12": ["A", "B", "C", "D", "E", "K", "H", "J"],
    #       Angled/tapered bar with hook end: B=left vert leg, J/A=hook detail,
    #       C=top horiz, D=right vert leg, H=shorter vert at right, K=horiz at base,
    #       E=bottom tail. NO G column.
    "13": ["B", "C", "D", "K", "O", "R"],
    #       2-leg 90° L-bend with hook foot (Dane Rios, 2026-06-28 — adds C dim,
    #       supersedes the 2026-06-26 4-dim note and the earlier 8-dim guess).
    #       B=long sloped leg up the battered stem,
    #       C=90° hook foot into the footing = 1'-3" fixed (for R=9"),
    #       K=batter offset at the top of the bar (height-dependent; was wrongly
    #       fixed at 1'-0"), O=overall out-to-out cut length, R=9" inside bend radius.
    #       Used for Caltrans wingwall stem c-bars: long leg runs up the stem
    #       (battered front face), hook foot ties into the footing.
    "14": ["A", "B", "C", "D", "E", "H", "O"],
    #       Trapezoidal bar (wide flat U with angled sides): O=overall top width,
    #       A=left top leg, E=right top leg, B=left angled side, D=right angled side,
    #       C=bottom flat span, H=bottom tail (two H's, same dimension both ends).
    #
    #       ⚠ DO NOT CONFUSE with "T14" (Vista shop designation for the stepped
    #         notched hoop used on G2 expanded inlets). T14 is a shape name stored
    #         in BarRow.shape — it is NOT this bend type number.
    #         T14 notched hoop dims: A,B,C,D,E,F,G (B=4" D=8" F=6" G=5" fixed).
    "16": ["A", "B", "C", "D", "E", "K", "H"],
    #       Stepped angled bar: B=left vert leg, A=bottom hook/foot,
    #       C=top horiz, D=diagonal, H=right vert drop, E=bottom tail, K=horiz at base.
    #       NO G column.
    "17": ["B", "C", "D"],
    #       Square U: B=left leg, C=body, D=right leg (Dane's chart). NO A, NO G.
    #       Dane, 2026-10-23: this is now the type for every right-angle bar
    #       (L: C=long leg, B=short leg, D blank) and for U-bars whose tails
    #       are 1'-0" or longer (B/D=tails, C=body). See to_dane_bend_type().
    "18": ["A", "B", "C", "J"],
    #       Hook-end L-bar: A=hook height, J=hook detail, B=long horizontal body,
    #       C=short vertical drop at right end. NO G column.
    "19": ["B", "C", "D", "K", "O"],
    #       Double-stepped diagonal bar: O=overall width, B=left angled leg,
    #       C=middle horizontal span, D=right angled leg, K=horizontal step width
    #       (two K's — one each side). NO G column.
    "20": ["B", "C", "D"],
    #       Z/offset bar: B=top vertical leg, C=diagonal/angled body, D=bottom vertical drop.
    #       Similar to type 17 but body is angled rather than flat. NO G column.
    "21": ["A", "B", "C", "J"],
    #       Hook-end straight bar: A=hook loop height, J=hook detail/width,
    #       B=short horizontal at hook base, C=long horizontal body. NO G column.
    "22": ["A", "B", "C", "D", "E", "F", "G", "H", "J", "K"],
    #       Complex S-curve bar with hooks both ends: O=overall length,
    #       A=left hook depth, B=left hook height, J=hook detail,
    #       H=step height (mid-left), C=upper horizontal, D=lower horizontal,
    #       E=step (mid-right), F=right hook height, G=right hook tail,
    #       K=hook radius (labeled H₂ in chart — bar dia / hook radius).
    #       Has O overall dimension (in notes); two H-type dims (H and K=H₂).
    "23": ["A", "B", "C", "D", "E", "F", "G", "H", "K", "O"],
    #       S-curve bar one hook end: A=left tail, B=upper left horiz, H=left step height,
    #       C=upper right of step, D=lower horiz span, E=S-curve start,
    #       F=right upper horiz, K=S-curve height (labeled H₂), G=right vert leg,
    #       O=overall length. Similar to type 22 but hook only at left end.
    "24": ["A", "B", "G", "J"],
    #       Hook-both-ends straight bar: A=left loop/hook height, J=left hook detail,
    #       B=long horizontal body, G=right hook/curl. Similar to type 1 but
    #       hooks are rounded loops rather than 90° bends.
    "25": ["B", "C", "D", "E", "F"],
    #       3D trapezoidal/pyramidal bar (shown in isometric view): D=top width,
    #       C=left height, E=right height, B=body diagonal, F=bottom foot/extension.
    #       NO G column. NO A column.
    "26": ["B", "C", "D", "E", "F"],
    #       Standee (isometric view) — rectangular U-bar chair: B=left bottom foot,
    #       C=left vertical leg, D=top horizontal span, E=right vertical leg,
    #       F=right bottom foot. NO G column. NO A column.
    "S1": ["A", "B", "C", "D", "G", "H"],
    #       U-bar with angled/hooked ends (shop designation, not a numbered type):
    #       H=left hook height, A=left angled leg, B=left vert leg,
    #       C=bottom horiz span (rounded corners), D=right vert leg, G=right angled leg.
    "S2": ["A", "B", "C", "D", "G", "H"],
    #       U-bar with squared left corner and stepped right end (shop designation):
    #       H=left hook height, A=left diagonal/inner, B=left vert leg (90° corner),
    #       C=bottom horiz span (rounded), D=right vert with shoulder, G=right hook.
    #       Same dims as S1 but left side is squared, right side has a step.
    "S3": ["A", "B", "C", "D", "G", "H"],
    #       Closed rectangular hoop with angled hooks at both top corners (shop designation):
    #       H=hook height, A=left top angled hook, B=left vert leg,
    #       C=bottom horiz span, D=right vert leg, G=right top angled hook.
    #       Same dims as S1/S2 but fully closed rectangle with hooks both top corners.
    "S4": ["A", "B", "C", "D", "G"],
    #       U-bar with top legs turned outward 90° (shop designation):
    #       A=left top horiz leg (outward), B=left vert leg, C=bottom horiz span,
    #       D=right vert leg, G=right top horiz leg (outward). NO H. NO K.
    "S5": ["A", "B", "C", "D", "G"],
    #       U-bar with top legs turned inward 90° / bracket shape (shop designation):
    #       A=left top horiz leg (inward), B=left vert leg, C=bottom horiz span,
    #       D=right vert leg, G=right top horiz leg (inward).
    #       Same dims as S4 but legs fold inward instead of outward. NO H. NO K.
    "S6": ["A", "B", "C", "D", "G"],
    #       Closed rectangular hoop with open top ends (standard stirrup, shop designation):
    #       A=left top leg, B=left vert, C=bottom horiz span, D=right vert,
    #       G=right top leg. Ends meet at top but not welded/closed. NO H. NO K.
    "S7": ["A", "B", "C", "D", "G", "J"],
    #       U-bar with full rounded loop left end and small hook detail right (shop designation):
    #       A=left loop height, B=left vert leg, C=bottom horiz span,
    #       D=right vert leg, J=right hook width detail, G=right hook tail. NO H. NO K.
    "S8": ["A", "B", "C", "D", "G", "J"],
    #       U-bar with full rounded loops both ends (shop designation):
    #       A=left loop height, B=left vert leg, C=bottom horiz span,
    #       D=right vert leg, J=right hook width detail, G=right hook tail.
    #       Same dims as S7 but loop/hook on both ends. NO H. NO K.
    "S9": ["A", "B", "C", "D", "G"],
    #       U-bar with full rounded loops both top ends, no J hook detail (shop designation):
    #       A=left loop, B=left vert leg, C=bottom horiz span,
    #       D=right vert leg, G=right loop. NO H. NO J. NO K.
    "S10": ["A", "G", "H", "O"],
    #       U-bar with inner top width O and outward legs (shop designation):
    #       A=left top horiz leg, O=inner top width, G=right top horiz leg,
    #       H=overall height of U. Minimal 4-dim form.
    "S11": ["A", "G", "H", "O"],
    #       U-bar with inner top width O and flat outward top legs (shop designation):
    #       A=left top leg (flat/outward), O=inner top gap, G=right top leg (flat/outward),
    #       H=height. Same dims as S10, slightly different geometry at top.
    "S12": ["A", "B", "C", "D", "E", "F", "G"],
    #       Double rectangular figure-8 hoop / two connected hoops (shop designation):
    #       B=left top, C=left hook/tail, D=bottom overall span, E=right hook/tail,
    #       F=right top, A=left inner divider, G=right inner divider.
    "T1": ["A", "B", "C", "D", "E", "G"],
    #       Closed rect hoop with diagonal clipped corner top-right (shop designation):
    #       B=top, C=left, D=bottom, E=right, G=inner top width, A=diagonal cut length.
    "T2": ["A", "B", "C", "D", "E", "G"],
    #       Closed rect hoop with small hook/tab at top-right corner (shop designation):
    #       B=top, G=inner top (short), A=right hook tail, C=left, D=bottom, E=right.
    #       Same dims as T1 but hook detail instead of diagonal cut.
    "T3": ["A", "G", "K", "O"],
    #       Circular ring hoop with lap splice (shop designation):
    #       O=diameter/height of ring, G=inner hook, A=hook detail,
    #       K=lap length at splice point (labeled LAP on chart).
    "T4": ["A", "B", "C", "D", "E", "G", "H", "K"],
    #       Diamond/rhombus shaped hoop (max 135° bend angle): K=overall width,
    #       H=overall height, B=top-left side, C=top-right side, D=bottom-right side,
    #       E=bottom-left side, G=inner width of diamond, A=inner diagonal/height.
    "T5": ["A", "B", "G", "J"],
    #       Straight bar with loop left end and L-hook right end (shop designation):
    #       A=left loop height, J=left hook detail, B=long horizontal body,
    #       G=right L-hook drop. NO C. NO D.
    "T6": ["A", "B", "C", "D", "E", "G", "H"],
    #       Closed rect hoop with two top tabs and internal cross dims (shop designation):
    #       A=left top tab, E=right top tab, B=left side, D=right side, C=bottom,
    #       G=internal width, H=internal height. Diagonal cross-brace inside.
    "T7": ["A", "B", "C", "D", "E", "G", "K"],
    #       Trapezoidal hoop with diagonal cut and extension tab (shop designation):
    #       E=top short side, K=right extension tab width, G=left hook/tab,
    #       A=left upper area/inner, B=left side, C=bottom, D=right angled side.
    "T8": ["A", "B", "C", "D", "E", "G", "H", "K"],
    #       Trapezoidal hoop with diagonal cut, extension tab, and internal dims (shop designation):
    #       A=left top tab, E=top short side, K=right extension tab width,
    #       G=internal width, H=internal height, B=left side, C=bottom, D=right angled side.
    #       Like T7 but with internal cross-brace dims H and G (same pattern as T6).
    "T9": ["A", "B", "G"],
    #       Angled L-bar one diagonal end (shop designation): A=left diagonal/angled leg,
    #       B=long horizontal body, G=right vertical drop. NO C. NO D. NO H.
    "T11": ["A", "B", "G"],
    #       Shallow U/valley bar with angled legs both ends (shop designation):
    #       A=left angled leg (outward), B=bottom horizontal span, G=right angled leg (outward).
    #       Same dims as T9 but symmetric — both ends angled. NO C. NO D. NO H.
    "T12": ["A", "B", "G", "J"],
    #       Angled-left L-bar with rounded loop right end (shop designation):
    #       A=left diagonal/angled leg, B=long horizontal body,
    #       J=right hook width at loop entry, G=rounded loop at right end.
    "T13": ["A", "C", "G", "K"],
    #       Circular ring hoop with lap splice — C variant (shop designation):
    #       C=diameter/height of ring, K=lap width at splice (labeled LAP),
    #       G=inner hook, A=hook detail. Same shape as T3 but C instead of O for diameter.
    "SPI": ["A", "B", "C", "D", "E", "J"],
    #       Continuous spiral (Vista shop designation, hand chart 2026-07-14):
    #       A=spiral height, B=OD, C=pitch, D=no. of turns top (finishing),
    #       E=no. of turns bottom (finishing), J=total turns.
    "T14": ["A", "B", "C", "D", "E", "F", "G"],
    #       Notched stepped hoop (Vista shop designation). Walking the bar per
    #       the T14 chart: A=closing tail at the bottom of the notch, B=inner
    #       vertical, C=top of the taller (right) box, D=right side, E=full
    #       bottom, F=shorter left side, G=top of the left box (runs past B).
    #       Dane 5-8: outputs B..G, B=4" D=8" F=6" G=5" fixed, C=E-2", E variable;
    #       D = F + 2" and E = C + 2" (the notch). A has no value yet (blank).
    #       Pinnacle/aSa use the same letters.
    #       ⚠ This is the shape used for HP2 bar in G2 expanded inlets (shape="T14" in BarRow).
    #         NOT the same as Caltrans bend type 14 (trapezoidal bar in BEND_TYPE_DIMS["14"]).
    "T15": ["A", "G", "H", "O"],
    #       Hairpin / elongated oval bar (shop designation):
    #       O=overall length, A=left hook/curl outer, G=left hook inner width,
    #       H=right loop divider width. Bar forms a long horizontal loop/oval.
    "SP1": ["A", "B", "C", "D", "E", "J"],
    #       Spiral / coil bar (shop designation):
    #       A=total height of spiral, B=outer diameter/width, C=pitch (spacing per turn).
    #       D=no. of turns at top (tighter), E=no. of turns at bottom (tighter),
    #       J=total no. of turns. D/E/J are COUNTS not length dimensions.
    "T10": ["A", "B", "C", "D", "G"],
    #       Triangular hoop with two small top hooks (shop designation):
    #       G=left top hook, A=right top hook, B=left side of triangle,
    #       D=right side of triangle, C=bottom span. NO E. NO H. NO K.
    "27": ["B", "C", "D", "E", "F"],  # S-bar standee (4 bends, symmetric):
                                       #   B=F (outer legs), C=E (inner legs),
                                       #   D=body span
    "29": ["A", "B", "C", "D", "G", "H", "K", "O"],
    #       Stepped offset bar: O=overall width, A=left tail, B=upper horiz,
    #       H=step height (vertical drop), K=step width (horiz at step),
    #       C=diagonal/angled transition, D=lower horiz, G=right vert leg.
    "30": ["B", "C", "D", "H", "K", "O"],
    # Type 0 — custom detail with no Caltrans chart entry. The G-inlet curb
    # splice dowel carries A/B/C/D in the table, but only A is live on the
    # figure: the 2" cover, 2" offset and 6" diagonal are printed in the
    # artwork because the standard fixes them (Waldo, 2026-09-05).
    "0":  ["A", "B", "C", "D"],
    "0B": ["A", "B", "C", "D"],
    #       Double-angled offset bar: O=overall width, B=left angled leg,
    #       H=step height at center, C=lower-left diagonal, D=right angled section,
    #       K=bottom foot/tail. NO G column. NO A column.
    "31": ["B", "C", "D", "E", "F", "H", "K"],
    #       W-shape / double-valley bar: H=left vert leg, B=left upper short horiz,
    #       C=left diagonal down, D=bottom flat span, E=right diagonal up,
    #       F=right upper short horiz, K=right vert leg. NO G column. NO A column.
    "33": ["A", "B", "C", "D", "G", "H", "K", "O"],
    #       Stepped offset bar (upward step variant): O=overall width, A=left tail,
    #       B=left vert leg, H=step height, K=step horiz width, C=diagonal up,
    #       D=long horiz span, G=right vert drop.
    #       Same dims as type 29 but step direction is inverted (up vs down).
    "32": ["B", "C", "D", "K"],
    #       U-channel with angled legs and hooked tops: B=left angled leg,
    #       C=bottom horizontal span, D=right angled leg,
    #       K=horizontal hook/offset at top of each leg (two K's, same dim both sides).
    #       NO G column. NO A column.
                                       #   B=F (outer legs), C=E (inner legs),
                                       #   D=body span
}


# Type 0 is a custom detail, so its fixed dimensions live with the type rather
# than as literals in whichever rule emits it. Only A (the vertical leg) is
# live; these three are printed on the detail because the sheet fixes them.
#
# NOTE (2026-09-05): the drawing dimensions the offset as 2", while the value
# carried here is 1 1/2" -- the number the barlist has always used. Left as it
# is pending confirmation, since changing it moves the stock length.
BEND_TYPE_0_FIXED_IN: dict[str, float] = {
    "B": 6.0,     # top run out to the curb face
    "C": 1.5,     # offset / crank        (detail draws 2")
    "D": 6.0,     # diagonal return leg
}


# Human-readable descriptions
BEND_TYPE_DESC: dict[str, str] = {
    "1":  "Straight bar with hooks both ends (A, B, G, J)",
    "2":  "U-bar open top (A, B, G)",
    "3":  "Complex stirrup 10-dim (A–H, J, O)",
    "4":  "Complex stirrup 9-dim (A–H, O)",
    "5":  "Complex shape (A, B, C, D, J, H, G, O)",
    "6":  "Complex shape (A, B, C, D, G, H, O)",
    "7":  "Complex multi-segment (A, C, D, E, H, G, two K, J, O)",
    "8":  "Straight bar angled end hooks (A, B, G)",
    "9":  "Curved/arc bar (B, O, R, H)",
    "10": "D-shape half-circle hoop (A, B, C, R, O)",
    "11": "L/hook bar (A, B, C, D, R, J, O) — NO G column",
    "12": "Angled/tapered bar with hook end (A, B, C, D, E, K, H, J) — NO G column",
    "13": "2-leg 90° L-bend with hook foot (B, C, D, K, O, R) — B=long sloped leg up battered stem, C=90° hook foot into footing (1'-3\" fixed for R=9\"), D=horizontal reach of the foot (retaining wall shop sheets), K=batter offset at top of bar (height-dependent), O=overall out-to-out cut length, R=9\" inside bend radius",
    "0":  "Custom detail (G-inlet curb splice dowel) — A is the live vertical "
          "leg; the 2\" cover, 2\" offset and 6\" diagonal are fixed on the sheet",
    "0B": "Custom detail (G-inlet curb splice dowel, curved curb face) — same "
          "bar as type 0 against the other curb profile",
    "14": "Trapezoidal bar angled sides (A, B, C, D, E, O, two H) — O=overall, C=bottom, B/D=diagonals, A/E=top legs, H=bottom tails",
    "16": "Stepped angled bar with foot (A, B, C, D, E, K, H) — NO G column",
    "17": "Square U / right-angle bar (B, C, D) — B, D=legs, C=body; an L leaves D blank (C=long leg, B=short leg) — NO A, NO G column",
    "18": "Hook-end L-bar (A, B, C, J) — A=hook height, J=hook detail, B=body, C=drop — NO G column",
    "19": "Double-stepped diagonal bar (B, C, D, two K, O) — O=overall, B/D=angled legs, C=middle horiz, K=step width each side — NO G column",
    "20": "Z/offset bar with angled body (B, C, D) — B=top vert, C=diagonal body, D=bottom drop — NO G column",
    "21": "Hook-end straight bar (A, B, C, J) — A=hook loop, J=hook detail, B=short horiz at base, C=long body — NO G column",
    "22": "Complex S-curve bar hooks both ends (A, B, C, D, E, F, G, H, J, K) — K=H₂ hook radius; O=overall in notes",
    "23": "S-curve bar one hook end (A, B, C, D, E, F, G, H, K, O) — K=H₂ S-curve height; O=overall",
    "24": "Hook-both-ends straight bar rounded loops (A, B, G, J) — A=left loop, J=left detail, B=body, G=right hook",
    "25": "3D trapezoidal/pyramidal bar isometric (B, C, D, E, F) — D=top width, C/E=heights, B=diagonal, F=foot — NO G column",
    "26": "Standee U-bar chair isometric (B, C, D, E, F) — B=left foot, C=left leg, D=top, E=right leg, F=right foot — NO G column",
    "S1": "U-bar with angled hooked ends (A, B, C, D, G, H) — H=left hook height, A=left angled leg, B=left vert, C=bottom span, D=right vert, G=right angled leg",
    "S2": "U-bar squared left corner stepped right end (A, B, C, D, G, H) — H=hook height, A=left inner diag, B=left vert 90°, C=bottom span, D=right vert w/shoulder, G=right hook",
    "S3": "Closed rect hoop angled hooks both top corners (A, B, C, D, G, H) — H=hook height, A=left top angled hook, B=left vert, C=bottom span, D=right vert, G=right top angled hook",
    "S4": "U-bar top legs turned outward 90° (A, B, C, D, G) — A=left top horiz outward, B=left vert, C=bottom span, D=right vert, G=right top horiz outward — NO H",
    "S5": "U-bar top legs turned inward 90° bracket shape (A, B, C, D, G) — A=left top horiz inward, B=left vert, C=bottom span, D=right vert, G=right top horiz inward — NO H",
    "S6": "Closed rect hoop open top ends stirrup (A, B, C, D, G) — A=left top leg, B=left vert, C=bottom span, D=right vert, G=right top leg — NO H",
    "S7": "U-bar loop left end small hook right (A, B, C, D, G, J) — A=left loop, B=left vert, C=bottom span, D=right vert, J=right hook width, G=right hook tail — NO H",
    "S8": "U-bar full loops both ends (A, B, C, D, G, J) — A=left loop, B=left vert, C=bottom span, D=right vert, J=right hook width, G=right hook tail — NO H",
    "S9": "U-bar full rounded loops both top ends no J (A, B, C, D, G) — A=left loop, B=left vert, C=bottom span, D=right vert, G=right loop — NO H NO J",
    "S10": "U-bar inner top O dimension with outward legs (A, O, G, H) — A=left top leg, O=inner top width, G=right top leg, H=height — minimal dims",
    "S11": "U-bar inner top O dimension with flat outward legs (A, O, G, H) — A=left top leg outward, O=inner top gap, G=right top leg outward, H=height — similar to S10 flatter top",
    "S12": "Double rectangular figure-8 hoop two connected hoops (A, B, C, D, E, F, G) — B=left top, C=left hook, D=bottom span, E=right hook, F=right top, A/G=inner dividers",
    "T1": "Closed rect hoop diagonal clipped corner (A, B, C, D, E, G) — B=top, C=left, D=bottom, E=right, G=inner top width, A=diagonal cut length",
    "T2": "Closed rect hoop small hook tab top-right (A, B, C, D, E, G) — B=top, G=inner top short, A=right hook tail, C=left, D=bottom, E=right",
    "SPI": "Continuous spiral (A, B, C, D, E, J) — A=height, B=OD, C=pitch, D=turns top, E=turns bottom, J=total turns",
    "T3": "Circular ring hoop with lap splice (A, G, K, O) — O=diameter, G=inner hook, A=hook detail, K=lap length",
    "T4": "Diamond/rhombus hoop 135° max bend (A, B, C, D, E, G, H, K) — K=overall width, H=overall height, B/C/D/E=sides, G=inner width, A=inner diagonal",
    "T5": "Straight bar loop left L-hook right (A, B, G, J) — A=left loop height, J=left hook detail, B=long horiz body, G=right L-hook drop",
    "T6": "Closed rect hoop two top tabs internal cross dims (A, B, C, D, E, G, H) — A=left top tab, E=right top tab, B=left, D=right, C=bottom, G=internal width, H=internal height",
    "T7": "Trapezoidal hoop diagonal cut with extension tab (A, B, C, D, E, G, K) — E=top short, K=right tab, G=left hook, A=left upper, B=left, C=bottom, D=right angled",
    "T8": "Trapezoidal hoop diagonal cut extension tab and internal dims (A, B, C, D, E, G, H, K) — like T7 plus G=internal width, H=internal height",
    "27": "S-bar standee 4-bend symmetric (B, C, D, E, F) — B=F outer legs, C=E inner legs, D=body span — NO G column",
    "29": "Stepped offset bar (A, B, C, D, G, H, K, O) — O=overall, A=left tail, B=upper horiz, H=step height, K=step width, C=transition, D=lower horiz, G=right leg",
    "30": "Double-angled offset bar (B, C, D, H, K, O) — O=overall, B=left leg, H=center step, C=lower-left diag, D=right section, K=bottom tail — NO G column",
    "31": "W-shape double-valley bar (B, C, D, E, F, H, K) — H/K=vert legs, B/F=upper horiz, C/E=diagonals, D=bottom span — NO G column",
    "32": "U-channel angled legs with hooked tops (B, C, D, two K) — B/D=angled legs, C=bottom span, K=hook offset each side — NO G column",
    "33": "Stepped offset bar upward step (A, B, C, D, G, H, K, O) — same dims as type 29, step goes up; O=overall, A=left tail, B=vert, H/K=step, C=diag, D=horiz, G=right drop",
}


def dims_for(bend_type: str) -> list[str]:
    """Return the list of valid dimension letters for a bend type."""
    return BEND_TYPE_DIMS.get(str(bend_type), [])


def validate_bar_dims(bend_type: str, **leg_kwargs) -> list[str]:
    """
    Check that only valid dimension columns are non-None for a given bend type.
    Returns list of warning strings (empty = OK).

    leg_kwargs: a=val, b=val, c=val, d=val, g=val
    """
    letter_map = {"a": "A", "b": "B", "c": "C", "d": "D", "g": "G"}
    valid = set(dims_for(bend_type))
    warnings = []
    for key, val in leg_kwargs.items():
        letter = letter_map.get(key.lower(), key.upper())
        if val is not None and letter not in valid:
            warnings.append(
                f"Type {bend_type}: column {letter}={val} not in valid dims {sorted(valid)}"
            )
    return warnings


# ---------------------------------------------------------------------------
# Bend-dimension gate (lives upstream in RebarGenerator; vendored copies inherit it)
# ---------------------------------------------------------------------------
# Full BarRow leg attribute → bend-chart letter mapping.
# BarRow stores A,B,C,D,E,F,G,H,J,K,O,R as explicit columns. H joined on
# 2026-11-10 (Dane asked for H and K on the Type 16 Z-bar).
BARROW_LEG_LETTERS: dict[str, str] = {
    "leg_a_in": "A",
    "leg_b_in": "B",
    "leg_c_in": "C",
    "leg_d_in": "D",
    "leg_e_in": "E",
    "leg_f_in": "F",
    "leg_g_in": "G",
    "leg_o_in": "O",
    "leg_k_in": "K",
    "leg_h_in": "H",
    "leg_j_in": "J",
    "leg_r_in": "R",
}


def validate_bar_row_dims(bend_type: str, populated: dict[str, Any]) -> list[str]:
    """
    Validate that only dimension columns valid for ``bend_type`` carry a value.

    This is the full-column counterpart to ``validate_bar_dims``: it accepts a
    dict keyed by BarRow leg attribute names (``leg_a_in`` … ``leg_r_in``) and
    flags any column that holds a value but is NOT in this bend type's chart.
    A value in an invalid column means a dimension was written to the wrong slot
    for the shape — a silent, high-cost error for the shop.

    Args:
        bend_type: Caltrans/CRSI bend type number or shop designation
                   (e.g. "2", "11", "S1", "T14"). Matched case-insensitively.
        populated: mapping of BarRow leg attribute name → value (None = empty).

    Returns:
        List of human-readable warning strings (empty list = clean).

    Guardrails:
    - Unknown / blank bend type (no chart entry) → returns ``[]``. The gate only
      validates shapes it has a chart for; whether a blank type itself warrants
      review is the caller's decision.
    - H is never flagged (BarRow has no leg_h_in column).
    """
    bt = str(bend_type or "").strip()
    if not bt:
        return []
    # Match digit types as-is; letter-prefixed shop types case-insensitively.
    valid = set(dims_for(bt)) or set(dims_for(bt.upper()))
    if not valid:
        return []  # unknown type — cannot validate columns, do not block
    warnings: list[str] = []
    for attr, val in populated.items():
        letter = BARROW_LEG_LETTERS.get(attr)
        if letter is None or val is None:
            continue
        if letter not in valid:
            warnings.append(
                f"col {letter}={val} invalid for bend type {bt} "
                f"(valid: {','.join(sorted(valid))})"
            )
    return warnings


# ---------------------------------------------------------------------------
# Type 17 relabel (Dane Rios, 2026-10-23)
# ---------------------------------------------------------------------------
# Rules still build right-angle bars as type 1 (A, B) and U-bars as type 2
# (A, B, G). Dane's barlists call them differently:
#   * L / right-angle bar          -> type 17, C = long leg, B = short leg,
#                                     D blank   (G Inlet 302: B 1'-0", C 7'-3")
#   * U-bar, tails >= 1'-0"        -> type 17, B and D = tails, C = body
#                                     (G Inlet 400: B 1'-0", C 2'-6", D 1'-0")
#   * U-bar, tails <  1'-0"        -> stays type 2 (A, B, G)
# Out of scope on purpose: L-bars typed 8 (hooked mat bars, junction
# right-angle bars, and the G2 family, whose blank type prints as 8). Dane's
# note moves type 1, so those wait on his call rather than a guess here.
# Only the labels move. The bends are the same 90-degree bends, so the cut
# length, the bend deduction and the weight do not change.

TYPE17_MIN_TAIL_IN = 12.0
_EPS = 1e-6


def _is_l_type1(bar) -> bool:
    """A two-leg right-angle bar still labelled the old way.

    Shape "L" with exactly the A and B legs. Type 1 is what the rules write;
    one draft rule writes its L as type 2, which is the same bar. A hooked bar
    (J or G populated, e.g. box culvert a-bars, the "Hook" e-bar) is a real
    type 1 and is left alone.

    An L written with no bend type is the same right angle (owner 2026-11-20:
    it printed blank, and the app's chart default for it was Type 8, which
    Dane ruled out on 2026-11-10). It relabels to 17 like the rest. An L
    written as Type 8 on purpose (the box culvert field-bent b-bar) is not.
    """
    return (
        (bar.shape or "").strip() == "L"
        and str(bar.bend_type or "").strip() in ("", "1", "2")
        and bar.leg_a_in is not None and bar.leg_b_in is not None
        and bar.leg_c_in is None and bar.leg_d_in is None
        and bar.leg_g_in is None and bar.leg_j_in is None
    )


def _is_long_tail_u(bar) -> bool:
    """A type 2 U-bar whose two tails (A and G) are both 1'-0" or longer.

    A U with no bend type prints as type 2 (the shape default), so it counts.
    """
    bt = str(bar.bend_type or "").strip()
    return (
        (bt == "2" or (not bt and (bar.shape or "").strip() == "U"))
        and bar.leg_a_in is not None and bar.leg_b_in is not None
        and bar.leg_g_in is not None
        and bar.leg_c_in is None and bar.leg_d_in is None and bar.leg_j_in is None
        and min(bar.leg_a_in, bar.leg_g_in) >= TYPE17_MIN_TAIL_IN - _EPS
    )


# Rules whose bars keep their bend type even when the shape would otherwise
# be relabelled to 17 (decisions recorded 2026-10-30):
#   rule_cage_rack_braces  -- the circular-cage (G06) rack brace stays type 2.
#   rule_rect_cage_braces  -- the rectangular-cage rack brace is the same
#                             shop item; kept on type 2 (production behaviour)
#                             until Dane says otherwise.
KEEP_BEND_TYPE_RULES = frozenset({"rule_cage_rack_braces", "rule_rect_cage_braces"})


TYPE17_FORM_UNKNOWN = "bend type 17 form unknown"


def type17_missing_letters(shape: str | None, populated: dict[str, Any]) -> list[str]:
    """Required-letter check for Dane's type 17 (2026-10-23 convention).

    Type 17 carries two layouts and only the bar shape tells them apart:
    an L uses B = short leg, C = long leg with D intentionally blank; a U uses
    B / D = tails and C = body. So D is required only on a U-shaped 17, and
    B and C on either; an L-shaped 17 must also leave D blank (owner
    convention 2026-11-06). Any other shape (blank, "Str", "Hook", a gold row
    with no Shape) names neither form: it is flagged ``TYPE17_FORM_UNKNOWN`` for
    review (owner 2026-11-06), and the form is never inferred from whether D is
    filled. B and C, required by both forms, are still checked; D is not judged.
    Returns warnings (flag only).
    """
    sh = (shape or "").strip()
    out: list[str] = []
    if sh == "L":
        required = ("B", "C")
    elif sh == "U":
        required = ("B", "C", "D")
    else:
        required = ("B", "C")
        out.append(f"{TYPE17_FORM_UNKNOWN}: shape {sh or '(blank)'!r} is neither L nor U; "
                   "review which form this bar is")
    # Callers key legs by BarRow attribute ("leg_b_in") or by letter ("B"); read both.
    legs = {BARROW_LEG_LETTERS.get(a, a): v for a, v in populated.items()
            if v is not None and (a in BARROW_LEG_LETTERS or a in BARROW_LEG_LETTERS.values())}
    missing = [L for L in required if L not in legs]
    if missing:
        who = f"{sh}-bar" if sh in ("L", "U") else "bar"
        return out + [f"bend type 17 {who} missing required col {','.join(missing)}"]
    if sh == "L":
        # An L has two legs: D stays blank (owner convention 2026-11-06). A D on
        # an L-shaped 17 is flagged, never dropped or moved.
        if "D" in legs:
            out.append(f"bend type 17 L-bar must leave D blank (D={legs['D']})")
        # B = short leg, C = long leg (Dane 2026-10-23): a swapped pair is flagged,
        # never corrected. A U has no confirmed ordering (a body may be shorter).
        try:
            if float(legs["B"]) > float(legs["C"]):
                out.append(f"bend type 17 L-bar: B={legs['B']} (short leg) exceeds C={legs['C']} (long leg)")
        except (TypeError, ValueError):
            out.append(f"bend type 17 L-bar: B={legs['B']} / C={legs['C']} not numeric")
    return out


def to_dane_bend_type(bar) -> bool:
    """Relabel *bar* in place to Dane's 2026-10-23 bend types.

    Returns True when the bar was relabelled. Idempotent: a bar already on
    type 17, or one that matches neither pattern, is left exactly as it is.
    Length, quantity and shape are never touched. Bars from
    KEEP_BEND_TYPE_RULES are never relabelled.
    """
    if (getattr(bar, "source_rule", "") or "") in KEEP_BEND_TYPE_RULES:
        return False
    if _is_l_type1(bar):
        a, b = float(bar.leg_a_in), float(bar.leg_b_in)
        # Type 17 orders the legs by length (B short, C long), which loses which
        # leg the rule meant as the foot, the deck leg or the return. Drawings
        # need that, so the rule's order is kept on the bar for them. It is a
        # plain attribute, not a dataclass field: barlists, exports and the
        # approval digests (dataclasses.asdict) never see it.
        bar._l_as_written = (a, b)
        bar.bend_type = "17"
        bar.leg_a_in = None
        bar.leg_b_in = min(a, b)      # short leg
        bar.leg_c_in = max(a, b)      # long leg
        return True
    if _is_long_tail_u(bar):
        a, b, g = float(bar.leg_a_in), float(bar.leg_b_in), float(bar.leg_g_in)
        bar.bend_type = "17"
        bar.leg_a_in = None
        bar.leg_g_in = None
        bar.leg_b_in = a              # first tail
        bar.leg_c_in = b              # body
        bar.leg_d_in = g              # second tail
        return True
    return False


def u_bar_legs(bar) -> tuple[float | None, float | None, float | None]:
    """(tail, body, tail) of a U-bar, whichever way it is labelled.

    Type 17 carries them as B, C, D; type 2 (and the older shapes) as A, B, G.
    For drawing code, so a relabel cannot move a leg on a diagram.
    """
    if str(bar.bend_type or "").strip() == "17":
        return bar.leg_b_in, bar.leg_c_in, bar.leg_d_in
    return bar.leg_a_in, bar.leg_b_in, bar.leg_g_in


def l_legs_as_written(bar) -> tuple[float | None, float | None]:
    """(A, B) of a right-angle bar in the order its rule wrote them.

    For drawing code that needs a leg's role (foot and body, deck leg and wall
    leg, main leg and return) rather than which is longer. A bar relabelled to
    type 17 carries its rule's order; any other L reads A and B as written.
    """
    kept = getattr(bar, "_l_as_written", None)
    if kept is not None:
        return kept
    return bar.leg_a_in, bar.leg_b_in


def l_bar_legs(bar) -> tuple[float | None, float | None]:
    """(long leg, short leg) of a right-angle bar, whichever way it is labelled.

    Type 17 carries them as C (long) and B (short); the older type 1 / type 2
    L carried them as A and B in whatever order the rule wrote them.
    """
    if str(bar.bend_type or "").strip() == "17":
        return bar.leg_c_in, bar.leg_b_in
    a, b = bar.leg_a_in, bar.leg_b_in
    if a is None or b is None:
        return a, b
    return max(a, b), min(a, b)


# ---------------------------------------------------------------------------
# Review flags for U-bars the type 17 relabel deliberately leaves alone
# (2026-10-24). Flags only: no bend type, letter, length or quantity moves.
# ---------------------------------------------------------------------------

MIXED_TAIL_REVIEW = (
    "U-bar tails straddle 1'-0\" (one under, one at or over): kept as bend "
    "type 2 -- type 17 needs both tails 1'-0\" or longer; confirm the bend type")

_ABC_U_REVIEW = (
    "U-bar second tail is written in column C (type 2 charts A, B, G), so the "
    "type 17 relabel does not apply{length_note} -- confirm the representation "
    "before it is relabelled")


def _u_type(bar) -> bool:
    bt = str(bar.bend_type or "").strip()
    return bt == "2" or (not bt and (bar.shape or "").strip() == "U")


def dane_bend_type_review(bar) -> str | None:
    """The review reason for a U-bar the type 17 relabel leaves alone, or None.

    * Mixed tails: a type 2 U (A, B, G) with one tail under 1'-0" and the other
      at or over it. Dane's 10-23 note covers both-long (17) and both-short (2)
      only, so this stays type 2 and is flagged rather than guessed.
    * A/B/C U: a U whose second tail sits in C instead of G (the G Inlet G4/G6
      wall horizontals). Same bar shape as the relabelled G1/G3/G5 bars, but
      the representation -- and, where it applies, the cut length convention --
      differs, so it is flagged rather than relabelled.
    """
    if not _u_type(bar):
        return None
    a, b, c, g = bar.leg_a_in, bar.leg_b_in, bar.leg_c_in, bar.leg_g_in
    if bar.leg_d_in is not None or bar.leg_j_in is not None:
        return None
    if a is not None and b is not None and g is not None and c is None:
        lo, hi = min(a, g), max(a, g)
        if lo < TYPE17_MIN_TAIL_IN - _EPS <= hi:
            return MIXED_TAIL_REVIEW
        return None
    if a is not None and b is not None and c is not None and g is None:
        note = ""
        if bar.length_in is not None and abs(float(bar.length_in) - (a + b + c)) < 0.01:
            note = ("; its cut length is the out-to-out leg sum with no bend "
                    "deduction, unlike the deducted type 17 U-bars")
        return _ABC_U_REVIEW.format(length_note=note)
    return None


# ---------------------------------------------------------------------------
# Bend types Dane's 2026-12-06 "North Star" note leaves open (flags only).
#
# Dane: train from the bending chart, which bend each structure takes; retaining
# wall vertical steel "typically requires a right-angle bend, such as a Type 11
# bend or a Type 17 configuration with only one leg, depending on the design".
# He did not say which design takes which, so these rows keep what they print
# today and carry a review reason. No bend type, letter, length or quantity
# moves here. Keyed by (source_rule, the rule's own mark), read before the
# numeric marks are assigned.
# ---------------------------------------------------------------------------

_RW_C_BAR_13 = (
    "retaining wall back-face c-bar written Type 13 (detailer's B3-1A c-bar "
    "drawing); Dane 12-06: RW verticals take a right angle, Type 11 or a "
    "one-leg 17 depending on the design -- confirm which this wall takes")

_RW_C_BAR_STRAIGHT = (
    "retaining wall c-bar prints straight; Dane 12-06: RW verticals take a "
    "right angle, Type 11 or a one-leg 17 depending on the design -- bend not "
    "modelled, confirm against his B3-1B barlist")

_RW_FOOTING_HOOK = (
    "notes call an 18\" hook but the row prints straight (no bend type) -- "
    "confirm the bend against Dane's B3-1B barlist")

_BOX_B_TYPE8 = (
    "field-bent b-bar prints bend type 8; Dane 11-10: a right angle is never "
    "type 8 -- confirm how this bar is called (open question N5)")

NORTH_STAR_BEND_REVIEW: dict[tuple[str, str], str] = {
    # Retaining Wall Type 1, case 1 (B3-1A shop-sheet model)
    ("rule_ct_rw_sheet_wall", "CW1"): _RW_C_BAR_13,
    # Retaining Wall Type 1, cases 2 and 3 (B3-1B / B3-1C table model)
    ("rule_ct_rw_stem_vert", "CW1"): _RW_C_BAR_STRAIGHT,
    ("rule_ct_rw_stem_vert", "CW1S"): _RW_C_BAR_STRAIGHT,
    ("rule_ct_rw_toe_heel", "CW4"): _RW_FOOTING_HOOK,
    ("rule_ct_rw_toe_heel", "CW4T"): _RW_FOOTING_HOOK,
    ("rule_ct_rw_toe_heel", "D"): _RW_FOOTING_HOOK,
    # Box Culvert Wingwall A/B/C: the stem is RW Type 1 (D84 Note 1)
    ("rule_ww_abc_verticals", "WV2"): _RW_C_BAR_13,
}


def north_star_bend_review(bar) -> str | None:
    """The open bend-type question for *bar* from Dane's 12-06 note, or None.

    Call before numeric marks replace the rule's own mark. The box culvert
    b-bar is flagged only in its field-bent form, the one that prints type 8.
    """
    rule = (getattr(bar, "source_rule", "") or "").strip()
    mark = (getattr(bar, "rule_mark", "") or getattr(bar, "mark", "") or "").strip()
    reason = NORTH_STAR_BEND_REVIEW.get((rule, mark))
    if reason:
        return reason
    if rule == "rule_bc_b_bars" and str(bar.bend_type or "").strip() == "8":
        return _BOX_B_TYPE8
    return None
