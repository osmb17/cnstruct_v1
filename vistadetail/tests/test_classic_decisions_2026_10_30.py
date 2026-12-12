"""Classic engineering decisions recorded 2026-10-30, and the circular-cage
vertical-quantity rule.

Bend types (labels and leg letters only -- no cut length, quantity or weight
moves):
* Existing type 8 bars stay type 8.
* G4/G6 wall U-bars are not relabelled to type 17.
* The G06 circular-cage rack brace stays type 2 (see also test_bend_type17).
* GT1 curb U: left exactly as the engine writes it (type 2, A 3'-0" / B 0'-6" /
  G 0'-6", flagged). Dane says GT1 uses a symmetrical U; the source drawing and
  barlist were not available to confirm which leg is the body, so nothing moves.
* aSa: a type 17 L exports with D blank (compatibility with the receiving
  system is still unverified), and Structure carries the CNStruct Unit.

Circular cage verticals:
* A typed quantity is kept.
* No quantity + a circumferential spacing: ceil(pi x D_cl / s) on the
  bar-centerline circle, D_cl = (hole - 2 x cover) - 2 x ring db - vert db.
* Both typed and disagreeing: quantity kept, conflict flagged.
* Neither: refused (422); a quantity is never invented.
* Ring count, vertical length, spiral end turns and T3 (no hooks) default are
  unchanged.
"""
from __future__ import annotations

import contextlib
import io
import math
import xml.etree.ElementTree as ET

import pytest

from vistadetail.engine import calculator
from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.rules.cage_rules import (
    VERT_QTY_SPACING_CONFLICT,
    vert_centerline_diameter_in,
    vert_count_for_spacing,
)
from vistadetail.engine.templates import TEMPLATE_REGISTRY, alias_seed_inputs, resolve_template


def _rows(name, **inputs):
    tpl = resolve_template(name)
    raw = alias_seed_inputs(name, dict(tpl.input_defaults(), **inputs))
    with contextlib.redirect_stdout(io.StringIO()):
        return generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)


def _by_rule(rows, rule):
    return [b for b in rows if b.source_rule == rule]


# ── bend types ───────────────────────────────────────────────────────────────

def test_type_8_bars_stay_type_8_everywhere(monkeypatch):
    """Every row the engine types 8 is still 8 after the type 17 pass.

    2026-11-10: Junction right angles no longer write type 8 (Dane: a right
    angle is never type 8), so the box culvert's field-bent b-bar (roof tail
    left straight) is the remaining type 8 row; it is run explicitly so the
    check never passes vacuously."""
    seen = 0
    cases = [(n, t, dict(t.input_defaults())) for n, t in TEMPLATE_REGISTRY.items()]
    bc = TEMPLATE_REGISTRY["Box Culvert"]
    cases.append(("Box Culvert", bc, {**bc.input_defaults(), "b_bar_roof_tail": "Straight (field bent)"}))
    for name, tpl, raw in cases:
        with monkeypatch.context() as m:
            m.setattr(calculator, "load_gold_override", lambda *a: None)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    rows = generate_barlist(tpl, dict(raw),
                                            ReasoningLogger(sheet=None), call_ai=False)
                    m.setattr(calculator, "_apply_dane_bend_types", lambda bars, log: 0)
                    old = generate_barlist(tpl, dict(raw),
                                           ReasoningLogger(sheet=None), call_ai=False)
            except (ValueError, RuntimeError):
                continue
        for o, n in zip(old, rows):
            if str(o.bend_type) == "8":
                seen += 1
                assert str(n.bend_type) == "8", (name, o.mark)
    assert seen > 0


@pytest.mark.parametrize("inlet", ["G4", "G6"])
def test_g4_g6_wall_u_bars_are_type_17(inlet):
    """Reversed 2026-11-25 by Dane ("type 17 for one foot and above"): the
    G4/G6 wall U-bars now relabel to 17 like every other 1'-0" tail U."""
    rows = _rows("G Inlet", inlet_type=inlet)
    wall = [b for b in rows if b.source_rule == f"rule_{inlet.lower()}_wall_bars" and (b.shape or "") == "U"]
    assert wall, inlet
    assert all(str(b.bend_type) == "17" for b in wall)


def test_rectangular_cage_braces_keep_their_bend_type():
    rows = _rows("Rectangular Cage")
    braces = _by_rule(rows, "rule_rect_cage_braces")
    assert braces and all(str(b.bend_type) != "17" for b in braces)


