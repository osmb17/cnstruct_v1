"""Guards on the marked-up drawing sheets in the barlist PDF (web/pdf_shopdrawings.py).

The export ships EVERY view the app draws, not just the first one: a detailer
works off the sections, and a barlist with only the plan attached is half a
package. These check that the whole gallery reaches the PDF, that the extra
sheets are landscape, and that a bar is only tagged on a drawing that actually
registered its zone.
"""
from __future__ import annotations

import contextlib
import inspect
import io

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web import bar_zones, diagram_gallery, diagram_gen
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
        # the junction isometric is ON HOLD (diagram_gallery.ISO_ON_HOLD), so
        # the package ends on its last section, with no iso page
        assert "iso" not in [v["kind"] for v in gallery]
        assert [v["kind"] for v in gallery][-1] == "section"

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

    def test_single_box_complete_section_carries_live_numbers(self):
        """The D80 typical section writes the job's T1/T2/T3/B into the base's
        blank slots: a different height changes the drawing on every base,
        and the small-span base keeps its bar anchors."""
        def complete_section(**p):
            gallery = diagram_gallery.render_gallery("Box Culvert", {
                "span_ft": 8, "height_ft": 6, "max_earth_cover_ft": 10, **p})
            return next(v for v in gallery
                        if v["name"] == "Complete Typical Section (D80)")

        small = complete_section()
        assert small["png"] != complete_section(height_ft=4)["png"]
        assert {"deck_outer_bar", "wall_face_out", "floor_inner_bar"} <= set(small["zones"])
        big = complete_section(span_ft=12, height_ft=8)
        assert big["png"] != complete_section(span_ft=12, height_ft=10)["png"]
        notch = complete_section(span_ft=12, height_ft=8, paving_notch="Yes")
        assert notch["png"] != complete_section(span_ft=12, height_ft=10, paving_notch="Yes")["png"]

    def test_single_box_invert_page_is_the_flat_invert_only(self):
        # Owner, 2026-11-14: only the flat invert is live and the Invert
        # Profile picker is gone; an old saved job that still carries one
        # loads and draws the same flat page
        assert "invert_profile" not in {f.name for f in TEMPLATE_REGISTRY["Box Culvert"].inputs}

        def invert_section(**extra):
            gallery = diagram_gallery.render_gallery("Box Culvert", {
                "span_ft": 8, "height_ft": 6, "max_earth_cover_ft": 10, **extra})
            return next(view for view in gallery if view["name"] == "Invert Profile (D80)")

        flat = invert_section()
        assert flat["name"] == "Invert Profile (D80)"
        assert invert_section(invert_profile="V")["png"] == flat["png"]

    def test_alternative_inverts_sheet_is_parked_not_deleted(self):
        # Waldo, 2026-11-07: the Invert Profile page carries the job's own
        # invert; the 2x2 sheet is out of the gallery (and the PDF) but its
        # renderer is kept, so putting it back is one registry line.
        gallery = diagram_gallery.render_gallery("Box Culvert", {
            "span_ft": 8, "height_ft": 6, "max_earth_cover_ft": 10,
        })
        names = [view["name"] for view in gallery]
        assert "Alternative Inverts (D80)" not in names
        assert "Invert Profile (D80)" in names
        diagram_gen._LIVE_PARAMS = {"span_ft": 8, "height_ft": 6, "max_earth_cover_ft": 10}
        try:
            png = diagram_gen._sect_box_culvert_alternative_inverts()
        finally:
            diagram_gen._LIVE_PARAMS = {}
            diagram_gen.take_hotspots()
            diagram_gen.take_zones()
        assert png[:8] == b"\x89PNG\r\n\x1a\n"

    def test_inverts_accept_string_form_values(self):
        gallery = diagram_gallery.render_gallery('Box Culvert', {
            'span_ft': '8', 'height_ft': '6', 'max_earth_cover_ft': '10',
        })
        views = {v['name']: v for v in gallery}
        for name in ('Invert Profile (D80)',):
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


class TestJunctionSectionAARoof:
    """Junction Section A-A roof, composition A (Waldo, 2026-09-19): the
    outer-course U-bar dots called out level from the right of each slab,
    the inner course and the seat ring plumb from below, the right slab's
    notes un-stacked. Targets are the frozen semantic ones; only the
    approach hints and the placer's respect for them are under test.

    Bars are named by rule mark (JA1U roof 'a' U-bar, JA1S roof 'a' straight,
    JL1/JL2 roof inner/outer long., JMH manhole ring): the printed mark is
    positional and moved when the barlist went bottom-to-top (Dane 2026-09-14)."""

    @pytest.fixture(scope="class")
    def aa(self):
        from reportlab.lib.pagesizes import landscape, letter
        from reportlab.lib.units import inch
        t, raw, bars = _run("Junction Structure")
        gallery = diagram_gallery.render_gallery(
            t.name, diagram_gallery.add_diagram_annotations(raw))
        zm = lambda vn: (bar_zones.zone_map_all(t.name, vn)
                         or bar_zones.zone_map_all(t.name))
        with contextlib.redirect_stdout(io.StringIO()):
            pages = build_pages(gallery, bars, zm, t.name,
                                landscape(letter)[0] - 1.1 * inch,
                                landscape(letter)[1] - 1.1 * inch)
        i = [k for k, v in enumerate(gallery) if "A-A" in v["name"]][0]
        page = [p for p in pages if isinstance(p, TaggedDiagram)][i]
        page.wrap(0, 0)
        out = {}
        for it in page._placed:
            out.setdefault(it["bar"].rule_mark, []).append(it)
        for v in out.values():
            v.sort(key=lambda it: it["ax"])         # left slab first
        return out

    @staticmethod
    def _level_from_right(it):
        return it["x"] > it["ax"] and abs((it["y"] + it["h"] / 2) - it["tip"][1]) < 0.5

    @staticmethod
    def _plumb_from_below(it):
        return it["y"] + it["h"] < it["ay"] and it["x"] < it["tip"][0] < it["x"] + it["w"]

    def test_u_bar_dots_level_from_the_right_of_each_slab(self, aa):
        assert len(aa["JA1U"]) == 2
        for it in aa["JA1U"]:
            assert it["kind"] == "dot" and it["from"] == "right"
            assert self._level_from_right(it)

    def test_inner_course_and_seat_ring_plumb_from_below(self, aa):
        for it in aa["JL1"]:
            assert self._plumb_from_below(it), it["ax"]
        assert self._plumb_from_below(aa["JA1S"][0])          # left slab
        assert self._plumb_from_below(aa["JMH"][0])

    def test_right_slab_notes_are_not_stacked(self, aa):
        s405, s401 = aa["JL2"][1], aa["JA1S"][1]
        assert self._level_from_right(s401)
        assert s405["y"] > aa["JA1U"][1]["y"]                    # above the U-bar note
        boxes = [(it["x"], it["y"], it["w"], it["h"]) for it in
                 (s405, aa["JA1U"][1], s401)]
        for a in boxes:
            for b in boxes:
                if a is not b:
                    assert not (a[0] < b[0] + b[2] and b[0] < a[0] + a[2]
                                and a[1] < b[1] + b[3] and b[1] < a[1] + a[3])



class TestG4SectionHH:
    """G4 Section H-H (D72B), approved 2026-09-19: the cut runs along L1, so
    the short wall's horizontals (dots) and verticals (outer line) tag, the
    slab B bars on the upper dot row, A bars on the lower row, the hoop on
    its right leg. Long-wall bars and the bottom mat are not in the cut."""

    @pytest.fixture(scope="class")
    def hh(self):
        from reportlab.lib.pagesizes import landscape, letter
        from reportlab.lib.units import inch
        t = TEMPLATE_REGISTRY["G Inlet"]
        raw = {f.name: f.default for f in t.inputs if f.default is not None}
        raw["inlet_type"] = "G4"
        with contextlib.redirect_stdout(io.StringIO()):
            bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
        gallery = diagram_gallery.render_gallery(
            t.name, diagram_gallery.add_diagram_annotations(raw))
        zm = lambda vn: (bar_zones.zone_map_all(t.name, vn)
                         or bar_zones.zone_map_all(t.name))
        with contextlib.redirect_stdout(io.StringIO()):
            pages = build_pages(gallery, bars, zm, t.name,
                                landscape(letter)[0] - 1.1 * inch,
                                landscape(letter)[1] - 1.1 * inch)
        i = [k for k, v in enumerate(gallery) if "H-H" in v["name"]][0]
        page = [p for p in pages if isinstance(p, TaggedDiagram)][i]
        page.wrap(0, 0)
        return {it["bar"].mark: it for it in page._placed}

    def test_only_the_exposed_families_are_tagged(self, hh):
        assert set(hh) == {"S501", "S500", "400", "502", "500"}

    def test_each_mark_is_on_its_own_physical_target(self, hh):
        zm = bar_zones.zone_map_all("G Inlet", "Section H-H (D72B)")
        want = {"S501": "deck", "S500": "gutter", "400": "grate_level",
                "502": "corner_outside", "500": "wall_upper"}
        for m, zone in want.items():
            it = hh[m]
            key = f"{it['bar'].source_rule}|{it['bar'].rule_mark}"
            assert zm[key][0][0] == zone, m
        assert hh["S501"]["kind"] == hh["S500"]["kind"] == hh["500"]["kind"] == "dot"
        assert hh["400"]["kind"] == hh["502"]["kind"] == "vline"
        assert hh["S501"]["ay"] > hh["S500"]["ay"]        # upper row above lower row


class TestG4SectionCC:
    """G4 Section C-C (D72B), approved 2026-09-19: cut across the width, so
    the LONG walls tag (horizontals on the wall dots, verticals on the outer
    line), the slab B/A bars on the upper/lower rows, the hoop on its right
    leg, the W-dir mat bar on the floor line and the L-dir mat on the floor
    dots. Short-wall bars are not in the cut.
    2026-11-25: walls #5 @ 5 and mat #5 @ 5 (Dane / D72B), so the mat
    bars are now the S502/S503 #5 straights."""

    @pytest.fixture(scope="class")
    def cc(self):
        from reportlab.lib.pagesizes import landscape, letter
        from reportlab.lib.units import inch
        t = TEMPLATE_REGISTRY["G Inlet"]
        raw = {f.name: f.default for f in t.inputs if f.default is not None}
        raw["inlet_type"] = "G4"
        with contextlib.redirect_stdout(io.StringIO()):
            bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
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

    def test_only_the_exposed_families_are_tagged(self, cc):
        assert set(cc) == {"S501", "S500", "400", "501", "503", "S503", "S502"}

    def test_each_mark_is_on_its_own_physical_target(self, cc):
        zm = bar_zones.zone_map_all("G Inlet", "Section C-C (D72B)")
        want = {"S501": ("deck", "dot"), "S500": ("gutter", "dot"),
                "400": ("grate_level", "vline"), "501": ("wall_upper", "dot"),
                "503": ("corner_outside", "vline"), "S503": ("floor", "dot"),
                "S502": ("floor_across", "hline")}
        for m, (zone, kind) in want.items():
            it = cc[m]
            key = f"{it['bar'].source_rule}|{it['bar'].rule_mark}"
            assert zm[key][0][0] == zone, m
            assert it["kind"] == kind, m

    def test_subtitles_carry_the_row_spacing(self, cc):
        from web.pdf_shopdrawings import short_note
        got = {m: short_note(it["note"], it["bar"].notes) for m, it in cc.items()}
        assert got == {"S501": "top slab B-bars @5oc", "S500": "top slab A-bars @5oc",
                       "400": "#4 hoops @5oc", "501": "wall horiz long @5oc",
                       "503": "wall vert long @5oc", "S502": "bottom mat W-dir @5oc",
                       "S503": "bottom mat L-dir @5oc"}


def _g_inlet_sheet(inlet_type: str, view_key: str):
    """The placed items of one G Inlet section sheet, keyed by mark."""
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.units import inch
    t = TEMPLATE_REGISTRY["G Inlet"]
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    raw["inlet_type"] = inlet_type
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
    gallery = diagram_gallery.render_gallery(
        t.name, diagram_gallery.add_diagram_annotations(raw))
    zm = lambda vn: (bar_zones.zone_map_all(t.name, vn)
                     or bar_zones.zone_map_all(t.name))
    with contextlib.redirect_stdout(io.StringIO()):
        pages = build_pages(gallery, bars, zm, t.name,
                            landscape(letter)[0] - 1.1 * inch,
                            landscape(letter)[1] - 1.1 * inch)
    i = [k for k, v in enumerate(gallery) if view_key in v["name"]][0]
    page = [p for p in pages if isinstance(p, TaggedDiagram)][i]
    page.wrap(0, 0)
    return {it["bar"].mark: it for it in page._placed}


class TestG5SectionDD:
    """G5 Section D-D (D72B), approved 2026-09-19 (Waldo's 2026-09-12 targets
    resolved on the ink): curb horizontal on the curb dot, the splice dowel
    on the diagonal, 401 / 302 on the right wall (dot / bar line), 301 on
    the left wall's lowest dot, the two mat rows on distinct floor targets.
    The 2'-wall horizontals (400, 300) run along the cut and stay off."""

    @pytest.fixture(scope="class")
    def dd(self):
        return _g_inlet_sheet("G5", "D-D")

    def test_exactly_the_exposed_marks(self, dd):
        assert set(dd) == {"S402", "303", "401", "302", "301", "S401", "S400"}
        assert "400" not in dd and "300" not in dd

    def test_dot_vs_line(self, dd):
        assert dd["S402"]["kind"] == dd["401"]["kind"] == dd["301"]["kind"] == dd["S401"]["kind"] == "dot"
        assert dd["302"]["kind"] == "vline" and dd["S400"]["kind"] == "hline"

    def test_mat_rows_have_distinct_floor_targets(self, dd):
        assert abs(dd["S400"]["ax"] - dd["S401"]["ax"]) > 20
        assert abs(dd["S400"]["ay"] - dd["S401"]["ay"]) < 6      # same mat level

    def test_303_stays_on_the_diagonal_dowel(self, dd):
        zm = bar_zones.zone_map_all("G Inlet", "Section D-D (D72B)")
        it = dd["303"]
        assert zm[f"{it['bar'].source_rule}|{it['bar'].rule_mark}"][0][0] == "curb_splice"
        assert it["kind"] is None                          # typed anchor, not a dot/line

    def test_subtitles(self, dd):
        from web.pdf_shopdrawings import short_note
        got = {m: short_note(it["note"], it["bar"].notes) for m, it in dd.items()}
        assert got == {"S402": "curb horizontal", "303": "curb splice dowel @6oc",
                       "401": "top 2'-0\" horiz @6oc", "302": "verts all around @6oc",
                       "301": "horiz below 2'-0\" @6oc", "S401": "bottom mat 3'-6\" @9oc",
                       "S400": "bottom mat 2'-6\" @9oc"}


