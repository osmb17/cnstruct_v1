"""
Template: Slab on Grade  (v2.1)

Rectangular concrete slab placed directly on compacted subgrade.
Bar size, spacing, and cover are inputs (defaults #4@12oc, 3" cover —
cast against earth). Optional thickened-edge G3 perimeter bars.
G1 (long) and G2 (short) mat bars.

Covers 7 PDFs in the clean_examples set:
  slabongrade.20x10by31x8, slabongrade.25x10by22x10,
  slabongrade.15-41x2by8-1x4, slabongrade.gmz.lapc.parkinglot07, etc.

Formulas (ACI 360R-10 / ACI 318-19):
  bar_length = span_dim_in - 2 × cover_in
  qty        = floor(perpendicular_dim_in / spacing_in)
"""

from __future__ import annotations

from vistadetail.engine.schema import InputField, Params
from vistadetail.engine.templates.base import BaseTemplate


class SlabOnGradeTemplate(BaseTemplate):
    name: str = "Slab on Grade"
    version: str = "2.1"
    description: str = (
        "Rectangular slab on compacted subgrade. Mat size/spacing/cover are "
        "inputs (defaults #4@12oc, 3\" cover); optional thickened-edge bars."
    )

    def __init__(self):
        super().__init__()
        self.name        = "Slab on Grade"
        self.version     = "2.1"
        self.description = (
            "Rectangular slab on compacted subgrade. Mat size/spacing/cover are "
            "inputs (defaults #4@12oc, 3\" cover); optional thickened-edge bars."
        )

        self.inputs = [
            # ── Plan dimensions ───────────────────────────────────────────
            InputField(
                "slab_length_ft", float,
                label="Slab Length (ft)  — long side",
                min=2.0, max=500.0, default=20.0,
                hint="Longer plan dimension in feet",
            ),
            InputField(
                "slab_width_ft", float,
                label="Slab Width (ft)  — short side",
                min=2.0, max=500.0, default=10.0,
                hint="Shorter plan dimension in feet",
            ),
            InputField(
                "slab_thickness_in", float,
                label="Slab Thickness (in)",
                min=3.5, max=24.0, default=5.0,
                hint="Nominal slab thickness (used for ACI spacing check)",
            ),
            # ── Mat bars ──────────────────────────────────────────────────
            InputField(
                "bar_size", str,
                label="Bar Size",
                choices=["#3", "#4", "#5", "#6", "#7", "#8", "#9", "#10", "#11"],
                default="#4",
                hint="Mat bar size — #4 typical for slab on grade",
                group="Bars",
            ),
            InputField(
                "spacing_in", float,
                label="Bar Spacing (in oc)",
                min=3.0, max=24.0, default=12.0,
                hint="Mat spacing each way — real SOG jobs commonly 16-18\" oc",
                group="Bars",
            ),
            InputField(
                "cover_in", float,
                label="Clearance (in)",
                min=1.5, max=4.0, default=3.0,
                hint="End cover — 3\" for concrete cast against earth (ACI 20.6.1.3.1)",
                group="Bars",
            ),
            InputField(
                "mats", str,
                label="Mats (single / double T&B)",
                choices=["single", "double"], default="single",
                hint="double = top AND bottom mat (doubles G1/G2 quantities)",
                group="Bars",
            ),
            # ── Thickened edge (optional) ─────────────────────────────────
            InputField(
                "has_edge_beam", str,
                label="Thickened Edge Beam?",
                choices=["no", "yes"], default="no",
                hint="Adds G3 perimeter bars in a thickened edge / haunch",
                group="Edge",
            ),
            InputField(
                "edge_bar_size", str,
                label="Edge Bar Size",
                choices=["#3", "#4", "#5", "#6", "#7", "#8"], default="#4",
                hint="Bar size for the thickened-edge perimeter bars",
                group="Edge",
            ),
            InputField(
                "edge_bars_per_side", int,
                label="Edge Bars per Side",
                min=1, max=6, default=2,
                hint="Continuous bars in the edge beam, each side",
                group="Edge",
            ),
        ]

        self.rules = [
            "rule_sog_long_bars",
            "rule_sog_short_bars",
            "rule_sog_edge_bars",
            "rule_validate_sog",
        ]

    def evaluate_triggers(self, params: Params) -> list[str]:
        triggers: list[str] = []
        area = params.slab_length_ft * params.slab_width_ft
        if area > 2000.0:
            triggers.append("large_sog_contraction_joints_required")
        return triggers


TEMPLATE = SlabOnGradeTemplate()
