"""
Template: Caltrans Retaining Wall Type 1 (v1.0) -- B3-1A (Case 1).

Cantilever retaining wall with level backfill, vertical exterior face.
All bar sizes, spacings, and footing dims looked up from Caltrans 2025
Standard Plans B3-1A tables by Design H.

User only needs to specify: Design H, wall length, and case.
Everything else comes from the table.
"""

from __future__ import annotations

from vistadetail.engine.schema import InputField, Params
from vistadetail.engine.templates.base import BaseTemplate


class CaltransRetWallTemplate(BaseTemplate):

    def __init__(self):
        super().__init__()
        self.name = "Retaining Wall Type 1"
        self.version = "1.0"
        self.description = (
            "Caltrans Retaining Wall Type 1 — standalone cantilever wall per "
            "STANDARD PLAN B3-1A/B/C (verified tables). The same B3-1 stem "
            "schedule also drives the A/B/C straight Box Culvert Wingwalls "
            "(D84 Note 1), selected there by load case."
        )

        self.inputs = [
            InputField("design_h_ft", float, label="Design H (ft)",
                       min=4.0, max=36.0, default=10.0,
                       hint="Design height per B3-1 table: 4 to 36 ft "
                            "(may exceed a tabulated H by up to 6\")"),
            InputField("wall_length_ft", float, label="Wall Length (ft)",
                       min=4.0, max=500.0, default=50.0,
                       hint="Total wall length for qty calculations"),
            InputField("wall_case", str, label="Loading Case",
                       choices=["case_1", "case_2", "case_3"],
                       default="case_1",
                       hint="Case 1: level + LL surcharge (B3-1A). "
                            "Case 2: 2:1 slope (B3-1B). Case 3: 1.5:1 slope (B3-1C)"),
            InputField("shear_key", str, label="Shear Key",
                       choices=["yes", "no"], default="no"),
            InputField("e_bars", str, label="e-bars",
                       choices=["yes", "no"], default="no",
                       hint="B3-1 Note 5 e-bars at expansion joints and wall ends"),
        ]

        self.rules = [
            "rule_ct_rw_stem_vert",
            "rule_ct_rw_stem_horiz",
            "rule_ct_rw_toe_heel",
            "rule_ct_rw_dowels",
            "rule_ct_rw_shear_key",
            "rule_ct_rw_e_bars",
            "rule_ct_rw_sheet_wall",
            "rule_ct_rw_sheet_footing",
            "rule_ct_rw_sheet_supports",
            "rule_validate_ct_rw",
        ]

    def evaluate_triggers(self, params: Params) -> list[str]:
        triggers: list[str] = []
        if params.design_h_ft > 20:
            triggers.append("tall_wall")
        return triggers


TEMPLATE = CaltransRetWallTemplate()
