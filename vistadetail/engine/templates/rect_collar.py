"""
Template: Rectangular Concrete Collar  (v0.1 — DRAFT)

A rectangular reinforced block around ONE pipe, every dimension and callout
read off the project's collar detail (no standard table is applied).
Anchored on Dane's Piru Canyon Rd Drainage Bid Item 21 collar (7-22-25).

⚠ DRAFT: every row is review-flagged. The longitudinal COUNT does not yet
reproduce Dane's number and the U-bar lap convention differs between jobs
(questions CC-1…CC-5 in docs/collar_catch_basin_dane_questions.md).

Kept separate from "Concrete Pipe Collar" (v2.0, #4@9 two-way mat), which is
left unchanged so saved runs do not move.

Defaults are a generic illustrative collar, NOT a customer job.
"""

from __future__ import annotations

from vistadetail.engine.schema import BAR_SIZES, InputField, Params
from vistadetail.engine.templates.base import BaseTemplate


class RectCollarTemplate(BaseTemplate):
    name: str = "Rectangular Concrete Collar (Draft)"
    version: str = "0.1-draft"
    description: str = (
        "DRAFT rectangular collar around one pipe: outer U-bars top & bottom, "
        "optional inner-face verticals/horizontals, longitudinals around the "
        "ring. All dimensions from the project detail; rows review-flagged."
    )

    def __init__(self):
        super().__init__()
        self.name = RectCollarTemplate.name
        self.version = RectCollarTemplate.version
        self.description = RectCollarTemplate.description

        self.inputs = [
            InputField("collar_width_ft", float, label="Collar Width W (ft) — across pipe",
                       min=1.5, max=20.0, default=4.5, group="Collar geometry",
                       hint="Out-to-out horizontal width from the collar section"),
            InputField("collar_height_ft", float, label="Collar Height H (ft)",
                       min=1.5, max=20.0, default=5.0,
                       hint="Out-to-out vertical height from the collar section"),
            InputField("collar_length_ft", float, label="Collar Length L (ft) — along pipe",
                       min=1.0, max=20.0, default=2.0,
                       hint="Length of the block along the pipe (plan view)"),
            InputField("pipe_od_in", float, label="Pipe OD (in)", min=6.0, max=144.0,
                       default=24.0, optional=True,
                       hint="Drawing + min-concrete check only; does not change bars"),
            InputField("bar_size", str, label="Bar Size", choices=BAR_SIZES, default="#4",
                       group="Reinforcement (from the detail callout)"),
            InputField("spacing_in", float, label="Spacing (in o.c., each way)",
                       min=3.0, max=18.0, default=9.0),
            InputField("long_spacing_in", float, label="Longitudinal Spacing (in o.c.)",
                       min=3.0, max=24.0, default=None, optional=True,
                       hint="Leave blank when the detail calls one spacing each way"),
            InputField("cover_in", float, label="Exterior Clear (in)", min=1.0, max=6.0,
                       default=3.0, hint="\"3\\\" CLR (TYP)\" on the section"),
            InputField("end_cover_in", float, label="End Clear (in)", min=1.0, max=6.0,
                       default=3.0, hint="Clear at the two collar ends"),
            InputField("inner_layer", str, label="Inner-face layer next to pipe",
                       choices=["Yes", "No"], default="Yes",
                       hint="Yes when the section shows a second face of steel at the pipe"),
            InputField("wall_min_in", float, label="Min concrete pipe→face (in)",
                       min=4.0, max=36.0, default=12.0, hint="\"1'-0\\\" MIN.\" on the section"),
            InputField("pipe_clear_in", float, label="Clear pipe→inner steel (in)",
                       min=1.0, max=6.0, default=2.0, hint="\"2\\\" CLR (TYP)\" on the section"),
            InputField("end_bars_per_end", int, label="Extra transverse sets each end",
                       min=0, max=4, default=0,
                       hint="Only when the detail calls extra bars at the ends"),
        ]

        self.rules = [
            "rule_validate_rect_collar",
            "rule_rc_outer_u_bars",
            "rule_rc_inner_verticals",
            "rule_rc_inner_horizontals",
            "rule_rc_longitudinals",
        ]

    def evaluate_triggers(self, params: Params) -> list[str]:
        return ["rect_collar_draft_conventions_pending"]


TEMPLATE = RectCollarTemplate()
