"""
Caltrans D72A CIP Drainage Inlet Type OS.

Opening inlet with a checkered-plate cover and frame, adjacent Type A or
Type B curb.  Fixed 3'-0" x 3'-6" interior; wall thickness, height and box
height vary.
Built from Dane Rios's 2026-07-27 hand barlist (Job 1679817 -- the sheet is
titled "GDO" in error; its plan view and Dane's email both say TYPE OS).

The cage is driven by the BOX height (top of footing to top of box), not by
H (grate to flowline) -- Dane: "these are funky because the height doesnt
correlate on one side."  See vistadetail/engine/rules/os_inlet_rules.py.
"""

# Rules: vistadetail/engine/rules/os_inlet_rules.py

from __future__ import annotations
from vistadetail.engine.schema import InputField
from vistadetail.engine.templates.base import BaseTemplate


class OSInletTemplate(BaseTemplate):
    def __init__(self):
        super().__init__()
        self.name = "OS Inlet"
        self.version = "1.0"
        self.description = (
            "Caltrans D72A -- CIP Drainage Inlet Type OS. Opening inlet with "
            "cover and frame, 3'-0\" x 3'-6\" interior. Cage follows the box "
            "height (top of footing to top of box), not H."
        )
        self.inputs = [
            InputField("y_dim_ft", float, label="H -- Inlet Height (ft)",
                       min=2.0, max=14.0, default=6.5,
                       hint="Grate to flowline, as the plan calls it out. "
                            "Does NOT drive the cage -- see Box Height."),
            InputField("box_height_ft", float,
                       label="Box Height -- Top of Footing to Top of Box (ft)",
                       min=2.0, max=16.0, default=7.5,
                       hint="The dimension that governs the verticals and the "
                            "below-top horizontals. Dane's example runs 7'-6\" "
                            "against an H of 6'-6\" (1'-0\" gutter depression)."),
            InputField("wall_thick_in", float, label="T -- Wall Thickness (in)",
                       min=6.0, max=12.0, default=6.0,
                       hint="6\" standard per Dane / D72A."),
            InputField("num_structures", int, label="Number of Inlets",
                       min=1, max=20, default=1,
                       hint="Informational count."),
        ]
        self.rules = [
            "rule_os_validate",
            "rule_os_geometry",
            "rule_os_bottom_mat",
            "rule_os_verticals",
            "rule_os_horizontals",
        ]


TEMPLATE = OSInletTemplate()
