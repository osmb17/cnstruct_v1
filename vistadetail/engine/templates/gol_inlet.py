"""
Caltrans D72A CIP Drainage Inlet Type GOL.

The grated sibling of the OL: a 3'-0" x 2'-11 3/8" box carrying a Type 24
grate, with a long channel extension off one side.  Extension length L is a
discrete plan choice: 7' or 10'.  Wall thickness follows L (6" at 7', 9"
above).

PLAN-DERIVED — no Dane barlist yet; wall steel from Table C (D72G), which
predicts his OS/GO/GDO sheets exactly.  All rows review-flagged.
See docs/ol_gol_inlet_dane_review.md.
"""

# Rules: vistadetail/engine/rules/ol_gol_inlet_rules.py

from __future__ import annotations
from vistadetail.engine.schema import InputField
from vistadetail.engine.templates.base import BaseTemplate


class GOLInletTemplate(BaseTemplate):
    def __init__(self):
        super().__init__()
        self.name = "GOL Inlet"
        self.version = "1.0"
        self.description = (
            "Caltrans D72A -- CIP Drainage Inlet Type GOL. Type 24 grate box "
            "with a long channel extension (L = 7' or 10'). PLAN-DERIVED, "
            "pending a Dane barlist."
        )
        self.inputs = [
            InputField("ext_length_ft", float, label="L -- Extension Length (ft)",
                       choices=["7", "10"], default="7",
                       hint="D72A tabulates only 7' and 10' for the GOL. Wall "
                            "thickness follows L: 6\" at 7', 9\" above."),
            InputField("y_dim_ft", float, label="H -- Inlet Height (ft)",
                       min=2.0, max=20.0, default=6.5,
                       hint="Selects the Table C row (H <= 8' vs above). Does "
                            "NOT set the cage length -- see Box Height."),
            InputField("box_height_ft", float,
                       label="Box Height -- Top of Footing to Top of Box (ft)",
                       min=2.0, max=22.0, default=7.5,
                       hint="Governs the verticals and the below-top "
                            "horizontals, exactly as on the OS."),
            InputField("ext_depth_in", float,
                       label="Extension Depth (in)",
                       min=12.0, max=60.0, default=24.0,
                       hint="Interior depth of the channel. The plan says "
                            "\"Var\" with 2'-0\" Min and a 10% min slope, so "
                            "this is an input rather than a derived value."),
            InputField("wall_thick_in", float, label="T -- Wall Thickness (in)",
                       min=6.0, max=12.0, default=6.0,
                       hint="Floors at the plan value for the chosen L."),
            InputField("pipe_dia_in", float,
                       label="Outlet Pipe Diameter (in, 0 = none)",
                       min=0.0, max=60.0, default=0.0,
                       hint="Drives the opening bars and hoops. Hoop OD = pipe + 6\"."),
            InputField("zbar_c_in", float,
                       label="Floor Z-bar end leg C (in)",
                       choices=["18", "24"], default="18",
                       hint="Type 16 Z-bar C up the end wall: 1'-6\" or 2'-0\" (either is accepted)."),
            InputField("num_structures", int, label="Number of Inlets",
                       min=1, max=20, default=1,
                       hint="Multiply the bar list by this count"),
        ]
        self.rules = [
            "rule_gol_validate",
            "rule_gol_geometry",
            "rule_gol_box_bars",
            "rule_gol_ext_bars",
            "rule_gol_pipe_bars",
        ]


TEMPLATE = GOLInletTemplate()
