from copy import deepcopy
from math import hypot
import xml.etree.ElementTree as ET

import pytest

from experiments.draft.draft import g5_splice
from experiments.draft.render_g1 import inputs, bars_for


def test_approved_offset_preserves_diagonal_and_engine_row():
    bars = bars_for(inputs({"inlet_type": "G5"}))
    row = next(b for b in bars if b.rule_mark == "CS")
    before = deepcopy(row)
    g = g5_splice.build(row)
    assert g.offset == 2
    assert hypot(g.offset, g.rise) == pytest.approx(row.leg_d_in)
    assert g.schedule_offset == row.leg_c_in == 1.5
    assert row == before
    svg = g5_splice.render(g)
    ET.fromstring(svg)
    assert 'id="leader-CS"' in svg
    assert "CURB INSTALLATION PENDING" in svg
