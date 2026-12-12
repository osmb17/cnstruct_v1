"""Normalized engine geometry for the variable-length G4/G6 inlet family.

This deliberately is not a G1 adapter.  G4/G6 have a 35.75-in standard width,
variable L1, a top slab and hoop reinforcement; those distinctions form the
geometry contract consumed by the forthcoming section/plan renderer.
"""
from __future__ import annotations

from dataclasses import dataclass


STANDARD_WIDTH = 35.75


@dataclass(frozen=True)
class G46Geometry:
    inlet_type: str
    length_in: float
    height_in: float
    width_in: float
    wall_in: float
    marks: frozenset[str]

    @property
    def exterior_length(self):
        return self.length_in

    @property
    def exterior_width(self):
        return self.width_in


def build(inlet_type: str, raw: dict, bars) -> G46Geometry:
    inlet_type = inlet_type.upper()
    if inlet_type not in {"G4", "G6"}:
        raise ValueError(f"{inlet_type} is not a variable-length G inlet")
    marks = {b.rule_mark for b in bars}
    # G6 walls are the G1/G3/G5 pattern since 2026-11-25 (TW/TL/HW/HL)
    walls = {"TW", "TL", "HW", "HL"} if inlet_type == "G6" else {"W1", "W2"}
    required = walls | {"V1", "V2", "A1", "B1", "BM1", "BM2", "HP"}
    missing = required - marks
    if missing:
        raise ValueError(f"{inlet_type} is missing engine marks: {sorted(missing)}")
    return G46Geometry(
        inlet_type=inlet_type,
        length_in=float(raw["x_dim_ft"]) * 12.0,
        height_in=float(raw["y_dim_ft"]) * 12.0,
        width_in=STANDARD_WIDTH,
        # The rule floors this family at 9 in, independent of the shared form's
        # nominal 6-in default.  Draw the rule value, not the UI default.
        wall_in=max(9.0, float(raw.get("wall_thick_in", 9.0) or 9.0)),
        marks=frozenset(marks),
    )
