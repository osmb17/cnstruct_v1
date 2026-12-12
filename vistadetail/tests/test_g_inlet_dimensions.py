"""Exercise the merged G picker with non-default geometry across every live view.

Fixed standard-sheet interiors and L1/L2 conventions are deliberately not
reinterpreted here. H remains symbolic on approved section lines.
"""
import matplotlib.pyplot as plt
from matplotlib.text import Text
import pytest
from web import diagram_gen as d


@pytest.fixture
def capture(monkeypatch):
    output = {'text': [], 'spots': [], 'pages': []}
    def png(fig, **kwargs):
        output['text'].extend(t.get_text() for t in fig.findobj(Text))
        output['spots'].extend(spot for _, spot, _ in d._PENDING_TAGS)
        d._PENDING_TAGS.clear()
        d._ZONES_PENDING.clear()
        plt.close(fig)
        return b'png'
    def overlay(fname, title, labels, **kwargs):
        output['pages'].append(title)
        output['text'].extend(row[2] for row in labels)
        output['spots'].extend(row[5] for row in labels if len(row) > 5 and row[5])
        for callout in kwargs.get('callouts', []):
            output['text'].append(callout[2])
            if len(callout) > 6:
                output['spots'].append(callout[6])
        output['text'].extend(kwargs.get('legend', []))
        return b'png'
    monkeypatch.setattr(d, '_to_png', png)
    monkeypatch.setattr(d, '_plan_overlay_png', overlay)
    return output


@pytest.mark.parametrize('kind', ['G1', 'G3', 'G4', 'G5', 'G6'])
def test_live_dimensions_follow_edits_across_views(kind, capture):
    # A -> B -> A catches stale display globals as well as hard-coded defaults.
    for height, thickness, length in [(62.375, 9.5, 66.625), (70.125, 10.25, 78.375), (62.375, 9.5, 66.625)]:
        params = dict(inlet_type=kind, y_dim_ft=height/12, wall_thick_in=thickness,
                      x_dim_ft=length/12, grate_type='Type 18')
        for values in capture.values():
            values.clear()
        assert d.get_diagram_live('G Inlet', params) == b'png'
        expected_t = d._fmt_dim_value('wall_thick_in', thickness)
        assert f'T\n{expected_t}' in capture['text']
        t_spot = next(s for s in capture['spots'] if s['field'] == 'wall_thick_in')
        assert float(t_spot['value']) == thickness
        if kind in ('G4', 'G6'):
            assert f'L1\n{d._in8(length)}' in capture['text']
            assert 'GRATE\nTYPE 18' in capture['text'] or any('TYPE 18' in t for t in capture['text'])
        else:
            assert not any(s['field'] == 'x_dim_ft' for s in capture['spots'])
        for values in capture.values():
            values.clear()
        assert d.get_plan_view_live('G Inlet', params) == b'png'
        # the plan's H note, in either layout (one line '(DEPTH)' on the
        # vector-drawn plans since 2026-11-13, two lines on the overlays)
        assert any(' '.join(t.lower().split()) == f'h = {d._in8(height)} (depth)'
                   for t in capture['text'])
        assert f'T = {d._in8(thickness)}' in capture['text']
        if kind == 'G4':
            assert d._in8(length) in capture['text']
        for values in capture.values():
            values.clear()
        sections = d.get_section_views_live('G Inlet', params)
        assert len(sections) == 2          # the no-pipe plan + the section, G6 included (2026-11-20)
        h_spots = [s for s in capture['spots'] if s.get('label') == 'H']
        assert len(h_spots) == 1
        assert h_spots[0]['field'] == 'y_dim_ft'
        assert h_spots[0]['value'] == d._fmt_dim_value('y_dim_ft', height/12)
        # the section's H: the bare letter on the overlays, 'H = value' on the
        # sheet-drawn sections (2026-11-14)
        assert any(t == 'H' or t.startswith('H = ') for t in capture['text'])
        assert f'T = {d._in8(thickness)}' in capture['text']


def test_g2_height_binding_remains_separate_from_plan_y(capture):
    d.get_section_views_live('G2 Inlet', dict(x_dim_ft=6, y_dim_ft=5.5, wall_height_ft=4.25, wall_thick_in=9))
    height = next(s for s in capture['spots'] if s.get('label') == 'H')
    assert height['field'] == 'wall_height_ft'
    assert height['value'] == '4\'-3"'
