"""
Junction Structure barlist runs bottom to top (Dane, 2026-09-14 markup).

His margin note on the junction barlist: "invert -> walls -> roof, organize
barlist to be all items from bottom to top". His hand numbers on the same sheet
(S405 invert 'a', S406 invert long., S407 wall 'e' verts, S409 roof 'a', S410
roof inner long., S411 roof outer long.; S408 wall horiz on his wall section)
fix the sequence of ten families. "interior" is struck on both wall rows and
"verts" written in.

Only that confirmed scope moves. Rows his sheet does not place keep their rule
order after the roof, and no row's contents change: the order is the only
thing that moves, and marks follow it because they are positional.
"""
from __future__ import annotations

import contextlib
import io
from dataclasses import asdict

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from vistadetail.engine.templates.base import BaseTemplate
from vistadetail.engine.templates.junction_structure import (
    JunctionStructureTemplate, _BOTTOM_TO_TOP)

JUNCTION = "Junction Structure"

# Dane's 2026-09-14 markup case (HPSCAN_20260914040650556).
DANE_0914 = {"span_ft": 7.0, "d1_in": 36, "d2_in": 48, "length_ft": 6.0,
             "hb_ft": 7.0, "max_earth_cover_ft": 10, "has_manhole": "yes",
             "lateral_offset_c_in": 7.0}

CASES = {
    "dane_0914": DANE_0914,
    "defaults": {},
    "no_manhole": {**DANE_0914, "has_manhole": "no"},
    "side_pipe": {**DANE_0914, "side_pipe_dia_in": "24"},
    "custom_mode": {**DANE_0914, "use_custom_params": "yes", "custom_bs_in": "10"},
}


def _run(overrides, *, rule_order=False):
    t = TEMPLATE_REGISTRY[JUNCTION]
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    raw.update(overrides)
    with contextlib.redirect_stdout(io.StringIO()):
        if rule_order:      # the pre-change order: rules as emitted
            orig = JunctionStructureTemplate.order_rows
            JunctionStructureTemplate.order_rows = BaseTemplate.order_rows
            try:
                return generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
            finally:
                JunctionStructureTemplate.order_rows = orig
        return generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)


def _fab(b):
    """Everything about a row except its positional mark."""
    d = asdict(b)
    d.pop("mark")
    return d


def _key(d):
    return repr(sorted(d.items()))


# ── Order ────────────────────────────────────────────────────────────────

def test_dane_case_runs_invert_walls_roof():
    rule_marks = [b.rule_mark for b in _run(DANE_0914)]
    assert rule_marks[:10] == list(_BOTTOM_TO_TOP)


def test_rows_his_sheet_does_not_place_keep_rule_order_after_the_roof():
    for name, case in CASES.items():
        new = [b.rule_mark for b in _run(case)]
        old = [b.rule_mark for b in _run(case, rule_order=True)]
        listed = [m for m in new if m in _BOTTOM_TO_TOP]
        assert new[:len(listed)] == listed, name
        assert new[len(listed):] == [m for m in old if m not in _BOTTOM_TO_TOP], name


def test_straight_marks_follow_his_hand_numbering():
    """His S405..S411 are the engine's S400..S406, in the same order."""
    by_rule = {b.rule_mark: b.mark for b in _run(DANE_0914)}
    assert [by_rule[m] for m in ("JA2S", "JD1", "JE1", "JC1", "JA1S", "JL1", "JL2")] == [
        "S400", "S401", "S402", "S403", "S404", "S405", "S406"]


def test_marks_stay_unique():
    for name, case in CASES.items():
        marks = [b.mark for b in _run(case)]
        assert len(marks) == len(set(marks)), name


# ── Nothing but the order (and two notes) moves ─────────────────────────

@pytest.mark.parametrize("name", sorted(CASES))
def test_fabrication_data_is_unchanged(name):
    new = [_fab(b) for b in _run(CASES[name])]
    old = [_fab(b) for b in _run(CASES[name], rule_order=True)]
    assert sorted(map(_key, new)) == sorted(map(_key, old))


def test_weight_and_bar_count_unchanged():
    from vistadetail.engine.hooks import BAR_WEIGHT_LB_FT
    for name, case in CASES.items():
        wt = lambda bars: round(sum(BAR_WEIGHT_LB_FT[b.size] * b.length_in / 12 * b.qty
                                    for b in bars), 6)
        new, old = _run(case), _run(case, rule_order=True)
        assert wt(new) == wt(old), name
        assert sum(b.qty for b in new) == sum(b.qty for b in old), name


def test_wall_rows_say_verts_not_interior():
    notes = {b.rule_mark: b.notes for b in _run(DANE_0914)}
    assert notes["JE1"].startswith("Wall verts 'e' bars @")
    assert notes["JB1"].startswith("Wall verts 'b' bars @")
    assert not any("interior" in n.lower() for n in notes.values())


# ── Exports follow the new order without changing format ────────────────

def test_asa_release_lists_rows_in_barlist_order():
    from xml.etree import ElementTree as ET
    from web.exporters import make_release_xml
    from vistadetail.engine.schema import is_draft_row
    bars = [b for b in _run(DANE_0914) if not is_draft_row(b)]   # drafts never reach aSa
    xml = make_release_xml(bars, {}, JUNCTION, {"Job #": "T", "Unit": "JS-1"})
    ns = {"a": "http://www.rebarsoftware.com/xml"}
    items = ET.fromstring(xml.encode()).findall(".//a:Item", ns)
    assert [int(i.find("a:Quantity", ns).text) for i in items] == [b.qty for b in bars]


# ── The calculator only lets a template permute its rows ─────────────────

def test_order_rows_may_not_drop_a_row(monkeypatch):
    monkeypatch.setattr(JunctionStructureTemplate, "order_rows", lambda self, bars: bars[1:])
    with pytest.raises(RuntimeError, match="permute"):
        _run(DANE_0914)
