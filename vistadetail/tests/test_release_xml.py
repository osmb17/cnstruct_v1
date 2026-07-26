"""Tests for the aSa ReleaseExchange XML exporter (web/exporters.make_release_xml).

Golden reference: "SM3274 Rancho Sisquoc Bridge / sm3274 - rel 1 2.xml" — a real
aSa production release file. The mini-golden test below mirrors items from that
file (Release 00001 items 4, 5, 11) and checks the emitted structure
field-by-field where the mapping is deterministic.
"""

import xml.etree.ElementTree as ET

import pytest

from vistadetail.engine.schema import BarRow
from web.exporters import asa_ft_in, make_release_xml

NS = "http://www.rebarsoftware.com/xml"
A = {"a": NS}


def _parse_inches(text: str) -> float:
    """Invert the aSa feet-inches format for round-trip checks."""
    text = text.strip()
    ft_part, in_part = text.split("-")
    quarters = 0
    if "," in in_part:
        in_part, q = in_part.split(",")
        quarters = int(q)
    return int(ft_part) * 12 + int(in_part) + quarters / 4.0


JOB_INFO = {
    "Job #": "SM003274",
    "Release": "1",
    "Date": "2022-06-28",
    "Detailer": "LLW",
    "Structure": "050",
}


def _bars():
    """Three bars mirroring SM3274 rel 00001 items 5, 11, and 4."""
    return [
        # item 5: 29 x #5 straight 18'-0
        BarRow(mark="LONGL", size="#5", qty=29, length_in=216.0),
        # item 11: 21 x #5 bend 17, B=1-3 C=7-7, cut 8-8,2
        BarRow(mark="VERTS", size="#5", qty=21, length_in=104.5, shape="L",
               bend_type="17", leg_b_in=15.0, leg_c_in=91.0),
        # item 4: 18 x #4 bend 02 (cross tie), A=0-8 B=2-6 G=0-8, cut 3-7,2
        BarRow(mark="CROSS TIES", size="#4", qty=18, length_in=43.5, shape="C",
               bend_type="2", leg_a_in=8.0, leg_b_in=30.0, leg_g_in=8.0),
    ]


def _release_items(xml_text):
    root = ET.fromstring(xml_text)
    release = root.find("a:Release", A)
    return root, release, release.findall("a:LineItems/a:Item", A)


# ── (a) feet-inches formatter — golden-file samples ──────────────────────────

class TestAsaFtIn:
    @pytest.mark.parametrize("inches,pad,expected", [
        (216.0, False, "18-0"),     # golden item 5 TotLength (2-digit feet, no pad)
        (48.0, True, " 4-0"),       # golden item 1 — single-digit feet padded
        (43.5, False, "3-7,2"),     # 3'-7 1/2" as comma-quarters
        (4.5, False, "0-4,2"),      # golden Dimension length (never padded)
        (43.5, True, " 3-7,2"),     # golden item 4 CutLength
        (106.0, True, " 8-10"),     # golden item 11 TotLength
        (159.0, True, "13-3"),      # pad is a no-op for 2-digit feet
        (2.25, False, "0-2,1"),     # quarter
        (8.75, False, "0-8,3"),     # three quarters
        (143.9, False, "12-0"),     # rounding carries into the next foot
    ])
    def test_format(self, inches, pad, expected):
        assert asa_ft_in(inches, pad=pad) == expected

    @pytest.mark.parametrize("sample", ["18-0", " 4-0", "3-7,2", "0-4,2"])
    def test_round_trip(self, sample):
        inches = _parse_inches(sample)
        assert asa_ft_in(inches, pad=sample.startswith(" ")) == sample


# ── (b) document parses with the aSa namespace and structure ─────────────────

class TestDocumentStructure:
    def test_parses_with_namespace(self):
        xml = make_release_xml(_bars(), None, "Straight Headwall", JOB_INFO)
        root, release, items = _release_items(xml)
        assert root.tag == f"{{{NS}}}ReleaseExchange"
        assert release is not None
        assert len(items) == 3

    def test_release_header_fields(self):
        xml = make_release_xml(_bars(), None, "Straight Headwall", JOB_INFO)
        _root, release, _items = _release_items(xml)
        get = lambda tag: release.findtext(f"a:{tag}", default=None, namespaces=A)
        assert get("JobID") == "SM003274"
        assert get("RelID") == "00001"
        assert get("System") == "Imperial"
        assert get("Structure") == "050"
        assert get("DetailerID") == "LLW"
        assert get("DateDetailed") == "2022-06-28T00:00:00"
        assert get("Status") == "Listed"
        assert get("TimeOrdered") == "00:00:00"
        # ReCutCode is present but empty
        assert release.find("a:ReCutCode", A) is not None
        # BarWgt/TotalWgt = sum of the integer item weights (544 + 193 + 46)
        assert get("BarWgt") == "783"
        assert get("TotalWgt") == "783"

    def test_declaration_and_item_numbering(self):
        xml = make_release_xml(_bars(), None, "Straight Headwall", JOB_INFO)
        assert xml.startswith(
            '<?xml version="1.0" encoding="UTF-8" standalone="no"?>')
        _root, _release, items = _release_items(xml)
        nums = [i.findtext("a:ItemNum", namespaces=A) for i in items]
        assert nums == ["1", "2", "3"]


# ── (c) straight vs bent bars ────────────────────────────────────────────────

