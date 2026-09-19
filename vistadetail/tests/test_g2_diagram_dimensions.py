"""G2 labels must retain entered dimensions; minimum notes are not live values."""
import pytest
import matplotlib.pyplot as plt
from matplotlib.text import Text
from web import diagram_gen as d, diagram_gallery as gallery, iso_dispatch


@pytest.mark.parametrize('t', [6, 9, 10])
def test_default_y_matches_engine_and_hotspot(t):
    from vistadetail.engine.rules.inlet_wall_rules import _MIN_INTERIOR_Y_IN
    params = gallery.add_diagram_annotations({'x_dim_ft': 5.5, 'wall_thick_in': t})
    assert params['_y_ext_ft'] * 12 == _MIN_INTERIOR_Y_IN + 2 * t
    assert d.get_diagram_live('G2 Inlet', params)
    spots = {s['label']: s['value'] for s in d.take_hotspots()}
    assert spots['Y interior'] == '3\'-0"'
    assert spots['Y exterior'] == d._in8(36 + 2 * t)


@pytest.mark.parametrize('template', ['G2 Inlet', 'G2 Inlet Top', 'G2 Expanded Inlet', 'G2 Expanded Inlet Top'])
def test_fractional_labels_and_value_emphasis(monkeypatch, template):
    captured = []
    def capture(fig):
        captured.extend(fig.findobj(Text))
        plt.close(fig)
        return b'captured'
    monkeypatch.setattr(d, '_to_png', capture)
    p = gallery.add_diagram_annotations(dict(x_dim_ft=78.375/12, y_dim_ft=72.5/12,
        wall_thick_in=9, wall_height_ft=5.25, y_expanded_ft=8))
    assert d.get_diagram_live(template, p) == b'captured'
    texts = [t.get_text() for t in captured]
    assert 'X\n6\'-6 3/8"' in texts
    assert 'Y\n6\'-0 1/2"' in texts  # never round up to the next six inches
    for expected in ['5\'-0 3/8"', '4\'-6 1/2"']:
        live = next(t for t in captured if t.get_text() == expected)
        assert live.get_fontweight() == 'bold'
        assert all(live.get_fontsize() > note.get_fontsize()
                   for note in captured if 'min' in note.get_text())
    if template in ('G2 Inlet', 'G2 Inlet Top'):
        assert 'L1\n3\'-0 3/8"' in texts
    if template == 'G2 Expanded Inlet Top':
        assert 'L₁\n3\'-0 3/8"' in texts
    # Capture bypasses the normal pending-artist drain.
    d._PENDING_TAGS.clear()
    d._ZONES_PENDING.clear()


def test_iso_uses_standard_y_and_preserves_override(monkeypatch):
    from web import inlet_iso
    calls = []
    monkeypatch.setattr(inlet_iso, 'g2_inlet_iso', lambda **kw: calls.append(kw))
    iso_dispatch._g2_inlet({'x_dim_ft': 6.5, 'wall_thick_in': 10})
    assert calls[-1]['y_ft'] == 56/12
    iso_dispatch._g2_inlet({'x_dim_ft': 6.5, 'wall_thick_in': 9, 'y_dim_ft': 72.5/12})
    assert calls[-1]['y_ft'] == 72.5/12


def test_iso_labels_preserve_fractional_inches(monkeypatch):
    from web import inlet_iso
    labels = []
    original = inlet_iso.dim_line
    def capture(*args, **kwargs):
        labels.append(args[3])
        return original(*args, **kwargs)
    monkeypatch.setattr(inlet_iso, 'dim_line', capture)
    inlet_iso.g2_inlet_iso(x_ft=78.375/12, y_ft=72.5/12, h_ft=60.5/12, t_in=9)
    assert 'X = 6\'-6 3/8"' in labels
    assert 'Y = 6\'-0 1/2"' in labels
    assert 'H = 5\'-0 1/2"' in labels
    assert 'inside 5\'-0 3/8"' in labels


def test_section_height_edits_height_not_overridden_plan_y(monkeypatch):
    captured = []
    def capture(_fname, _title, labels, **kwargs):
        captured.extend(labels)
        return b'captured'
    monkeypatch.setattr(d, '_plan_overlay_png', capture)
    monkeypatch.setattr(d, '_LIVE_PARAMS', {'x_dim_ft': 6.5, 'y_dim_ft': 6, 'wall_height_ft': 5})
    assert d._sect_g2() == b'captured'
    height = next(label for label in captured if label[2] == 'H')
    assert height[5]['field'] == 'wall_height_ft'
