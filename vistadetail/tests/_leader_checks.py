"""Shared leader checks for shop-drawing tests: where each leader's final tip
lands (on drawn ink or not) and which tags/leaders collide on a sheet."""
import contextlib
import io

import numpy as np
from PIL import Image

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web import bar_zones, diagram_gallery
from web.pdf_shopdrawings import build_pages

W, H = 720, 540


def placed_pages(name: str, **over):
    """(view, laid-out TaggedDiagram) for every gallery view that has tags."""
    t = TEMPLATE_REGISTRY[name]
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    raw.update(over)
    with contextlib.redirect_stdout(io.StringIO()):
        g = diagram_gallery.render_gallery(name, diagram_gallery.add_diagram_annotations(raw))
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
    pages = build_pages(g, bars, lambda v: bar_zones.zone_map_all(name, v), name, W, H)
    out = []
    for v, p in zip(g, pages):
        if not p.tagged:
            continue
        p.wrap(W, H)
        if not p._placed:
            p._layout()
        out.append((v, p))
    return out


def tips_off_ink(p, r: int = 3) -> list[str]:
    """MK labels whose final leader tip is not on drawn ink."""
    a = np.asarray(Image.open(io.BytesIO(p._sheet_png())).convert("L"))
    h, w = a.shape
    ix, iy, iw, ih = p._img
    bad = []
    for it in p._placed:
        tx, ty = it.get("tip", (it["ax"], it["ay"]))
        px = int(round((tx - ix) / iw * (w - 1)))
        py = int(round((1 - (ty - iy) / ih) * (h - 1)))
        win = a[max(0, py - r):py + r + 1, max(0, px - r):px + r + 1]
        if not (win < 110).any():
            bad.append(it["lines"][0][0])
    return bad


def _segs(p, it):
    ax, ay = it.get("tip", (it["ax"], it["ay"]))
    fx, fy, el = p._tail(it, (ax, ay))
    pts = [(fx, fy)] + ([(el, fy)] if el is not None else []) + [(ax, ay)]
    return list(zip(pts, pts[1:]))


def _cross(a, b, c, d):
    def o(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return (o(c, d, a) * o(c, d, b) < -1e-6) and (o(a, b, c) * o(a, b, d) < -1e-6)


def _through(a, b, box):
    x0, y0, w, h = box[0] + 1, box[1] + 1, box[2] - 2, box[3] - 2
    for i in range(41):
        t = i / 40
        x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        if x0 < x < x0 + w and y0 < y < y0 + h:
            return True
    return False


def collisions(p) -> set[str]:
    """Tag-on-tag overlaps, leader-over-leader crossings, leaders through
    another tag. Each entry names the two MKs."""
    items, out = p._placed, set()
    for i, a in enumerate(items):
        ba = (a["x"], a["y"], a["w"], a["h"])
        for j, b in enumerate(items):
            if i == j:
                continue
            bb = (b["x"], b["y"], b["w"], b["h"])
            ma, mb = a["lines"][0][0], b["lines"][0][0]
            if j > i:
                if ba[0] < bb[0] + bb[2] and bb[0] < ba[0] + ba[2] \
                        and ba[1] < bb[1] + bb[3] and bb[1] < ba[1] + ba[3]:
                    out.add(f"overlap {ma}/{mb}")
                if any(_cross(*s1, *s2) for s1 in _segs(p, a) for s2 in _segs(p, b)):
                    out.add(f"cross {ma}x{mb}")
            if any(_through(*s, bb) for s in _segs(p, a)):
                out.add(f"through {ma}->{mb}")
    return out
