"""Template: G2 Expanded Inlet Top (v3.0) — top extension for G2 Expanded Inlet.

Inputs: X, Y, T, H (top of existing box to top of grade), grate type, and
Total Height (bottom of box to top of grade), which picks the D72G Table C
wall-reinforcement row (<= 8'-0" or 8'-0"..20'-0") and is dimensioned on the
drawings.  Y Expanded is no longer an input (Waldo 2026-09-25): every job so
far has had Y_exp == Y, so the geometry uses Y for it.

Bar marks produced:
  H1/H2/H3/H4  — horizontal wall bars (shared rule_g2_horizontals)
  V1/V2         — vertical bars (rule_g2exptop_verticals)
  A1/B1         — A&B bars spanning X (shared rule_g2exp_ab_bars)
  A2/B2         — A&B bars spanning Y, over the gut (Ds 8 J, 2026-09-25)
  RA1/RA2       — right-angle bars, both directions (rule_g2exptop_right_angle)
  HP1/HP2       — hoops (shared rule_g2exp_hoops)
"""

# Rules: vistadetail/engine/rules/inlet_top_rules.py


from __future__ import annotations

from vistadetail.engine.schema import InputField, Params
from vistadetail.engine.templates.base import BaseTemplate


class G2ExpandedInletTopTemplate(BaseTemplate):

    def __init__(self):
        super().__init__()
        self.name = "G2 Expanded Inlet Top"
        self.version = "3.0"
        self.description = (
            "Top extension rebar for a G2 expanded inlet. "
            "Bar sizes/spacings per Dane's Ds 13 A and Ds 8 J corrections."
        )

        self.inputs = [
            InputField(
                "x_dim_ft", float,
                label="X -- Exterior Width (ft)",
                min=2.5, max=30.0, default=5.667,
                hint="Exterior face-to-face width in plan. Interior X = X − 2×T.",
            ),
            InputField(
                "y_dim_ft", float,
                label="Y -- Exterior (ft)",
                min=5.666, max=20.0, default=5.667,
                hint="Exterior Y dimension (minimum 5'-8\")",
            ),
            InputField(
                "wall_thick_in", int,
                label="Wall Thickness (in)",
                min=9, max=12, default=9,
                hint="9\" standard; 11\" for larger spans.",
            ),
            InputField(
                "wall_height_ft", float,
                label="Height",
                min=1.0, max=20.0, default=5.917,
                hint="Height from top of existing box to top of grade "
                     "(1'-0\" minimum per D72)",
            ),
            InputField(
                "total_height_ft", float,
                label="Total Height",
                min=1.0, max=40.0, default=None, optional=True,
                hint="Bottom of the box to top of grade. Picks the Caltrans "
                     "D72G Table C wall steel: up to 8'-0\" = #5 @ 5\" verts, "
                     "over 8'-0\" = #6 @ 4.5\" verts and #6 @ 4\" horizontals. "
                     "Blank = H is used.",
            ),
            InputField(
                "grate_type", str,
                label="Grate Type",
                choices=["Type 24", "Type 18"], default="Type 24",
                hint="Controls grate deduction: Type 24 = 24\", Type 18 = 18\"",
            ),
            InputField(
                "num_structures", int,
                label="Number of Structures",
                min=1, max=50, default=1,
                hint="Multiplier for quantities",
            ),
        ]

        self.rules = [
            "rule_g2exptop_geometry",
            "rule_g2_horizontals",
            "rule_g2exptop_verticals",
            "rule_g2exp_ab_bars",
            "rule_g2exptop_right_angle",
            "rule_g2exp_hoops",
        ]

    def evaluate_triggers(self, params: Params) -> list[str]:
        triggers: list[str] = []
        x_ft = getattr(params, "x_dim_ft", 5.667)
        ratio = params.wall_height_ft / max(x_ft, 0.1)
        if ratio > 2.5:
            triggers.append("aspect_ratio_high")
        return triggers


TEMPLATE = G2ExpandedInletTopTemplate()
