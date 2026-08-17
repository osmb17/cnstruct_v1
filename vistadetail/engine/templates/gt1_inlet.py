"""
Caltrans D72D / D73D CIP Drainage Inlet Type GT1.

Grate-top gutter inlet, tandem Type 18 grates, curb one side (matches
adjacent curb, Type D shown).  Fixed 2'-0" x 6'-4 3/4" interior; the only
variables are wall thickness T and height H (<= 6'-6").
Built from Dane Rios's 2026-07-19 hand barlist (Job 1679817).
"""

# Rules: vistadetail/engine/rules/gt_inlet_rules.py

from __future__ import annotations
from vistadetail.engine.schema import InputField
from vistadetail.engine.templates.base import BaseTemplate


class GT1InletTemplate(BaseTemplate):
    def __init__(self):
        super().__init__()
        self.name = "GT1 Inlet"
        self.version = "1.0"
        self.description = (
            "Caltrans D72D/D73D -- CIP Drainage Inlet Type GT1. Grate-top "
            "gutter inlet, tandem grates, 2'-0\" interior width. Fixed plan; "
            "variable wall thickness and height."
        )
        self.inputs = [
            InputField("y_dim_ft", float, label="H -- Inlet Height (ft)",
                       min=2.0, max=6.5, default=6.5,
                       hint="Grate to flowline. Max 6'-6\" for a standard GT1."),
            InputField("wall_thick_in", float, label="T -- Wall Thickness (in)",
                       min=6.0, max=12.0, default=6.0,
                       hint="6\" nominal per D72D."),
            InputField("num_structures", int, label="Number of Inlets",
                       min=1, max=20, default=1,
                       hint="Multiply the bar list by this count"),
        ]
        self.rules = [
            "rule_gt1_validate",
            "rule_gt1_geometry",
            "rule_gt1_bottom_mat",
            "rule_gt1_wall_bars",
            "rule_gt1_curb",
        ]


TEMPLATE = GT1InletTemplate()