def test_gt1_curb_u_is_left_as_written_pending_the_source_barlist():
    curb = _by_rule(_rows("GT1 Inlet"), "rule_gt1_curb")
    u = next(b for b in curb if b.shape == "U")
    assert (u.qty, u.size, u.bend_type) == (50, "#5", "2")
    assert (u.leg_a_in, u.leg_b_in, u.leg_g_in) == (36.0, 6.0, 6.0)
    assert u.review_flag                       # flagged for review, not relabelled


def test_asa_type17_l_bar_exports_with_blank_d():
    """Structure = Unit through the export API is covered by
    test_bend17_review_and_unit.test_asa_structure_is_the_clean_unit_*."""
    from web.exporters import make_release_xml

    rows = _rows("G Inlet")
    l17 = next(b for b in rows if b.shape == "L" and str(b.bend_type) == "17")
    assert l17.leg_d_in is None and l17.leg_b_in is not None and l17.leg_c_in is not None
    xml = make_release_xml(rows, {"Unit": "Unit 3", "Job #": "7788"}, "G Inlet")
    root = ET.fromstring(xml.encode())
    ns = {"a": "http://www.rebarsoftware.com/xml"}
    items = root.findall(".//a:Item", ns)
    item = items[[b.mark for b in rows].index(l17.mark)]
    dims = {d.findtext("a:DimID", namespaces=ns): d for d in item.findall(".//a:Dimension", ns)}
    assert item.findtext(".//a:BendID", namespaces=ns) == "17"
    assert "B" in dims and "C" in dims
    d = dims.get("D")
    assert d is None or not (d.findtext("a:Value", namespaces=ns) or d.findtext("a:DimValue", namespaces=ns) or "").strip()


# ── circular cage: vertical quantity ─────────────────────────────────────────

def _cage(**kw):
    rows = _rows("Circular Cage", **kw)
    return _by_rule(rows, "rule_cage_verticals")[0], rows


def test_centerline_diameter_is_od_minus_ring_and_vert_bars():
    # 3'-0" hole, 3" cover -> OD 30"; #5 ring (0.625) both sides, #5 vert (0.625)
    assert vert_centerline_diameter_in(3.0, 3.0, "#5", "#5") == pytest.approx(30 - 1.25 - 0.625)
    # cover is honoured
    assert vert_centerline_diameter_in(3.0, 4.0, "#5", "#5") == pytest.approx(28 - 1.25 - 0.625)


@pytest.mark.parametrize("dc,sp,want", [
    (28.125, 12.0, 8),        # pi*28.125 = 88.36 -> 7.36 -> 8
    (28.125, math.pi * 28.125 / 7, 7),  # a spacing that exactly fits 7 stays 7
    (10.0, 10.0, 4),          # 31.4 / 10 -> 3.14 -> 4
])
def test_count_for_spacing_never_exceeds_the_spacing(dc, sp, want):
    n = vert_count_for_spacing(dc, sp)
    assert n == want
    assert math.pi * dc / n <= sp + 1e-6


def test_count_for_spacing_rejects_bad_geometry():
    with pytest.raises(ValueError):
        vert_count_for_spacing(28.0, 0)
    with pytest.raises(ValueError):
        vert_count_for_spacing(-1.0, 12.0)


def test_typed_quantity_is_kept_and_default_is_unchanged():
    v1, _ = _cage()
    assert (v1.qty, v1.size, v1.length_in, v1.review_flag) == (4, "#5", 54.0, "")
    v1, _ = _cage(vert_count=10.0)
    assert v1.qty == 10


def test_quantity_from_spacing_when_count_is_blank():
    v1, _ = _cage(vert_count=None, vert_spacing_in=12.0)
    dc = vert_centerline_diameter_in(3.0, 3.0, "#5", "#5")
    assert v1.qty == math.ceil(math.pi * dc / 12.0) == 8
    assert v1.review_flag == ""
    v1, _ = _cage(vert_count="", vert_spacing_in=12.0, cover_in=4.0, ring_bar_size="#4")
    assert v1.qty == math.ceil(math.pi * vert_centerline_diameter_in(3.0, 4.0, "#4", "#5") / 12.0)


def test_schedule_ring_size_feeds_the_centerline():
    v1, _ = _cage(vert_count=None, vert_spacing_in=6.0, ring_schedule="#3 ties @9oc")
    assert v1.qty == math.ceil(math.pi * vert_centerline_diameter_in(3.0, 3.0, "#3", "#5") / 6.0)


