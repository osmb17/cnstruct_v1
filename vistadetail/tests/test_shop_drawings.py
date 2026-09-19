"""Guards on the marked-up drawing sheets in the barlist PDF (web/pdf_shopdrawings.py).

The export ships EVERY view the app draws, not just the first one: a detailer
works off the sections, and a barlist with only the plan attached is half a
package. These check that the whole gallery reaches the PDF, that the extra
sheets are landscape, and that a bar is only tagged on a drawing that actually
registered its zone.
"""
from __future__ import annotations

import contextlib
import io

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web import bar_zones, diagram_gallery
from web.pdf_shopdrawings import TaggedDiagram, bar_tag_key, build_pages


def _run(name: str):
    """Barlist + raw inputs for a template at its own defaults."""
    t = TEMPLATE_REGISTRY[name]
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
    return t, raw, bars


@pytest.fixture(scope="module")
def junction():
    t, raw, bars = _run("Junction Structure")
    gallery = diagram_gallery.render_gallery(
        t.name, diagram_gallery.add_diagram_annotations(raw))
    return t, raw, bars, gallery


class TestGallery:
    def test_every_view_has_a_kind_and_a_png(self, junction):
        _t, _raw, _bars, gallery = junction
        assert gallery, "junction structure draws nothing"
        for v in gallery:
            assert v["kind"] in {"detail", "plan", "section", "iso"}
            assert v["png"][:8] == b"\x89PNG\r\n\x1a\n"
            assert v["name"]

    def test_sections_ship_not_just_the_first_drawing(self, junction):
        """The whole reason for the export change: D91A's sections are part of
        the package, so a junction gallery is never one page."""
        _t, _raw, _bars, gallery = junction
        assert sum(1 for v in gallery if v["kind"] == "section") >= 3
        assert [v["kind"] for v in gallery][0] == "detail"
        assert [v["kind"] for v in gallery][-1] == "iso"

    def test_names_are_unique(self, junction):
        _t, _raw, _bars, gallery = junction
        names = [v["name"] for v in gallery]
        assert len(names) == len(set(names))

    def test_single_box_complete_section_changes_at_ten_foot_span(self):
        """D80 switches from the small-span haunch detail at 10 ft."""
        def complete_section(span_ft, **extra):
            gallery = diagram_gallery.render_gallery("Box Culvert", {
                "span_ft": span_ft,
                "height_ft": 6,
                "max_earth_cover_ft": 10,
                **extra,
            })
            return next(view for view in gallery
                        if view["name"] == "Complete Typical Section (D80)")

        under_ten = complete_section(8)
        ten_and_over = complete_section(10)
        assert under_ten["kind"] == ten_and_over["kind"] == "section"
        assert under_ten["png"] != ten_and_over["png"]
        # The paving-notch detail is an explicit Advanced choice, not an
        # automatic consequence of a 10 ft-or-greater span.
        assert ten_and_over["png"] != complete_section(10, paving_notch="Yes")["png"]

    def test_single_box_invert_reference_follows_its_picker(self):
        def invert_section(profile):
            gallery = diagram_gallery.render_gallery("Box Culvert", {
                "span_ft": 8, "height_ft": 6, "max_earth_cover_ft": 10,
                "invert_profile": profile,
            })
            return next(view for view in gallery if view["name"] == "Invert Profile (D80)")

        assert invert_section("Flat")["png"] != invert_section("V")["png"]

    def test_single_box_gallery_includes_all_alternative_inverts(self):
        gallery = diagram_gallery.render_gallery("Box Culvert", {
            "span_ft": 8, "height_ft": 6, "max_earth_cover_ft": 10,
        })
        alternatives = next(view for view in gallery
                            if view["name"] == "Alternative Inverts (D80)")
        assert alternatives["kind"] == "section"
        assert alternatives["png"][:8] == b"\x89PNG\r\n\x1a\n"

    @pytest.mark.parametrize('profile', ['Flat', 'V', 'Trapezoidal', 'Sloped'])
    def test_inverts_accept_string_form_values(self, profile):
        gallery = diagram_gallery.render_gallery('Box Culvert', {
            'span_ft': '8', 'height_ft': '6', 'max_earth_cover_ft': '10',
            'invert_profile': profile,
        })
        views = {v['name']: v for v in gallery}
        for name in ('Invert Profile (D80)', 'Alternative Inverts (D80)'):
            assert name in views
            spots = {s['field']: s['value'] for s in views[name]['hotspots']}
            assert spots['span_ft'] == "8'-0\""
            assert spots['height_ft'] == "6'-0\""

    def test_d84_references_only_ship_for_straight_wingwalls(self):
        def sections(wingwall_type):
            return [view["name"] for view in diagram_gallery.render_gallery(
                "Box Culvert Wingwall", {"wingwall_type": wingwall_type})
                    if view["kind"] == "section"]

        assert "Section A-A (D84)" in sections("A")
        assert not sections("E")