class TestG6SectionEE:
    """G6 Section E-E (D72B), approved 2026-09-19: the cut is across the
    width, so the long walls (horizontals = dots, verticals = bar line) and
    the floor mat (W-dir in the page = line, L-dir end-on = dot) tag. The
    top rectangle is the grate frame casting, not a hoop, and no top slab
    steel is drawn: 402 (hoop), S500, S501 stay off, as do the short-wall bars.
    2026-11-25: walls are the G1/G3/G5 pattern (TL #4 upper, HL #3 lower on
    the left wall dots, V2 #3 on the right bar line), mat #4 @ 9."""

    @pytest.fixture(scope="class")
    def ee(self):
        return _g_inlet_sheet("G6", "E-E")

    def test_exactly_the_exposed_marks(self, ee):
        assert set(ee) == {"401", "301", "303", "S400", "S401"}
        for off in ("402", "S500", "S501", "400", "300", "302"):
            assert off not in ee

    def test_dot_vs_line(self, ee):
        assert ee["401"]["kind"] == "dot" and ee["S401"]["kind"] == "dot"
        assert ee["301"]["kind"] == "dot"
        assert ee["303"]["kind"] == "vline" and ee["S400"]["kind"] == "hline"

    def test_mat_rows_have_distinct_targets(self, ee):
        assert abs(ee["S400"]["ax"] - ee["S401"]["ax"]) > 20
        assert abs(ee["S400"]["ay"] - ee["S401"]["ay"]) < 6

    def test_nothing_lands_on_the_frame_casting_or_the_pipe(self, ee):
        # frame casting: the top of the view; pipe ring: the middle of the
        # interior. Every anchor is on a wall column or the floor mat.
        ys = [it["ay"] for it in ee.values()]
        top = max(ys)
        for m, it in ee.items():
            assert it["ay"] < top + 1                       # nothing above the wall dots
        for m in ("401", "301", "303"):
            assert 0.35 < ee[m]["ay"] / top < 1.01, m       # on the walls, not the top
        floor_y = ee["S400"]["ay"]
        for m in ("S400", "S401"):
            assert abs(ee[m]["ay"] - floor_y) < 6            # on the mat, not the pipe
        zm = bar_zones.zone_map_all("G Inlet", "Section E-E (D72B)")
        zones = {zm[f"{it['bar'].source_rule}|{it['bar'].rule_mark}"][0][0] for it in ee.values()}
        assert zones == {"wall_upper", "wall_lower", "wall_right", "floor", "floor_across"}
        assert "grate_level" not in zones and "pipe_opening" not in zones

    def test_subtitles_keep_the_row_spacing(self, ee):
        from web.pdf_shopdrawings import short_note
        got = {m: short_note(it["note"], it["bar"].notes) for m, it in ee.items()}
        assert got == {"401": "top 2'-0\" horiz @6oc",
                       "301": "horiz below 2'-0\" @6oc",
                       "303": "wall vert long @6oc",
                       "S400": "bottom mat W-dir @9oc", "S401": "bottom mat L-dir @9oc"}


class TestG3SectionBB:
    """G3 Section B-B (D72B), approved 2026-09-19: the curb is the left wall
    (S402 on the top curb dot, 303 on its bar line, 301 on its lowest dot),
    401 / 302 on the right wall (dot / bar line), the mat rows on distinct
    floor targets with S401's box nudged clear of the dimension extension
    line while its leader stays plumb. 300 / 400 run along the cut."""

    @pytest.fixture(scope="class")
    def bb(self):
        return _g_inlet_sheet("G3", "B-B")

    def test_exactly_the_exposed_marks(self, bb):
        assert set(bb) == {"S402", "401", "303", "302", "301", "S401", "S400"}
        assert "300" not in bb and "400" not in bb

    def test_dot_vs_line(self, bb):
        for m in ("S402", "401", "301", "S401"):
            assert bb[m]["kind"] == "dot", m
        assert bb["303"]["kind"] == bb["302"]["kind"] == "vline"
        assert bb["S400"]["kind"] == "hline"

    def test_targets_are_the_approved_steel(self, bb):
        zm = bar_zones.zone_map_all("G Inlet", "Section B-B (D72B)")
        want = {"S402": "curb", "401": "wall_upper", "303": "wall_left", "302": "wall_perimeter",
                "301": "wall_lower", "S401": "floor", "S400": "floor_across"}
        for m, zone in want.items():
            it = bb[m]
            assert zm[f"{it['bar'].source_rule}|{it['bar'].rule_mark}"][0][0] == zone, m
        assert bb["303"]["ax"] < bb["302"]["ax"]                   # curb wall left, other wall right
        assert bb["401"]["ay"] > bb["301"]["ay"]                   # 401 high, 301 at the foot
        assert abs(bb["S400"]["ax"] - bb["S401"]["ax"]) > 20      # distinct mat targets
        assert abs(bb["S400"]["ay"] - bb["S401"]["ay"]) < 6

    def test_s401_box_nudged_but_leader_still_plumb(self, bb):
        it = bb["S401"]
        assert it["x"] < it["tip"][0] < it["x"] + it["w"]          # plumb: tip within the box span
        assert it["x"] > it["tip"][0] - 20                         # box sits to the right of the dot
        assert it["y"] + it["h"] < it["ay"]                        # below the floor
        s400 = bb["S400"]
        assert s400["x"] + s400["w"] < it["x"]                     # separate from S400

    def test_subtitles(self, bb):
        from web.pdf_shopdrawings import short_note
        got = {m: short_note(it["note"], it["bar"].notes) for m, it in bb.items()}
        assert got == {"S402": "curb horizontal", "401": "top 2'-0\" horiz @6oc",
                       "303": "curb-side verts @6oc", "302": "verts @6oc",
                       "301": "horiz below 2'-0\" @6oc", "S401": "bottom mat 3'-6\" @9oc",
                       "S400": "bottom mat 2'-6\" @9oc"}


class TestG1SectionAA:
    """G1 Section A-A (D72B), approved 2026-09-19: Waldo's targets resolved on
    the ink. 401 on the second left-wall dot from the top, 301 on the dot
    immediately above 302's line landing, 302 on the wall bar line, the mat
    rows on distinct floor targets (S400 line, S401 end-on dot). 400 / 300
    run along the cut and stay off."""

    @pytest.fixture(scope="class")
    def aa(self):
        return _g_inlet_sheet("G1", "A-A")

    def test_exactly_the_exposed_marks(self, aa):
        assert set(aa) == {"401", "301", "302", "S400", "S401"}
        assert "400" not in aa and "300" not in aa

    def test_dot_vs_line(self, aa):
        assert aa["401"]["kind"] == aa["301"]["kind"] == aa["S401"]["kind"] == "dot"
        assert aa["302"]["kind"] == "vline" and aa["S400"]["kind"] == "hline"

    def test_left_wall_stack_and_targets(self, aa):
        zm = bar_zones.zone_map_all("G Inlet", "Section A-A (D72B)")
        want = {"401": "wall_upper", "301": "wall_lower", "302": "wall_perimeter",
                "S401": "floor", "S400": "floor_across"}
        for m, zone in want.items():
            it = aa[m]
            assert zm[f"{it['bar'].source_rule}|{it['bar'].rule_mark}"][0][0] == zone, m
        # all three wall marks on the same (left) wall column, in order
        assert abs(aa["401"]["ax"] - aa["301"]["ax"]) < 3
        assert aa["401"]["ay"] > aa["301"]["ay"] > aa["302"]["ay"]
        # 301 is the dot immediately above 302's landing: closer than a dot pitch
        assert 0 < aa["301"]["ay"] - aa["302"]["ay"] < 45
        # 401 is high on the wall (second dot from the top), well above 301
        assert aa["401"]["ay"] - aa["301"]["ay"] > 120
        # mats: distinct targets on the same level, S401 leader plumb
        assert abs(aa["S400"]["ax"] - aa["S401"]["ax"]) > 20
        assert abs(aa["S400"]["ay"] - aa["S401"]["ay"]) < 6
        assert aa["S401"]["x"] < aa["S401"]["tip"][0] < aa["S401"]["x"] + aa["S401"]["w"]

    def test_subtitles(self, aa):
        from web.pdf_shopdrawings import short_note
        got = {m: short_note(it["note"], it["bar"].notes) for m, it in aa.items()}
        assert got == {"401": "top 2'-0\" horiz @6oc", "301": "horiz below 2'-0\" @6oc",
                       "302": "verts all around @6oc", "S401": "bottom mat 3'-6\" @9oc",
                       "S400": "bottom mat 2'-6\" @9oc"}


class TestG1StandardPlan:
    """G1 Standard Plan (D72B), 2026-09-19: NO VISIBLE REINFORCEMENT = NO BAR
    MARK. The plan draws concrete outlines, the grate frame band, the grate's
    own flat bearing bars (casting), the "GRATE TYPE 24" text, the opening's
    construction diagonal and the outlet pipe; no rebar. Every G1 row is
    OFF here and nothing may be anchored to that geometry. A row that is
    valid for the structure is not thereby visible in every view."""

    @pytest.mark.parametrize("view", ["Standard Plan (D72B)", "Standard Plan, No Pipe (D72B)"])
    def test_no_reinforcement_callouts_on_the_plan(self, view):
        assert _g_inlet_sheet("G1", view) == {}

    def test_no_g1_row_maps_to_a_plan_zone(self):
        for view in ("Standard Plan (D72B)", "Standard Plan, No Pipe (D72B)"):
            zm = bar_zones.zone_map_all("G Inlet", view)
            for key, pairs in zm.items():
                if key.startswith("rule_g1_"):
                    assert not pairs, (view, key)


class TestG3StandardPlan:
    """G3 Standard Plan (D72B), 2026-09-19: NO VISIBLE REINFORCEMENT = NO BAR
    MARK. The plan adds the curb (face line + hidden edge) to the G1 base;
    still no rebar dot or bar line, only the grate frame band, the grate's
    outlined flat bars (casting), the "GRATE TYPE 24" text, the opening
    diagonal, the outlet pipe and concrete outlines. Every G3 row is OFF on
    both plan sheets; Section B-B carries the wall, curb and floor callouts."""

    @pytest.mark.parametrize("view", ["Standard Plan (D72B)", "Standard Plan, No Pipe (D72B)"])
    def test_no_reinforcement_callouts_on_the_plan(self, view):
        assert _g_inlet_sheet("G3", view) == {}

    def test_no_g3_row_maps_to_a_plan_zone(self):
        # so no generic fallback can re-anchor a row to the frame band, the
        # grate bars, the text, the pipe, the curb lines or the outlines
        for view in ("Standard Plan (D72B)", "Standard Plan, No Pipe (D72B)"):
            zm = bar_zones.zone_map_all("G Inlet", view)
            for key, pairs in zm.items():
                if key.startswith("rule_g3_"):
                    assert not pairs, (view, key)

    def test_section_bb_still_carries_the_families(self):
        assert set(_g_inlet_sheet("G3", "B-B")) == {"S402", "401", "303", "302", "301", "S401", "S400"}


class TestGDOSectionBB:
    """GDO Section B-B (D72E), frozen 2026-09-19 against Dane's 2026-09-13
    marked sheet: 501 / 402 on the cut (length) walls' dots, 400 on the
    right wall's bar line, S600 (mat in the page) on the floor line and
    S601 (mat end-on) on a floor dot. The width-wall rows 500 / 401 are not
    in the cut. Provenance: BM1 -> S600, BM2 -> S601, 500 -> 501, 401 -> 402."""

    @pytest.fixture(scope="class")
    def bb(self):
        from reportlab.lib.pagesizes import landscape, letter
        from reportlab.lib.units import inch
        t = TEMPLATE_REGISTRY["GDO Inlet"]
        raw = {f.name: f.default for f in t.inputs if f.default is not None}
        with contextlib.redirect_stdout(io.StringIO()):
            bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
        gallery = diagram_gallery.render_gallery(
            t.name, diagram_gallery.add_diagram_annotations(raw))
        zm = lambda vn: (bar_zones.zone_map_all(t.name, vn)
                         or bar_zones.zone_map_all(t.name))
        with contextlib.redirect_stdout(io.StringIO()):
            pages = build_pages(gallery, bars, zm, t.name,
                                landscape(letter)[0] - 1.1 * inch,
                                landscape(letter)[1] - 1.1 * inch)
        i = [k for k, v in enumerate(gallery) if "B-B" in v["name"]][0]
        page = [p for p in pages if isinstance(p, TaggedDiagram)][i]
        page.wrap(0, 0)
        return {it["bar"].mark: it for it in page._placed}

    def test_exactly_the_exposed_marks(self, bb):
        assert set(bb) == {"501", "402", "400", "S600", "S601"}
        assert "500" not in bb and "401" not in bb

    def test_dot_vs_line(self, bb):
        assert bb["501"]["kind"] == bb["402"]["kind"] == bb["S601"]["kind"] == "dot"
        assert bb["400"]["kind"] == "vline" and bb["S600"]["kind"] == "hline"

    def test_targets_and_approaches(self, bb):
        zm = bar_zones.zone_map_all("GDO Inlet", "Section B-B (D72E)")
        want = {"501": ("wall_upper", "left"), "402": ("wall_lower", "left"),
                "400": ("wall_far", "right"), "S600": ("floor_across", "below"),
                "S601": ("floor", "below")}
        for m, (zone, frm) in want.items():
            it = bb[m]
            assert zm[f"{it['bar'].source_rule}|{it['bar'].rule_mark}"][0][0] == zone, m
            assert it["from"] == frm, m
        # the mats are two physical directions on the same floor level
        assert abs(bb["S600"]["ax"] - bb["S601"]["ax"]) > 60
        assert abs(bb["S600"]["ay"] - bb["S601"]["ay"]) < 6
        # 501 above 402 on the same (left) wall; 400 on the other (right) wall
        assert abs(bb["501"]["ax"] - bb["402"]["ax"]) < 3
        assert bb["501"]["ay"] > bb["402"]["ay"]
        assert bb["400"]["ax"] > bb["501"]["ax"] + 150
        # every anchor is on wall or floor steel, none up at the grate frame
        top = max(it["ay"] for it in bb.values())
        assert top == bb["501"]["ay"]

    def test_subtitles(self, bb):
        from web.pdf_shopdrawings import short_note
        got = {m: short_note(it["note"], it["bar"].notes) for m, it in bb.items()}
        assert got["S600"] == "bottom mat 5'-3\" @4oc"
        assert got["S601"] == "bottom mat 3'-6\" @4oc"
        assert got["501"].endswith("@6oc") and got["402"].endswith("@6oc") and got["400"].endswith("@6oc")


