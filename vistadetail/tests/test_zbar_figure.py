"""Bend type 16 (Z-bar) is an SVG figure drawn as the bar-bend chart draws it,
without the hook foot."""

import re
from pathlib import Path

from web import shapes

_SVG = Path(shapes._SHAPES_DIR) / "Type16.svg"


def test_type16_serves_the_svg_figure():
    data = shapes.bend_figure_bytes("16")
    assert data == _SVG.read_bytes()
    assert shapes.figure_media_type(data) == "image/svg+xml"
    assert "16" in shapes.bend_figure_types()
    assert shapes.bend_figure_types().count("16") == 1


def test_png_figures_keep_png_media_type():
    data = shapes.bend_figure_bytes("17")
    assert data is not None
    assert shapes.figure_media_type(data) == "image/png"


def test_type16_letters_are_the_engine_legs_and_anchored_on_the_svg():
    text = _SVG.read_text()
    vb = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', text)
    w, h = float(vb.group(1)), float(vb.group(2))
    letters = {m.group(3): (float(m.group(1)) / w, float(m.group(2)) / h)
               for m in re.finditer(r'<text x="([\d.]+)" y="([\d.]+)">([A-Z])</text>', text)}
    # The chart's type 16 letters without the foot (A, B): C, D, E, H, K.
    assert set(letters) == {"C", "D", "E", "H", "K"}
    anchors = shapes.BEND_FIGURE_ANCHORS["16"]
    assert set(anchors) == set(letters)
    for L, (fx, fy) in letters.items():
        assert abs(anchors[L][0] - fx) < 0.005 and abs(anchors[L][1] - fy) < 0.005, L
    assert "16" in shapes.FIGURE_LETTERS_DRAWN


def test_z_thumbnail_is_the_chart_outline():
    segs = shapes.shape_segments("Z")
    assert len(segs) == 3
    (ax1, ay1, ax2, ay2), (bx1, by1, bx2, by2), (cx1, cy1, cx2, cy2) = (s["pts"] for s in segs)
    assert ay1 == ay2 and cy1 == cy2 and ay1 < cy1            # two parallel legs, top and bottom
    assert (bx1, by1) == (ax2, ay2) and (bx2, by2) == (cx1, cy1)  # joined by the middle leg
    assert ax1 < ax2 < bx2 < cx2                              # runs on left to right, as the chart draws it
