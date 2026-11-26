"""
Caltrans D72E CIP Drainage Inlet Type GDO.

Grate double-opening inlet -- the wide sibling of the GO, Type 24 grate,
variable gutter flowline depression, adjacent dike or curb.  Fixed
4'-9" x 2'-11 3/8" interior; the only variables are wall thickness T and
height H.
Built from Dane Rios's 2026-07-26 hand barlist (Job 1679817).
"""

# Rules: vistadetail/engine/rules/go_inlet_rules.py

from __future__ import annotations
from vistadetail.engine.schema import InputField
from vistadetail.engine.templates.base import BaseTemplate


class GDOInletTemplate(BaseTemplate):
    def __init__(self):
        super().__init__()
        self.name = "GDO Inlet"
        self.version = "1.0"
        self.description = (
            "Caltrans D72E -- CIP Drainage Inlet Type GDO. Grate "
            "double-opening inlet, Type 24 grate, 4'-9\" interior width. "
            "Fixed plan; variable wall thickness and height."
        )
        self.inputs = [
            InputField("y_dim_ft", float, label="H -- Inlet Height (ft)",
                       min=2.0, max=14.0, default=6.5,
                       hint="Grate to flowline. Bar schedule confirmed at "
                            "8'-0\" and below; taller is allowed but flagged."),
            InputField("wall_thick_in", float, label="T -- Wall Thickness (in)",
                       min=6.0, max=12.0, default=6.0,
                       hint="6\" standard per Dane / D72E."),
            # Owner 2026-11-25: editable interior, still the GDO bar schedule
            InputField("int_width_ft", float, label="Interior Width (ft)",
                       min=1.0, max=12.0, default=57.0 / 12.0,
                       hint="Inside face to inside face. D72E: 4'-9\". "
                            "Change it if the job's box is different."),
            InputField("int_length_ft", float, label="Interior Length (ft)",
                       min=1.0, max=12.0, default=35.375 / 12.0,
                       hint="Grate direction, inside face to inside face. "
                            "D72E: 2'-11 3/8\"."),
            InputField("num_structures", int, label="Number of Inlets",
                       min=1, max=20, default=1,
                       hint="Multiply the bar list by this count"),
        ]
        self.rules = [
            "rule_gdo_validate",
            "rule_gdo_geometry",
            "rule_gdo_bottom_mat",
            "rule_gdo_verticals",
            "rule_gdo_horizontals",
        ]


TEMPLATE = GDOInletTemplate()