class TestTagging:
    def test_a_bar_is_only_tagged_where_its_zone_was_drawn(self, junction):
        t, _raw, bars, gallery = junction
        pages = build_pages(gallery, bars,
                            lambda v: (bar_zones.zone_map(t.name, v)
                                       or bar_zones.zone_map(t.name)),
                            t.name, 700, 500)
        assert len(pages) == len(gallery)
        for page, view in zip(pages, gallery):
            for zone_name, _bar, _note in page.tagged:
                assert zone_name in view["zones"]

    def test_some_bars_actually_get_tagged(self, junction):
        t, _raw, bars, gallery = junction
        pages = build_pages(gallery, bars,
                            lambda v: bar_zones.zone_map(t.name, v),
                            t.name, 700, 500)
        assert sum(len(p.tagged) for p in pages) > 0

    def test_tag_key_is_the_stable_one(self, junction):
        """Keyed on (source_rule, rule_mark), never on `mark` — mark is assigned
        positionally and shifts whenever a bar above it changes."""
        _t, _raw, bars, _g = junction
        bar = bars[0]
        assert bar_tag_key(bar) == f"{bar.source_rule}|{bar.rule_mark}"


class TestPdf:
    def test_export_carries_a_landscape_sheet_per_view(self, junction):
        pypdf = pytest.importorskip("pypdf")
        from web.pdf_gen import make_pdf
        t, raw, bars, gallery = junction
        with contextlib.redirect_stdout(io.StringIO()):
            pdf = make_pdf(bars, t.name, {"Project": "T"}, raw, t)
        pages = pypdf.PdfReader(io.BytesIO(pdf)).pages
        land = [p for p in pages
                if float(p.mediabox.width) > float(p.mediabox.height)]
        port = [p for p in pages
                if float(p.mediabox.width) <= float(p.mediabox.height)]
        assert len(land) == len(gallery)
        assert port, "the barlist itself is still portrait"

    def test_a_template_with_no_drawing_still_exports(self):
        """No gallery is a normal state, not an error — the barlist ships alone."""
        from web.pdf_gen import make_pdf
        t, raw, bars = _run("Pipe Encasement")
        with contextlib.redirect_stdout(io.StringIO()):
            pdf = make_pdf(bars, t.name, None, raw, t)
        assert pdf[:4] == b"%PDF"


class TestG2SectionCC:
    """The G2 Section C-C sheet is the approved drafting reference
    (docs/drafting_decision_bank.md, 2026-09-19): arrow scale B and the
    line-vs-dot landing rule, with 400/506 called out plumb from above."""

    @pytest.fixture(scope="class")
    def cc(self):
        from reportlab.lib.pagesizes import landscape, letter
        from reportlab.lib.units import inch
        t, raw, bars = _run("G2 Inlet")
        gallery = diagram_gallery.render_gallery(
            t.name, diagram_gallery.add_diagram_annotations(raw))
        zm = lambda vn: (bar_zones.zone_map_all(t.name, vn)
                         or bar_zones.zone_map_all(t.name))
        with contextlib.redirect_stdout(io.StringIO()):
            pages = build_pages(gallery, bars, zm, t.name,
                                landscape(letter)[0] - 1.1 * inch,
                                landscape(letter)[1] - 1.1 * inch)
        i = [k for k, v in enumerate(gallery) if "C-C" in v["name"]][0]
        page = [p for p in pages if isinstance(p, TaggedDiagram)][i]
        page.wrap(0, 0)
        return {it["bar"].mark: it for it in page._placed}

    def test_arrow_scale_is_dane_option_b(self):
        assert TaggedDiagram.MIN_ARROWHEAD_SIZE == 9.0
        assert TaggedDiagram.LEADER_STROKE_PT == 1.0

    def test_every_mark_is_placed_with_a_tip(self, cc):
        assert set(cc) == {"400", "506", "504", "600", "505", "503", "500",
                           "502", "S500", "S501"}
        assert all("tip" in it for it in cc.values())

    def test_dot_targets_stop_at_the_dot_edge(self, cc):
        import math
        for m in ("400", "504", "600", "500", "S500"):
            it = cc[m]
            assert it["kind"] == "dot"
            d = math.hypot(it["tip"][0] - it["ax"], it["tip"][1] - it["ay"])
            assert abs(d - TaggedDiagram.DOT_EDGE_PT) < 0.05, m

    def test_400_and_506_are_plumb_from_above(self, cc):
        for m in ("400", "506"):
            it = cc[m]
            assert it["y"] > it["ay"] + TaggedDiagram.MIN_VISIBLE_LEADER_LENGTH - 1
            assert abs((it["x"] + it["w"] / 2) - it["tip"][0]) < 0.5, m

    def test_s500_left_level_onto_dot_and_s501_below_right_plumb_onto_line(self, cc):
        s500, s501 = cc["S500"], cc["S501"]
        assert s500["x"] + s500["w"] < s500["ax"]
        assert abs((s500["y"] + s500["h"] / 2) - s500["tip"][1]) < 0.5
        assert s501["kind"] == "hline"
        assert s501["y"] + s501["h"] < s501["ay"]
        # plumb: the leader rises from the label's top edge, not a corner
        assert s501["x"] < s501["tip"][0] < s501["x"] + s501["w"]
        assert s501["tip"][0] != s501["ax"]           # moved off the dot

    def test_line_targets_land_level_on_a_clean_run(self, cc):
        for m in ("505", "503"):
            it = cc[m]
            assert it["kind"] == "vline"
            assert abs((it["y"] + it["h"] / 2) - it["tip"][1]) < 0.5, m
            assert it["tip"][1] != it["ay"], m
