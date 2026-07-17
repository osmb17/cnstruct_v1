"""
Template: Drilled Shaft Cage  (v1.0)

Circular rebar cage for a drilled pier / caisson.

Generates:
  V1 — vertical bars (longitudinal)
  H1 — standard hoops (full depth, uniform spacing)
  H2 — confinement hoops (optional seismic zone, top of cage, closer spacing)

Covers 24 PDFs in the clean_examples set:
  cage.5x3.*, cage.layout.6ft.tall.3ft.wide, ACI.cages, pacifictide.*.pdf, etc.

Formulas (re-verified 2026-07-14 against the gold barlist PDFs):
  vert_length = hole_depth_in - 6"          (3" clear each end)
  ring_OD     = hole_diameter_in - 2 × 3"
  ring_length = π × OD + 36" lap
  ring_qty    = floor(vert_len / spacing) + 1          (no confinement)
  ring_qty    = 3 + floor((vert_len - 6) / spacing)    (confinement replaces top)
  braces      = 2 × #4 U (top = OD - 1", legs = 12")
"""

from __future__ import annotations

from vistadetail.engine.schema import BAR_SIZES, InputField, Params
from vistadetail.engine.templates.base import BaseTemplate


class CageTemplate(BaseTemplate):
    name: str = "Drilled Shaft Cage"
    version: str = "2.0"
    description: str = (
        "Drilled shaft cage. Verts = depth − 6\", rings π·OD + 3ft lap, rack braces. Gold-verified."
    )

    def __init__(self):
        super().__init__()
        self.name        = "Drilled Shaft Cage"
        self.version     = "2.0"
        self.description = (
            "Drilled shaft cage. Verts = depth − 6\", rings π·OD + 3ft lap, rack braces. Gold-verified."
        )

        self.inputs = [
            # ── Cage geometry ─────────────────────────────────────────────
            InputField(
                "cage_depth_ft", float,
                label="Cage Depth (ft)",
                min=2.0, max=200.0, default=5.0,
                hint="Depth of the drilled hole (verts run this − 6\")",
            ),
            InputField(
                "hole_diameter_ft", float,
                label="Drilled Hole Diameter (ft)",
                min=0.5, max=12.0, default=3.0,
                hint="Nominal borehole diameter in feet (ring OD = this - 2×cover)",
            ),
            # ── Vertical bars ─────────────────────────────────────────────
            InputField(
                "vert_bar_size", str,
                label="Vertical Bar Size",
                choices=BAR_SIZES, default="#5",
                hint="Size of the longitudinal vertical bars",
            ),
            InputField(
                "vert_count", float,
                label="Number of Vertical Bars",
                min=4.0, max=40.0, default=4.0,
                hint="Count of vertical bars around cage perimeter (must be ≥ 4)",
            ),
            # ── Rings ─────────────────────────────────────────────────────
            InputField(
                "ring_bar_size", str,
                label="Ring Bar Size",
                choices=["#3", "#4", "#5", "#6"], default="#5",
                hint="Ring (hoop) size — gold barlists use #5 on 3ft holes",
            ),
            InputField(
                "ring_spacing_in", float,
                label="Standard Ring Spacing (in)",
                min=3.0, max=18.0, default=16.0,
                hint="Center-to-center ring spacing over the vertical-bar run",
            ),
            # ── Confinement zone (optional) ───────────────────────────────
            InputField(
                "has_confinement_zone", float,    # stored as float 0/1 for Excel compat
                label="Confinement Zone? (0=No 1=Yes)",
                min=0.0, max=1.0, default=0.0,
                hint="1 = first 6\" of cage rings @3\" oc (replaces the top of the standard run)",
            ),
        ]

        self.rules = [
            "rule_cage_verticals",
            "rule_cage_hoops_standard",
            "rule_cage_rack_braces",
            "rule_validate_cage",
        ]

    def evaluate_triggers(self, params: Params) -> list[str]:
        triggers: list[str] = []
        if params.cage_depth_ft > 50.0:
            triggers.append("deep_cage_splice_required")
        if bool(params.has_confinement_zone):
            triggers.append("seismic_confinement_zone_present")
        ratio = params.cage_depth_ft / max(params.hole_diameter_ft, 0.1)
        if ratio > 15.0:
            triggers.append("high_slenderness_cage")
        return triggers


TEMPLATE = CageTemplate()
