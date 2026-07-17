"""
Template: Rectangular Cage  (v1.0)

Rectangular rebar cage — column / pier / pilaster cages and grade-beam style
cages alike (neutral wording: section W x D, cage length). The rectangular
sibling of the Drilled Shaft Cage: longitudinal bars on a rectangular
perimeter with CLOSED RECTANGULAR TIES instead of circular rings.

Generates:
  L1 — longitudinal bars (full cage length + embed)
  T1 — standard closed ties (full length, uniform spacing)
  T2 — confinement ties (optional seismic zone, end of cage, closer spacing)

Conventions mirror cage.py (Drilled Shaft Cage): sum-of-legs stock, embed and
hook-allowance constants are field-practice ASSUMPTIONS pending Dane review —
see rectangular_cage_rules.py for the per-constant source notes.
"""

from __future__ import annotations

from vistadetail.engine.schema import BAR_SIZES, InputField, Params
from vistadetail.engine.templates.base import BaseTemplate


class RectangularCageTemplate(BaseTemplate):
    name: str = "Rectangular Cage"
    version: str = "1.0"
    description: str = (
        "Rectangular cage: longs + closed ties. 1.5\" cover, 12\" tie hook "
        "allowance, 3\"oc confinement over 6\" zone (constants pending Dane)."
    )

    def __init__(self):
        super().__init__()
        self.name        = "Rectangular Cage"
        self.version     = "1.0"
        self.description = (
            "Rectangular cage: longs + closed ties. 1.5\" cover, 12\" tie hook "
            "allowance, 3\"oc confinement over 6\" zone (constants pending Dane)."
        )

        self.inputs = [
            # ── Cage geometry ─────────────────────────────────────────────
            InputField(
                "section_width_in", float,
                label="Section Width (in)",
                min=6.0, max=120.0, default=24.0,
                hint="Outside concrete section width (tie leg = this - 2×1.5\" cover)",
            ),
            InputField(
                "section_depth_in", float,
                label="Section Depth (in)",
                min=6.0, max=120.0, default=24.0,
                hint="Outside concrete section depth (tie leg = this - 2×1.5\" cover)",
            ),
            InputField(
                "cage_length_ft", float,
                label="Cage Length (ft)",
                min=2.0, max=200.0, default=10.0,
                hint="Total cage length (column height or beam run) before embed add-on",
            ),
            # ── Longitudinal bars ─────────────────────────────────────────
            InputField(
                "long_bar_size", str,
                label="Longitudinal Bar Size",
                choices=BAR_SIZES, default="#6",
                hint="Size of the longitudinal bars",
            ),
            InputField(
                "long_count", float,
                label="Number of Longitudinal Bars",
                min=4.0, max=60.0, default=8.0,
                hint="Direct count around the perimeter, like the schedule calls it (8-#6)",
            ),
            # ── Ties ──────────────────────────────────────────────────────
            InputField(
                "tie_bar_size", str,
                label="Tie Bar Size",
                choices=["#3", "#4", "#5"], default="#4",
                hint="Closed rectangular tie size",
            ),
            InputField(
                "tie_spacing_in", float,
                label="Tie Spacing (in)",
                min=3.0, max=18.0, default=12.0,
                hint="Center-to-center tie spacing over the full cage length",
            ),
            # ── Seismic confinement zone (optional) ───────────────────────
            InputField(
                "has_confinement_zone", float,    # stored as float 0/1 for Excel compat
                label="Seismic Confinement Zone? (0=No 1=Yes)",
                min=0.0, max=1.0, default=0.0,
                hint="1 = add closely-spaced ties at the cage end (seismic requirement)",
            ),
        ]

        self.rules = [
            "rule_rect_cage_longs",
            "rule_rect_cage_ties",
            "rule_rect_cage_ties_confinement",
            "rule_validate_rect_cage",
        ]

    def evaluate_triggers(self, params: Params) -> list[str]:
        triggers: list[str] = []
        if params.cage_length_ft > 50.0:
            triggers.append("long_cage_splice_required")
        if bool(params.has_confinement_zone):
            triggers.append("seismic_confinement_zone_present")
        return triggers


TEMPLATE = RectangularCageTemplate()
