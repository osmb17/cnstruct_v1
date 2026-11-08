"""Bend type 17 (Dane Rios, 2026-10-23).

* L / right-angle bars: type 1 -> 17, C = long leg, B = short leg, D blank.
* U-bars with tails >= 1'-0": type 2 -> 17, B and D = tails, C = body.
* U-bars with tails < 1'-0": stay type 2 (A, B, G).

Only the label and the leg letters move. The bends are the same 90-degree
bends, so cut length, quantity and weight must be identical to the old run for
every template; the parity sweep below holds the engine to that.
"""
from __future__ import annotations

import contextlib
import io

import pytest

from vistadetail.engine import calculator
from vistadetail.engine.bend_types import (
    BEND_TYPE_DIMS,
    l_bar_legs,
    to_dane_bend_type,
    u_bar_legs,
)
from vistadetail.engine.calculator import barlist_total_weight_lb, generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow
from vistadetail.engine.templates import TEMPLATE_REGISTRY, alias_seed_inputs, resolve_template


def _bar(**kw) -> BarRow:
    base = dict(mark="X", size="#4", qty=1, length_in=0.0, shape="U", bend_type="2")
    base.update(kw)
    return BarRow(**base)


# ── the relabel itself ──────────────────────────────────────────────────────

def test_type17_chart_is_b_c_d():
    assert BEND_TYPE_DIMS["17"] == ["B", "C", "D"]


def test_l_bar_long_leg_is_c_short_leg_is_b():
    b = _bar(shape="L", bend_type="1", leg_a_in=81.0, leg_b_in=12.0, length_in=92.25)
    assert to_dane_bend_type(b)
    assert (b.bend_type, b.leg_a_in, b.leg_b_in, b.leg_c_in, b.leg_d_in, b.leg_g_in) == \
        ("17", None, 12.0, 81.0, None, None)
    assert b.length_in == 92.25


def test_l_bar_order_does_not_matter():
    """The OL/GOL extension horizontal writes its 12" corner as A."""
    b = _bar(shape="L", bend_type="1", leg_a_in=12.0, leg_b_in=111.0)
    to_dane_bend_type(b)
    assert (b.leg_b_in, b.leg_c_in) == (12.0, 111.0)


@pytest.mark.parametrize("tail", [12.0, 24.0, 43.0])
def test_long_tail_u_becomes_17(tail):
    b = _bar(leg_a_in=tail, leg_b_in=30.0, leg_g_in=tail)
    assert to_dane_bend_type(b)
    assert (b.bend_type, b.leg_a_in, b.leg_b_in, b.leg_c_in, b.leg_d_in, b.leg_g_in) == \
        ("17", None, tail, 30.0, tail, None)


@pytest.mark.parametrize("a,g", [(6.0, 6.0), (11.99, 12.0), (36.0, 6.0)])
def test_short_tail_u_stays_type_2(a, g):
    """Both tails must reach 1'-0"; GT1's curb U (3'-0"/0'-6") stays type 2."""
    b = _bar(leg_a_in=a, leg_b_in=6.0, leg_g_in=g)
    assert not to_dane_bend_type(b)
    assert (b.bend_type, b.leg_a_in, b.leg_b_in, b.leg_g_in) == ("2", a, 6.0, g)


def test_untyped_u_prints_as_2_so_it_converts():
    b = _bar(bend_type="", leg_a_in=12.0, leg_b_in=48.0, leg_g_in=12.0)
    assert to_dane_bend_type(b)
    assert b.bend_type == "17"


@pytest.mark.parametrize("kw", [
    # box culvert a-bar: a hooked type 1 with J, a real type 1
    dict(shape="C", bend_type="1", leg_a_in=8.0, leg_b_in=107.0, leg_j_in=6.0),
    # retaining wall e-bar: body + standard hook
    dict(shape="Hook", bend_type="1", leg_a_in=131.0, leg_g_in=9.0),
    # type 8 L (mat hooks, junction right angles): waits on Dane, not moved here
    dict(shape="L", bend_type="8", leg_a_in=24.0, leg_b_in=24.0),
    dict(shape="L", bend_type="", leg_a_in=12.0, leg_b_in=63.0),
])
def test_other_bars_untouched(kw):
    b = _bar(**kw)
    before = dict(vars(b))
    assert not to_dane_bend_type(b)
    assert vars(b) == before


def test_idempotent():
    b = _bar(leg_a_in=12.0, leg_b_in=30.0, leg_g_in=12.0)
    to_dane_bend_type(b)
    after = dict(vars(b))
    assert not to_dane_bend_type(b)
    assert vars(b) == after


def test_leg_accessors_read_both_labellings():
    old_u = _bar(leg_a_in=12.0, leg_b_in=30.0, leg_g_in=12.0)
    new_u = _bar(leg_a_in=12.0, leg_b_in=30.0, leg_g_in=12.0)
    to_dane_bend_type(new_u)
    assert u_bar_legs(old_u) == u_bar_legs(new_u) == (12.0, 30.0, 12.0)
    old_l = _bar(shape="L", bend_type="1", leg_a_in=12.0, leg_b_in=111.0)
    new_l = _bar(shape="L", bend_type="1", leg_a_in=12.0, leg_b_in=111.0)
    to_dane_bend_type(new_l)
    assert l_bar_legs(old_l) == l_bar_legs(new_l) == (111.0, 12.0)