def _d72e_sheet(template: str, view_key: str):
    """The placed items of a GO / GDO section sheet, keyed by mark."""
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.units import inch
    t = TEMPLATE_REGISTRY[template]
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
    gallery = diagram_gallery.render_gallery(
        t.name, diagram_gallery.add_diagram_annotations(raw))
    zm = lambda vn: (bar_zones.zone_map_all(t.name, vn)
                     or bar_zones.zone_map_all(t.name))
    with contextlib.redirect_stdout(io.StringIO()):
        pages = build_pages(gallery, bars, zm, t.name,
                            landscape(letter)[0] - 1.1 * inch,
                            landscape(letter)[1] - 1.1 * inch)
    i = [k for k, v in enumerate(gallery) if view_key in v["name"]][0]
    page = [p for p in pages if isinstance(p, TaggedDiagram)][i]
    page.wrap(0, 0)
    return {it["bar"].mark: it for it in page._placed}, bars


class TestGOSectionAA:
    """GO Section A-A (D72E), frozen 2026-09-20 against Dane's 2026-09-13
    marked sheet and corrected GO barlist. Provenance: the older print's
    cut-wall 500 -> 501, 401 -> 402 (@9oc on GO), BM1 -> S600 (in the
    page), BM2 -> S601 (end-on); 400 stays the vertical family. Width-wall
    rows 500 / 401 are not in the cut. GO is not normalised to GDO."""

    @pytest.fixture(scope="class")
    def aa(self):
        return _d72e_sheet("GO Inlet", "A-A")

    def test_exactly_the_exposed_marks(self, aa):
        items, _ = aa
        assert set(items) == {"501", "402", "400", "S600", "S601"}
        assert "500" not in items and "401" not in items

    def test_dot_vs_line(self, aa):
        items, _ = aa
        assert items["501"]["kind"] == items["402"]["kind"] == items["S601"]["kind"] == "dot"
        assert items["400"]["kind"] == "vline" and items["S600"]["kind"] == "hline"

    def test_targets_and_approaches(self, aa):
        items, _ = aa
        zm = bar_zones.zone_map_all("GO Inlet", "Section A-A (D72E)")
        want = {"501": ("wall_upper", "left"), "402": ("wall_lower", "left"),
                "400": ("wall_far", "right"), "S600": ("floor_across", "below"),
                "S601": ("floor", "below")}
        for m, (zone, frm) in want.items():
            it = items[m]
            assert zm[f"{it['bar'].source_rule}|{it['bar'].rule_mark}"][0][0] == zone, m
            assert it["from"] == frm, m
        assert abs(items["S600"]["ax"] - items["S601"]["ax"]) > 60     # distinct mat targets
        assert abs(items["S600"]["ay"] - items["S601"]["ay"]) < 6
        assert abs(items["501"]["ax"] - items["402"]["ax"]) < 3         # same (left) wall
        assert items["501"]["ay"] > items["402"]["ay"]
        assert items["400"]["ax"] > items["501"]["ax"] + 100            # the other wall
        assert max(it["ay"] for it in items.values()) == items["501"]["ay"]  # nothing at the grate frame

    def test_go_rows_and_subtitles(self, aa):
        from web.pdf_shopdrawings import short_note
        items, bars = aa
        rows = {b.mark: b for b in bars}
        assert (rows["S600"].size, rows["S600"].qty, rows["S600"].length_in) == ("#6", 11, 38.0)
        assert (rows["S601"].size, rows["S601"].qty, rows["S601"].length_in) == ("#6", 10, 42.0)
        assert (rows["400"].size, rows["400"].qty, rows["400"].length_in) == ("#4", 29, 94.0)
        assert (rows["500"].size, rows["500"].qty, rows["500"].length_in) == ("#5", 8, 59.0)
        assert (rows["401"].size, rows["401"].qty, rows["401"].length_in) == ("#4", 14, 60.0)
        assert (rows["501"].size, rows["501"].qty, rows["501"].length_in) == ("#5", 8, 63.0)
        assert (rows["402"].size, rows["402"].qty, rows["402"].length_in) == ("#4", 14, 64.0)
        got = {m: short_note(it["note"], it["bar"].notes) for m, it in items.items()}
        assert got == {"501": "top 2' horiz #5 @6oc", "402": "below-top horiz @9oc",
                       "400": "verts @6oc", "S600": "bottom mat 3'-2\" @4oc",
                       "S601": "bottom mat 3'-6\" @4oc"}


class TestGOGDOStandardPlans:
    """GO and GDO Standard Plan (D72E), 2026-09-20: NO VISIBLE REINFORCEMENT =
    NO BAR MARK. The plans draw concrete outlines, the curb / batter with
    dashed hidden edges, the grate frame with the grate's outlined flat
    bars, the "GRATE TYPE 24" text and the outlet pipe; no rebar. All seven
    rows stay off and nothing may be re-anchored onto that geometry, while
    the frozen sections keep their marks."""

    ROWS = {"400", "500", "401", "501", "402", "S600", "S601"}

    @pytest.mark.parametrize("template", ["GO Inlet", "GDO Inlet"])
    def test_plan_has_zero_callouts_and_no_plan_zones(self, template):
        items, bars = _d72e_sheet(template, "Standard Plan")
        assert items == {}
        assert {b.mark for b in bars} == self.ROWS
        # no row maps to any zone on the plan, and the plan registers none
        zm = bar_zones.zone_map_all(template, "Standard Plan (D72E)")
        assert not any(pairs for pairs in zm.values()), zm
        t = TEMPLATE_REGISTRY[template]
        raw = {f.name: f.default for f in t.inputs if f.default is not None}
        gallery = diagram_gallery.render_gallery(
            t.name, diagram_gallery.add_diagram_annotations(raw))
        plan = next(v for v in gallery if v["name"] == "Standard Plan (D72E)")
        assert not (plan.get("zones") or {})

    @pytest.mark.parametrize("template,view", [("GO Inlet", "A-A"), ("GDO Inlet", "B-B")])
    def test_frozen_section_unchanged(self, template, view):
        items, _ = _d72e_sheet(template, view)
        assert set(items) == {"501", "402", "400", "S600", "S601"}
        assert items["501"]["kind"] == items["402"]["kind"] == items["S601"]["kind"] == "dot"
        assert items["400"]["kind"] == "vline" and items["S600"]["kind"] == "hline"


class TestOSSectionAA:
    """OS Section A-A (D72A), frozen 2026-09-20: the parametric box section
    drawn from the Caltrans sheet. The cut walls are the 3'-6" (length)
    walls, so 501 / 402 tag their dots and 400 the wall bar line; the 3'-6"
    mat bars are the in-page floor line (S500, ABOVE the vertical tails) and
    the 4'-0" ones its end-on dots (S501). 500 / 401 (width walls) are off."""

    @pytest.fixture(scope="class")
    def aa(self):
        from reportlab.lib.pagesizes import landscape, letter
        from reportlab.lib.units import inch
        t = TEMPLATE_REGISTRY["OS Inlet"]
        raw = {f.name: f.default for f in t.inputs if f.default is not None}
        with contextlib.redirect_stdout(io.StringIO()):
            bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
        gallery = diagram_gallery.render_gallery(
            t.name, diagram_gallery.add_diagram_annotations(raw))
        view = next(v for v in gallery if v["name"] == "Section A-A (D72A)")
        zm = lambda vn: (bar_zones.zone_map_all(t.name, vn)
                         or bar_zones.zone_map_all(t.name))
        with contextlib.redirect_stdout(io.StringIO()):
            pages = build_pages(gallery, bars, zm, t.name,
                                landscape(letter)[0] - 1.1 * inch,
                                landscape(letter)[1] - 1.1 * inch)
        i = gallery.index(view)
        page = [p for p in pages if isinstance(p, TaggedDiagram)][i]
        page.wrap(0, 0)
        return {it["bar"].mark: it for it in page._placed}, view["zones"], bars

    def test_exactly_the_exposed_marks(self, aa):
        items, _, _ = aa
        assert set(items) == {"501", "402", "400", "S500", "S501"}
        assert "500" not in items and "401" not in items

    def test_kinds_zones_and_approaches(self, aa):
        items, zones, _ = aa
        zm = bar_zones.zone_map_all("OS Inlet", "Section A-A (D72A)")
        want = {"501": ("wall_upper", "dot", "left"), "402": ("wall_lower", "dot", "left"),
                "400": ("wall_perimeter", "vline", "left"),
                "S500": ("floor_across", "hline", "below"), "S501": ("floor", "dot", "below")}
        for m, (zone, kind, frm) in want.items():
            it = items[m]
            assert zm[f"{it['bar'].source_rule}|{it['bar'].rule_mark}"][0][0] == zone, m
            assert it["kind"] == kind and it["from"] == frm, m
        assert set(zones) == {"wall_upper", "wall_lower", "wall_perimeter", "floor_across", "floor"}

    def test_left_wall_stack_and_the_mat_targets(self, aa):
        items, _, _ = aa
        # all three wall marks on the left wall column, 501 highest, 400 on a run below 402
        assert abs(items["501"]["ax"] - items["402"]["ax"]) < 4
        assert items["501"]["ay"] > items["402"]["ay"] > items["400"]["ay"]
        # the mat marks share the mat elevation and are distinct targets
        assert abs(items["S500"]["ay"] - items["S501"]["ay"]) < 4
        assert items["S501"]["ax"] - items["S500"]["ax"] > 40
        # S500 sits on the continuous bar between the walls, never on a tail:
        # the tails run 12" in from each wall bar line, i.e. inside the outer
        # quarter of the width; the target is in the middle of the span
        x_lo, x_hi = min(it["ax"] for it in items.values()), max(it["ax"] for it in items.values())
        span = x_hi - x_lo
        assert x_lo + 0.3 * span < items["S500"]["ax"] < x_lo + 0.7 * span
        # S501 is the right-end dot of the mat row, right of S500
        assert items["S501"]["ax"] > items["S500"]["ax"]

    def test_subtitles_from_the_rows(self, aa):
        from web.pdf_shopdrawings import short_note
        items, _, bars = aa
        rows = {b.mark: b for b in bars}
        got = {m: short_note(it["note"], it["bar"].notes) for m, it in items.items()}
        assert got == {"501": "top 2' horiz #5 @6oc", "402": "below-top horiz @8oc",
                       "400": "verts @6oc", "S500": "bottom mat 3'-6\" @6oc",
                       "S501": "bottom mat 4'-0\" @6oc"}
        assert "@8" in rows["402"].notes and "@6" in rows["501"].notes
        # the engineering rows are the Dane-verified ones (H 6'-6", T 6")
        assert (rows["400"].qty, rows["400"].length_in) == (32, 98.0)
        # mats: one count rule for every box inlet (owner 2026-11-26), 9 / 8
        assert (rows["S500"].qty, rows["S500"].length_in) == (9, 42.0)
        assert (rows["S501"].qty, rows["S501"].length_in) == (8, 48.0)


class TestOSStandardPlan:
    """OS Standard Plan (D72A), frozen 2026-09-20: NO VISIBLE REINFORCEMENT =
    NO BAR MARK. The plan trace (static/diagrams/OSinlet.png) draws the
    cover frame, the adjacent curb, the outlet pipe and the dimension
    chains; no rebar. Every OS row maps EXPLICITLY to None on the plan (no
    missing-zone fallback), the view registers no zones, and the live
    T | 3'-0" | T, T | 3'-6" | T and H callout stay. Section A-A is
    unchanged."""

    ROWS = {"400", "500", "501", "401", "402", "S500", "S501"}
    VIEW = "Standard Plan (D72A)"
    ROWS_RULE_MARKS = {"VB", "HWT", "HWB", "HLT", "HLB", "BM1", "BM2"}

    def test_plan_is_registered_under_its_d72a_name(self):
        t = TEMPLATE_REGISTRY["OS Inlet"]
        raw = {f.name: f.default for f in t.inputs if f.default is not None}
        gallery = diagram_gallery.render_gallery(
            t.name, diagram_gallery.add_diagram_annotations(raw))
        assert [v["name"] for v in gallery] == [self.VIEW, "Section A-A (D72A)"]
        plan = next(v for v in gallery if v["name"] == self.VIEW)
        assert not (plan.get("zones") or {})
        assert diagram_gen._PLAN_VIEW_LABEL["OS Inlet"] == self.VIEW

    def test_plan_has_zero_callouts(self):
        items, bars = _d72e_sheet("OS Inlet", "Standard Plan")
        assert items == {}
        assert {b.mark for b in bars} == self.ROWS

    def test_every_row_maps_explicitly_to_none(self):
        # explicit None per row on the plan; never a fallback to the "*" zone
        raw = bar_zones.BAR_ZONES["OS Inlet"]
        for (rule, mark), spec in raw.items():
            assert isinstance(spec, dict) and (spec.get(self.VIEW, "missing") is None
                                               or spec.get("*", "missing") is None), (rule, mark)
        assert {m for _, m in raw} == self.ROWS_RULE_MARKS
        zm = bar_zones.zone_map_all("OS Inlet", self.VIEW)
        assert not any(pairs for pairs in zm.values()), zm

    def test_live_dimensions_and_h_callout(self):
        diagram_gen._LIVE_PARAMS.clear()
        diagram_gen._LIVE_PARAMS.update({"wall_thick_in": 8.0, "y_dim_ft": 7.0})
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                png = diagram_gen._plan_os()
        finally:
            diagram_gen._LIVE_PARAMS.clear()
        assert png and len(png) > 10_000
        # the dimension calls themselves are the contract: two live T's per
        # chain (four in all) plus the fixed interior and the clickable H.
        # (Vector redraw 2026-11-13: the T's are _pl_dim_* calls, no longer
        # overlay label tuples.)
        src = inspect.getsource(diagram_gen._plan_os)
        assert src.count("T, hs_t, outside=True") == 4
        assert "3'-6\\\"" in src and "3'-0\\\"" in src and '"H (depth)"' in src
        assert "_plan_overlay_png" not in src

    def test_section_aa_unchanged(self):
        items, _ = _d72e_sheet("OS Inlet", "Section A-A")
        assert set(items) == {"501", "402", "400", "S500", "S501"}
        assert items["501"]["kind"] == items["402"]["kind"] == items["S501"]["kind"] == "dot"
        assert items["400"]["kind"] == "vline" and items["S500"]["kind"] == "hline"