def test_conflicting_quantity_and_spacing_keeps_quantity_and_flags():
    v1, _ = _cage(vert_count=6.0, vert_spacing_in=12.0)
    assert v1.qty == 6
    assert "disagrees" in v1.review_flag and "8 bars needed" in v1.review_flag
    # agreeing values raise no flag
    v1, _ = _cage(vert_count=8.0, vert_spacing_in=12.0)
    assert (v1.qty, v1.review_flag) == (8, "")
    assert "{qty}" in VERT_QTY_SPACING_CONFLICT


def test_missing_quantity_and_spacing_is_refused_not_invented():
    with pytest.raises(ValueError, match="not assumed"):
        _cage(vert_count=None)


def test_api_returns_422_when_no_quantity_or_spacing(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from api import db, history, main
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "h.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    c = TestClient(main.app)
    r = c.post("/api/generate", json={"template": "Circular Cage", "inputs": {"vert_count": ""}})
    assert r.status_code == 422 and "not assumed" in r.text
    # a cleared count with a spacing uses the spacing
    r = c.post("/api/generate", json={"template": "Circular Cage",
                                      "inputs": {"vert_count": "", "vert_spacing_in": "12"}})
    assert r.status_code == 200
    v1 = next(b for b in r.json()["bars"] if b["mark"] == "V1" or "Cage verts" in (b.get("notes") or ""))
    assert v1["qty"] == 8
    # a request that never sends vert_count keeps the default 4 (saved jobs)
    r = c.post("/api/generate", json={"template": "Circular Cage", "inputs": {}})
    assert r.status_code == 200


# ── circular cage: behaviour that must not move ──────────────────────────────

def test_ring_count_and_od_unchanged():
    _, rows = _cage()
    h1 = _by_rule(rows, "rule_cage_hoops_standard")[0]
    assert h1.qty == 4                                 # floor(54/16)+1 (gold rings16oc)
    assert h1.leg_o_in == pytest.approx(30.0) or h1.leg_c_in == pytest.approx(30.0) \
        or "2'-6\"" in (h1.notes or "")                # OD = 36 - 2x3
    _, rows = _cage(cover_in=4.0)
    h1 = _by_rule(rows, "rule_cage_hoops_standard")[0]
    assert "2'-4\"" in (h1.notes or "")                # OD = 36 - 2x4


def test_default_rings_have_no_hooks():
    _, rows = _cage()
    h1 = _by_rule(rows, "rule_cage_hoops_standard")[0]
    assert str(h1.bend_type) != "T13" and h1.leg_a_in is None and h1.leg_g_in is None


def test_spiral_end_turns_are_configurable_and_rings_ignore_them():
    _, two = _cage(transverse_type="Spiral")
    _, one = _cage(transverse_type="Spiral", spiral_end_turns=1.0)
    s2 = _by_rule(two, "rule_cage_hoops_standard")[0]
    s1 = _by_rule(one, "rule_cage_hoops_standard")[0]
    assert s2.length_in > s1.length_in               # 2 x 1 extra turn each end
    _, r2 = _cage(spiral_end_turns=2.0)
    _, r1 = _cage(spiral_end_turns=1.0)
    a = _by_rule(r2, "rule_cage_hoops_standard")[0]
    b = _by_rule(r1, "rule_cage_hoops_standard")[0]
    assert (a.qty, a.length_in) == (b.qty, b.length_in)


def test_extra_end_rings_only_when_the_schedule_says_so():
    _, plain = _cage(ring_schedule="rings @12oc")
    _, extra = _cage(ring_schedule="2 extra rings top and bottom, rings @12oc")
    q_plain = _by_rule(plain, "rule_cage_hoops_standard")[0].qty
    q_extra = _by_rule(extra, "rule_cage_hoops_standard")[0].qty
    assert q_extra > q_plain


def test_vertical_length_is_labelled_provisional_in_the_reasoning():
    tpl = resolve_template("Circular Cage")
    log = ReasoningLogger(sheet=None)
    with contextlib.redirect_stdout(io.StringIO()):
        generate_barlist(tpl, dict(tpl.input_defaults()), log, call_ai=False)
    text = repr(getattr(log, "entries", None) or getattr(log, "_entries", None) or log.__dict__)
    assert "PROVISIONAL" in text
