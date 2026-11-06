"""Template: Junction Structure (v6.0) — Caltrans D91A/D91B CIP junction structure.

Standard mode: structural parameters (ts/t/bs/bar sizes/spacings/B) are looked up from
the D91B table based on Span, Hb, and Max Earth Cover.

Custom mode (use_custom_params=yes): user overrides all structural parameters directly.
Use for engineered structures outside D91B table range (e.g. Piru Canyon — span=15ft,
t=18", #8 bars) or any structure where the engineer specifies params directly.
"""

from __future__ import annotations

from vistadetail.engine.schema import InputField, Params
from vistadetail.engine.templates.base import BaseTemplate

# Standard pipe sizes (in) — extended to cover large-diameter RCP
_PIPE_SIZES = [
    "18", "24", "30", "36", "42", "48",
    "54", "60", "66", "72", "78", "84",
    "90", "96", "108", "120", "144", "168", "180",
]

_BAR_SIZES    = ["#4", "#5", "#6", "#7", "#8", "#9", "#10", "#11"]
_SPACINGS     = ["4", "5", "6", "7", "8", "9", "10", "12"]
_THICKNESSES  = [
    "6", "7", "8", "9", "10", "11", "12", "13",
    "14", "15", "16", "17", "18", "20", "22", "24",
]
_B_DIMS = [
    "24", "27", "28", "29", "30", "31", "32", "33", "34", "35",
    "36", "38", "40", "42", "44", "48", "50", "54", "58", "60",
]


# Barlist order, bottom of the structure to the top (Dane, 2026-09-14 markup of
# the junction barlist: "invert -> walls -> roof, organize barlist to be all
# items from bottom to top"). His hand numbers on that sheet fix the sequence of
# these ten families: S405 invert 'a', S406 invert long., S407 wall 'e' verts,
# S408 wall horiz (his wall section), S409 roof 'a', S410 roof inner long.,
# S411 roof outer long.; each 'a' U-bar stays beside its straight bar and the
# 'b' verts beside the 'e' verts. His sheet does NOT place the opening, manhole,
# lateral, standee or spreader rows, so they keep their rule order after the
# roof. See docs/junction_correction_audit_2026-09-13.md.
_BOTTOM_TO_TOP = (
    "JA2S", "JA2U", "JD1",           # invert: 'a' straight, 'a' U, long. EF
    "JE1", "JB1", "JC1",             # walls: 'e' verts, 'b' verts, horizontals
    "JA1S", "JA1U", "JL1", "JL2",    # roof: 'a' straight, 'a' U, inner/outer long.
)


