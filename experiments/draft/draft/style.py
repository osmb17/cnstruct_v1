"""
The single stylesheet for the experimental renderer.

Every weight, size and offset on a drawing lives here. The rule that makes the
drawings look like one system is the split below:

    MODEL space  scales with the structure   (concrete, bar centrelines)
    PAPER space  never scales                (text, arrowheads, dots, offsets)

Paper quantities are millimetres on the finished sheet. A 3'-0" headwall and a
30'-0" one get the same 2.2 mm dimension text and the same 0.85 mm bar dot,
which is the whole reason a set of drawings reads as a set.
"""
from __future__ import annotations

import math

# ── The sheet ───────────────────────────────────────────────────────────────
# Fixed, for every structure. A4 landscape. The structure is fitted to a snapped
# engineering scale and then CENTRED in the drawing region; it never resizes the
# sheet, and it is never distorted to fill it.
SHEET_W = 297.0
SHEET_H = 210.0
BORDER  = 8.0            # sheet border inset
TITLE_H = 16.0           # title block strip along the bottom

# Where concrete may go. What is left over is annotation space, and because the
# region is fixed, the tag columns and dimension lanes land in the same place on
# every sheet.
# Sized so that even a drawing that FILLS the region still leaves both
# dimension lanes (19 mm) and a tag column clear. At the first elevation the
# region was 165 wide, the wall filled it, and the H1 lane landed straight on
# top of the left-hand bar marks.
REGION_X = 78.0
REGION_Y = 26.0
REGION_W = 141.0
REGION_H = 142.0

# ── Stroke hierarchy (mm on paper) ──────────────────────────────────────────
# Taken off the D89A traced reference: the concrete outline is the heaviest line
# on the sheet, rebar is thin, annotation thinner again. Dimension and extension
# lines share one weight, as drafting convention has them.
W_CONCRETE   = 0.60      # outline of poured concrete
W_CONCRETE_2 = 0.30      # interior / hidden concrete edges
W_CONSTR     = 0.20      # construction lines (const jt, design line)
W_REBAR      = 0.32      # bar centrelines
# One extra weight, and only because D89A itself uses it: on the
# Reinforcement Modification detail the added steel around the opening is
# drawn heavier than the wall grid behind it. Without that the diamond
# disappears into the mesh, and the diamond is the point of the view.
W_REBAR_ADD  = 0.50      # Note 4 additional reinforcement
W_DIM        = 0.15      # dimension AND extension lines
W_LEADER     = 0.18      # bar-mark leaders
W_HATCH      = 0.13      # earth hatching
W_BORDER     = 0.50      # sheet border and title block

# ── Text (mm, emitted as font-size) ─────────────────────────────────────────
T_DIM    = 2.20
T_MARK   = 2.55
T_NOTE   = 2.05
T_TITLE  = 3.60
T_SUB    = 2.30
FONT     = "Helvetica Neue, Helvetica, Arial, sans-serif"

# ── Annotation graphics (mm) ────────────────────────────────────────────────
ARROW_LEN    = 2.20      # dimension / leader arrowhead length
ARROW_HALF   = 0.38      # half-width at the base
DOT_R        = 0.85      # bar cross-section dot radius
DOT_HALO     = 0.55      # white ring so a dot occludes the bar behind it
EXT_GAP      = 1.20      # air between the object and the start of its ext line
EXT_OVER     = 1.60      # ext line overshoot past the dimension line
DIM_TEXT_GAP = 0.90      # text baseline off its dimension line
DIM_OFF_1    = 11.0      # first dimension lane, off the geometry
DIM_OFF_2    = 19.0      # second lane (overall chains)
TIGHT_ARROW  = 5.0       # a span shorter than this gets arrows OUTSIDE it

# ── Leaders ─────────────────────────────────────────────────────────────────
LEADER_STUB  = 4.20      # horizontal shoulder the mark text sits on
LEADER_ANGLE = math.radians(30.0)   # nominal slope of the angled run
LEADER_TAN   = math.tan(LEADER_ANGLE)
LEADER_RISE_MAX = 14.0   # cap, so a margin leader cannot fling its tag away
TAG_MIN_SEP  = 5.60      # minimum vertical pitch between two stacked marks
TAG_L_X      = 54.0      # left tag column: text ends here
TAG_R_X      = 243.0     # right tag column: text starts here
VOID_MIN_MM  = 40.0      # a void this wide can hold marks; narrower falls back
VOID_INSET   = 9.0       # inches into the void before the tag text starts

# ── Earth ───────────────────────────────────────────────────────────────────
GROUND_BELOW_TOP = 12.0  # ground line, inches below top of wall (D89 1'-0" Min)
HATCH_BAND   = 4.4       # mm of hatching under the ground line, and no more
HATCH_PITCH  = 4.0       # mm between ticks

# ── Ink ─────────────────────────────────────────────────────────────────────
INK      = "#111111"
DIM_INK  = "#111111"
HATCH    = "#8a8a8a"
RULE     = "#111111"
DEBUG    = "#c81e78"
REBAR    = "#111111"

# ── Engineering scales, largest first ───────────────────────────────────────
SCALES: list[tuple[int, str]] = [
    (4,  '3" = 1\'-0"'),
    (8,  '1 1/2" = 1\'-0"'),
    (12, '1" = 1\'-0"'),
    (16, '3/4" = 1\'-0"'),
    (24, '1/2" = 1\'-0"'),
    (32, '3/8" = 1\'-0"'),
    (48, '1/4" = 1\'-0"'),
    (64, '3/16" = 1\'-0"'),
    (96, '1/8" = 1\'-0"'),
]


def pick_scale(world_w_in: float, world_h_in: float,
               box_w_mm: float, box_h_mm: float) -> tuple[float, str]:
    """Largest snapped engineering scale that fits. Returns (mm_per_inch, label)."""
    for denom, label in SCALES:
        mm_per_in = 25.4 / denom
        if world_w_in * mm_per_in <= box_w_mm and world_h_in * mm_per_in <= box_h_mm:
            return mm_per_in, label
    denom, label = SCALES[-1]
    return 25.4 / denom, label
