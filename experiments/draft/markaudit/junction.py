"""Build only Batch 2, including real production PDFs and API/PDF parity.

python3 -m experiments.draft.markaudit.junction
"""
import base64
import json
import io
from html import escape

from PIL import Image

from . import approval
from .audit import CASES, run_case
from .render_pdfs import export
from web import bar_zones
from web.pdf_shopdrawings import bar_tag_key, build_pages, short_note


def verify_case(extra):
    from api.main import GenerateRequest, diagram
    name = "Junction Structure"
    _, raw, bars, gallery = run_case(name, extra)
    payload = diagram(GenerateRequest(template=name, inputs=raw))
    app_views = {v['name']: v for v in payload['views']}
    pages = build_pages(gallery, bars, lambda n: bar_zones.zone_map(name, n),
                        name, 720, 500)
    result = []
    for view, page in zip(gallery, pages):
        app = app_views[view['name']]
        assert app['zones'] == page.zones, view['name']
        assert base64.b64decode(app['image'].split(',', 1)[1]) == page.png, view['name']
        table = app.get('bar_zones', payload['bar_zones'])
        joined = [(table[bar_tag_key(b)][0], b, table[bar_tag_key(b)][1])
                  for b in bars if bar_tag_key(b) in table
                  and table[bar_tag_key(b)][0] in app['zones']]
        assert joined == page.tagged, view['name']
        page.wrap(720, 500)
        ix, iy, iw, ih = page._img
        for item in page._placed:
            key = bar_tag_key(item['bar'])
            zone = app['zones'][table[key][0]]
            assert abs((item['ax'] - ix) / iw - zone['x']) < 1e-9
            assert abs(1 - (item['ay'] - iy) / ih - zone['y']) < 1e-9
        image = Image.open(io.BytesIO(page.png)).convert('L')
        for z, _, _ in joined:
            point = page.zones[z]
            x = round(point['x'] * (image.width - 1))
            y = round(point['y'] * (image.height - 1))
            assert image.crop((max(0, x-3), max(0, y-3),
                               min(image.width, x+4), min(image.height, y+4))).getextrema()[0] < 140
        if view['kind'] == 'iso' or view['name'] not in {
            'Plan & Section', 'Section A-A (D91A)',
            'Section C-C (D91A)', 'Section D-D (D91A)'}:
            assert not joined, view['name']
        if view['name'] == 'Section D-D (D91A)':
            assert not {b.rule_mark for _, b, _ in joined} & {
                'JMH', 'JME', 'JD1B', 'JD2B', 'JD1R', 'JD2R', 'JD1V', 'JD2V'}
        result.append({'view': view['name'], 'parity': 'PASS', 'tags': [
            {'mark': b.mark, 'family': b.rule_mark, 'zone': z,
             'anchor': page.zones[z], 'label': short_note(n, b.notes)}
            for z, b, n in joined]})
    return result


def main():
    approval.Q.mkdir(parents=True, exist_ok=True)
    report = {tag: verify_case(extra) for tag, extra in CASES['Junction Structure']}
    export(['Junction Structure'], both=True)
    (approval.Q / 'junction-parity.json').write_text(json.dumps(report, indent=2))
    intro = ('<h1>BATCH 2 — JUNCTION STRUCTURE</h1>'
             '<p>Pending visual approval. App-style images replay the tag layout; '
             'API/PDF bar routing, image bytes and resolved anchors verified for both cases. '
             '<a href="junction-parity.json">Parity report</a>.</p>'
             '<p>D-D is intentionally absent from the lateral case because has_manhole=no.</p>')
    for tag, _ in CASES['Junction Structure']:
        intro += f'<p><a href="../pdf/Junction_Structure_{escape(tag)}.pdf">Current production PDF — {escape(tag)}</a></p>'
    html = ('<!doctype html><meta charset="utf-8"><title>Junction approval</title>'
            f'<style>{approval.CSS}</style>' + intro
            + approval.build_structure('Junction Structure'))
    (approval.Q / 'junction.html').write_text(html)
    (approval.Q / 'index.html').write_text(html)
    print(approval.Q / 'junction.html')


if __name__ == '__main__':
    main()
