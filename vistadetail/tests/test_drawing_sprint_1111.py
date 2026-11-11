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
    ("Circular Cage", {}, {"V1", "H1"}, {"B1"}),
    ("Circular Cage", {"transverse_type": "Spiral"}, {"V1", "H1"}, {"B1"}),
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
        for name, key in (("Circular Cage", ("rule_cage_rack_braces", "B1")),
                          ("Rectangular Cage", ("rule_rect_cage_braces", "B1"))):
            assert key in bar_zones.BAR_ZONES[name]
            assert bar_zones.BAR_ZONES[name][key] is None

    def test_new_zone_names_have_labels(self):
        for z in ("mat_long", "mat_short", "cage_vert", "cage_tie"):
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

    def test_k_bars_not_on_the_type_d_cuts(self):
        e = bar_zones.BAR_ZONES["Box Culvert Wingwall"][("rule_ww_de_common", "WCK")]
        assert e["Section B-B (D85)"] is None and e["Section C-C (D85)"] is None
        assert e["*"][0] == "cutoff_wall"           # Type E sections keep it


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
        spec = dict(diagram_gen._D81_ZONES)
        assert spec["floor_i"][-1] == "from:above"
        lo, hi = spec["wall_perimeter"][2], spec["wall_perimeter"][4]
        # the longitudinal's dot stays clear of the outer b-bar tip (y 0.55)
        assert hi < spec["wall_face_out"][2] - 0.1 and lo < hi

    def test_d81_pages_still_tag_all_nine(self):
        _g, tagged = _gallery_and_pages("Double Box Culvert")
        for view in ("Typical Section — Live Dimensions (D81)",
                     "Complete Typical Section, 4–8 ft (D81)"):
            assert len(tagged[view]) == 9
