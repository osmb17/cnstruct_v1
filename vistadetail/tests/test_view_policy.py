"""Phase 1 bar-mark visibility policy (web/view_policy.py).

One registry decides whether a rendered view may carry bar marks. It is applied
in diagram_gallery.render_gallery, the path shared by /api/diagram and the PDF
shop sheets, so the app, API, gallery and PDF cannot disagree.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("MPLBACKEND", "Agg")

from api import main as api_main  # noqa: E402
from vistadetail.engine.templates import TEMPLATE_REGISTRY  # noqa: E402
from web import bar_zones, diagram_gallery, view_policy  # noqa: E402
from web.pdf_shopdrawings import bar_tag_key, build_pages  # noqa: E402

# (template, inputs, view) -- the approved ZERO decisions.
G_TYPES = ("G1", "G3", "G4", "G5", "G6")
ZERO_VIEWS = (
    [("G Inlet", {"inlet_type": t}, "2D Detail") for t in G_TYPES]
    + [("G Inlet", {"inlet_type": t}, "Standard Plan (D72B)") for t in G_TYPES]
    + [("G Inlet", {"inlet_type": t}, "Standard Plan, No Pipe (D72B)")
       for t in ("G1", "G3", "G5")]
    + [("G2 Inlet", {}, "Plan & Section"),
       ("G2 Expanded Inlet", {}, "Plan & Section"),
       ("G2 Expanded Inlet", {}, "Standard Plan (D72B)"),
       ("G2 Inlet Top", {}, "Top Slab Plan"),
       ("G2 Expanded Inlet Top", {}, "Top Slab Plan"),
       ("L Headwall", {}, "Plan & Section")]
)
# Approved reinforcement sections that must keep their marks.
MARKED_SECTIONS = [
    ("G Inlet", {"inlet_type": "G1"}, "Section A-A (D72B)"),
    ("G Inlet", {"inlet_type": "G3"}, "Section B-B (D72B)"),
    ("G Inlet", {"inlet_type": "G4"}, "Section C-C (D72B)"),
    ("G Inlet", {"inlet_type": "G5"}, "Section D-D (D72B)"),
    ("G Inlet", {"inlet_type": "G6"}, "Section E-E (D72B)"),
    ("G2 Inlet", {}, "Section C-C (D72B)"),
    ("G2 Expanded Inlet", {}, "Section C-C (D72B)"),
    ("G2 Expanded Inlet", {}, "Section H-H (D72B)"),
    ("G2 Expanded Inlet", {}, "Section G-G (D72B)"),
    ("G2 Expanded Inlet", {}, "Section F-F (D72B)"),
    ("GO Inlet", {}, "Section A-A (D72E)"),
    ("Straight Headwall", {}, "Typical Section (D89)"),
    ("Box Culvert", {}, "Complete Typical Section (D80)"),
]

_cache: dict = {}


def _run(template: str, inputs: dict):
    """(gallery, bars) through the same calls the API and PDF make."""
    key = (template, tuple(sorted(inputs.items())))
    if key not in _cache:
        tpl = api_main._resolve_template(template)
        bars, params_raw, _ = api_main._generate_bars(tpl, dict(inputs))
        params = diagram_gallery.add_diagram_annotations(params_raw)
        _cache[key] = (diagram_gallery.render_gallery(tpl.name, params), bars)
    return _cache[key]


def _view(gallery, name):
    v = next((v for v in gallery if v["name"] == name), None)
    assert v is not None, f"view {name!r} not rendered"
    return v


def _pdf_tags(template, gallery, bars, fallback):
    """build_pages with the PDF's own fallback shape; return tag counts."""
    def zone_map_for(view_name):
        return fallback
    pages = build_pages(gallery, bars, zone_map_for, template, 700, 500)
    return {v["name"]: len(p.tagged) for v, p in zip(gallery, pages)}


