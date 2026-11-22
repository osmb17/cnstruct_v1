"""Exports print the sheet replays (owner, 2026-11-15: "wire up all new
diagrams to be able to be exported instead of the old ones").

An app-drawn 2D detail that a sheet page in the same gallery covers in full
leaves the PDF; page 1 shows the first drawing the export keeps, so a
structure drawn only by its sheets still gets a picture. The app's viewer
keeps every view.
"""
from __future__ import annotations

import contextlib
import io

import pytest

from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web import diagram_gallery


def _gallery(name, **over):
    t = TEMPLATE_REGISTRY[name]
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    raw.update(over)
    with contextlib.redirect_stdout(io.StringIO()):
        return diagram_gallery.render_gallery(name, diagram_gallery.add_diagram_annotations(raw))


@pytest.mark.parametrize("name, over", [
    ("Box Culvert", {}), ("Double Box Culvert", {}), ("G Inlet", {}),
    ("G Inlet", {"inlet_type": "G4"}), ("GT1 Inlet", {}), ("GT2 Inlet", {}),
])
def test_an_old_detail_a_sheet_page_covers_leaves_the_export(name, over):
    old, new = diagram_gallery.EXPORT_SUPERSEDED[name]
    gallery = _gallery(name, **over)
    names = [v["name"] for v in gallery]
    assert old in names and new in names            # the app still shows both
    out = [v["name"] for v in diagram_gallery.export_views(name, gallery)]
    assert old not in out and new in out
    # page 1 shows the sheet page that replaced it
    assert diagram_gallery.export_headline(diagram_gallery.export_views(name, gallery))["name"] == new


@pytest.mark.parametrize("name", ["GT3 Inlet", "GT4 Inlet", "GO Inlet", "GDO Inlet",
                                  "OS Inlet", "OL Inlet", "GOL Inlet"])
def test_sheet_only_structures_get_their_standard_plan_on_page_one(name):
    head = diagram_gallery.export_headline(diagram_gallery.export_views(name, _gallery(name)))
    assert head is not None and head["kind"] == "plan"


@pytest.mark.parametrize("name", ["G2 Inlet", "Circular Cage", "Junction Structure",
                                  "Box Culvert Wingwall", "Straight Headwall"])
def test_a_live_detail_without_a_replacement_stays_page_one(name):
    gallery = _gallery(name)
    out = diagram_gallery.export_views(name, gallery)
    assert [v["name"] for v in out] == [v["name"] for v in gallery]
    assert diagram_gallery.export_headline(out)["kind"] == "detail"


def test_the_pdf_prints_the_export_set():
    from vistadetail.engine.calculator import generate_barlist
    from vistadetail.engine.reasoning_logger import ReasoningLogger
    from web import pdf_gen
    t = TEMPLATE_REGISTRY["Box Culvert"]
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
        story = pdf_gen.make_pdf(bars, "Box Culvert", {"Project": "T"}, raw, t, as_story=True)
    from web.pdf_shopdrawings import TaggedDiagram
    titles = [str(getattr(f, "title", "")).upper() for f in story if isinstance(f, TaggedDiagram)]
    assert "COMPLETE TYPICAL SECTION (D80)" in titles
    assert "TYPICAL SECTION" not in titles


def test_trim_to_ink_crops_margins_and_keeps_the_drawing():
    from PIL import Image, ImageDraw
    from web.pdf_gen import _trim_to_ink
    im = Image.new("RGB", (400, 300), "white")
    ImageDraw.Draw(im).rectangle((150, 100, 250, 200), outline="black", width=3)
    buf = io.BytesIO(); im.save(buf, format="PNG")
    out = Image.open(io.BytesIO(_trim_to_ink(buf.getvalue())))
    assert out.size[0] < 200 and out.size[1] < 200
    blank = io.BytesIO(); Image.new("RGB", (50, 50), "white").save(blank, format="PNG")
    assert _trim_to_ink(blank.getvalue()) == blank.getvalue()
