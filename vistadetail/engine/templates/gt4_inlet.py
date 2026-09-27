"""
Caltrans D72D / D73D CIP Drainage Inlet Type GT4.

Grate-top gutter inlet, tandem Type 24 grates, variable gutter flowline
depression, curb one side (matches adjacent curb, Type A shown).  Wall
reinforcement extends up into the curb, plus the sheet's "#4 Tot 3 ADD"
longitudinals at the depression.  Fixed 3'-0" x 6'-4 3/4" interior; the only
variables are wall thickness T and height H (<= 6'-6").

Plan-derived from the D73D sheet and the SB3129 (05-0N7AU4) job markups --
no Dane barlist yet, so vert_ext / curb_ext are carried over from GT2 / GT3
(tracked as ASSUMPTIONS in docs/gt_inlet_dane_review.md).
"""

# Rules: vistadetail/engine/rules/gt_inlet_rules.py

from __future__ import annotations
from vistadetail.engine.schema import InputField
from vistadetail.engine.templates.base import BaseTemplate


class GT4InletTemplate(BaseTemplate):
    def __init__(self):
        super().__init__()
        self.name = "GT4 Inlet"
        self.version = "1.0"
        self.description = (
            "Caltrans D72D/D73D -- CIP Drainage Inlet Type GT4. Grate-top "
            "gutter inlet, tandem Type 24 grates, 3'-0\" interior width, "
            "gutter flowline depression. Fixed plan; variable wall thickness "
            "and height. Plan-derived pending Dane barlist."
        )
        self.inputs = [
            InputField("y_dim_ft", float, label="H -- Inlet Height (ft)",
                       min=1.0, max=6.5, default=6.5,
                       hint="Grate to flowline. Max 6'-6\" for a standard GT4."),
            InputField("wall_thick_in", float, label="T -- Wall Thickness (in)",
                       min=8.0, max=12.0, default=8.0,
                       hint="8\" nominal per D73D Table C."),
            InputField("num_structures", int, label="Number of Inlets",
                       min=1, max=20, default=1,
                       hint="Multiply the bar list by this count"),
        ]
        self.rules = [
            "rule_gt4_validate",
            "rule_gt4_geometry",
            "rule_gt4_bottom_mat",
            "rule_gt4_wall_bars",
            "rule_gt4_curb",
        ]


TEMPLATE = GT4InletTemplate()
