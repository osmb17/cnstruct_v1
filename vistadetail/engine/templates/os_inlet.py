"""
Caltrans D72A CIP Drainage Inlet Type OS.

Opening inlet with a checkered-plate cover and frame, adjacent Type A or
Type B curb.  Fixed 3'-0" x 3'-6" interior; wall thickness, height and box
height vary.
Built from Dane Rios's 2026-07-27 hand barlist (Job 1679817 -- the sheet is
titled "GDO" in error; its plan view and Dane's email both say TYPE OS).

H alone does not reach the cage -- Dane: "these are funky because the height
doesnt correlate on one side."  D72A Section A-A supplies the rest as printed
dimensions: the top of box sits 4" above H over a 10" minimum slab, so the
cage is H + 14".  See vistadetail/engine/rules/os_inlet_rules.py.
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
            "cover and frame, 3'-0\" x 3'-6\" interior. Cage runs H + 14\" "
            "(4\" rim over a 10\" minimum slab, per Section A-A)."
        )
        self.inputs = [
            InputField("y_dim_ft", float, label="H -- Inlet Height (ft)",
                       min=2.0, max=14.0, default=6.5,
                       hint="As the plan calls it out. The cage runs 14\" "
                            "deeper: D72A Section A-A puts the top of box 4\" "
                            "above H over a 10\" minimum slab."),
            InputField("box_height_ft", float,
                       label="Box Height override -- Bottom of Slab to Top of Box (ft)",
                       min=2.0, max=16.0, default=None, optional=True,
                       hint="Leave blank. Derived from H as H + 4\"(rim) + "
                            "10\"(min slab) per D72A Section A-A. Set it only "
                            "when the job's slab beats the 10\" minimum."),
            InputField("wall_thick_in", float, label="T -- Wall Thickness (in)",
                       min=6.0, max=12.0, default=6.0,
                       hint="6\" standard per Dane / D72A."),
            InputField("num_structures", int, label="Number of Inlets",
                       min=1, max=20, default=1,
                       hint="Multiply the bar list by this count"),
        ]
        self.rules = [
            "rule_os_validate",
            "rule_os_geometry",
            "rule_os_bottom_mat",
            "rule_os_verticals",
            "rule_os_horizontals",
        ]


TEMPLATE = OSInletTemplate()
