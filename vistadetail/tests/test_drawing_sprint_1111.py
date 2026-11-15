"""2D drawing sprint, 2026-11-11.

- Field-practice templates (collar, slabs, cages) get bar tags on their own
  schematics; every tip sits on drawn ink; undrawn bars stay untagged.
- Pipe Encasement stays untagged: its drawing does not show the engine's bars.
- Explicit no-mark decisions: G1/G3/G5 2'-0" wall bars on the cross-width cut,
  wingwall 'k' bars on the D85 Type D cuts.
- Leader fixes: D85 B-B "#5 Tot 6", D81 invert i-bars and longitudinals.
"""
import pytest

from web import bar_zones, diagram_gen
from vistadetail.tests.test_shop_drawings import _gallery_and_pages, _ink_near


FIELD = [
    # template, overrides, tagged rule marks, deliberately untagged
    ("Concrete Pipe Collar", {}, {"C1", "C2"}, set()),
    ("Flat Slab", {}, {"S1", "S2"}, set()),
    ("Slab on Grade", {}, {"G1", "G2"}, set()),
    # 2026-11-14: the circular cage draws its rack brace (U or Z) and tags it
    ("Circular Cage", {}, {"V1", "H1", "B1"}, set()),
    ("Circular Cage", {"transverse_type": "Spiral"}, {"V1", "H1", "B1"}, set()),
    ("Circular Cage", {"brace_type": "Z-bar"}, {"V1", "H1", "B1"}, set()),
    ("Rectangular Cage", {}, {"L1", "T1"}, {"B1"}),
]


class TestFieldTemplateTags:
    @pytest.mark.parametrize("name, over, want, off", FIELD,
                             ids=[f"{n}{'-' + str(o) if o else ''}" for n, o, _w, _f in FIELD])
    def test_every_drawn_bar_is_tagged(self, name, over, want, off):
        gallery, tagged = _gallery_and_pages(name, **over)
        view = gallery[0]["name"]
        assert tagged[view] == want
        assert not tagged[view] & off

    @pytest.mark.parametrize("name, over, want, off", FIELD,
                             ids=[f"{n}{'-' + str(o) if o else ''}" for n, o, _w, _f in FIELD])
    def test_tips_land_on_ink(self, name, over, want, off):
        gallery, _ = _gallery_and_pages(name, **over)
        v = gallery[0]
        table = bar_zones.zone_map_all(name, v["name"])
        used = set()
        for e in table.values():
            if e:   # a [zone, note] pair or a list of them
                used |= {p[0] for p in (e if isinstance(e[0], (list, tuple)) else [e])}
        assert used
        for zname in used:
            assert zname in v["zones"], zname
            assert _ink_near(v["png"], v["zones"][zname]), (name, zname)

    def test_braces_are_a_decision_not_a_gap(self):
        # Rectangular Cage draws no brace, so its B1 is an explicit no-tag;
        # the Circular Cage draws its U / Z brace (2026-11-14) and tags it.
        key = ("rule_rect_cage_braces", "B1")
        assert key in bar_zones.BAR_ZONES["Rectangular Cage"]
        assert bar_zones.BAR_ZONES["Rectangular Cage"][key] is None
        assert bar_zones.BAR_ZONES["Circular Cage"][("rule_cage_rack_braces", "B1")][0] == "cage_brace"

    @pytest.mark.parametrize("btype", ["U-bar", "Z-bar"])
    def test_circular_cage_brace_is_drawn_and_tagged(self, btype):
        _g, tagged = _gallery_and_pages("Circular Cage", brace_type=btype)
        (view,) = [v for v in _g if v["name"] == "Elevation & Plan"]
        assert _ink_near(view["png"], view["zones"]["cage_brace"])
        assert "B1" in tagged["Elevation & Plan"]

    def test_new_zone_names_have_labels(self):
        for z in ("mat_long", "mat_short", "cage_vert", "cage_tie", "cage_brace"):
            assert z in bar_zones.ZONE_LABELS

    def test_pipe_encasement_stays_untagged(self):
        # The drawing shows round dashed hoops and no longitudinals; the
        # engine bends rectangular hoops. A tag would name the wrong shape.
        assert "Pipe Encasement" not in bar_zones.BAR_ZONES
        _g, tagged = _gallery_and_pages("Pipe Encasement")
        assert all(not t for t in tagged.values())