# ── Dane's own examples ─────────────────────────────────────────────────────

def _rows(name: str, **inputs) -> list[BarRow]:
    tpl = resolve_template(name)
    raw = alias_seed_inputs(name, dict(tpl.input_defaults(), **inputs))
    return generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)


def test_g_inlet_302_and_400_match_dane():
    """G Inlet: mk 400 B 1'-0" C 2'-6" D 1'-0"; mk 302 B 1'-0", C the leg, D blank."""
    by_mark = {b.mark: b for b in _rows("G Inlet")}
    tw = by_mark["400"]
    assert (tw.bend_type, tw.leg_b_in, tw.leg_c_in, tw.leg_d_in) == ("17", 12.0, 30.0, 12.0)
    assert tw.leg_a_in is None and tw.leg_g_in is None
    vb = by_mark["302"]
    assert (vb.shape, vb.bend_type, vb.leg_b_in, vb.leg_d_in) == ("L", "17", 12.0, None)
    assert vb.leg_c_in > vb.leg_b_in and vb.leg_a_in is None


def test_cage_rack_brace_stays_type_2():
    """Decision 2026-10-30: the G06 circular-cage rack brace (2 x #4,
    2'-5" top, 1'-0" legs) stays bend type 2 A/B/G even though both tails are
    1'-0" -- it is excluded from the type 17 relabel by rule."""
    bars = _rows("Circular Cage", cage_depth_ft=5.0, hole_diameter_ft=3.0)
    brace = next(b for b in bars if b.source_rule == "rule_cage_rack_braces")
    assert (brace.qty, brace.size, brace.bend_type) == (2, "#4", "2")
    assert (brace.leg_a_in, brace.leg_b_in, brace.leg_g_in) == (12.0, 29.0, 12.0)
    assert brace.leg_c_in is None and brace.leg_d_in is None
    assert brace.length_in == pytest.approx(53.0)


_G2_TEMPLATES = ["G2 Inlet", "G2 Inlet Top", "G2 Expanded Inlet", "G2 Expanded Inlet Top"]
_G2_RA_RULES = ("rule_g2_right_angle", "rule_g2top_right_angle", "rule_g2exptop_right_angle")
_G2_HORZ_RULES = ("rule_g2_horizontals", "rule_g2exp_horizontals")


def _g2_cases():
    """Each G2 template at its defaults, every choice flipped, and with pipes."""
    for name in _G2_TEMPLATES:
        tpl = TEMPLATE_REGISTRY[name]
        base = tpl.input_defaults()
        yield name, {}
        for f in tpl.inputs:
            for choice in (f.choices or []):
                if str(base.get(f.name)) != choice:
                    yield name, {f.name: choice}
        if "num_pipes" in base:
            yield name, {"num_pipes": 2}


@pytest.mark.parametrize("name,inputs", list(_g2_cases()))
def test_g2_barlists_have_no_type_17(name, inputs):
    """Owner 2026-11-08: no type 17 anywhere on a G2 barlist."""
    bars = _rows(name, **inputs)
    assert [b.mark for b in bars if str(b.bend_type).strip() == "17"] == []


@pytest.mark.parametrize("name", _G2_TEMPLATES)
def test_g2_right_angles_and_horizontals_are_type_1(name):
    """Owner 2026-11-08: the outside right angles (A = deck, B = vert) and the
    1'-0" hook-EE horizontals (A, B = body, G) print as bend type 1."""
    bars = _rows(name)
    ras = [b for b in bars if b.source_rule in _G2_RA_RULES]
    horz = [b for b in bars if b.source_rule in _G2_HORZ_RULES]
    assert horz, f"{name}: no horizontal rows"
    for b in ras:
        assert (b.shape, b.bend_type) == ("L", "1")
        assert b.leg_a_in is not None and b.leg_b_in is not None
        assert b.leg_c_in is None and b.leg_d_in is None
    for b in horz:
        assert (b.shape, b.bend_type) == ("U", "1")
        assert (b.leg_a_in, b.leg_g_in) == (12.0, 12.0) and b.leg_b_in
        assert b.leg_c_in is None and b.leg_d_in is None


@pytest.mark.parametrize("name", ["G2 Inlet", "G2 Expanded Inlet"])
def test_g2_pipe_opening_u_bar_is_type_2(name):
    """Owner 2026-11-08: the straight pipe-opening U (1'-2\" legs EE) is type 2."""
    pb = [b for b in _rows(name, num_pipes=2)
          if b.source_rule.endswith("pipe_bars") and b.shape == "U"]
    assert pb and all(b.bend_type == "2" for b in pb)
    assert all((b.leg_a_in, b.leg_g_in) == (14.0, 14.0) for b in pb)


# ── engine-wide parity: nothing but the label and letters moves ─────────────

