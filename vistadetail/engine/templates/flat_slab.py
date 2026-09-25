"""
Template: Flat Slab  (v3.0)

Rectangular flat slab, single mat, bars each way.
Two straight bar marks: S1 (long-way) and S2 (short-way).

Covers 20 PDFs in the clean_examples set:
  flatslab.10.2x3.6, flatslab.10.2x4.4, flatslab5x4, flatslab7x3, etc.

Formula (verified against gold barlists):
  bar_length = span_dim - 2 x clearance
  qty        = floor(perpendicular_dim / spacing)

v3.0 (Waldo 2026-07-14): clearance, slab thickness, bar size, and spacing
became inputs (were hardcoded #5 @12oc, 3" cover). Defaults preserve the
old behavior. Thickness drives the section-cut drawing.
"""

from __future__ import annotations

from vistadetail.engine.schema import BAR_SIZES, InputField, Params
from vistadetail.engine.templates.base import BaseTemplate


class FlatSlabTemplate(BaseTemplate):
    name: str = "Flat Slab"
    version: str = "3.1"
    description: str = (
        "Rectangular flat slab, single mat each way. "
        "Generates S1 (long-way) and S2 (short-way) marks."
    )

    def __init__(self):
        super().__init__()
        self.name        = "Flat Slab"
        self.version     = "3.1"
        self.description = (
            "Rectangular flat slab, single mat each way. "
            "Generates S1 (long-way) and S2 (short-way) marks."
        )

        self.inputs = [
            InputField(
                "slab_length_ft", float,
                label="Slab Length (ft)  — long side",
                min=2.0, max=120.0, default=10.167,   # 10'-2"
                hint="Longer plan dimension (10'-2\" or 10.167 both work)",
            ),
            InputField(
                "slab_width_ft", float,
                label="Slab Width (ft)  — short side",
                min=2.0, max=120.0, default=3.5,       # 3'-6"
                hint="Shorter plan dimension",
            ),
            InputField(
                "slab_thickness_in", float,
                label="Slab Thickness (in)",
                min=3.0, max=24.0, default=8.0,
                hint="Slab thickness — shown on the section cut",
            ),
            InputField(
                "bar_size", str,
                label="Bar Size",
                choices=BAR_SIZES, default="#5",
                hint="Bar size, both ways",
            ),
            InputField(
                "spacing_in", float,
                label="Bar Spacing (in)",
                min=3.0, max=18.0, default=12.0,
                hint="Center-to-center spacing, both ways",
            ),
            InputField(
                "cover_in", float,
                label="Clearance (in)",
                min=1.5, max=4.0, default=3.0,
                hint="Clear cover each edge (bar length = span − 2 × this)",
            ),
            InputField(
                "mats", str,
                label="Mats (single / double T&B)",
                choices=["single", "double"], default="single",
                hint="double = top AND bottom mat (doubles S1/S2 quantities)",
            ),
            InputField(
                "min_bars_each_way", int,
                label="Minimum bars each way (from drawing), 0 = none",
                min=0, max=50, default=0,
                hint="Only for an explicit drawing note such as '3 bars EW min'",
            ),
        ]

        self.rules = [
            "rule_slab_long_bars",
            "rule_slab_short_bars",
            "rule_validate_flat_slab",
        ]

    def evaluate_triggers(self, params: Params) -> list[str]:
        triggers: list[str] = []
        ratio = params.slab_length_ft / max(params.slab_width_ft, 0.1)
        if ratio > 4.0:
            triggers.append("high_aspect_ratio_slab")
        return triggers


TEMPLATE = FlatSlabTemplate()