class TestExplicitNoMark:
    @pytest.mark.parametrize("gtype, rule, view", [
        ("G1", "rule_g1_wall_bars", "Section A-A (D72B)"),
        ("G3", "rule_g3_wall_bars", "Section B-B (D72B)"),
        ("G5", "rule_g5_wall_bars", "Section D-D (D72B)"),
    ])
    def test_two_foot_wall_bars_not_on_the_cross_width_cut(self, gtype, rule, view):
        for mk in ("TW", "HW"):
            entry = bar_zones.BAR_ZONES["G Inlet"][(rule, mk)]
            assert isinstance(entry, dict) and view in entry and entry[view] is None
        _g, tagged = _gallery_and_pages("G Inlet", inlet_type=gtype)
        assert {"TL", "HL"} <= tagged[view]          # the 3' walls are in section
        assert not {"TW", "HW"} & tagged[view]

    def test_k_to_cutoff_bars_untagged_until_identified(self):
        assert bar_zones.BAR_ZONES["Box Culvert Wingwall"][("rule_ww_de_common", "WCK")] is None


class TestLeaderFixes:
    def _zones(self, monkeypatch, fn, *a):
        got = {}
        orig = diagram_gen.zone

        def spy(ax, name, x, y, *aa, **k):
            got[name] = k
            return orig(ax, name, x, y, *aa, **k)

        monkeypatch.setattr(diagram_gen, "zone", spy)
        fn(*a)
        return got

    def test_d85_bb_base_tag_hangs_plumb_clear_of_the_dimension(self, monkeypatch):
        gallery, tagged = _gallery_and_pages("Box Culvert Wingwall", wingwall_type="D",
                                             wall_height_ft=5.0, wall_length_ft=7.5)
        bb = next(v for v in gallery if v["name"] == "Section B-B (D85)")
        z = bb["zones"]["stem_base"]
        assert z["from"] == "below" and z["label"] == -22.0
        assert "WDB" in tagged["Section B-B (D85)"]

    def test_d81_invert_i_bars_called_from_the_barrel(self):
        # 2026-11-14: the D81 typical sections replay the sheet; the reading
        # is checked on the rendered zones (0..1 of the png, y down)
        from web import diagram_gallery
        for span in (8, 12):
            gal = diagram_gallery.render_gallery("Double Box Culvert", {
                "span_ft": span, "height_ft": 6, "max_earth_cover_ft": 10})
            z = next(v for v in gal if v["name"] == "Typical Section — Live Dimensions (D81)")["zones"]
            assert z["floor_i"]["from"] == "above"
            # the longitudinal's dot stays clear of the outer b-bar tip, low
            # on the wall
            assert z["wall_perimeter"]["y"] > z["wall_face_out"]["y"] + 0.1

    def test_d81_pages_still_tag_all_nine(self):
        _g, tagged = _gallery_and_pages("Double Box Culvert")
        for view in ("Typical Section — Live Dimensions (D81)",
                     "Complete Typical Section, 4–8 ft (D81)"):
            assert len(tagged[view]) == 9


