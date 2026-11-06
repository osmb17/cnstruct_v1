"""
Page 1 of the barlist PDF lists only inputs that shaped the bars.

Dane's 2026-09-14 markup of the Junction Structure printout struck every
"Custom Structural Parameters" value off the sheet ('a'/'e'/'b' bar size and
spacing, B slab lap, standee and spreader qty/size, ts/t/bs): with custom mode
off the D91B table drives the bars, so those form defaults named sizes and
counts that appear nowhere in the barlist. Custom mode on must still list them.
"""
from __future__ import annotations

import contextlib
import io

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web.pdf_gen import page_one_inputs

JUNCTION = "Junction Structure"
CUSTOM_GROUP = "Custom Structural Parameters"

# The case on Dane's 2026-09-14 markup (HPSCAN_20260914040650556).
DANE_0914 = {"span_ft": 7.0, "d1_in": 36, "d2_in": 48, "length_ft": 6.0,
             "hb_ft": 7.0, "max_earth_cover_ft": 10, "has_manhole": "yes",
             "lateral_offset_c_in": 7.0}


def _raw(**overrides):
    t = TEMPLATE_REGISTRY[JUNCTION]
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    raw.update(DANE_0914)
    raw.update(overrides)
    return t, raw


def _custom_fields(t):
    return {f.name for f in t.inputs if f.group == CUSTOM_GROUP}


def test_the_junction_has_a_custom_group_to_gate():
    t, _ = _raw()
    assert len(_custom_fields(t)) >= 10


def test_custom_mode_off_lists_none_of_the_custom_fields():
    t, raw = _raw(use_custom_params="no")
    names = {n for n, _l, _v in page_one_inputs(t, raw)}
    assert names.isdisjoint(_custom_fields(t))
    # The geometry Dane wrote on the sheet is still there to print.
    assert {"span_ft", "d1_in", "d2_in", "length_ft", "hb_ft"} <= names


def test_a_missing_switch_counts_as_off():
    t, raw = _raw()
    raw.pop("use_custom_params", None)
    names = {n for n, _l, _v in page_one_inputs(t, raw)}
    assert names.isdisjoint(_custom_fields(t))


def test_custom_mode_on_still_lists_every_custom_field():
    t, raw = _raw(use_custom_params="yes")
    names = {n for n, _l, _v in page_one_inputs(t, raw)}
    assert _custom_fields(t) <= names


@pytest.mark.parametrize("name", sorted(n for n in TEMPLATE_REGISTRY if n != JUNCTION))
def test_no_other_template_loses_an_input(name):
    """Only gated groups move: every other template lists what it did before."""
    t = TEMPLATE_REGISTRY[name]
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    expected = [f.name for f in t.inputs
                if raw.get(f.name) is not None
                and not (isinstance(raw[f.name], str) and not raw[f.name].strip())]
    assert [n for n, _l, _v in page_one_inputs(t, raw)] == expected


def _pdf(raw_overrides):
    pypdf = pytest.importorskip("pypdf")
    from web.pdf_gen import make_pdf
    t, raw = _raw(**raw_overrides)
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
        pdf = make_pdf(bars, t.name, {"Project": "T", "Unit": "JS-1"}, raw, t)
    return pypdf.PdfReader(io.BytesIO(pdf)), bars


def _largest_image_pt(page) -> tuple[float, float]:
    """(width, height) in points of the biggest image drawn on *page*.

    An image XObject is painted into the unit square, so the current transform
    at its `Do` carries the placed size: (a, d) of [a b c d e f].
    """
    sizes: list[tuple[float, float]] = []

    def visit(op, _args, cm, _tm):
        if op == b"Do":
            sizes.append((abs(cm[0]), abs(cm[3])))

    page.extract_text(visitor_operand_before=visit)
    return max(sizes, key=lambda wh: wh[0] * wh[1])


def test_pdf_page_one_drops_the_struck_values():
    reader, _bars = _pdf({"use_custom_params": "no"})
    page1 = reader.pages[0].extract_text().upper()
    for struck in ("STANDEE QTY", "WALL SPREADER QTY", "SLAB LAP", "'A' BAR SIZE"):
        assert struck not in page1, struck


# ── Page-1 drawing scale ───────────────────────────────────────────────────
# Production (e43ca7d) printed Dane's 9-14 junction plan 3.00" tall x 3.61"
# wide. Hiding the inactive fields must not shrink it.

def test_junction_detail_keeps_its_production_height():
    reader, _bars = _pdf({"use_custom_params": "no"})
    w, h = _largest_image_pt(reader.pages[0])
    assert h == pytest.approx(3.0 * 72, abs=0.5)
    assert w == pytest.approx(3.61 * 72, abs=1.0)


def test_custom_mode_on_is_not_shrunk_either():
    reader, _bars = _pdf({"use_custom_params": "yes"})
    _w, h = _largest_image_pt(reader.pages[0])
    assert h >= 3.0 * 72 - 0.5


def test_height_cap_floor_is_junction_only():
    from web.pdf_gen import detail_max_height_in
    # Dane's 9-14 case: 20 rows, 5 side rows once the custom fields are gone.
    assert detail_max_height_in(JUNCTION, 20, 5) == 3.0
    # Every other template keeps the row-count tiers and side-column growth.
    assert detail_max_height_in("Box Culvert", 20, 5) == 2.1
    assert detail_max_height_in("Box Culvert", 8, 2) == 3.0
    assert detail_max_height_in("Box Culvert", 4, 2) == 3.9
    assert detail_max_height_in("Box Culvert", 20, 11) == pytest.approx(3.3)
    assert detail_max_height_in("Box Culvert", 20, 30) == 4.0
    # A floor never lowers a taller cap.
    assert detail_max_height_in(JUNCTION, 4, 0) == 3.9
