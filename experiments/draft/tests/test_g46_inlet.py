"""Variable-length G4/G6 drafting contracts."""
from __future__ import annotations

import pytest

from experiments.draft.draft.g46_inlet import STANDARD_WIDTH, build
from experiments.draft.render_g1 import bars_for, inputs


@pytest.mark.parametrize("inlet_type", ["G4", "G6"])
def test_g46_keeps_top_slab_and_hoops(inlet_type):
    raw = inputs({"inlet_type": inlet_type, "x_dim_ft": 7.0})
    g = build(inlet_type, raw, bars_for(raw))
    assert {"A1", "B1", "HP"} <= g.marks
    assert g.width_in == STANDARD_WIDTH
    assert g.wall_in == 9.0


@pytest.mark.parametrize("inlet_type", ["G4", "G6"])
def test_g46_length_is_parametric(inlet_type):
    small = inputs({"inlet_type": inlet_type, "x_dim_ft": 3.0})
    large = inputs({"inlet_type": inlet_type, "x_dim_ft": 9.0})
    a, b = build(inlet_type, small, bars_for(small)), build(inlet_type, large, bars_for(large))
    assert b.exterior_length - a.exterior_length == pytest.approx(72.0)