class JunctionStructureTemplate(BaseTemplate):

    def __init__(self):
        super().__init__()
        self.name = "Junction Structure"
        self.version = "6.0"
        self.description = (
            "Caltrans 2025 Standard Plan D91A/D91B — CIP Reinforced Concrete "
            "Junction Structure. Standard mode: wall/slab thicknesses and bar data from "
            "D91B table (Hb 5'-6\" to 12', Span 4'–12'). Custom mode: enter structural "
            "parameters directly for engineered structures outside D91B range."
        )

        self.inputs = [
            # ── Pipe geometry ──────────────────────────────────────────────────
            InputField("d1_in", int, label="D1 — Inlet Diameter (in)",
                       choices=_PIPE_SIZES, default="36",
                       group="Pipe Geometry",
                       hint="Diameter of the inlet (upper) pipe"),
            InputField("d2_in", int, label="D2 — Outlet Diameter (in)",
                       choices=_PIPE_SIZES, default="48",
                       group="Pipe Geometry",
                       hint="Diameter of the outlet (lower) pipe"),

            # ── Box geometry ───────────────────────────────────────────────────
            InputField("span_ft", float, label="Inside Span (ft)",
                       min=4.0, max=20.0, default=5.0,
                       group="Box Geometry",
                       hint="Clear inside span. D91B standard range: 4'–12'. Custom mode allows up to 20'."),
            InputField("length_ft", float, label="Length (ft)",
                       min=3.0, max=30.0, default=6.0,
                       group="Box Geometry",
                       hint="Inside plan length perpendicular to Span. D91A Note 8 sets a "
                            "6'-0\" minimum; shorter lengths are allowed here and warned about, "
                            "not blocked."),
            InputField("hb_ft", float, label="Height HB (ft)",
                       min=4.0, max=20.0, default=5.5,
                       group="Box Geometry",
                       hint="Inside height from floor to top slab soffit. HB is 5'-6\" minimum "
                            "(D91B standard range 5'-6\" to 12'). "
                            "For tapered structures, enter the minimum height."),

            # ── Loading ────────────────────────────────────────────────────────
            InputField("max_earth_cover_ft", int, label="Max Earth Cover (ft)",
                       choices=["10", "20"], default="10",
                       group="Loading",
                       hint="Maximum earth cover over top slab — governs D91B table row (10 or 20 ft)"),

            # ── Openings ───────────────────────────────────────────────────────
            InputField("has_manhole", str, label="Manhole",
                       choices=["yes", "no"], default="yes",
                       group="Openings",
                       hint="Include manhole in top slab (adds circular hoops and extra bars)"),
            InputField("side_pipe_dia_in", str, label="Side Pipe Diameter",
                       choices=["None"] + _PIPE_SIZES, default="None",
                       group="Openings",
                       hint="Diameter of pipe entering through side wall, or 'None' if no side pipe"),
            # D91B note: "When C is specified, the Contractor may, at his
            # option, bring the lateral pipe directly into the wall for use as
            # an inside form. A collar conforming with the wall thickness and
            # reinforcement as shown in section B-B shall be poured around the
            # pipe. When C is not specified, bring the lateral pipe directly
            # into the wall of the structure."
            #
            # So C is specified on the project plans, not tabulated: D91B
            # tabulates only DIMENSION "B". Blank is a real, meaningful value
            # here — it means "not specified" and selects the other detail —
            # so this stays optional rather than taking a default.
            # Section C-C dimensions the lateral opening off the flow line, and
            # Section B-B sizes the collar from PIPE OD (9 1/2" each side,
            # 10" above and below). Neither can be placed without knowing how
            # far the flow line sits below the deck, so the stirrup and collar
            # rules are blocked on this field existing (Waldo, 2026-09-05;
            # docs/junction_dane_review.md section 2).
            #
            # Optional, and consumed by no rule yet: entering it changes no
            # barlist today. It is here so a job can record the measurement now
            # and so the lateral rules have somewhere to read it from.
            InputField("lateral_fl_below_deck_in", float,
                       label="Lateral Flow Line Below Deck (in)",
                       default="", optional=True, min=0.0,
                       group="Openings",
                       hint="Top of deck down to the lateral pipe flow line, "
                            "off the project plans. Records the lateral's "
                            "height; the stirrup and collar bars that use it "
                            "are not modelled yet"),
            InputField("lateral_offset_c_in", float, label="C — Lateral Offset (in)",
                       default="", optional=True, min=0.0,
                       group="Openings",
                       hint="Optional, from the project plans (D91B does not "
                            "tabulate it). Leave blank if C is not specified: "
                            "the lateral then goes directly into the wall. When "
                            "given, a collar is poured around the pipe."),

            # ── Custom structural parameters (shown when use_custom_params=yes) ──
            InputField("use_custom_params", str, label="Custom Structural Parameters",
                       choices=["no", "yes"], default="no",
                       group="Custom Structural Parameters",
                       hint="Override D91B table — for engineered structures or spans > 12ft"),
            InputField("custom_ts_in", int, label="Top Slab Thickness ts (in)",
                       choices=_THICKNESSES, default="8",
                       group="Custom Structural Parameters",
                       hint="Top slab thickness — replaces D91B ts"),
            InputField("custom_t_in", int, label="Wall Thickness t (in)",
                       choices=_THICKNESSES, default="8",
                       group="Custom Structural Parameters",
                       hint="Wall thickness — replaces D91B t"),
            InputField("custom_bs_in", int, label="Bottom Slab Thickness bs (in)",
                       choices=_THICKNESSES, default="8",
                       group="Custom Structural Parameters",
                       hint="Bottom slab (invert) thickness — replaces D91B bs"),
            InputField("custom_a_s", str, label="'a' Bar Size",
                       choices=_BAR_SIZES, default="#4",
                       group="Custom Structural Parameters",
                       hint="Slab transverse 'a' bar size"),
            InputField("custom_a_sp", int, label="'a' Bar Spacing (in)",
                       choices=_SPACINGS, default="6",
                       group="Custom Structural Parameters",
                       hint="'a' bar spacing"),
            InputField("custom_e_s", str, label="'e' Bar Size",
                       choices=_BAR_SIZES, default="#4",
                       group="Custom Structural Parameters",
                       hint="Wall exterior vertical 'e' bar size"),
            InputField("custom_e_sp", int, label="'e' Bar Spacing (in)",
                       choices=_SPACINGS, default="6",
                       group="Custom Structural Parameters",
                       hint="'e' bar spacing"),
            InputField("custom_b_s", str, label="'b' Bar Size",
                       choices=_BAR_SIZES, default="#4",
                       group="Custom Structural Parameters",
                       hint="Wall interior vertical 'b' bar size"),
            InputField("custom_b_sp", int, label="'b' Bar Spacing (in)",
                       choices=_SPACINGS, default="6",
                       group="Custom Structural Parameters",
                       hint="'b' bar spacing"),
            InputField("custom_B_in", int, label="B Dimension — Slab Lap (in)",
                       choices=_B_DIMS, default="31",
                       group="Custom Structural Parameters",
                       hint="'b' bar slab lap length into top AND bottom slab"),
            InputField("standee_qty", int, label="Standee Qty",
                       choices=["4", "8", "12", "16", "20", "24", "28", "32"], default="16",
                       group="Custom Structural Parameters",
                       hint="Number of standees (chair bars) in slabs — custom mode only"),
            InputField("standee_s", str, label="Standee Bar Size",
                       choices=["#4", "#5", "#6"], default="#4",
                       group="Custom Structural Parameters",
                       hint="Standee bar size"),
            InputField("spreader_qty", int, label="Wall Spreader Qty",
                       choices=["8", "12", "16", "20", "24", "26", "28", "32", "36", "40"], default="26",
                       group="Custom Structural Parameters",
                       hint="Number of wall spreader bars — custom mode only"),
            InputField("spreader_s", str, label="Spreader Bar Size",
                       choices=["#4", "#5", "#6"], default="#4",
                       group="Custom Structural Parameters",
                       hint="Wall spreader bar size"),

            # ── Quantity ───────────────────────────────────────────────────────
            InputField("num_structures", int, label="Number of Structures",
                       min=1, max=10, default=1,
                       group="Quantity",
                       hint="Multiply bar list by this count"),
        ]

        self.rules = [
            "rule_validate_junction",
            "rule_junc_a_bars",            # JA1/JA2 — slab transverse U-bars
            "rule_junc_e_bars",            # JE1 — wall exterior vertical bars
            "rule_junc_b_bars",            # JB1 — wall interior U-bars
            "rule_junc_slab_longs",        # JD1/JL1/JL2 — longitudinal slab bars
            "rule_junc_wall_horiz",        # JC1 — horizontal wall bars (double curtain)
            "rule_junc_hoops",             # JMH/JPH/JME/JDPH — hoops + extra bars
            "rule_junc_add_bars",          # JX1 — additional bars at side pipe openings
            "rule_junc_lateral_stirrups",  # JS1 — Section C-C stirrups at the lateral
            "rule_junc_main_pipe_bars",    # JD1B/JD2B — bars above+below D1/D2 if D>12"
            "rule_junc_right_angle_bars",  # JD1R/JD2R — right-angle bars if D≥5'-0"
            "rule_junc_standees",          # JST — standees (custom mode only)
            "rule_junc_spreaders",         # JSP — wall spreaders (custom mode only)
        ]

    def evaluate_triggers(self, params: Params) -> list[str]:
        triggers: list[str] = []
        use_custom = str(getattr(params, "use_custom_params", "no")).lower() == "yes"
        if not use_custom and params.hb_ft < 5.5:
            triggers.append("height_below_minimum")
        length_ft = float(getattr(params, "length_ft", params.span_ft))
        d_max = max(int(params.d1_in), int(params.d2_in))
        # Pipe must fit within both horizontal plan dimensions
        if d_max / 12.0 > params.span_ft - 2.0:
            triggers.append("pipe_too_large_for_span")
        if d_max / 12.0 > length_ft - 2.0:
            triggers.append("pipe_too_large_for_length")
        return triggers

    def order_rows(self, bars):
        """Invert, walls, roof, then every other row in rule order (stable)."""
        rank = {m: i for i, m in enumerate(_BOTTOM_TO_TOP)}
        rest = len(rank)
        return sorted(bars, key=lambda b: rank.get(b.rule_mark or b.mark, rest))


TEMPLATE = JunctionStructureTemplate()