class TestGTZeroMarks:
    """GT inlets (D72D), reviewed 2026-09-20: NO VISIBLE REINFORCEMENT = NO
    BAR MARK. The 2D Detail draws shaded walls, the curb band and the Type 18
    grates; the D72D trace draws the outline, the hidden wall edge, the grate
    frame with its bolt holes and the grate text; Section A-A is the grate-
    seat casting. None of them draws a bar, so every row is explicitly None
    on every view, the renderers register no zones, and the live T / interior
    / H dimensions stay. Types join REVIEWED as each is reconciled against
    its own barlist."""

    REVIEWED = {
        # + the 4-#6 x 4'-0" through the W6 web (owner 2026-11-25), not drawn
        "GT1 Inlet": {"500", "501", "502", "503", "S400", "S500", "S501", "S600"},
        "GT2 Inlet": {"400", "500", "501", "502", "S400", "S600", "S601", "S602"},
        "GT3 Inlet": {"500", "501", "502", "503", "S500", "S501", "S502", "S600"},
        "GT4 Inlet": {"500", "501", "502", "503", "S400", "S600", "S601", "S602"},
    }
    ALL_VIEWS = ("2D Detail", "Standard Plan (D72D)", "Section A-A (D72D)")
    # GT3 / GT4 have no 2D detail wired up
    VIEWS_OF = {"GT1 Inlet": ALL_VIEWS, "GT2 Inlet": ALL_VIEWS,
                "GT3 Inlet": ALL_VIEWS[1:], "GT4 Inlet": ALL_VIEWS[1:]}

    @pytest.mark.parametrize("template", sorted(REVIEWED))
    def test_zero_callouts_on_every_view(self, template):
        for view in self.VIEWS_OF[template]:
            items, bars = _d72e_sheet(template, view)
            assert items == {}, (view, sorted(items))
            assert {b.mark for b in bars} == self.REVIEWED[template]

    @pytest.mark.parametrize("template", sorted(REVIEWED))
    def test_every_row_explicitly_none_no_fallback(self, template):
        raw = bar_zones.BAR_ZONES[template]
        t = TEMPLATE_REGISTRY[template]
        raw_in = {f.name: f.default for f in t.inputs if f.default is not None}
        with contextlib.redirect_stdout(io.StringIO()):
            bars = generate_barlist(t, raw_in, ReasoningLogger(sheet=None), call_ai=False)
        keys = {(b.source_rule, b.rule_mark) for b in bars}
        assert keys == set(raw), keys ^ set(raw)
        for key, spec in raw.items():
            assert isinstance(spec, dict) and spec.get("*", "missing") is None, key
            for view in self.ALL_VIEWS:
                assert spec.get(view, "missing") is None, (key, view)
            zm = bar_zones.zone_map_all(template, view)
            assert not any(pairs for pairs in zm.values()), zm

    @pytest.mark.parametrize("template", sorted(REVIEWED))
    def test_renderers_register_no_zones_and_keep_dimensions(self, template):
        t = TEMPLATE_REGISTRY[template]
        raw = {f.name: f.default for f in t.inputs if f.default is not None}
        with contextlib.redirect_stdout(io.StringIO()):
            gallery = diagram_gallery.render_gallery(
                t.name, diagram_gallery.add_diagram_annotations(raw))
        names = [v["name"] for v in gallery]
        # 2026-11-08: each type's own D72D box section follows the three
        # no-steel views (TestGTBoxSections); the zero-mark rule holds for
        # these three exactly as reviewed
        n = len(self.VIEWS_OF[template])
        assert names[:n] == list(self.VIEWS_OF[template]), names
        assert len(names) == n + 1 and names[-1] in {
            "Section B-B (D72D)", "Section C-C (D72D)",
            "Section D-D (D72D)", "Section E-E (D72D)"}, names
        for v in gallery[:n]:
            assert not (v.get("zones") or {}), (v["name"], v.get("zones"))
            assert v.get("png")
        # the live T / H slots stay on the plan; no zone can be added on a
        # reviewed type without flipping its mark_zones gate
        plan_src = inspect.getsource(diagram_gen._plan_gt)
        assert '_hs("wall_thick_in"' in plan_src and '_hs("y_dim_ft"' in plan_src
        gt = template.split()[0].lower()
        src = inspect.getsource(getattr(diagram_gen, f"_plan_{gt}"))
        assert "mark_zones=False" in src
        if hasattr(diagram_gen, f"_diag_{gt}_inlet"):
            src = inspect.getsource(getattr(diagram_gen, f"_diag_{gt}_inlet"))
            assert "mark_zones=False" in src


class TestStraightHeadwallD89:
    """Straight Headwall, Typical Section (D89), frozen 2026-09-20 (Option 1:
    positional marks kept; Waldo's 2026-09-13 handwritten sheet is placement
    evidence, not numbering authority). Section across the wall: bars along
    the wall are DOTS, bars bent across it are LINES. S402 (front vertical)
    and 400 (back C-bar through R=9") are separate LINE targets; S400
    (bottom transverse) and S500 (top d-bars) are separate LINE targets;
    S401 is a footing dot, S403 a wall dot, S501 the top-of-wall dot. The
    handwritten "404" has no row (NO ROW = NO MARK); spreaders / standees
    are not drawn and never called out."""

    VIEW = "Typical Section (D89)"

    @pytest.fixture(scope="class")
    def sheet(self):
        return _d72e_sheet("Straight Headwall", "Typical Section")

    def test_visible_and_off_marks(self, sheet):
        items, bars = sheet
        assert set(items) == {"S501", "S403", "S402", "400", "S500", "S401", "S400"}
        assert {b.mark for b in bars} >= {"401", "402"}
        assert "401" not in items and "402" not in items and "404" not in items
        for b in bars:
            if b.rule_mark in ("WS", "ST"):
                assert bar_zones.zone_for("Straight Headwall", b.source_rule, b.rule_mark,
                                          view=self.VIEW)[0] is None

    def test_kinds(self, sheet):
        items, _ = sheet
        for m in ("S501", "S403", "S401"):
            assert items[m]["kind"] == "dot", m
        for m in ("S402", "400", "S500", "S400"):
            assert items[m]["kind"] in ("vline", "hline"), m
        assert items["S402"]["kind"] == items["400"]["kind"] == "vline"
        assert items["S500"]["kind"] == items["S400"]["kind"] == "hline"

    def test_families_and_zones(self, sheet):
        items, _ = sheet
        zm = bar_zones.zone_map_all("Straight Headwall", self.VIEW)
        want = {"S501": ("TW", "stem_top"), "S403": ("LW", "wall_face"),
                "S402": ("VW", "stem_face_air"), "400": ("CB", "stem_face_earth"),
                "S500": ("D1", "footing_heel"), "S401": ("LI", "footing_toe"),
                "S400": ("TF", "floor")}
        for m, (rule_mark, zone) in want.items():
            b = items[m]["bar"]
            assert b.rule_mark == rule_mark, m
            assert zm[f"{b.source_rule}|{b.rule_mark}"][0][0] == zone, m

    def test_distinct_physical_targets(self, sheet):
        items, _ = sheet
        # front vertical vs back C-bar: two bar lines, the C-bar on the earth
        # (right) face, the vertical on the exposed (left) face
        assert items["400"]["ax"] - items["S402"]["ax"] > 10
        assert items["400"]["from"] == "right" and items["S402"]["from"] == "left"
        # d-bars ride the footing TOP bar, transverse the BOTTOM bar
        assert items["S500"]["ay"] - items["S400"]["ay"] > 12
        # the longitudinal dot sits in the toe, left of the stem, on the bottom row
        assert items["S401"]["ax"] < items["S402"]["ax"] - 10
        assert abs(items["S401"]["ay"] - items["S400"]["ay"]) < 6
        # the wall horizontal dot and the top-of-wall dot are on the front column
        assert abs(items["S403"]["ax"] - items["S501"]["ax"]) < 4
        assert items["S501"]["ay"] > items["S403"]["ay"] + 40

    def test_c_bar_lands_on_the_bar_that_bends_through_r9(self, sheet):
        # the ink spec for the C-bar is the back-face vline of this base; the
        # base draws that line curving into the footing at "R=9"" and no
        # other vertical bar does
        src = inspect.getsource(diagram_gen._d89_section_png)
        assert '("stem_face_earth", ("vline",  0.367, 0.645, 0.008, "from:right"))' in src
        assert '("stem_face_air",   ("vline",  0.333, 0.645, 0.008, "from:left"))' in src

    def test_approaches(self, sheet):
        items, _ = sheet
        assert items["S403"]["from"] == "left"
        assert items["S500"]["from"] == "above"

    def test_subtitles_from_live_rows(self, sheet):
        items, bars = sheet
        sub = {m: it["lines"][1][0] for m, it in items.items()}
        assert sub["400"] == "c-bars @12oc"
        assert sub["S400"] == "footing transv @12oc"
        assert sub["S500"] == "d-bars @8oc"          # D89A d_p at the default H
        for m in ("S401", "S402", "S403", "S501"):
            assert "@" not in sub[m], (m, sub[m])
        for s in sub.values():
            assert "@?" not in s and "@None" not in s and s.count("@") <= 1


class TestLHeadwallD89:
    """L Headwall, Typical Section (D89), frozen 2026-09-20 on the SAME base
    as the straight headwall (the L-shaped drawing is not used for mark
    verification). Representative cut through ONE leg: the L1 rows ride the
    approved physical targets; the L2 rows, corner bars, spreaders and
    standees are OFF. No synthetic zones are added to the shared base."""

    VIEW = "Typical Section (D89)"

    @pytest.fixture(scope="class")
    def sheet(self):
        return _d72e_sheet("L Headwall", "Typical Section")

    def test_visible_and_off_marks(self, sheet):
        items, bars = sheet
        assert set(items) == {"S501", "S402", "S401", "401", "S500", "400", "S400"}
        off = {"S502", "S403", "402", "403", "404", "500"}
        assert off <= {b.mark for b in bars}
        assert not off & set(items)
        for b in bars:
            if b.mark in off:
                assert bar_zones.zone_for("L Headwall", b.source_rule, b.rule_mark,
                                          view=self.VIEW)[0] is None, b.mark

    def test_kinds_families_and_targets(self, sheet):
        items, _ = sheet
        zm = bar_zones.zone_map_all("L Headwall", self.VIEW)
        want = {"S501": ("TW1", "stem_top", "dot"), "S402": ("LW1", "wall_face", "dot"),
                "S401": ("VW", "stem_face_air", "vline"), "401": ("CB", "stem_face_earth", "vline"),
                "S500": ("D1", "footing_heel", "hline"), "400": ("LI", "footing_toe", "dot"),
                "S400": ("TF", "floor", "hline")}
        for m, (rule_mark, zone, kind) in want.items():
            b = items[m]["bar"]
            assert b.rule_mark == rule_mark and items[m]["kind"] == kind, m
            assert zm[f"{b.source_rule}|{b.rule_mark}"][0][0] == zone, m
        # front vertical vs back C-bar (through R=9"): separate lines
        assert items["401"]["ax"] - items["S401"]["ax"] > 10
        assert items["401"]["from"] == "right" and items["S401"]["from"] == "left"
        # top d-bar line vs bottom transverse line
        assert items["S500"]["ay"] - items["S400"]["ay"] > 12
        assert items["S402"]["from"] == "left" and items["S500"]["from"] == "above"

    def test_same_physical_targets_as_the_straight_headwall(self, sheet):
        items, _ = sheet
        shw, _ = _d72e_sheet("Straight Headwall", "Typical Section")
        pairs = {"S501": "S501", "S402": "S403", "S401": "S402", "401": "400",
                 "S500": "S500", "400": "S401", "S400": "S400"}
        for l_mark, s_mark in pairs.items():
            assert abs(items[l_mark]["ax"] - shw[s_mark]["ax"]) < 0.5, l_mark
            assert abs(items[l_mark]["ay"] - shw[s_mark]["ay"]) < 0.5, l_mark
        assert set(shw) == {"S501", "S403", "S402", "400", "S500", "S401", "S400"}
        src = inspect.getsource(diagram_gen._d89_section_png)
        assert "two_legs" not in src and "wall_leg_2" not in src

    def test_subtitles_from_live_rows(self, sheet):
        items, _ = sheet
        sub = {m: it["lines"][1][0] for m, it in items.items()}
        assert sub == {"S501": "top of wall L1 face", "S402": "wall horiz L1 face @12oc",
                       "S401": "front-face verts @12oc", "401": "back-face C-bars @12oc",
                       "S500": "d-bars @8oc", "400": "footing long",
                       "S400": "footing bottom transv @12oc"}


# ---------------------------------------------------------------------------
# Isometrics on hold (Waldo, 2026-11-07)
# ---------------------------------------------------------------------------

def test_held_isometrics_are_out_of_the_gallery_but_still_render():
    from web import iso_dispatch
    from web.diagram_gallery import ISO_ON_HOLD
    assert set(ISO_ON_HOLD) == set(iso_dispatch._DISPATCH)   # every iso is held
    for name in ISO_ON_HOLD:
        t = TEMPLATE_REGISTRY[name]
        raw = diagram_gallery.add_diagram_annotations(t.input_defaults())
        with contextlib.redirect_stdout(io.StringIO()):
            gal = diagram_gallery.render_gallery(t.name, raw)
            png = iso_dispatch.get_iso_live(t.name, raw)     # code kept
        diagram_gen.take_hotspots(); diagram_gen.take_zones()
        kinds = [v["kind"] for v in gal]
        assert "iso" not in kinds, name
        assert kinds, name                                    # 2D views remain
        assert png and png[:8] == b"\x89PNG\r\n\x1a\n", name


# ---------------------------------------------------------------------------
# D80 Complete Typical Section: the invert a-bar's B is dimensioned too
# ---------------------------------------------------------------------------

def _d80_texts(monkeypatch, fn, **params):
    """Every text the D80 renderer writes, by running it with live params."""
    import matplotlib.axes
    seen = []
    orig = matplotlib.axes.Axes.text

    def spy(self, x, y, s, *a, **k):
        seen.append(str(s))
        return orig(self, x, y, s, *a, **k)

    monkeypatch.setattr(matplotlib.axes.Axes, "text", spy)
    monkeypatch.setattr(diagram_gen, "_LIVE_PARAMS", dict(params))
    assert fn() is not None
    return seen


def test_small_span_section_labels_both_b_dimensions(monkeypatch):
    """Dane's 9-14 markup writes the B value on both the roof and the invert
    dimension of the small-span D80 section; the invert one was blank."""
    from vistadetail.engine.rules.box_culvert_rules import _D80
    texts = _d80_texts(monkeypatch, diagram_gen._sect_box_culvert_typical,
                       span_ft=8, height_ft=6, max_earth_cover_ft=10, paving_notch="No")
    b = [t for t in texts if t.startswith("B = ")]
    expect = f"B = {diagram_gen.fmt_inches(_D80[(8, 6, 10)]['B'])}"
    assert b == [expect, expect]


