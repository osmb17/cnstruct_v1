"""
Template: G2 Expanded Inlet  (v6.0)

Caltrans D72B / D72C G2 expanded inlet box (PLAN EXPANDED TYPE G2 OR G4
on D72B).  Has an expansion room on one side.

Rebuilt 2026-07-26 against Dane Rios's 31 "Ex.g2.inlet.exp" gold barlists
(interior 3'-0" x 4'-6", grate Type 24, two 24" OD pipes; T = 11" for
H = 8'-1"..20'-0" and T = 12" for H = 6'-0"..8'-5").  Every rule is now
expanded-specific (rule_g2exp_*) — the standard-G2 bottom mat / two-zone
horizontals / grate-width right angles no longer apply here.
Open items: docs/g_inlet_dane_review.md.
"""

# Rules: vistadetail/engine/rules/inlet_wall_rules.py


from __future__ import annotations

from vistadetail.engine.schema import InputField, Params
from vistadetail.engine.templates.base import BaseTemplate


class G2ExpandedInletTemplate(BaseTemplate):

    def __init__(self):
        super().__init__()
        self.name = "G2 Expanded Inlet"
        self.version = "6.0"
        self.description = (
            "Caltrans G2 expanded inlet -- main box + expansion room. "
            "Y is the main box exterior dimension (min 5'-8\"). "
            "Expanded section Y defaults to 8'-0\" per Caltrans D72B and "
            "drives the mat, hoop, vertical, horizontal and right-angle "
            "counts. Formulas match Dane Rios's 31 gold barlists (2026-07)."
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
                label="Y -- Main Box Exterior (ft)",
                min=5.666, max=15.0, default=5.667,
                hint="Main box exterior Y dimension (minimum 5'-8\")",
            ),
            InputField(
                "y_expanded_ft", float,
                label="Y Expanded -- Exterior (ft)",
                min=5.666, max=20.0, default=8.0,
                hint="Expanded section exterior Y dimension (default 8'-0\" per D72B)",
            ),
            InputField(
                "wall_height_ft", float,
                label="Wall Height (ft)",
                min=1.0, max=20.0, default=5.0,
                hint="Bottom of footing to top of wall (1'-0\" minimum per D72)",
            ),
            InputField(
                "wall_thick_in", int,
                label="Wall Thickness (in)",
                min=9, max=12, default=9,
                hint="9\" standard; 11\" for larger spans.",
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
            InputField(
                "num_pipes", int,
                label="Pipe Openings (count)",
                min=0, max=6, default=0,
                hint="24\" OD pipe openings through the walls — Dane's expanded "
                     "G2 sheets all carry 2 (inlet + outlet). Adds top/bottom "
                     "and diagonal #6 bars per pipe.",
            ),
            InputField(
                "pipe_wall", str,
                label="Pipe Wall Direction",
                choices=["Y", "X"], default="Y",
                hint="Which wall the pipe openings sit in; the top/bottom bars "
                     "span that wall. Dane sheets: pipes in the Y-span walls.",
            ),
        ]

        # Rule order mirrors the row order on Dane's gold sheets.
        self.rules = [
            "rule_g2exp_geometry",
            "rule_g2exp_bottom_mat",
            "rule_g2exp_hoops",
            "rule_g2exp_right_angle",
            "rule_g2exp_verticals",
            "rule_g2exp_horizontals",
            "rule_g2exp_ab_bars",
            "rule_g2exp_pipe_bars",
        ]

    def evaluate_triggers(self, params: Params) -> list[str]:
        triggers: list[str] = []
        x_ft = getattr(params, "x_dim_ft", 5.667)
        ratio = params.wall_height_ft / max(x_ft, 0.1)
        if ratio > 2.5:
            triggers.append("aspect_ratio_high")
        return triggers


TEMPLATE = G2ExpandedInletTemplate()
