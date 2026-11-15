"""Bar-mark accuracy on the shop-drawing sheets (web/ink_anchors.py,
web/bar_zones.NO_MARK_VIEWS, the ink specs in web/diagram_gen.py).

The standard is the one set on 2026-09-13 against Waldo's hand-corrected
sheets (VistaSteel/Diagramcorrection): a leader is only allowed on a drawing
that DRAWS the bar it names, and then its tip must sit on that bar -- the
exact dot when the bar is seen end-on, the exact line when it runs in the
page -- not beside it and not on the concrete. These tests check the shipped
PNG, so they see what the PDF and the app see.

Two inputs per structure: the traced bases do not move with the inputs, but
the barlist does (counts, which bars exist), and the join must survive it.
"""
from __future__ import annotations

import contextlib
import io

import numpy as np
import pytest
from PIL import Image

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web import bar_zones, diagram_gallery, diagram_gen, ink_anchors
from web.pdf_shopdrawings import bar_tag_key

# Inputs off the corrected sheets, plus a second valid set per structure.
CASES = {
    "G2 Inlet": [
        {"x_dim_ft": 5.5, "wall_height_ft": 4, "wall_thick_in": 9},
        {"x_dim_ft": 7, "wall_height_ft": 6.5, "wall_thick_in": 9},
    ],
    "Junction Structure": [
        {"d1_in": 36, "d2_in": 48, "span_ft": 7, "length_ft": 6, "hb_ft": 7,
         "has_manhole": "yes", "side_pipe_dia_in": "None"},
        {"d1_in": 24, "d2_in": 30, "span_ft": 5, "length_ft": 8, "hb_ft": 9,
         "has_manhole": "no", "side_pipe_dia_in": "18"},
    ],
    "Straight Headwall": [
        {"wall_width_ft": 8, "wall_height_ft": 3.9167, "pipe_qty": 0},
        {"wall_width_ft": 12, "wall_height_ft": 6, "pipe_qty": 1,
         "pipe_dia_in": "24\""},
    ],
    "GO Inlet":  [{"y_dim_ft": 6.5, "wall_thick_in": 6}, {"y_dim_ft": 4.0, "wall_thick_in": 6}],
    "GDO Inlet": [{"y_dim_ft": 6.5, "wall_thick_in": 6}, {"y_dim_ft": 4.0, "wall_thick_in": 6}],
    "Box Culvert": [
        {"span_ft": 5, "height_ft": 2, "max_earth_cover_ft": 10},
        {"span_ft": 8, "height_ft": 6, "max_earth_cover_ft": 10},
    ],
}

# What each leader must touch on the corrected sheets: DOT (bar end-on) or
# LINE (bar in the page). Keyed by view name, then rule_mark.
EXPECT = {
    ("G2 Inlet", "Section C-C (D72B)"): {
        "B1": "DOT", "A1": "DOT", "HP1": "LINE", "RA1": "LINE", "V1": "LINE",
        "V2": "LINE", "H1": "DOT", "H3": "DOT", "BM1": "DOT", "BM2": "LINE"},
    ("G2 Inlet", "Section H-H (D72B)"): {
        "B1": "DOT", "A1": "DOT", "HP1": "LINE", "RA1": "LINE", "V1": "LINE",
        "H1": "DOT", "H3": "DOT"},
    ("GO Inlet", "Section A-A (D72E)"): {
        "HLT": "DOT", "HLB": "DOT", "VB": "LINE", "BM1": "LINE", "BM2": "DOT"},
    ("GDO Inlet", "Section B-B (D72E)"): {
        "HLT": "DOT", "HLB": "DOT", "VB": "LINE", "BM1": "LINE", "BM2": "DOT"},
    ("Junction Structure", "Section A-A (D91A)"): {
        "JA1U": "LINE", "JA1S": "LINE", "JL2": "DOT", "JL1": "DOT",
        "JA2U": "LINE", "JA2S": "LINE", "JD1": "DOT", "JD1H": "DOT", "JD2H": "DOT"},
    ("Junction Structure", "Section C-C (D91A)"): {
        "JA1U": "LINE", "JA1S": "LINE", "JL2": "DOT", "JL1": "DOT",
        "JA2U": "LINE", "JA2S": "LINE", "JD1": "DOT",
        "JE1": "LINE", "JB1": "LINE", "JC1": "DOT"},
    ("Junction Structure", "Section D-D (D91A)"): {
        "JA1U": "LINE", "JA1S": "LINE", "JL2": "DOT", "JL1": "DOT",
        "JA2U": "LINE", "JA2S": "LINE", "JD1": "DOT"},
    ("Straight Headwall", "Typical Section (D89)"): {
        "TW": "DOT", "LW": "DOT", "VW": "LINE", "CB": "LINE",
        "D1": "LINE", "LI": "DOT", "TF": "LINE"},
    ("Box Culvert", "Complete Typical Section (D80)"): {
        "A2": "LINE", "RL1": "DOT", "A1": "LINE", "I1": "DOT",
        "B1": "LINE", "E1": "LINE", "H1": "DOT"},
}