@pytest.mark.parametrize("template,inputs,view", ZERO_VIEWS,
                         ids=[f"{t}-{i.get('inlet_type', '')}-{v}" for t, i, v in ZERO_VIEWS])
def test_zero_view_has_no_marks_in_gallery(template, inputs, view):
    gallery, bars = _run(template, inputs)
    v = _view(gallery, view)
    assert v["supports_bar_marks"] is False
    assert v["steel_evidence"] == view_policy.NONE
    assert v["zones"] == {}


@pytest.mark.parametrize("template,inputs,view", ZERO_VIEWS,
                         ids=[f"{t}-{i.get('inlet_type', '')}-{v}" for t, i, v in ZERO_VIEWS])
def test_zero_view_has_no_marks_in_pdf_even_with_template_wide_fallback(
        template, inputs, view):
    gallery, bars = _run(template, inputs)
    # Worst case: every view offered the template-wide map, AND the ZERO view
    # still carrying the zones the renderer registered.
    wide = bar_zones.zone_map_all(template_name(template))
    poisoned = [dict(g) for g in gallery]
    for g in poisoned:
        if g["name"] == view:
            g["zones"] = {z: (0.5, 0.5) for pairs in wide.values()
                          for z, _ in pairs}
    counts = _pdf_tags(template, poisoned, bars, wide)
    assert counts[view] == 0


def template_name(t):
    return api_main._resolve_template(t).name


@pytest.mark.parametrize("template,inputs,view", MARKED_SECTIONS,
                         ids=[f"{t}-{i.get('inlet_type', '')}-{v}" for t, i, v in MARKED_SECTIONS])
def test_valid_sections_keep_their_marks(template, inputs, view):
    gallery, bars = _run(template, inputs)
    v = _view(gallery, view)
    assert v["supports_bar_marks"] is True
    table = bar_zones.zone_map_all(template_name(template), view)
    tagged = [b for b in bars
              if any(z in v["zones"] for z, _ in table.get(bar_tag_key(b), []))]
    assert tagged, f"{template} {view} lost its marks"
    counts = _pdf_tags(template, gallery, bars, table)
    assert counts[view] > 0


def test_client_fallback_cannot_reach_a_zero_view():
    """The API only emits per-view maps for views that support marks, and the
    policy flag travels with every view so api.ts can refuse the fallback."""
    gallery, _ = _run("G Inlet", {"inlet_type": "G5"})
    for v in gallery:
        assert "supports_bar_marks" in v and "steel_evidence" in v
        if not v["supports_bar_marks"]:
            assert v["zones"] == {}


def test_g4_uses_the_live_template_name():
    # The old NO_MARK_VIEWS key "G4 Inlet" matched nothing after the G merge.
    assert not view_policy.supports_bar_marks(
        "G Inlet", "Standard Plan (D72B)", "plan", {"inlet_type": "G4"})
    assert not bar_zones.marks_allowed("G Inlet", "detail", "2D Detail",
                                       {"inlet_type": "G4"})


def test_iso_never_supports_marks():
    assert not view_policy.supports_bar_marks("Box Culvert", "Isometric View", "iso")


def test_every_rendered_view_resolves_a_policy():
    names = sorted({t.name for t in TEMPLATE_REGISTRY.values()})
    unresolved = []
    for name in names:
        variants = [{"inlet_type": t} for t in G_TYPES] if name == "G Inlet" else [{}]
        for inputs in variants:
            try:
                gallery, _ = _run(name, inputs)
            except Exception:
                continue          # templates that cannot render at defaults
            for v in gallery:
                pol = view_policy.resolve(name, v["name"], v["kind"], inputs)
                if pol.steel_evidence not in (view_policy.EXPLICIT, view_policy.NONE,
                                              view_policy.AMBIGUOUS,
                                              view_policy.UNREVIEWED):
                    unresolved.append((name, v["name"]))
                assert v["supports_bar_marks"] == pol.supports_bar_marks
    assert not unresolved