# ---------------------------------------------------------------------------
# Cycle 2 (2026-11-11, after the #55 release)
# ---------------------------------------------------------------------------
class TestTypeEPerStepAnchors:
    """Each step-cut group (WEk/WEV/WEe/WEn suffix j) has its own anchor, on a
    drawn bar in its own step band, instead of six marks sharing one point."""

    WW = "Box Culvert Wingwall"

    @pytest.mark.parametrize("over", [{}, {"wall_height_ft": 5.0},
                                      {"wall_height_ft": 12.0, "wall_length_ft": 16.0},
                                      {"box_config": "Multiple"}])
    def test_every_step_mark_tagged_on_its_own_ink(self, over):
        gallery, tagged = _gallery_and_pages(self.WW, wingwall_type="E", **over)
        v = gallery[0]
        from vistadetail.engine.templates import TEMPLATE_REGISTRY
        from vistadetail.engine.calculator import generate_barlist
        from vistadetail.engine.reasoning_logger import ReasoningLogger
        import contextlib, io
        t = TEMPLATE_REGISTRY[self.WW]
        raw = {f.name: f.default for f in t.inputs if f.default is not None}
        raw.update(wingwall_type="E", **over)
        with contextlib.redirect_stdout(io.StringIO()):
            bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
        step = {b.rule_mark for b in bars if b.rule_mark[:3] in ("WEk", "WEV", "WEe", "WEn", "WEm")}
        assert step and step <= tagged[v["name"]]
        table = bar_zones.zone_map_all(self.WW, v["name"])
        zones = set()
        for b in bars:
            if b.rule_mark in step:
                z = table[f"{b.source_rule}|{b.rule_mark}"]
                z = z[0] if isinstance(z[0], str) else z[0][0]
                assert _ink_near(v["png"], v["zones"][z]), (b.rule_mark, z)
                zones.add(z)
        # one zone per mark: no two step groups share a tip
        assert len(zones) == len(step)

    def test_groups_follow_the_engine_numbering(self):
        # WEk1 is the longest k group (the bottom band), so its anchor is the
        # lowest of the k anchors; WEV1 the tallest verticals, at the box face.
        gallery, _ = _gallery_and_pages(self.WW, wingwall_type="E")
        z = gallery[0]["zones"]
        hs = [z[f"e_out_h{j}"]["y"] for j in range(1, 7)]
        vs = [z[f"e_out_v{j}"]["x"] for j in range(1, 7)]
        assert hs == sorted(hs, reverse=True)      # y down: j=1 lowest on the page
        assert vs == sorted(vs)                    # j=1 nearest the box face

    def test_top_bars_point_at_the_drawn_top_bars(self):
        gallery, tagged = _gallery_and_pages(self.WW, wingwall_type="E")
        v = gallery[0]
        assert "WET" in tagged[v["name"]]
        z = v["zones"]["stem_top"]
        assert _ink_near(v["png"], z)
        assert z["x"] < v["zones"]["e_in_h1"]["x"]  # the outside panel, not the inside


class TestTypeDElevationGrid:
    WW = "Box Culvert Wingwall"

    def test_verticals_and_horizontals_have_their_own_lines(self):
        gallery, tagged = _gallery_and_pages(self.WW, wingwall_type="D")
        v = gallery[0]
        assert {"WDV", "WDH"} <= tagged[v["name"]]
        gv, gh = v["zones"]["grid_vert"], v["zones"]["grid_horiz"]
        assert (gv["x"], gv["y"]) != (gh["x"], gh["y"])
        assert gv["from"] == "above" and gh["from"] == "left"
        assert _ink_near(v["png"], gv) and _ink_near(v["png"], gh)


class TestRetainingWallFaces:
    """B3-1 typical section: the earth-face c-bars and the front-face verts
    are tipped on their OWN bar lines, each called from its own side."""

    @pytest.mark.parametrize("case", ["case_1", "case_2", "case_3"])
    def test_faces_on_their_own_lines(self, case):
        gallery, tagged = _gallery_and_pages("Retaining Wall Type 1", wall_case=case)
        v = gallery[0]
        air, earth = v["zones"]["stem_face_air"], v["zones"]["stem_face_earth"]
        assert air["from"] == "left" and earth["from"] == "right"
        assert _ink_near(v["png"], air, r=2) and _ink_near(v["png"], earth, r=2)
        # c-bars on the back face: clearly right of the front bar line
        assert earth["x"] - air["x"] > 0.03
        table = bar_zones.zone_map_all("Retaining Wall Type 1", v["name"])
        names = {e[0] if isinstance(e[0], str) else e[0][0] for e in table.values() if e}
        assert {"stem_face_air", "stem_face_earth"} <= names