# Bars a corrected sheet must NOT tag (hidden, struck, or not separable).
FORBIDDEN = {
    ("G2 Inlet", "Section H-H (D72B)"): {"H2", "H4", "V2"},
    ("GO Inlet", "Section A-A (D72E)"): {"HWT", "HWB"},
    ("GDO Inlet", "Section B-B (D72E)"): {"HWT", "HWB"},
    ("Junction Structure", "Section A-A (D91A)"): {"JD1B", "JD2B", "JD1R", "JD1V",
                                                   "JD2R", "JD2V", "JME"},
    ("Junction Structure", "Section D-D (D91A)"): {"JMH", "JME"},
    # Lateral / collar pages have no correction sheet yet: held back entirely
    # (bar_zones.zone_for whitelist), anchors registered but untagged.
    ("Junction Structure", "Section E-E (D91A)"): {"JPH", "JS1", "JX1", "JC1", "JA1U", "JA2U", "JD1"},
    ("Junction Structure", "Section C-C Optional (D91A)"): {"JA2U", "JA2S", "JD1", "JX1"},
    ("Junction Structure", "Section B-B (D91A)"): {"JPH", "JX1", "JS1", "JA1U", "JA2U"},
    ("Junction Structure", "Plan & Section"): {"JA2U", "JA2S", "JD1", "JE1",
                                              "JB1", "JC1", "JA1S", "JL1"},
    ("Straight Headwall", "Typical Section (D89)"): {"WS", "ST"},
}


def _render(template_name, extra):
    t = TEMPLATE_REGISTRY[template_name]
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    raw.update(extra)
    with contextlib.redirect_stdout(io.StringIO()), \
         contextlib.redirect_stderr(io.StringIO()):
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
        gallery = diagram_gallery.render_gallery(
            t.name, diagram_gallery.add_diagram_annotations(raw))
    return bars, gallery


def _tags(template_name, view, bars):
    """The (zone, bar) pairs the PDF draws on this view."""
    zones = view.get("zones") or {}
    table = (bar_zones.zone_map(template_name, view["name"])
             or bar_zones.zone_map(template_name))
    out = []
    for bar in bars:
        entry = table.get(bar_tag_key(bar))
        if entry and entry[0] in zones:
            out.append((entry[0], bar))
    return out


_KIND = {"dot": "DOT", "dot_in": "DOT", "vline": "LINE", "hline": "LINE",
         "row_line": "LINE", "ink": "LINE", "fixed": "FIXED"}


def _ink_under(png: bytes, x: float, y: float, r: int = 3) -> bool:
    """Dark ink within r px of a leader tip on the SHIPPED sheet."""
    a = np.asarray(Image.open(io.BytesIO(png)).convert("L"))
    H, W = a.shape
    px, py = int(round(x * (W - 1))), int(round(y * (H - 1)))
    return bool((a[max(0, py - r):py + r + 1, max(0, px - r):px + r + 1] < 140).any())


@pytest.fixture(scope="module")
def rendered():
    """Renders plus, per template, the KIND of ink spec behind every zone
    name the renderers resolved (the spec is what says 'this is a dot' or
    'this is the line'; the resolver only ever returns a point on that)."""
    out = {}
    kinds: dict[str, dict[str, str]] = {}
    orig_specs = diagram_gen._resolve_zone_specs
    orig_reg = diagram_gen._register_ink_zones
    current = {"t": None}

    def _log(name, spec):
        kinds.setdefault(current["t"], {})[name] = _KIND[spec[0]]

    def spy_specs(fname, zones, inset=0.0):
        for z in zones:
            _log(z[0], z[1])
        return orig_specs(fname, zones, inset=inset)

    def spy_reg(ax, img, specs, *, frac=True):
        for name, spec in specs:
            _log(name, spec)
        return orig_reg(ax, img, specs, frac=frac)

    # Sheet-replay drawers (the D72E GO / GDO sections and the other
    # linework replays) place their anchors on the sheet's own vectors and
    # say what they sit on through zone(..., kind=): the same statement an
    # ink spec makes, so it counts the same way.
    orig_zone = diagram_gen.zone

    def spy_zone(ax, name, x, y, *a, **k):
        if k.get("kind") in _KIND:
            _log(name, (k["kind"],))
        return orig_zone(ax, name, x, y, *a, **k)

    diagram_gen._resolve_zone_specs = spy_specs
    diagram_gen._register_ink_zones = spy_reg
    diagram_gen.zone = spy_zone
    try:
        for name, cases in CASES.items():
            current["t"] = name
            for i, extra in enumerate(cases):
                out[(name, i)] = _render(name, extra)
    finally:
        diagram_gen._resolve_zone_specs = orig_specs
        diagram_gen._register_ink_zones = orig_reg
        diagram_gen.zone = orig_zone
    out["kinds"] = kinds
    return out