def test_paving_notch_detail_keeps_its_single_b(monkeypatch):
    # its base has no invert B slot: a second label would float on blank paper
    texts = _d80_texts(monkeypatch, diagram_gen._sect_box_culvert_overlay,
                       span_ft=8, height_ft=6, max_earth_cover_ft=10, paving_notch="Yes")
    assert sum(t.startswith("B = ") for t in texts) == 1

# ---------------------------------------------------------------------------
# D80 invert profiles: S is a real dimension (Waldo's note "Box culvert Span
# diagram arrow"), drawn like the V base's own
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("span,height", [(4, 3), (8, 6), (14, 10)])
def test_invert_span_is_dimensioned_between_the_inside_faces(monkeypatch, span, height):
    """2026-11-14: the Invert Profile rebuilds the sheet's FLAT INVERT sketch
    at the job's S and H (flat only, owner 2026-11-14); S is one dimension
    between the inside wall faces, H runs soffit to the invert elevation."""
    profile = "Flat"
    seen = []
    orig = diagram_gen._pl_dim_h

    def spy(ax, x0, x1, y, text, spot=None, **k):
        seen.append((x0, x1, text))
        return orig(ax, x0, x1, y, text, spot, **k)

    monkeypatch.setattr(diagram_gen, "_pl_dim_h", spy)
    monkeypatch.setattr(diagram_gen, "_LIVE_PARAMS", dict(
        span_ft=span, height_ft=height, max_earth_cover_ft=10))
    assert diagram_gen._sect_box_culvert_invert() is not None
    spots = diagram_gen.take_hotspots(); diagram_gen.take_zones()
    g = diagram_gen._inv_geometry(profile.lower(), span, height)
    (s_dim,) = [d for d in seen if d[2].startswith("S = ")]
    assert s_dim[0] == pytest.approx(g["XL"] * 10) and s_dim[1] == pytest.approx(g["XR"] * 10)
    assert g["XR"] - g["XL"] == pytest.approx(span * 12 * diagram_gen._INV_S_PT)
    assert g["YE"] - g["YS"] == pytest.approx(height * 12 * diagram_gen._INV_S_PT)
    (x0, y0), (x1, y1) = g["floor"][0], g["floor"][-1]
    assert y0 == y1 == g["YE"]                                  # a flat floor
    # H stays a clickable input, draggable along its dimension line (the
    # hotspot list accumulates outside a gallery render: read the newest)
    h = [s_ for s_ in spots if s_["field"] == "height_ft"][-1]
    assert h["drag"]["axis"] == "y" and h["drag"]["inches"] == pytest.approx(height * 12)


def test_invert_span_stays_a_clickable_input(monkeypatch):
    # the span label was a hotspot before; it must stay one
    monkeypatch.setattr(diagram_gen, "_LIVE_PARAMS",
                        dict(span_ft=8, height_ft=6, max_earth_cover_ft=10))
    assert diagram_gen._sect_box_culvert_invert() is not None
    spots = diagram_gen.take_hotspots()
    diagram_gen.take_zones()
    assert any((s.get("field") or s.get("name")) == "span_ft" for s in spots)


@pytest.mark.parametrize("span,height,cover", [(5, 3, 10), (8, 6, 10), (14, 8, 20)])
def test_invert_profile_sheet_carries_t1_t2_and_span(monkeypatch, span, height, cover):
    """Waldo, 2026-11-07: the Invert Profile page shows T1, T2 and S, with
    the D80 values for the job (same row as its H and T3)."""
    import io as _io, contextlib as _cl
    import matplotlib.axes
    from vistadetail.engine.rules.box_culvert_rules import _bc_lookup
    with _cl.redirect_stdout(_io.StringIO()):
        row = _bc_lookup(span, height, cover, ReasoningLogger(sheet=None))
    seen = []
    orig = matplotlib.axes.Axes.text

    def spy(self, x, y, s, *a, **k):
        seen.append(str(s))
        return orig(self, x, y, s, *a, **k)

    monkeypatch.setattr(matplotlib.axes.Axes, "text", spy)
    monkeypatch.setattr(diagram_gen, "_LIVE_PARAMS", dict(
        span_ft=span, height_ft=height, max_earth_cover_ft=cover))
    assert diagram_gen._sect_box_culvert_invert() is not None
    diagram_gen.take_hotspots(); diagram_gen.take_zones()
    f = diagram_gen.fmt_inches
    assert f"T1 = {f(row['T1'])}" in seen
    assert f"T2 = {f(row['T2'])}" in seen
    assert f"S = {f(span * 12)}" in seen
    assert sum(t.startswith("T1 = ") for t in seen) == 1
    assert sum(t.startswith("T2 = ") for t in seen) == 1

# ---------------------------------------------------------------------------
# D80 drawing polish (2026-11-07): sloped T3 value, x'-0 1/2" formatting,
# paving-notch S/2 dimension line
# ---------------------------------------------------------------------------

def _render_texts(monkeypatch, fn, **params):
    """Texts and arrow annotations one D80 renderer draws."""
    import matplotlib.axes
    texts, arrows = [], []
    orig_text, orig_ann = matplotlib.axes.Axes.text, matplotlib.axes.Axes.annotate

    def spy_text(self, x, y, s, *a, **k):
        texts.append(str(s))
        return orig_text(self, x, y, s, *a, **k)

    def spy_ann(self, text, xy, *a, **k):
        arrows.append((tuple(xy), tuple(k.get("xytext") or ())))
        return orig_ann(self, text, xy, *a, **k)

    monkeypatch.setattr(matplotlib.axes.Axes, "text", spy_text)
    monkeypatch.setattr(matplotlib.axes.Axes, "annotate", spy_ann)
    monkeypatch.setattr(diagram_gen, "_LIVE_PARAMS", dict(params))
    assert fn() is not None
    diagram_gen.take_hotspots(); diagram_gen.take_zones()
    return texts, arrows


@pytest.mark.parametrize("total,expect", [
    (12.5, "1'-0 1/2\""), (24.5, "2'-0 1/2\""), (0.5, "0'-0 1/2\""),
    (6.5, "0'-6 1/2\""), (12.0, "1'-0\""), (13.5, "1'-1 1/2\""), (36.25, "3'-0 1/4\""),
])
def test_drawing_dimensions_write_the_zero_inch(total, expect):
    assert diagram_gen._fmt_dim(total) == expect


@pytest.mark.parametrize("span,height", [(5, 3), (8, 6), (14, 9)])
def test_invert_profile_shows_its_t3(monkeypatch, span, height):
    from vistadetail.engine.rules.box_culvert_rules import _bc_lookup
    with contextlib.redirect_stdout(io.StringIO()):
        row = _bc_lookup(span, height, 10, ReasoningLogger(sheet=None))
    texts, _ = _render_texts(monkeypatch, diagram_gen._sect_box_culvert_invert,
                             span_ft=span, height_ft=height, max_earth_cover_ft=10)
    assert f"T3 = {diagram_gen._fmt_dim(row['T3'])}" in texts


def test_no_d80_drawing_writes_a_bare_fraction_after_the_feet(monkeypatch):
    """Every D80 row, every D80 drawing: no 1'-1/2" style values."""
    import re as _re
    from vistadetail.engine.rules.box_culvert_rules import _D80
    bare = _re.compile(r"\d+'-\d+/\d+\"")
    for (span, h, c) in sorted(_D80):
        for fn, extra in ((diagram_gen._sect_box_culvert_typical, {}),
                          (diagram_gen._sect_box_culvert_overlay, {"paving_notch": "Yes"}),
                          (diagram_gen._sect_box_culvert_invert, {})):
            texts, _ = _render_texts(monkeypatch, fn, span_ft=span, height_ft=h,
                                     max_earth_cover_ft=c, **extra)
            assert not [t for t in texts if bare.search(t)], (span, h, c)
            import matplotlib.pyplot as plt
            plt.close("all")


def test_paving_notch_detail_draws_its_s2_dimension_line(monkeypatch):
    s2 = diagram_gen._D80_BASE_MISSING_DIMS["Singleboxculvertdrawings.png"]["S2"]
    texts, arrows = _render_texts(monkeypatch, diagram_gen._sect_box_culvert_overlay,
                                  span_ft=8, height_ft=6, max_earth_cover_ft=10, paving_notch="Yes")
    assert "S/2 = 4'-0\"" in texts
    assert ((s2["x0"], s2["y"]), (s2["x1"], s2["y"])) in arrows


def test_plain_small_span_section_is_not_drawn_over(monkeypatch):
    # the plain base traces its own S/2 line; nothing is added on it
    _texts, arrows = _render_texts(monkeypatch, diagram_gen._sect_box_culvert_typical,
                                   span_ft=8, height_ft=6, max_earth_cover_ft=10, paving_notch="No")
    assert arrows == []


# ---------------------------------------------------------------------------
# G2 Inlet Top, Section C-C: the upper inlet only, cropped at a section break
# (Waldo 2026-11-07/08). The G2 Expanded Inlet Top keeps its full C-C.
# ---------------------------------------------------------------------------

def _cc_view(name):
    t = TEMPLATE_REGISTRY[name]
    raw = t.input_defaults()
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
        gal = diagram_gallery.render_gallery(t.name, diagram_gallery.add_diagram_annotations(raw))
    return t, bars, gal, next(v for v in gal if v["name"] == "Section C-C (D72B)")


def _run_cc(monkeypatch, name):
    """Run this C-C alone; return (png, texts written, zone data-y's)."""
    import matplotlib.axes
    texts, zone_ys = [], []
    orig_text, orig_zone = matplotlib.axes.Axes.text, diagram_gen.zone

    def spy_text(self, x, y, s, *a, **k):
        texts.append(str(s))
        return orig_text(self, x, y, s, *a, **k)

    def spy_zone(ax, name, x, y, *a, **k):
        zone_ys.append((name, y))
        return orig_zone(ax, name, x, y, *a, **k)

    monkeypatch.setattr(matplotlib.axes.Axes, "text", spy_text)
    monkeypatch.setattr(diagram_gen, "zone", spy_zone)
    monkeypatch.setattr(diagram_gen, "_LIVE_PARAMS", TEMPLATE_REGISTRY[name].input_defaults())
    fn = dict(diagram_gen._SECTION_VIEW_FN[name])["Section C-C (D72B)"]
    png = fn()
    diagram_gen.take_hotspots(); diagram_gen.take_zones()
    assert png is not None
    return png, texts, zone_ys


def test_g2_top_cc_marks_every_bar_on_the_visible_part():
    """Every bar the C-C zone map tags has a target, none under the cut."""
    from web.pdf_shopdrawings import bar_tag_key
    t, bars, gal, cc = _cc_view("G2 Inlet Top")
    zm = bar_zones.zone_map_all(t.name, cc["name"]) or bar_zones.zone_map_all(t.name)
    wanted = set()
    for b in bars:
        e = zm.get(bar_tag_key(b))
        if e:
            for zname, _note in (e if isinstance(e[0], (list, tuple)) else [e]):
                wanted.add(zname)
    assert wanted and wanted <= set(cc["zones"]), wanted - set(cc["zones"])


def test_g2_top_cc_is_cropped_at_a_section_break(monkeypatch):
    from PIL import Image
    png, texts, zone_ys = _run_cc(monkeypatch, "G2 Inlet Top")
    w, h = Image.open(io.BytesIO(png)).size
    assert h < 0.5 * w, (w, h)               # the lower half is gone, not blank
    # 2026-11-14: sheet replay; zones in canvas units (sheet pt x 10, y down)
    cut = diagram_gen._G2_TOP_CC_CUT * 10.0
    assert zone_ys and all(y <= cut for _n, y in zone_ys), zone_ys
    # the floor goes; Total H and the T | interior | T chain stay readable
    assert not [s for s in texts if s.startswith('8" Max')]
    assert [s for s in texts if s.startswith("Total H")]
    assert [s for s in texts if s.startswith("T = ")]
    assert len([s for s in texts if s.startswith(("T = ", "9\"", "4'"))]) >= 3


def test_g2_expanded_top_cc_keeps_its_full_section(monkeypatch):
    # owner 2026-11-08: the crop is the plain G2 Inlet Top's only
    _png, texts, zone_ys = _run_cc(monkeypatch, "G2 Expanded Inlet Top")
    assert [s for s in texts if s.startswith('8" Max')]
    assert any(n == "floor" for n, _y in zone_ys)


def test_section_break_line_draws_one_z_per_zigzag():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots()
    try:
        diagram_gen._section_break_line(ax, 0.5, 0.0, 1.0, zigzags=(0.4,))
        (line,) = ax.lines
        ys = list(line.get_ydata())
        assert ys[0] == ys[-1] == 0.5 and max(ys) > 0.5 > min(ys)
        assert len(ys) == 6                  # x0, Z (4 points), x1
    finally:
        plt.close(fig)


def test_standard_g2_cc_keeps_its_full_section():
    # the crop is the Top's only: standard G2 C-C still draws and tags the floor
    _t, _bars, _gal, cc = _cc_view("G2 Inlet")
    assert {"floor", "floor_across", "wall_lower"} <= set(cc["zones"])
    # 2026-11-14: G2 C-C replays the D72B sheet (_sect_g2_cc_sheet)
    assert diagram_gen._SECTION_VIEW_FN["G2 Inlet"][0][1] is diagram_gen._sect_g2_cc_sheet


@pytest.mark.parametrize("name", ["G2 Inlet Top", "G2 Expanded Inlet Top"])
def test_g2_top_hh_is_untouched(name):
    sect = dict((n, fn) for n, fn in diagram_gen._SECTION_VIEW_FN[name])
    fn = sect["Section H-H (D72B)"]
    # G2 Inlet Top uses the sheet H-H directly; the Expanded Top wraps it for Y Exp
    assert fn is diagram_gen._sect_hh_sheet or "run" in getattr(fn, "__name__", "")