def _cases():
    """Defaults, plus each choice field flipped one value at a time."""
    for name, tpl in TEMPLATE_REGISTRY.items():
        base = tpl.input_defaults()
        yield name, base
        for f in tpl.inputs:
            for choice in (f.choices or [])[:6]:
                if str(base.get(f.name)) != choice:
                    yield name, dict(base, **{f.name: choice})


def _run(name, raw, relabel: bool, monkeypatch):
    tpl = TEMPLATE_REGISTRY[name]
    with monkeypatch.context() as m:
        m.setattr(calculator, "load_gold_override", lambda *a: None)
        if not relabel:
            m.setattr(calculator, "_apply_dane_bend_types", lambda bars, log: 0)
        with contextlib.redirect_stdout(io.StringIO()):
            return generate_barlist(tpl, dict(raw), ReasoningLogger(sheet=None), call_ai=False)


_LEGS = ("leg_a_in", "leg_b_in", "leg_c_in", "leg_d_in", "leg_g_in")


def test_every_template_keeps_cut_length_qty_and_weight(monkeypatch):
    checked = relabelled = 0
    for name, raw in _cases():
        try:
            old = _run(name, raw, False, monkeypatch)
        except (ValueError, RuntimeError):
            continue                       # an invalid choice combination
        new = _run(name, raw, True, monkeypatch)
        assert len(new) == len(old), name
        for o, n in zip(old, new):
            where = f"{name} {raw} {o.mark}"
            assert (n.mark, n.size, n.qty, n.length_in, n.shape, n.notes, n.source_rule) == \
                (o.mark, o.size, o.qty, o.length_in, o.shape, o.notes, o.source_rule), where
            legs_o = sum(getattr(o, a) or 0.0 for a in _LEGS)
            legs_n = sum(getattr(n, a) or 0.0 for a in _LEGS)
            assert legs_n == pytest.approx(legs_o), where   # same out-to-out legs
            if n.bend_type != o.bend_type:
                relabelled += 1
                assert n.bend_type == "17" and o.bend_type in ("1", "2", ""), where
                assert n.leg_a_in is None and n.leg_g_in is None, where
                # the type 17 letters pass the bend-dimension gate
                assert "bend-dim mismatch" not in (n.review_flag or ""), where
            else:
                assert [getattr(n, a) for a in _LEGS] == [getattr(o, a) for a in _LEGS], where
        assert barlist_total_weight_lb(new) == pytest.approx(barlist_total_weight_lb(old)), name
        checked += 1
    assert checked > 50 and relabelled > 50, (checked, relabelled)


# ── exports carry the new type and letters, weight unchanged ────────────────

def test_exports_show_type_17_with_b_c_d(monkeypatch):
    import xml.etree.ElementTree as ET

    from web.exporters import make_release_xml, make_xlsx

    new = _run("G Inlet", TEMPLATE_REGISTRY["G Inlet"].input_defaults(), True, monkeypatch)
    old = _run("G Inlet", TEMPLATE_REGISTRY["G Inlet"].input_defaults(), False, monkeypatch)

    # CSV: the Bend # column reads 17 and the legs sit under B, C, D.
    rows = calculator.barlist_to_rows(new)
    hdr = rows[0]
    tw = next(r for r in rows[1:] if r[0] == "400")
    assert tw[hdr.index("Bend #")] == "17"
    assert [tw[hdr.index(k)] for k in ("A", "B", "C", "D", "G")] == ["", "1'-0\"", "2'-6\"", "1'-0\"", ""]

    # aSa: BendID 17 with B/C/D dimensions; weights identical to the type 2 run.
    ns = {"a": "http://www.rebarsoftware.com/xml"}
    def items(bars):
        root = ET.fromstring(make_release_xml(bars, None, "G Inlet").encode())
        return root.findall(".//a:Item", ns)
    new_items, old_items = items(new), items(old)
    assert [i.findtext("a:Weight", namespaces=ns) for i in new_items] == \
        [i.findtext("a:Weight", namespaces=ns) for i in old_items]
    assert [i.findtext("a:TotLength", namespaces=ns) for i in new_items] == \
        [i.findtext("a:TotLength", namespaces=ns) for i in old_items]
    first = new_items[[b.mark for b in new].index("400")]
    assert first.findtext(".//a:BendID", namespaces=ns) == "17"
    assert [d.findtext("a:DimID", namespaces=ns) for d in first.findall(".//a:Dimension", ns)] == \
        ["B", "C", "D"]

    # XLSX: C and D columns are present once a type 17 row is on the list.
    import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(make_xlsx(new, "G Inlet"))).active
    header = [c.value for c in ws[4]]
    assert {"BEND #", "B", "C", "D"} <= set(header)


def test_sketch_payload_draws_17_by_type():
    from web.shapes import BEND_FIGURE_ANCHORS, bend_shape_geometry
    geo = bend_shape_geometry()
    assert "17" in geo["type_first"]
    assert [leg["letter"] for leg in geo["paths"]["17"]] == ["B", "C", "D"]
    assert set(BEND_FIGURE_ANCHORS["17"]) == {"B", "C", "D"}
