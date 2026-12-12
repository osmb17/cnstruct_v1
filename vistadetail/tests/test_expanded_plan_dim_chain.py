"""Expanded G2 standard plan: the right-hand dimension chain must read.

The chain is five short segments (T, L2, grate, L2, T). Written upright the
labels ran into each other on the PDF page; they are written level, outside
the dimension line. Sizes here are synthetic.
"""
import itertools

import matplotlib.pyplot as plt
import pytest
from matplotlib.text import Text

from web import diagram_gen as d, diagram_gallery as gallery

SIZES = [
    dict(x_dim_ft=6.5, y_dim_ft=5.75, wall_thick_in=10, wall_height_ft=1.5),
    dict(x_dim_ft=7.0, y_dim_ft=9.0, wall_thick_in=12, wall_height_ft=4.0),
    dict(x_dim_ft=5.667, y_dim_ft=5.667, wall_thick_in=9, wall_height_ft=3.0),
]


def _plan_boxes(monkeypatch, template, params):
    """[(text, bbox, rotation)] for every label on the plan page."""
    out = []

    def capture(fig):
        r = fig.canvas.get_renderer()
        for t in fig.findobj(Text):
            if t.get_text().strip():
                out.append((t.get_text(), t.get_window_extent(r), t.get_rotation()))
        plt.close(fig)
        return b"captured"

    monkeypatch.setattr(d, "_to_png", capture)
    assert d.get_plan_view_live(template, gallery.add_diagram_annotations(dict(params)))
    d._PENDING_TAGS.clear()
    d._ZONES_PENDING.clear()
    return out


def _chain(boxes):
    """The right-hand chain: the labels right of every other label's centre."""
    cut = max(b.x0 for _, b, _ in boxes if True) - 1.0
    right = [x for x in boxes if x[1].x0 >= cut - 1.0]
    return right


@pytest.mark.parametrize("template", ["G2 Expanded Inlet Top", "G2 Expanded Inlet"])
@pytest.mark.parametrize("params", SIZES)
def test_right_chain_labels_are_level_and_do_not_touch(monkeypatch, template, params):
    p = dict(params)
    if template == "G2 Expanded Inlet":
        p["y_expanded_ft"] = p["y_dim_ft"]
    boxes = _plan_boxes(monkeypatch, template, p)
    chain = _chain(boxes)
    texts = [t for t, _, _ in chain]
    assert len(chain) == 5, texts
    assert sum(t.startswith("T = ") for t in texts) == 2
    assert sum(t.startswith("L2 = ") for t in texts) == 2
    assert all(rot == 0 for _, _, rot in chain)
    for (ta, a, _), (tb, b, _) in itertools.combinations(chain, 2):
        assert not a.overlaps(b), (ta, tb)


@pytest.mark.parametrize("params", SIZES)
def test_no_label_on_the_plan_overlaps_a_chain_label(monkeypatch, params):
    boxes = _plan_boxes(monkeypatch, "G2 Expanded Inlet Top", params)
    chain = _chain(boxes)
    others = [x for x in boxes if x not in chain]
    for (ta, a, _), (tb, b, _) in itertools.product(chain, others):
        assert not a.overlaps(b), (ta, tb)