class TestOLSectionDD:
    """OL Section D-D (D72A), registered 2026-11-06. D-D is the OS box cut
    across the 3'-0" width, so the OS A-A reading carries over: 501 / 402
    (length-wall horizontals) on the left-wall dots, 400 on the wall bar
    line, S500 (3'-6" mat) on the in-page floor line and S501 (4'-0") on an
    end-on dot. D-D draws no extension or pipe steel, so the extension rows
    (502, S400, S401, S502, 503) and the width-wall rows (500, 401) carry no
    mark here."""

    VIEW = "Section D-D (D72A)"

    @pytest.fixture(scope="class")
    def dd(self):
        from reportlab.lib.pagesizes import landscape, letter
        from reportlab.lib.units import inch
        t = TEMPLATE_REGISTRY["OL Inlet"]
        raw = {f.name: f.default for f in t.inputs if f.default is not None}
        with contextlib.redirect_stdout(io.StringIO()):
            bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
        gallery = diagram_gallery.render_gallery(
            t.name, diagram_gallery.add_diagram_annotations(raw))
        view = next(v for v in gallery if v["name"] == self.VIEW)
        zm = lambda vn: (bar_zones.zone_map_all(t.name, vn)
                         or bar_zones.zone_map_all(t.name))
        with contextlib.redirect_stdout(io.StringIO()):
            pages = build_pages(gallery, bars, zm, t.name,
                                landscape(letter)[0] - 1.1 * inch,
                                landscape(letter)[1] - 1.1 * inch)
        i = gallery.index(view)
        page = [p for p in pages if isinstance(p, TaggedDiagram)][i]
        page.wrap(0, 0)
        return {it["bar"].mark: it for it in page._placed}, view["zones"], bars

    def test_section_is_registered(self):
        # D-D first (the box), then the traced B-B and F-F (TestOLSectionBB/FF)
        assert [n for n, _ in diagram_gen._SECTION_VIEW_FN["OL Inlet"]] == [
            self.VIEW, "Section B-B (D72A)", "Section F-F (D72A)"]

    def test_floor_z_bar_is_not_on_d_d(self, dd):
        items, zones, bars = dd
        assert any(b.bend_type == "16" for b in bars)          # the engine emits it
        assert not [m for m, it in items.items() if it["bar"].bend_type == "16"]
        assert "ext_floor_slope" not in zones

    def test_exactly_the_box_marks_in_the_page(self, dd):
        items, _, _ = dd
        assert set(items) == {"501", "402", "400", "S500", "S501"}

    def test_kinds_zones_and_approaches(self, dd):
        items, zones, _ = dd
        zm = bar_zones.zone_map_all("OL Inlet", self.VIEW)
        want = {"501": ("wall_upper", "dot", "left"), "402": ("wall_lower", "dot", "left"),
                "400": ("wall_perimeter", "vline", "left"),
                "S500": ("floor_across", "hline", "below"), "S501": ("floor", "dot", "below")}
        for m, (zone, kind, frm) in want.items():
            it = items[m]
            assert zm[f"{it['bar'].source_rule}|{it['bar'].rule_mark}"][0][0] == zone, m
            assert it["kind"] == kind and it["from"] == frm, m
        assert set(zones) == {"wall_upper", "wall_lower", "wall_perimeter", "floor_across", "floor"}

    def test_targets_on_the_drawn_steel(self, dd):
        items, _, _ = dd
        assert abs(items["501"]["ax"] - items["402"]["ax"]) < 4
        assert items["501"]["ay"] > items["402"]["ay"] > items["400"]["ay"]
        assert abs(items["S500"]["ay"] - items["S501"]["ay"]) < 4
        x_lo = min(it["ax"] for it in items.values())
        x_hi = max(it["ax"] for it in items.values())
        span = x_hi - x_lo
        assert x_lo + 0.3 * span < items["S500"]["ax"] < x_lo + 0.7 * span
        assert items["S501"]["ax"] > items["S500"]["ax"]

    def test_labels_agree_with_the_barlist(self, dd):
        from web.pdf_shopdrawings import short_note
        items, _, bars = dd
        rows = {b.mark: b for b in bars}
        got = {m: short_note(it["note"], it["bar"].notes) for m, it in items.items()}
        assert got == {"501": "top 2' horiz #5 @6oc", "402": "below-top horiz @6oc",
                       "400": "verts @6oc", "S500": "bottom mat 3'-6\" @5oc",
                       "S501": "bottom mat 4'-0\" @5oc"}
        assert "@6" in rows["402"].notes and "@5" in rows["S500"].notes
        assert (rows["S500"].length_in, rows["S501"].length_in) == (42.0, 48.0)

    def test_every_ol_row_is_mapped_explicitly(self):
        # no row may fall back to an unintended zone: each is named, and the
        # extension / pipe / width-wall rows are explicitly off
        raw = bar_zones.BAR_ZONES["OL Inlet"]
        off = {m for (_, m), spec in raw.items() if spec.get("*") is None}
        # + the four DRAFT marks (owner 2026-11-08): no drawn steel, so off here
        assert off == {"HWT", "HWB", "EU", "ETL", "ETT", "EL", "EHS", "EZ", "PO", "PH",
                       "VBC", "EFC", "EEH", "EEV"}
        t = TEMPLATE_REGISTRY["OL Inlet"]
        raw_in = {f.name: f.default for f in t.inputs if f.default is not None}
        raw_in["pipe_dia_in"] = 30
        with contextlib.redirect_stdout(io.StringIO()):
            bars = generate_barlist(t, raw_in, ReasoningLogger(sheet=None), call_ai=False)
        assert {(b.source_rule, b.rule_mark) for b in bars} <= set(raw)


def _ol_page(view_name, **overrides):
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.units import inch
    t = TEMPLATE_REGISTRY["OL Inlet"]
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    raw.update(overrides)
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
    gallery = diagram_gallery.render_gallery(
        t.name, diagram_gallery.add_diagram_annotations(raw))
    view = next(v for v in gallery if v["name"] == view_name)
    zm = lambda vn: (bar_zones.zone_map_all(t.name, vn)
                     or bar_zones.zone_map_all(t.name))
    with contextlib.redirect_stdout(io.StringIO()):
        pages = build_pages(gallery, bars, zm, t.name,
                            landscape(letter)[0] - 1.1 * inch,
                            landscape(letter)[1] - 1.1 * inch)
    page = [p for p in pages if isinstance(p, TaggedDiagram)][gallery.index(view)]
    page.wrap(0, 0)
    return {it["bar"].mark: it for it in page._placed}, view, bars


class TestOLSectionBB:
    """OL Section B-B (D72A), TRACED 2026-11-08 (sectionb-bd72a.png). Cut
    along the 3'-6" interior: S501 (4'-0" mat) in the page, S500 end-on, the
    width-wall horizontals 500/401 on the left-wall dots, 400 on its bar line;
    in the extension the floor Z-bar 504 on the sloped bar line and the
    channel U-bars 502 on the floor dots. Top slab / end wall untagged (the
    sheet and the engine disagree on where "#4 @ 10" goes)."""

    VIEW = "Section B-B (D72A)"

    @pytest.fixture(scope="class")
    def bb(self):
        return _ol_page(self.VIEW)

    def test_uses_the_sheet_linework(self):
        # 2026-11-13: drawn from the D72A sheet's own vector paths (replacing
        # the traced sectionb-bd72a.png overlay); the D73A trace stays gone
        import inspect as _insp
        assert "d72a_ol_sections_trace" in _insp.getsource(diagram_gen._sect_ol_bb)
        assert "_plan_overlay_png" not in _insp.getsource(diagram_gen._sect_ol_bb)
        from pathlib import Path as _P
        diagrams = _P(diagram_gen.__file__).parent.parent / "static" / "diagrams"
        assert not (diagrams / "sectionb-bd73A.png").exists()   # wrong trace, removed

    def test_exactly_these_marks(self, bb):
        items, _, _ = bb
        assert set(items) == {"500", "401", "400", "S500", "S501", "504", "502"}

    def test_kinds_and_approaches(self, bb):
        items, view, _ = bb
        want = {"500": ("dot", "left"), "401": ("dot", "left"), "400": ("vline", "left"),
                "S501": ("hline", "below"), "S500": ("dot", "below"),
                "504": ("hline", "below"), "502": ("dot", "below")}
        for m, (kind, frm) in want.items():
            assert (items[m]["kind"], items[m]["from"]) == (kind, frm), m
        assert set(view["zones"]) == {"wall_upper", "wall_lower", "wall_perimeter",
                                      "floor_across", "floor", "ext_floor_slope",
                                      "ext_floor_dots"}

    def test_targets_on_the_drawn_steel(self, bb):
        items, _, _ = bb
        # left wall: top-2' dot above the lower dot, both on one column
        assert abs(items["500"]["ax"] - items["401"]["ax"]) < 4
        assert items["500"]["ay"] > items["401"]["ay"]
        # box mat level, extension floor above it and to the right
        assert abs(items["S500"]["ay"] - items["S501"]["ay"]) < 6
        for m in ("504", "502"):
            assert items[m]["ay"] > items["S500"]["ay"] + 40, m
            assert items[m]["ax"] > items["S500"]["ax"], m

    def test_l_and_t_are_live(self):
        diagram_gen._LIVE_PARAMS.clear()
        diagram_gen._LIVE_PARAMS.update({"ext_length_ft": 14, "wall_thick_in": 6})
        try:
            import inspect as _insp
            src = _insp.getsource(diagram_gen._sect_ol_bb)
            assert 'f"L = {_in8(ext * 12.0)}"' in src
            assert diagram_gen._ol_live()[:2] == (14.0, 9.0)   # T follows L
            assert diagram_gen._sect_ol_bb()
        finally:
            diagram_gen._LIVE_PARAMS.clear()


class TestOLSectionFF:
    """OL Section F-F (D72A), TRACED 2026-11-08 (sectionf-fd73A.png: drawn off
    the D73A F-F, same steel as the D72A one). Across the channel: S502 on
    the wall dots, 504 end-on on the floor dots, 502 on the U line."""

    VIEW = "Section F-F (D72A)"

    @pytest.fixture(scope="class")
    def ff(self):
        return _ol_page(self.VIEW)

    def test_exactly_these_marks(self, ff):
        items, view, _ = ff
        assert set(items) == {"S502", "504", "502"}
        assert set(view["zones"]) == {"ext_wall_dots", "ext_floor_dots", "ext_u_bar"}

    def test_kinds_and_targets(self, ff):
        items, _, _ = ff
        assert (items["S502"]["kind"], items["S502"]["from"]) == ("dot", "left")
        assert (items["504"]["kind"], items["504"]["from"]) == ("dot", "below")
        assert (items["502"]["kind"], items["502"]["from"]) == ("hline", "below")
        # the U line runs just under the floor dots
        assert abs(items["502"]["ay"] - items["504"]["ay"]) < 8
        assert items["S502"]["ax"] < items["502"]["ax"] < items["504"]["ax"]


class TestOLGOLStandardPlan:
    """OL / GOL Standard Plan (D72A), 2026-11-08: the PLAN TYPE OL / GOL cut
    from the D72A sheet is the first page each template loads (as OS loads
    its plan). The plan draws no steel, so it carries no tags; this job's
    live L / T / H ride in the note block."""

    @pytest.mark.parametrize("name,first_section", [("OL Inlet", "Section D-D (D72A)"),
                                                    ("GOL Inlet", "Section C-C (D72A)")])
    def test_plan_loads_first(self, name, first_section):
        t = TEMPLATE_REGISTRY[name]
        raw = {f.name: f.default for f in t.inputs if f.default is not None}
        gallery = diagram_gallery.render_gallery(
            name, diagram_gallery.add_diagram_annotations(raw))
        names = [v["name"] for v in gallery]
        assert names[:2] == ["Standard Plan (D72A)", first_section]
        assert not gallery[0]["zones"]
        assert bar_zones.zone_map_all(name, "Standard Plan (D72A)") == {}

    @pytest.mark.parametrize("fn_name", ["_plan_ol", "_plan_gol"])
    def test_each_plan_is_its_own_drawing_with_live_l_and_t(self, fn_name):
        """OL and GOL are separate drawings (no shared base image) whose L
        and T follow the form: changing either changes the picture."""
        fn = getattr(diagram_gen, fn_name)
        try:
            diagram_gen._LIVE_PARAMS.clear()
            diagram_gen._LIVE_PARAMS.update({"ext_length_ft": 7, "wall_thick_in": 6})
            short = fn()
            diagram_gen._LIVE_PARAMS.update({"ext_length_ft": 10})
            longer = fn()       # L 10' -> T 9"
        finally:
            diagram_gen._LIVE_PARAMS.clear()
        assert short and longer and short != longer

    def test_plans_are_drawn_not_cut_from_sheet_images(self):
        from pathlib import Path as _P
        import inspect as _insp
        diagrams = _P(diagram_gen.__file__).parent.parent / "static" / "diagrams"
        assert not (diagrams / "OLinlet.png").exists()
        assert not (diagrams / "GOLinlet.png").exists()
        for fn in (diagram_gen._plan_ol, diagram_gen._plan_gol):
            assert "_plan_overlay_png" not in _insp.getsource(fn)