# ---------------------------------------------------------------------------
# Leader regression checks (2026-11-11): final tips on drawn ink, and a
# collision ratchet. Counts may only go DOWN; raise one only with a reason.
# ---------------------------------------------------------------------------
from vistadetail.tests._leader_checks import collisions, placed_pages, tips_off_ink  # noqa: E402


class TestLeaderInkAndCollisions:
    @pytest.mark.parametrize("case", ["case_1", "case_2", "case_3"])
    def test_retaining_wall_every_tip_on_its_bar_no_collisions(self, case):
        pages = placed_pages("Retaining Wall Type 1", wall_case=case)
        assert pages
        for v, p in pages:
            assert tips_off_ink(p) == [], v["name"]
            assert collisions(p) == set(), v["name"]

    @pytest.mark.parametrize("over", [{}, {"wall_height_ft": 5.0, "wall_length_ft": 7.5}])
    def test_type_d_pages_clean(self, over):
        pages = placed_pages("Box Culvert Wingwall", wingwall_type="D", **over)
        assert {v["name"] for v, _ in pages} == {
            "Typical Section", "Section B-B (D85)", "Section C-C (D85)"}
        for v, p in pages:
            assert tips_off_ink(p) == [], v["name"]
            assert collisions(p) == set(), v["name"]

    def test_type_d_elevation_tags_only_drawn_bars(self):
        _g, tagged = _gallery_and_pages("Box Culvert Wingwall", wingwall_type="D")
        assert tagged["Typical Section"] == {"WDV", "WDH", "WDB"}
        assert {"WDA", "WD2", "WDO"} <= tagged["Section B-B (D85)"]

    # (overrides, collision budget). main @ 8758e31 had 29 at the defaults.
    # 5 ft: 5, not 4 (raised 2026-11-15, owner's OK). The 4 was counted with
    # matplotlib 3.9.4; the pinned test env (requirements-test.lock, 3.11.2)
    # lays the same sheet out with 5. Each anchor moves a few hundredths of a
    # point between the two, enough to flip three tag placements. Same drawing,
    # no leader moved; production installs matplotlib unpinned.
    TYPE_E = [({}, 4), ({"wall_height_ft": 5.0}, 5),
              ({"wall_height_ft": 12.0, "wall_length_ft": 16.0}, 10),
              ({"box_config": "Multiple"}, 4)]

    @pytest.mark.parametrize("over, budget", TYPE_E)
    def test_type_e_collision_ratchet_and_ink(self, over, budget):
        [(v, p)] = placed_pages("Box Culvert Wingwall", wingwall_type="E", **over)
        assert len(collisions(p)) <= budget
        # Known open: the cutoff 2-#4 (WCL) tip, whose drawn bar in the
        # cutoff block is not identified. Nothing else.
        assert len(tips_off_ink(p)) <= 1

    @pytest.mark.parametrize("name, over", [
        ("Concrete Pipe Collar", {}), ("Flat Slab", {}), ("Slab on Grade", {}),
        ("Circular Cage", {}), ("Circular Cage", {"transverse_type": "Spiral"}),
        ("Rectangular Cage", {})])
    def test_field_templates_clean(self, name, over):
        for v, p in placed_pages(name, **over):
            assert tips_off_ink(p) == [], (name, v["name"])
            assert collisions(p) == set(), (name, v["name"])


class TestD81InvertIBarTip:
    """D81 MK S403 (invert i-bars): the arrow ends on its dot (2026-11-11)."""

    def test_tip_on_the_dot_both_pages(self):
        pages = placed_pages("Double Box Culvert")
        assert len(pages) == 2
        for v, p in pages:
            mk = [it["lines"][0][0] for it in p._placed if it["bar"].rule_mark == "DI2"]
            assert mk, v["name"]
            # r=1: on the dot itself, not beside it
            assert not set(mk) & set(tips_off_ink(p, r=1)), v["name"]
            assert collisions(p) == set(), v["name"]