@pytest.mark.parametrize("template_name,i",
                         [(n, i) for n, c in CASES.items() for i in range(len(c))])
def test_overview_views_carry_no_marks(rendered, template_name, i):
    """Isometrics, plans without a drawn mat, the headwall front elevation:
    concrete only, so no zones and therefore no leaders."""
    bars, gallery = rendered[(template_name, i)]
    for v in gallery:
        if not bar_zones.marks_allowed(template_name, v["kind"], v["name"]):
            assert v["zones"] == {}, f"{template_name} {v['name']} still carries zones"
            assert _tags(template_name, v, bars) == []


@pytest.mark.parametrize("template_name,i",
                         [(n, i) for n, c in CASES.items() for i in range(len(c))])
def test_every_leader_tip_touches_the_bar_it_names(rendered, template_name, i):
    """On the corrected sheets each tag's tip is on the kind of ink its bar is
    drawn as, on BOTH input sets."""
    bars, gallery = rendered[(template_name, i)]
    for v in gallery:
        expect = EXPECT.get((template_name, v["name"]))
        if not expect:
            continue
        kinds = rendered["kinds"][template_name]
        seen = {}
        for zone_name, bar in _tags(template_name, v, bars):
            z = v["zones"][zone_name]
            assert zone_name in kinds, (
                f"{template_name} {v['name']}: {bar.rule_mark} -> {zone_name} is "
                "a typed coordinate, not an ink spec")
            assert _ink_under(v["png"], z["x"], z["y"]), (
                f"{template_name} {v['name']}: {bar.rule_mark} tip at "
                f"({z['x']:.3f}, {z['y']:.3f}) has no ink under it")
            seen[bar.rule_mark] = kinds[zone_name]
        for mark, kind in expect.items():
            if not any(b.rule_mark == mark for b in bars):
                continue            # this input set does not produce the bar
            assert mark in seen, f"{template_name} {v['name']}: {mark} lost its tag"
            assert seen[mark] == kind, (
                f"{template_name} {v['name']}: {mark} is anchored to a "
                f"{seen[mark]} spec, the bar is drawn as a {kind}")


@pytest.mark.parametrize("template_name,i",
                         [(n, i) for n, c in CASES.items() for i in range(len(c))])
def test_hidden_or_struck_bars_carry_no_tag(rendered, template_name, i):
    bars, gallery = rendered[(template_name, i)]
    for v in gallery:
        forbid = FORBIDDEN.get((template_name, v["name"]))
        if not forbid:
            continue
        tagged = {bar.rule_mark for _z, bar in _tags(template_name, v, bars)}
        assert not (tagged & forbid), (
            f"{template_name} {v['name']}: tagged bars that this sheet must not "
            f"mark: {sorted(tagged & forbid)}")


@pytest.mark.parametrize("template_name,i",
                         [(n, i) for n, c in CASES.items() for i in range(len(c))])
def test_one_tip_one_bar_on_corrected_sections(rendered, template_name, i):
    """Two bars sharing one tip is the old 'deck = four families' failure."""
    bars, gallery = rendered[(template_name, i)]
    for v in gallery:
        if (template_name, v["name"]) not in EXPECT:
            continue
        by_zone = {}
        for zone_name, bar in _tags(template_name, v, bars):
            by_zone.setdefault(zone_name, []).append(bar.rule_mark)
        shared = {z: m for z, m in by_zone.items() if len(m) > 1}
        assert not shared, f"{template_name} {v['name']}: one tip, several bars: {shared}"


def test_spec_resolution_lands_on_ink_or_drops():
    """The resolver itself: a spec that names nothing yields None (the caller
    then registers no zone), never a coordinate on concrete."""
    img = np.full((200, 200, 3), 255, dtype=np.uint8)
    img[100, 20:180] = 0                     # one horizontal bar line
    img[30:170, 60] = 0                      # one vertical bar line
    dots = [(0.5, 0.5)]
    assert ink_anchors.resolve(img, dots, ("hline", 0.4, 0.52, 0.05)) == \
        pytest.approx((0.4, 1 - 100 / 199), abs=0.006)
    assert ink_anchors.resolve(img, dots, ("vline", 0.33, 0.5, 0.05))[0] == \
        pytest.approx(60 / 199, abs=1e-6)
    assert ink_anchors.resolve(img, dots, ("vline", 0.9, 0.5, 0.02)) is None
    assert ink_anchors.resolve(img, dots, ("dot", 0.9, 0.9, 0.05)) is None
    assert ink_anchors.resolve(img, dots, ("dot", 0.51, 0.49, 0.05)) == (0.5, 0.5)
    assert ink_anchors.resolve(img, dots, ("dot_in", 0, 0, 1, 1, 0)) == (0.5, 0.5)
    assert ink_anchors.resolve(img, dots, ("dot_in", 0, 0, 0.4, 0.4, 0)) is None
