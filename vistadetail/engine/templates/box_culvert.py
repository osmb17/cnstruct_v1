"""Template: Box Culvert (D80) v3.0 — Caltrans D80 CIP single box culvert."""

from __future__ import annotations

from vistadetail.engine.schema import InputField, Params
from vistadetail.engine.templates.base import BaseTemplate


class BoxCulvertTemplate(BaseTemplate):

    def __init__(self):
        super().__init__()
        self.name = "Box Culvert"
        self.version = "3.1"
        self.description = (
            "Caltrans D80 CIP single box culvert. "
            "Bar sizes and concrete thicknesses looked up from the D80 table "
            "by (span, height, max earth cover)."
        )

        self.inputs = [
            InputField(
                "span_ft", int, label="Span (ft)",
                choices=["4", "5", "6", "7", "8", "10", "12", "14"],
                default="8",
                group="Geometry",
                hint="INTERIOR (clear) horizontal span, not out-to-out — D80 standard sizes",
            ),
            InputField(
                "height_ft", float, label="Height (ft)",
                min=2.0, max=14.0, default=6.0,
                hint="INTERIOR (clear) vertical height, not out-to-out",
            ),
            InputField(
                "barrel_length_ft", float, label="Length (ft)",
                min=4.0, max=200.0, default=20.0,
                group="Geometry",
                hint="Barrel length along the culvert axis — drives longitudinal bar quantities",
            ),
            InputField(
                "max_earth_cover_ft", int, label="Max Earth Cover (ft)",
                choices=["10", "20"],
                default="10",
                group="Loading",
                hint="Maximum earth cover over the roof slab — governs D80 table row selection",
            ),
            # Fabrication choice, not a design one. The wall b-bar is drawn as
            # a U on D80 sections C-C and E-E and Dane's May-2026 gold confirms
            # it, so the U stays the default. Leaving the roof tail straight
            # lets the carpenters set the wall, pour, then bend the tail over
            # before the roof pour. Stock length and weight are the same either
            # way -- the field bend consumes the same deduction -- so barlist
            # totals do not move; only the shop drawing changes.
            # D80 Note 5: the haunch C-bars only exist under a paving notch,
            # so they are off by default and this asks the question. Advanced
            # (not in PRIMARY_INPUTS): most culverts have no notch, and a
            # question every job has to answer "No" to is noise.
            InputField(
                "paving_notch", str, label="Paving Notch",
                choices=["No", "Yes"], default="No",
                hint="Yes adds the #5 C-bar haunch stirrups at the four inside "
                     "corners per D80 Note 5. Only when the plan calls a "
                     "paving notch",
            ),
            InputField(
                "invert_profile", str, label="Invert Profile",
                choices=["Flat", "V", "Sloped", "Trapezoidal"], default="Flat",
                group="Geometry",
                hint="Selects the D80 invert reference shown in the drawing gallery; "
                     "verify its geometry and reinforcement on the contract plans.",
            ),
            InputField(
                "b_bar_roof_tail", str, label="Wall b-bar roof tail",
                choices=["U-bar (shop bent)", "Straight (field bent)"],
                default="U-bar (shop bent)",
                hint="Straight leaves the tail in the roof unbent for the "
                     "carpenters, bent over after the first pour. Same stock "
                     "length and weight either way",
            ),
            InputField(
                "num_structures", int, label="Number of Culverts",
                min=1, max=20, default=1,
                group="Quantity",
                hint="Multiply the bar list by this count. For a longer single "
                     "barrel, raise Barrel Length instead.",
            ),
        ]

        self.rules = [
            "rule_bc_a_bars",
            "rule_bc_b_bars",
            "rule_bc_e_bars",
            "rule_bc_h_bars",
            "rule_bc_f_bars",
            "rule_bc_i_bars",
            "rule_bc_roof_long_bars",
            "rule_bc_well_spreaders",
            "rule_bc_haunch_bars",       # HC1 — only when paving_notch = Yes
            "rule_bc_validate",
        ]

    def evaluate_triggers(self, params: Params) -> list[str]:
        triggers: list[str] = []
        span = int(params.span_ft)
        # All D80 standard spans (4-14) now have table data — no interpolation triggers
        if params.height_ft > 14.0:
            triggers.append("height_exceeds_d80_table")
        if span > 14:
            triggers.append("span_exceeds_d80_table")
        return triggers


TEMPLATE = BoxCulvertTemplate()
