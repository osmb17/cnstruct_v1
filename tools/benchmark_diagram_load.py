"""Local diagram-route timing without HTTP, auth, or saved-job writes.

Run in a fresh process for a cold renderer/cache measurement. Browser timings
and limits of this microbenchmark are recorded in docs/performance/.
"""
from __future__ import annotations

import argparse
import functools
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--template', default='G Inlet')
    parser.add_argument('--inputs', default='{"inlet_type":"G3","y_dim_ft":"5.25","wall_thick_in":"9.5"}')
    args = parser.parse_args()
    start = time.perf_counter()
    from api import main as api
    from web import diagram_gen, diagram_gallery, pdf_shopdrawings
    import_ms = (time.perf_counter() - start) * 1000
    stages = {}

    def trace(module, name):
        original = getattr(module, name)
        @functools.wraps(original)
        def measured(*a, **kw):
            start = time.perf_counter()
            try:
                return original(*a, **kw)
            finally:
                stages.setdefault(name, []).append((time.perf_counter() - start) * 1000)
        setattr(module, name, measured)

    for module, names in [
        (diagram_gallery, ['render_gallery', '_render_iso']),
        (diagram_gen, ['_plan_base_img', '_find_dots', 'get_diagram_live',
                       'get_plan_view_live', 'get_section_views_live']),
        (pdf_shopdrawings, ['suggest_tag_layout']),
    ]:
        for name in names:
            trace(module, name)
    req = api.GenerateRequest(template=args.template, inputs=json.loads(args.inputs), call_ai=False)
    start = time.perf_counter()
    payload = api.diagram(req)
    cold_ms = (time.perf_counter() - start) * 1000
    start = time.perf_counter()
    warm = api.diagram(req)
    warm_ms = (time.perf_counter() - start) * 1000
    assert payload == warm
    start = time.perf_counter()
    body = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()
    json_ms = (time.perf_counter() - start) * 1000
    print(json.dumps(dict(
        template=args.template, inputs=req.inputs, import_ms=import_ms,
        cold_diagram_ms=cold_ms, response_cache_hit_ms=warm_ms,
        json_encode_ms=json_ms, json_bytes=len(body), gzip_bytes=len(gzip.compress(body)),
        payload_sha256=hashlib.sha256(body).hexdigest(), views=len(payload['views']),
        stages={name: {'calls': len(values), 'inclusive_ms': sum(values)}
                for name, values in stages.items()},
    ), indent=2))


if __name__ == '__main__':
    main()
