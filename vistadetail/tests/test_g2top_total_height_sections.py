"""
G2 Inlet Top: Total Height on the drawings + the G2 Inlet sections (2026-09-28).

On the plain Top, Total Height is drawings-only: the Top Slab Plan's HEIGHTS
key and Section C-C show it; the barlist still runs off H. The Top carries the
G2 Inlet's C-C and H-H, routed the way the box routes them. Also: S500 (V2)
is off Section F-F on the Expanded Top / Expanded box for now.
"""
from __future__ import annotations

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web import bar_zones, view_policy

NAME = "G2 Inlet Top"
TPL = TEMPLATE_REGISTRY[NAME]
BASE = {"x_dim_ft": 68/12, "y_dim_ft": 5.0, "wall_thick_in": 9,
        "wall_height_ft": 7.0, "grate_type": "Type 24", "num_structures": 1}
CC, HH = "Section C-C (D72B)", "Section H-H (D72B)"


def _raw(total=None):
    raw = TPL.input_defaults()
    raw.update(BASE)
    if total is not None:
        raw["total_height_ft"] = total
    return raw


def _bars(total=None):
    bars = generate_barlist(TPL, _raw(total), ReasoningLogger(sheet=None), call_ai=False)
    return [(b.mark, b.size, b.qty, round(b.length_in, 3), b.notes) for b in bars]


def _grab_texts(monkeypatch):
    from web import diagram_gen as dg
    seen: list[str] = []

    def grab(fig, dpi=200):
        for ax in fig.axes:
            seen.extend(t.get_text() for t in ax.texts)
        import matplotlib.pyplot as plt
        plt.close(fig)
        return b"png"
    monkeypatch.setattr(dg, "_to_png", grab)
    return dg, seen


def test_total_height_is_an_optional_input_that_does_not_move_the_barlist():
    field = next(f for f in TPL.inputs if f.name == "total_height_ft")
    assert getattr(field, "optional", False)
    assert _bars(None) == _bars(9.5) == _bars(20.0)


@pytest.mark.parametrize("total, shown", [(9.5, "9'-6\""), (12.0, "12'-0\"")])
def test_plan_key_shows_entered_total_height(monkeypatch, total, shown):
    dg, texts = _grab_texts(monkeypatch)
    assert dg.get_diagram_live(NAME, _raw(total)) == b"png"
    assert f"TOTAL HEIGHT\n{shown}" in texts
    assert "H\n7'-0\"" in texts and "HEIGHTS (N.T.S.)" in texts
    assert not any("from top of existing" in t for t in texts)   # old H arrow gone


def test_plan_key_blank_total_is_label_only(monkeypatch):
    dg, texts = _grab_texts(monkeypatch)
    dg.get_diagram_live(NAME, _raw(None))
    assert "TOTAL HEIGHT" in texts
    assert not any(t.startswith("TOTAL HEIGHT\n") for t in texts)


def test_sections_are_the_g2_inlet_pair_with_total_h_on_cc(monkeypatch):
    dg, texts = _grab_texts(monkeypatch)
    labels = [v[0] for v in dg.get_section_views_live(NAME, _raw(9.5))]
    assert labels == [CC, HH]
    assert "Total H\n9'-6\"" in texts


def test_cc_blank_total_is_label_only(monkeypatch):
    dg, texts = _grab_texts(monkeypatch)
    dg.get_section_views_live(NAME, _raw(None))
    assert "Total H" in texts
    assert not any(t.startswith("Total H\n") for t in texts)


def test_section_views_carry_marks():
    for view in (CC, HH):
        assert (NAME, "*", view) in view_policy.VIEW_POLICY


@pytest.mark.parametrize("rule, mark, cc, hh", [
    ("rule_g2_horizontals",    "H1",  "wall_upper",      "wall_upper"),
    ("rule_g2_horizontals",    "H2",  None,              None),
    ("rule_g2_horizontals",    "H3",  "wall_lower",      "wall_lower"),
    ("rule_g2_horizontals",    "H4",  None,              None),
    ("rule_g2top_verticals",   "V1",  "wall_bottom",     "wall_bottom"),
    ("rule_g2top_verticals",   "V2",  "wall_grate_side", None),
    ("rule_g2_ab_bars",        "A1",  "gutter",          "gutter"),
    ("rule_g2_ab_bars",        "B1",  "deck",            "deck"),
    ("rule_g2top_right_angle", "RA1", "corner_outside",  "corner_outside"),
    ("rule_g2_hoops",          "HP1", "grate_level",     "grate_level"),
])
def test_section_routing_matches_g2_inlet(rule, mark, cc, hh):
    got = [bar_zones.zone_for(NAME, rule, mark, v)[0] for v in (CC, HH)]
    assert got == [cc, hh]


@pytest.mark.parametrize("tpl, rule", [
    ("G2 Expanded Inlet Top", "rule_g2exptop_verticals"),
    ("G2 Expanded Inlet",     "rule_g2exp_verticals")])
def test_v2_is_off_section_ff(tpl, rule):
    assert bar_zones.zone_for(tpl, rule, "V2", "Section F-F (D72B)")[0] is None
    assert bar_zones.zone_for(tpl, rule, "V2", "Section C-C (D72B)")[0] == "wall_grate_side"