class TestStraightVsBent:
    def test_straight_bar_has_no_mark(self):
        xml = make_release_xml(_bars(), None, "T", JOB_INFO)
        _root, _release, items = _release_items(xml)
        straight = items[0]
        assert straight.findtext("a:LineType", namespaces=A) == "Straight"
        assert straight.find("a:Mark", A) is None

    def test_bent_bar_has_mark_bendid_dimensions(self):
        xml = make_release_xml(_bars(), None, "T", JOB_INFO)
        _root, _release, items = _release_items(xml)
        mark = items[1].find("a:Mark", A)
        assert mark is not None
        assert mark.findtext("a:BendID", namespaces=A) == "17"
        assert mark.findtext("a:MarkID", namespaces=A).isdigit()
        dims = mark.findall("a:Dimensions/a:Dimension", A)
        assert [(d.findtext("a:DimID", namespaces=A),
                 d.findtext("a:Length", namespaces=A)) for d in dims] == \
            [("B", "1-3"), ("C", "7-7")]
        assert mark.find("a:BCD", A) is not None
        assert mark.findtext("a:BVBS", namespaces=A) == \
            "BF2D@HjSM003274@r00001@i1-"

    def test_line_type_classification(self):
        """Golden file: stirrup/tie bends (S*/T*) are Light, standard bends are
        Heavy regardless of size (#4 appears as both), straight is Straight."""
        bars = [
            BarRow(mark="A", size="#5", qty=1, length_in=120.0),          # straight
            BarRow(mark="B", size="#4", qty=1, length_in=157.0, shape="S",
                   bend_type="S3", leg_a_in=4.5, leg_b_in=60.0, leg_c_in=30.0,
                   leg_d_in=60.0, leg_g_in=4.5),                          # stirrup
            BarRow(mark="C", size="#4", qty=1, length_in=38.0, shape="T9",
                   bend_type="T9", leg_a_in=4.5, leg_b_in=30.0,
                   leg_g_in=4.5),                                         # tie
            BarRow(mark="D", size="#4", qty=1, length_in=43.5, shape="C",
                   bend_type="2", leg_a_in=8.0, leg_b_in=30.0,
                   leg_g_in=8.0),                                         # std bend
            BarRow(mark="E", size="#3", qty=1, length_in=40.0, shape="L",
                   bend_type="1", leg_a_in=12.0, leg_b_in=30.0),          # #3 bent
        ]
        xml = make_release_xml(bars, None, "T", JOB_INFO)
        _root, _release, items = _release_items(xml)
        types = [i.findtext("a:LineType", namespaces=A) for i in items]
        assert types == ["Straight", "Light", "Light", "Heavy", "Light"]

    def test_identical_bent_geometry_shares_markid(self):
        bent = _bars()[1]
        bars = [bent, BarRow(mark="V2", size="#5", qty=5, length_in=104.5,
                             shape="L", bend_type="17", leg_b_in=15.0,
                             leg_c_in=91.0)]
        xml = make_release_xml(bars, None, "T", JOB_INFO)
        _root, _release, items = _release_items(xml)
        ids = [i.findtext("a:Mark/a:MarkID", namespaces=A) for i in items]
        assert ids[0] == ids[1]


# ── (d) mini golden: field-by-field vs SM3274 items ──────────────────────────

class TestMiniGolden:
    """Deterministic fields of SM3274 rel 00001 items 5, 11, 4 (in that order).
    MarkID and BCD are shop-convention values we approximate, so they are
    checked for presence elsewhere, not for exact golden equality."""

    EXPECTED = [
        # (Quantity, LineType, PartID, Size, TotLength, CutLength, Weight, BendID)
        ("29", "Straight", "5+", "#5", "18-0", "18-0", "544", None),
        ("21", "Heavy", "5+", "#5", " 8-10", " 8-8,2", "193", "17"),
        ("18", "Heavy", "4+", "#4", " 3-10", " 3-7,2", "46", "02"),
    ]

    def test_items_match_golden(self):
        xml = make_release_xml(_bars(), None, "Abutment", JOB_INFO)
        _root, _release, items = _release_items(xml)
        assert len(items) == len(self.EXPECTED)
        for item, (qty, ltype, part_id, size, tot, cut, wgt, bend) in \
                zip(items, self.EXPECTED):
            get = lambda path: item.findtext(f"a:{path}".replace("/", "/a:"),
                                             default=None, namespaces=A)
            assert get("Quantity") == qty
            assert get("LineType") == ltype
            assert get("Part/PartID") == part_id
            assert get("Part/Size") == size
            assert get("Part/Grade") == "A706/60"
            assert get("Part/Shape") == "D"
            assert item.find("a:Part/a:Coating", A) is not None
            assert get("TotLength") == tot
            assert get("CutLength") == cut
            assert get("Weight") == wgt
            if bend is None:
                assert item.find("a:Mark", A) is None
            else:
                assert get("Mark/BendID") == bend
                assert get("Mark/BVBS") == "BF2D@HjSM003274@r00001@i1-"

    def test_golden_item4_dimensions(self):
        xml = make_release_xml(_bars(), None, "Abutment", JOB_INFO)
        _root, _release, items = _release_items(xml)
        dims = items[2].findall("a:Mark/a:Dimensions/a:Dimension", A)
        assert [(d.findtext("a:DimID", namespaces=A),
                 d.findtext("a:Length", namespaces=A)) for d in dims] == \
            [("A", "0-8"), ("B", "2-6"), ("G", "0-8")]