class TestGOLSectionGG:
    """GOL Section G-G (D72A), PROVISIONAL 2026-11-08. E-E still waits on the
    box-size question (D72A 4'-6" interior vs the engine's 3'-0"), so it may
    not be registered; C-C and F-F joined G-G on 2026-11-08 (2D coverage)."""

    def test_sheet_order_without_e_e(self):
        names = [n for n, _fn in diagram_gen._SECTION_VIEW_FN["GOL Inlet"]]
        assert names == ["Section C-C (D72A)", "Section F-F (D72A)", "Section G-G (D72A)"]
        assert not any("E-E" in n for n in names)

    @pytest.mark.parametrize("pipe", [0, 30])
    def test_every_gol_row_is_mapped_explicitly(self, pipe):
        t = TEMPLATE_REGISTRY["GOL Inlet"]
        raw_in = {f.name: f.default for f in t.inputs if f.default is not None}
        raw_in["pipe_dia_in"] = pipe
        with contextlib.redirect_stdout(io.StringIO()):
            bars = generate_barlist(t, raw_in, ReasoningLogger(sheet=None), call_ai=False)
        table = bar_zones.BAR_ZONES["GOL Inlet"]
        keys = {(b.source_rule, b.rule_mark) for b in bars}
        assert keys <= set(table), keys - set(table)

    def test_the_cut_shows_width_walls_and_the_length_mat_in_page(self):
        # engine geometry, not a guess: "length" is the grate direction,
        # the in-page extent of G-G: 2'-11 3/8", the D72A plan (owner 2026-11-26)
        from vistadetail.engine.rules.ol_gol_inlet_rules import _GOL_BOX_L_INT
        assert _GOL_BOX_L_INT == pytest.approx(35.375)
        table = bar_zones.BAR_ZONES["GOL Inlet"]
        on = {k[1]: v["*"][0] for k, v in table.items() if v["*"]}
        assert on == {"BM1": "floor", "BM2": "floor_across", "VB": "wall_perimeter",
                      "HWT": "wall_upper", "HWB": "wall_lower"}

    @pytest.mark.parametrize("ext_len", ["7", "10"])
    def test_every_anchor_sits_on_drawn_steel(self, monkeypatch, ext_len):
        """2026-11-13: G-G replays the D72A sheet (web/d72a_ol_sections_trace.GG),
        so the anchors are checked on the rendered ink rather than against the
        old inch-frame constants: the two wall dots and the vertical on the
        left wall (upper above lower above the run), the mat tags on the mat."""
        import numpy as _np
        from PIL import Image as _Image
        params = TEMPLATE_REGISTRY["GOL Inlet"].input_defaults()
        params["ext_length_ft"] = ext_len
        monkeypatch.setattr(diagram_gen, "_LIVE_PARAMS", params)
        png = diagram_gen._sect_gol_gg()
        assert png is not None
        diagram_gen.take_hotspots(); zones = diagram_gen.take_zones()
        assert set(zones) == {"wall_upper", "wall_lower", "wall_perimeter", "floor_across", "floor"}
        im = _np.asarray(_Image.open(io.BytesIO(png)).convert("L")); H, W = im.shape
        for n, z in zones.items():
            x, y = int(z["x"] * W), int(z["y"] * H)
            assert im[max(0, y - 4):y + 5, max(0, x - 4):x + 5].min() < 140, (n, "off ink")
        assert zones["wall_upper"]["kind"] == zones["wall_lower"]["kind"] == "dot"
        assert zones["wall_perimeter"]["kind"] == "vline"
        assert abs(zones["wall_upper"]["x"] - zones["wall_lower"]["x"]) < 0.01
        assert zones["wall_upper"]["y"] < zones["wall_lower"]["y"] < zones["wall_perimeter"]["y"]
        assert abs(zones["floor"]["y"] - zones["floor_across"]["y"]) < 0.01
        assert zones["wall_perimeter"]["x"] < zones["floor_across"]["x"] < zones["floor"]["x"]


@pytest.mark.parametrize("ext_len", ["7", "10", "14", "21"])
def test_ol_dd_anchors_sit_on_drawn_steel_clear_of_the_inlet(monkeypatch, ext_len):
    """Every OL D-D anchor is on reinforcement ink: wall marks on the left
    bar line / its dots, mat marks on the mat elevation. The vertical's run
    clears the INLET stub crown (flow line 10" slab + 6" outlet rise + 3'-0"
    at 1:12, plus the 13" stub) at every plan L, since T changes with L."""
    got = {}
    monkeypatch.setattr(diagram_gen, "zone",
                        lambda ax, name, x, y, **kw: got.__setitem__(name, (x, y, kw.get("kind"))))
    t_in = diagram_gen._ol_t_in(float(ext_len), 6.0)
    diagram_gen._ol_box_section_dd_png(title="t", t_in=t_in, h_in=78.0,
                                       ext_len_ft=float(ext_len))
    assert set(got) == {"wall_upper", "wall_lower", "wall_perimeter", "floor_across", "floor"}
    xb_l = diagram_gen._OS_CLEAR_IN + 0.5
    assert got["wall_perimeter"][0] == pytest.approx(xb_l)
    assert got["wall_upper"][0] == got["wall_lower"][0] == pytest.approx(xb_l - 1.6)
    crown = diagram_gen._OS_SLAB_MIN_IN + 6.0 + 36.0 / 12.0 + 13.0
    assert crown + 8.0 < got["wall_perimeter"][1] < got["wall_lower"][1] < got["wall_upper"][1]
    y_mat = diagram_gen._OS_MAT_CLEAR_IN + 1.4
    assert got["floor"][1] == got["floor_across"][1] == pytest.approx(y_mat)


# ---------------------------------------------------------------------------
# CL-23: PDF leaders leave from the "MK nnn" text, not the label box
# ---------------------------------------------------------------------------

def _page_items(name: str, view_part: str):
    """Placed labels of one PDF sheet, keyed by mark, plus the page."""
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.units import inch
    t, raw, bars = _run(name)
    gallery = diagram_gallery.render_gallery(
        t.name, diagram_gallery.add_diagram_annotations(raw))
    zm = lambda vn: (bar_zones.zone_map_all(t.name, vn)  # noqa: E731
                     or bar_zones.zone_map_all(t.name))
    with contextlib.redirect_stdout(io.StringIO()):
        pages = build_pages(gallery, bars, zm, t.name,
                            landscape(letter)[0] - 1.1 * inch,
                            landscape(letter)[1] - 1.1 * inch)
    i = [k for k, v in enumerate(gallery) if view_part in v["name"]][0]
    page = [p for p in pages if isinstance(p, TaggedDiagram)][i]
    page.wrap(0, 0)
    return {it["bar"].mark: it for it in page._placed}, page


class TestTailOnMarkRule:
    """The rule itself, in sheet points (y up). Same cases as the app's
    tagPlacement.tailOnMark tests."""

    BOX = (100.0, 100.0, 60.0, 16.0)          # label box
    MARK = (103.0, 108.0, 24.0, 5.0)          # "MK 601" (top line)
    FAM = (103.0, 101.0, 50.0, 5.5)           # "roof a-bars @5oc" (longer)

    def _tail(self, tip):
        from web.pdf_shopdrawings import tail_on_mark
        return tail_on_mark(tip, self.BOX, self.MARK, self.FAM, gap=1.5)

    def test_bar_above_leaves_from_the_mark_top(self):
        x, y, elbow = self._tail((115.0, 140.0))
        assert (x, y, elbow) == (115.0, 108.0 + 5.0 + 1.5, None)

    def test_bar_level_leaves_from_the_mark_side(self):
        x, y, elbow = self._tail((40.0, 110.0))
        assert (x, y, elbow) == (103.0 - 1.5, 110.0, None)

    def test_bar_below_and_clear_leaves_from_the_mark_end(self):
        # far left and low: the shaft from the mark's left end misses the
        # spacing line, so no shoulder
        x, y, elbow = self._tail((20.0, 60.0))
        assert (x, y, elbow) == (103.0 - 1.5, 108.0 + 2.5, None)

    def test_bar_below_the_spacing_line_takes_a_level_shoulder(self):
        from web.pdf_shopdrawings import _segment_crosses_rect
        tip = (175.0, 60.0)
        x, y, elbow = self._tail(tip)
        assert (x, y) == (103.0 + 24.0 + 1.5, 108.0 + 2.5)
        assert elbow is not None and elbow >= self.FAM[0] + self.FAM[2]
        assert not _segment_crosses_rect((elbow, y), tip, self.FAM)

    def test_unmeasured_mark_keeps_the_box_edge(self):
        from web.pdf_shopdrawings import tail_on_mark
        assert tail_on_mark((40.0, 110.0), self.BOX, None, None) == (100.0, 110.0, None)

    def test_no_clean_way_round_keeps_the_box_edge(self):
        # straight below the middle of a wide spacing line: any shoulder past
        # SHOULDER_MAX_PT, so the leader stays plumb off the box, as before
        from web.pdf_shopdrawings import tail_on_mark
        fam = (103.0, 101.0, 120.0, 5.5)
        assert tail_on_mark((140.0, 40.0), self.BOX, self.MARK, fam) == (140.0, 100.0, None)


class TestLeadersLeaveFromTheMark:
    """Box Culvert Complete Typical Section (D80) at defaults, the sheet
    Dane marked up on 9-14. Labels do not move; only where leaders start."""

    @pytest.fixture(scope="class")
    def d80(self):
        return _page_items("Box Culvert", "Complete Typical Section")

    def test_level_wall_marks_leave_from_their_mk_text(self, d80):
        items, page = d80
        for m in ("602", "S400", "S401"):
            it = items[m]
            mark = page._text_rects(it)[0]
            x, y, _elbow = page._tail(it, it["tip"])
            # within the 1.5 pt gap of the bold MK text, not on the box edge
            assert mark[0] - 1.6 <= x <= mark[0] + mark[2] + 1.6, m
            assert mark[1] - 1.6 <= y <= mark[1] + mark[3] + 1.6, m
            assert it["x"] < x < it["x"] + it["w"], m

    def test_no_leader_cuts_its_own_spacing_line(self, d80):
        from web.pdf_shopdrawings import _segment_crosses_rect
        items, page = d80
        for m, it in items.items():
            rects = page._text_rects(it)
            if len(rects) < 2:
                continue
            x, y, elbow = page._tail(it, it["tip"])
            start = (elbow, y) if elbow is not None else (x, y)
            assert not _segment_crosses_rect(start, it["tip"], rects[1]), m

    def test_labels_and_tips_do_not_move(self, d80):
        # label placement is scored on the box-edge leader and stays so; the
        # D80 marks are still all here and land where they did
        items, _page = d80
        assert set(items) == {"600", "601", "602", "S400", "S401", "S403", "S404"}


def test_detailer_hinted_leaders_keep_the_box_edge():
    """G2 C-C 400/506 are called out plumb from above by a detailer hint
    (2026-09-19, frozen): the hint wins over the MK-text rule."""
    items, page = _page_items("G2 Inlet", "C-C")
    for m in ("400", "506"):
        it = items[m]
        x, y, elbow = page._tail(it, it["tip"])
        assert elbow is None
        assert y == pytest.approx(it["y"])                 # bottom edge of the box
        assert x == pytest.approx(it["tip"][0])            # plumb


@pytest.mark.parametrize("name,view", [
    ("G2 Inlet", "Section C-C (D72B)"),
    ("G2 Inlet", "Section H-H (D72B)"),
    ("Junction Structure", "Section A-A (D91A)"),
])
def test_frozen_control_views_keep_every_box_edge_leader(name, view):
    """Until Waldo signs the MK-text leaders off on the frozen controls
    (2026-11-07), every leader there leaves from the label box edge, as
    approved: no shoulder, no start inside the box."""
    from web.pdf_shopdrawings import FROZEN_TAIL_VIEWS, _near_on_rect
    assert (name, view) in FROZEN_TAIL_VIEWS
    items, page = _page_items(name, view)
    assert page.title == view and page.template == name
    for it in items.values():
        tip = it["tip"]
        x, y, elbow = page._tail(it, tip)
        assert elbow is None
        assert (x, y) == _near_on_rect(tip[0], tip[1], (it["x"], it["y"], it["w"], it["h"]))


@pytest.mark.parametrize("template,view", [("GO Inlet", "A-A"), ("GDO Inlet", "B-B")])
def test_end_on_mat_dot_is_clear_of_the_vertical_bar_line(template, view):
    """The S601 (end-on mat) leader must land on a mat dot the 400 vertical
    line does not run through; otherwise it reads as a callout on the
    vertical. GDO B-B already stops its floor-dot search short of the far
    wall's vertical; GO A-A ran its search through it and picked the corner
    dot under the 400 line (found 2026-11-06)."""
    items, _ = _d72e_sheet(template, view)
    assert items["400"]["ax"] - items["S601"]["ax"] > 8, (
        items["S601"]["ax"], items["400"]["ax"])


class TestGOLSectionsCCandFF:
    """GOL Sections C-C and F-F (D72A), 2026-11-08 2D-coverage cycle 1.

    C-C is drawn to the engine's Z-bar (zbar_dims), like the OL Z-bar page:
    the page cannot disagree with the barlist. F-F is the one D72A F-F, cut
    from both plans, so GOL reuses the traced OL page with its own title."""

    @staticmethod
    def _spy(monkeypatch, ext_len):
        calls = {}
        orig = diagram_gen.zone

        def spy(ax, name, x, y, *a, **k):
            calls[name] = (x, y, k.get("kind"), k.get("segment"))
            return orig(ax, name, x, y, *a, **k)

        monkeypatch.setattr(diagram_gen, "zone", spy)
        params = TEMPLATE_REGISTRY["GOL Inlet"].input_defaults()
        params["ext_length_ft"] = ext_len
        monkeypatch.setattr(diagram_gen, "_LIVE_PARAMS", params)
        return calls, params

    @pytest.mark.parametrize("ext_len", ["7", "10"])
    def test_cc_anchors_sit_on_drawn_steel(self, monkeypatch, ext_len):
        from vistadetail.engine.rules.ol_gol_inlet_rules import zbar_dims
        got, params = self._spy(monkeypatch, ext_len)
        assert diagram_gen._sect_gol_cc() is not None
        diagram_gen.take_hotspots(); diagram_gen.take_zones()
        assert set(got) == {"wall_upper", "wall_lower", "wall_perimeter", "floor_across",
                            "floor", "ext_floor_slope", "ext_floor_dots"}
        # 2026-11-14: the D72A sheet replay, canvas units (sheet pt x 10, y down)
        assert got["wall_perimeter"][0] < got["floor"][0]          # the left wall's bar line
        assert got["wall_upper"][1] < got["wall_lower"][1] < got["floor"][1]
        # the Z-bar tag lies ON the drawn bar, which climbs at the engine's rise / run
        x, y, kind, seg = got["ext_floor_slope"]
        x0, y0, x1, y1 = seg
        z = zbar_dims(float(ext_len) * 12.0, float(params["y_dim_ft"]) * 12.0, 20.0)
        assert (y0 - y1) / (x1 - x0) == pytest.approx(z["rise"] / z["run"], rel=0.12)
        assert y == pytest.approx(y0 + (x - x0) * (y1 - y0) / (x1 - x0))
        # the U-bar dots sit just under the Z-bar line
        fx, fy = got["ext_floor_dots"][:2]
        assert 0 < fy - (y0 + (fx - x0) * (y1 - y0) / (x1 - x0)) < 30.0

    def test_cc_returns_none_when_the_engine_emits_no_z_bar(self):
        assert diagram_gen._gol_section_cc_png(title="t", t_in=6.0, h_in=30.0,
                                               ext_len_ft=7.0) is None

    def test_ff_is_the_shared_d72a_cut(self, monkeypatch):
        got, _ = self._spy(monkeypatch, "7")
        assert diagram_gen._sect_gol_ff() is not None
        diagram_gen.take_hotspots(); diagram_gen.take_zones()
        assert set(got) == {"ext_wall_dots", "ext_floor_dots", "ext_u_bar"}

    def test_zone_map_per_view(self):
        def on(view):
            return {k.split("|")[1]: v[0][0]
                    for k, v in bar_zones.zone_map_all("GOL Inlet", view).items()}
        assert on("Section C-C (D72A)") == {
            "BM1": "floor", "BM2": "floor_across", "VB": "wall_perimeter",
            "HWT": "wall_upper", "HWB": "wall_lower",
            "EZ": "ext_floor_slope", "EU": "ext_floor_dots"}
        assert on("Section F-F (D72A)") == {
            "EL": "ext_wall_dots", "EZ": "ext_floor_dots", "EU": "ext_u_bar"}
        # top slab, end wall and the inferred DRAFT rows carry no leader
        for view in ("Section C-C (D72A)", "Section F-F (D72A)", "Section G-G (D72A)"):
            assert not {"ETL", "ETT", "EHS", "VBC", "EFC", "EEH", "EEV"} & set(on(view))

    @pytest.mark.parametrize("ext_len", ["7", "10"])
    def test_pdf_ships_c_c_and_f_f_with_their_tags(self, ext_len):
        t = TEMPLATE_REGISTRY["GOL Inlet"]
        raw = t.input_defaults()
        raw["ext_length_ft"] = ext_len
        gallery = diagram_gallery.render_gallery(
            "GOL Inlet", diagram_gallery.add_diagram_annotations(raw))
        names = [v["name"] for v in gallery]
        assert names == ["Standard Plan (D72A)", "Section C-C (D72A)",
                         "Section F-F (D72A)", "Section G-G (D72A)"]
        with contextlib.redirect_stdout(io.StringIO()):
            bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
        from web.pdf_shopdrawings import build_pages
        pages = build_pages(gallery, bars, lambda v: bar_zones.zone_map_all("GOL Inlet", v),
                            "GOL Inlet", 10.0, 7.5)
        tagged = {p.title: {b.rule_mark for _z, b, _n in p.tagged} for p in pages}
        assert tagged["Section C-C (D72A)"] == {"BM1", "BM2", "VB", "HWT", "HWB", "EZ", "EU"}
        assert tagged["Section F-F (D72A)"] == {"EL", "EZ", "EU"}


