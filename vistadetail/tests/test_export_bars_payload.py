"""
Tests for the bars-based export payload conversion (api/main.py).

/api/export_bars/{format} feeds client-supplied bars (e.g. a reviewed
CnstructPRO extraction) into the same shop-output writers as the engine
exports. The conversion must:
- parse feet-inches strings into INCHES (parse_ft_in returns feet),
- reject unusable rows loudly (by mark) instead of dropping them silently.
"""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from api.main import ExportBarIn, _bars_from_payload  # noqa: E402


def test_valid_row_converts_with_inch_units():
    bars, problems = _bars_from_payload([
        ExportBarIn(mark="400", size="#4", qty=6, length="8-9",
                    bend_type="1", leg_a="0-10", leg_b="8-0"),
    ])
    assert problems == []
    assert len(bars) == 1
    b = bars[0]
    assert b.length_in == 105.0  # 8'-9" — feet-inches, not decimal feet
    assert b.leg_a_in == 10.0
    assert b.leg_b_in == 96.0
    assert b.leg_c_in is None
    assert b.shape == "Str"  # default when client sends no shape
    assert b.source_rule == "imported_bars"


def test_decimal_feet_length_accepted():
    bars, problems = _bars_from_payload([
        ExportBarIn(mark="1", size="#5", qty=1, length="5.5"),
    ])
    assert problems == []
    assert bars[0].length_in == 66.0


def test_unusable_rows_reported_by_mark_not_dropped():
    bars, problems = _bars_from_payload([
        ExportBarIn(mark="999", size="#4", qty=6, length=""),
        ExportBarIn(mark="998", size="", qty=1, length="4-0"),
        ExportBarIn(mark="997", size="#5", qty=0, length="4-0"),
    ])
    assert bars == []
    assert len(problems) == 3
    assert any("999" in p and "length" in p for p in problems)
    assert any("998" in p and "size" in p for p in problems)
    assert any("997" in p and "quantity" in p for p in problems)


def test_review_flag_and_refs_pass_through():
    bars, problems = _bars_from_payload([
        ExportBarIn(mark="401", size="#4", qty=10, length="4-4",
                    notes="mat and footing", ref="Detail 1/S3",
                    review_flag="quantity inferred from spacing"),
    ])
    assert problems == []
    b = bars[0]
    assert b.notes == "mat and footing"
    assert b.ref == "Detail 1/S3"
    assert b.review_flag == "quantity inferred from spacing"


# ── Edited-rows export (bar_row_to_dict → bar_row_from_dict) ─────────────────
# The classic export endpoints accept the client's on-screen rows (possibly
# user-edited) in the bar_row_to_dict JSON shape. The round trip must preserve
# everything the writers consume.

def test_bar_row_dict_round_trip():
    from api.serializers import bar_row_to_dict, bar_row_from_dict
    from vistadetail.engine.schema import BarRow

    orig = BarRow(mark="CB", size="#5", qty=24, length_in=105.0, shape="C",
                  bend_type="11", leg_a_in=80.0, leg_b_in=12.0, leg_c_in=14.0,
                  notes="A(=6'-8\") + B + C", ref="D89A", source_rule="rule_hw_c")
    back = bar_row_from_dict(bar_row_to_dict(orig))
    for attr in ("mark", "size", "qty", "length_in", "shape", "bend_type",
                 "leg_a_in", "leg_b_in", "leg_c_in", "leg_d_in", "leg_g_in",
                 "notes", "ref", "review_flag", "source_rule"):
        assert getattr(back, attr) == getattr(orig, attr), attr


def test_bar_row_from_dict_carries_user_edits():
    from api.serializers import bar_row_to_dict, bar_row_from_dict
    from vistadetail.engine.schema import BarRow

    d = bar_row_to_dict(BarRow(mark="V1", size="#4", qty=9, length_in=79.0,
                               shape="Str"))
    d["qty"] = 99                      # the user edited the quantity
    d["notes"] = "field change"
    back = bar_row_from_dict(d)
    assert back.qty == 99
    assert back.notes == "field change"