class TestGTBoxSections:
    """GT1-GT4 box sections (D72D), 2026-11-08 2D-coverage cycle 2: one
    reinforcement section per type, cut across the curb. Box, mat and wall
    steel come from the engine's GT table; every tag sits on drawn ink."""

    CUTS = {"GT1": "B-B", "GT2": "C-C", "GT3": "D-D", "GT4": "E-E"}

    @pytest.mark.parametrize("kind", ["GT1", "GT2", "GT3", "GT4"])
    def test_each_type_registers_its_own_section_after_a_a(self, kind):
        names = [n for n, _ in diagram_gen._SECTION_VIEW_FN[f"{kind} Inlet"]]
        assert names == ["Section A-A (D72D)", f"Section {self.CUTS[kind]} (D72D)"]

    @pytest.mark.parametrize("kind", ["GT1", "GT2", "GT3", "GT4"])
    def test_anchors_sit_on_the_sheet_steel(self, monkeypatch, kind):
        """2026-11-14: the cut replays the D72D sheet's own linework, so the
        anchors are checked on the rendered ink (through render_gallery, the
        path the app and the PDF use) at the nominal T / H and at a thick,
        tall box: every tag on steel, the wall tags in the grate-side wall
        (the right one), the mat tags in the slab."""
        from vistadetail.engine.rules.gt_inlet_rules import _GT_CFG
        name = f"{kind} Inlet"
        t = TEMPLATE_REGISTRY[name]
        for T, H in ((None, None), (_GT_CFG[kind]["t_nom"] + 2, 10.0)):
            raw = t.input_defaults()
            if T is not None:
                raw.update(wall_thick_in=T, y_dim_ft=H)
            gal = diagram_gallery.render_gallery(name, diagram_gallery.add_diagram_annotations(raw))
            v = next(x for x in gal if x["name"] == f"Section {self.CUTS[kind]} (D72D)")
            z = v["zones"]
            assert set(z) == {"wall_horiz", "wall_vert", "floor_across", "floor",
                              "curb_bar", "curb_long"}
            assert {z["wall_horiz"]["kind"], z["wall_vert"]["kind"], z["floor"]["kind"],
                    z["floor_across"]["kind"], z["curb_long"]["kind"]} == {"dot", "vline", "hline"}
            for n, zz in z.items():
                assert _ink_near(v["png"], zz), (kind, T, H, n)
            # wall steel in the far (grate-side) wall; curb steel on the curb side, up top
            assert z["wall_vert"]["x"] > 0.5 and z["wall_horiz"]["x"] > z["wall_vert"]["x"]
            assert z["curb_long"]["x"] < 0.5 and z["curb_long"]["y"] < z["wall_horiz"]["y"]
            # the mat below the wall tags, its run and its dot on the same row
            assert z["floor"]["y"] > z["wall_horiz"]["y"]
            assert abs(z["floor"]["y"] - z["floor_across"]["y"]) < 0.01

    @pytest.mark.parametrize("kind", ["GT1", "GT2", "GT3", "GT4"])
    def test_pdf_tags_every_row_but_the_width_wall_horizontals(self, kind):
        name = f"{kind} Inlet"
        t = TEMPLATE_REGISTRY[name]
        raw = t.input_defaults()
        gallery = diagram_gallery.render_gallery(
            name, diagram_gallery.add_diagram_annotations(raw))
        with contextlib.redirect_stdout(io.StringIO()):
            bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
        from web.pdf_shopdrawings import build_pages
        pages = build_pages(gallery, bars, lambda v: bar_zones.zone_map_all(name, v),
                            name, 10.0, 7.5)
        tagged = {p.title: {b.rule_mark for _z, b, _n in p.tagged} for p in pages}
        assert tagged[f"Section {self.CUTS[kind]} (D72D)"] == {
            "BM1", "BM2", "VB", "HL", "CV", "CL"}
        # the three original GT views still draw no steel and carry no tag
        for v in ("2D Detail", "Standard Plan (D72D)", "Section A-A (D72D)"):
            assert not tagged.get(v)


# ---------------------------------------------------------------------------
# Wingwall D85 Type D cuts, D84 zero-steel pages, D81 4-8 ft section
# (2D-coverage sprint, 2026-11-10)
# ---------------------------------------------------------------------------
def _ink_near(png: bytes, z: dict, r: int = 4) -> bool:
    """A zone (0..1 of the saved png, y down) sits on dark drawn pixels."""
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(io.BytesIO(png)).convert("L"))
    h, w = a.shape
    px, py = int(round(z["x"] * (w - 1))), int(round(z["y"] * (h - 1)))
    win = a[max(0, py - r):py + r + 1, max(0, px - r):px + r + 1]
    return bool((win < 110).any())


def _gallery_and_pages(name: str, **over):
    t = TEMPLATE_REGISTRY[name]
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    raw.update(over)
    gallery = diagram_gallery.render_gallery(
        name, diagram_gallery.add_diagram_annotations(raw))
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
    pages = build_pages(gallery, bars, lambda v: bar_zones.zone_map_all(name, v),
                        name, 10.0, 7.5)
    tagged = {p.title: {b.rule_mark for _z, b, _n in p.tagged} for p in pages}
    return gallery, tagged


class TestWingwallD85TypeDSections:
    """D85 Type D Sections B-B and C-C: the sheet's own linework (2026-11-14);
    the tags follow the sheet's leaders onto its drawn bars."""

    WW = "Box Culvert Wingwall"
    TYPE_D = dict(wingwall_type="D", wall_height_ft=5.0, wall_length_ft=7.5)

    def test_registered_after_the_d84_pages(self):
        names = [n for n, _ in diagram_gen._SECTION_VIEW_FN[self.WW]]
        assert names[-2:] == ["Section B-B (D85)", "Section C-C (D85)"]

    @pytest.mark.parametrize("kind", ["A", "B", "C", "E"])
    def test_type_d_only(self, kind):
        gallery, _ = _gallery_and_pages(self.WW, wingwall_type=kind)
        names = {v["name"] for v in gallery}
        assert not names & {"Section B-B (D85)", "Section C-C (D85)"}

    def _zones(self, name):
        gallery, _ = _gallery_and_pages(self.WW, **self.TYPE_D)
        return next(v for v in gallery if v["name"] == name)["zones"]

    def test_bb_anchors_on_the_sheet_steel(self):
        # 2026-11-14: B-B replays D85's own linework; the anchors are read
        # off the rendered page (0..1 of the png, y down)
        z = self._zones("Section B-B (D85)")
        assert set(z) == {"parapet", "stem_top_upper", "stem_top_lower", "stem_base"}
        assert z["parapet"]["kind"] == "hline"
        # 2-#5 over the #4 Tot 2, same left column of the parapet hoop,
        # both under the hoop's top run
        up, lo = z["stem_top_upper"], z["stem_top_lower"]
        assert up["kind"] == lo["kind"] == "dot"
        assert up["x"] == pytest.approx(lo["x"]) and up["x"] < z["parapet"]["x"]
        assert z["parapet"]["y"] < up["y"] < lo["y"]
        # #5 Tot 6: a dot in the base, far below the parapet
        assert z["stem_base"]["kind"] == "dot" and z["stem_base"]["y"] > lo["y"] + 0.4

    def test_cc_anchors_in_the_wing(self):
        z = self._zones("Section C-C (D85)")
        assert set(z) == {"wall_vert_endon", "wall_horiz_line"}
        assert z["wall_vert_endon"]["kind"] == "dot"
        assert z["wall_horiz_line"]["kind"] == "hline"
        # both in the wing, left of the box wall (clear of its extended bars)
        assert all(v["x"] < 0.3 for v in z.values())

    def test_every_anchor_lands_on_ink(self):
        gallery, _ = _gallery_and_pages(self.WW, **self.TYPE_D)
        views = {v["name"]: v for v in gallery}
        for name in ("Section B-B (D85)", "Section C-C (D85)"):
            v = views[name]
            assert v["zones"], name
            for zn, z in v["zones"].items():
                assert _ink_near(v["png"], z), (name, zn, z)

    def test_pdf_tags(self):
        _, tagged = _gallery_and_pages(self.WW, **self.TYPE_D)
        assert tagged["Section B-B (D85)"] == {"WDO", "WDA", "WD2", "WDB"}
        assert tagged["Section C-C (D85)"] == {"WDH", "WDV"}


class TestWingwallD84ZeroSteelPages:
    """D84's A/B elevations and A-A/B-B/C-C draw no wingwall-rule steel, so
    they are recorded as zero-mark views, not left as untagged gaps."""

    VIEWS = ("Type A Elevation (D84)", "Type B Elevation (D84)",
             "Section A-A (D84)", "Section B-B (D84)", "Section C-C (D84)")

    def test_policy_says_zero(self):
        from web import view_policy
        for v in self.VIEWS:
            pol = view_policy.resolve("Box Culvert Wingwall", v, "section")
            assert pol.explicit and not pol.supports_bar_marks, v

    def test_no_type_c_elevation_page(self):
        # D84 prints END ELEVATIONs for Types A and B only; Type C is in PLAN.
        names = [n for n, _ in diagram_gen._SECTION_VIEW_FN["Box Culvert Wingwall"]]
        assert not any("Type C" in n for n in names)

    @pytest.mark.parametrize("kind", ["A", "B"])
    def test_pdf_carries_no_tag_on_them(self, kind):
        _, tagged = _gallery_and_pages("Box Culvert Wingwall", wingwall_type=kind)
        for v in self.VIEWS:
            assert not tagged.get(v), v


class TestDoubleBoxD81Sections:
    """The 4-8 ft Complete Typical Section is the same trace as the live-
    dimension page, so it takes the same nine anchors; the live hatched
    'Typical Section' is a zero-mark overview, like D80's."""

    DB = "Double Box Culvert"
    ALL = {"DA1", "DA2", "DB1", "DB2", "DE1", "DF1", "DH1", "DI1", "DI2"}

    def test_both_traced_pages_tag_every_family_on_ink(self):
        gallery, tagged = _gallery_and_pages(self.DB, span_ft="6")
        views = {v["name"]: v for v in gallery}
        for name in ("Typical Section — Live Dimensions (D81)",
                     "Complete Typical Section, 4–8 ft (D81)"):
            v = views[name]
            assert len(v["zones"]) == 9, name
            for zn, z in v["zones"].items():
                assert _ink_near(v["png"], z), (name, zn, z)
            assert tagged[name] == self.ALL, name

    def test_live_overview_is_zero_mark(self):
        _, tagged = _gallery_and_pages(self.DB, span_ft="6")
        assert not tagged.get("Typical Section")

    def test_4_to_8_page_absent_over_8ft(self):
        gallery, _ = _gallery_and_pages(self.DB, span_ft="10")
        assert "Complete Typical Section, 4–8 ft (D81)" not in {v["name"] for v in gallery}


class TestG2SectionCCShortWideBox:
    """A short, wide G2 / G4 box squeezes the C-C wall: the lower bars fold
    up onto the top-2'-0" rows and the page keeps one dot per pair. The dot
    a tag points at must be the one kept (2026-11-18: the below-2'-0"
    horizontals tag pointed at bare concrete at H 4'-0", X 7'-0")."""

    CASES = [
        ("G2 Inlet", {"wall_height_ft": 4.0, "x_dim_ft": 7.0}),
        ("G2 Inlet", {"wall_height_ft": 3.0, "x_dim_ft": 10.0}),
        ("G2 Inlet", {"wall_height_ft": 6.5, "x_dim_ft": 10.0}),
        ("G2 Expanded Inlet", {"wall_height_ft": 4.0, "x_dim_ft": 7.0}),
        ("G Inlet", {"inlet_type": "G4", "y_dim_ft": 4.0, "x_dim_ft": 7.0}),
    ]

    @staticmethod
    def _cc(name, over, view="Section C-C (D72B)"):
        t = TEMPLATE_REGISTRY[name]
        raw = t.input_defaults()
        raw.update(over)
        gal = diagram_gallery.render_gallery(name, diagram_gallery.add_diagram_annotations(raw))
        return next(v for v in gal if v["name"] == view)

    @pytest.mark.parametrize("name, over, view", [c + ("Section C-C (D72B)",) for c in CASES] + [
        # GOL C-C runs the same column code: its tagged dot is not the lowest
        ("GOL Inlet", {"y_dim_ft": 3.5, "ext_length_ft": 7.0}, "Section C-C (D72A)"),
    ])
    def test_every_tag_lands_on_a_drawn_bar(self, name, over, view):
        v = self._cc(name, over, view)
        for zn, z in v["zones"].items():
            assert _ink_near(v["png"], z), (name, over, zn)

    @pytest.mark.parametrize("name, over", CASES)
    def test_the_lower_wall_tag_stays_below_the_upper_one(self, name, over):
        z = self._cc(name, over)["zones"]
        assert z["wall_lower"]["x"] == pytest.approx(z["wall_upper"]["x"])
        assert z["wall_lower"]["y"] > z["wall_upper"]["y"] + 0.05
