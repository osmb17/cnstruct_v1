"""
web/ink_anchors.py -- bar-mark anchors resolved on the ink of a traced base.

The section and plan sheets in the gallery are TRACED standard-plan drawings
(static/diagrams/*.png): the bars on them are pixels, not geometry. A leader
is only honest on such a sheet if its endpoint sits on the drawn steel, so an
anchor here is never a bare coordinate. It is a SPEC that names what kind of
reinforcement it wants and roughly where, and the resolver finds that thing in
the base's own pixels:

    ("dot",   x, y[, r])            the bar dot nearest (x, y), within r
    ("dot_in", x0, y0, x1, y1, k)   the k-th dot (sorted along the box's long
                                    side) among the dots inside the box; k may
                                    be negative, or "mid"
    ("vline", x, y[, r])            the vertical bar line at height y nearest
                                    x, within r  (an in-plane vertical bar)
    ("hline", x, y[, r])            the horizontal bar line at x nearest y,
                                    within r     (an in-plane horizontal bar)
    ("row_line", x0, y0, x1, y1, k) the bar LINE of a dotted row: the ink at
                                    the midpoint between the k-th and (k+1)-th
                                    dots in the box (an in-plane bar drawn
                                    through the dots of its own course, level
                                    or sloped)
    ("ink",   x, y[, r])            the nearest drawn pixel; for a curved bar
                                    (a ring, a hoop corner) neither test fits
    ("fixed", x, y)                 exactly (x, y); for a feature that is not a
                                    bar (a pipe ring, the manhole)

A spec may end with an approach hint, "from:left" / "from:right" /
"from:above" / "from:below": which side the tag should hang on. Use it where
the drawing knows better than the placer's outward rule, e.g. the back-face
bar of a wall is reached from behind the wall, not through the front bar.

All coordinates are 0..1 fractions of the base image, y UP, the same frame the
overlay renderers already calibrate their labels in. The resolver returns None
when nothing of the requested kind is there, and the caller then registers no
anchor: a leader that cannot find its bar is dropped, not pointed at concrete.

`classify()` is the inverse -- given a point, say what is under it -- and is
what the audit tests use to keep every shipped anchor on steel.
"""
from __future__ import annotations

from typing import Sequence

import numpy as np

# A bar line in the traces is 1-4 px wide; a "line" has to extend at least this
# many px in its own direction so a stray dot edge or a hatch tick is not one.
_LINE_MIN_RUN = 12
_INK = 128


def _mask(img) -> np.ndarray:
    a = np.asarray(img)
    if a.ndim == 3:
        a = a.mean(axis=2)
    return a < _INK


def _px(img, x: float, y: float) -> tuple[int, int]:
    ih, iw = np.asarray(img).shape[:2]
    return (int(round(x * (iw - 1))), int(round((1 - y) * (ih - 1))))


def _frac(img, px: int, py: int) -> tuple[float, float]:
    ih, iw = np.asarray(img).shape[:2]
    return (px / (iw - 1), 1 - py / (ih - 1))


# -- primitives ---------------------------------------------------------------

def nearest_dot(dots: Sequence[tuple[float, float]], x: float, y: float,
                r: float) -> tuple[float, float] | None:
    best, best_d2 = None, r * r
    for dx, dy in dots:
        d2 = (dx - x) ** 2 + (dy - y) ** 2
        if d2 < best_d2:
            best, best_d2 = (dx, dy), d2
    return best


def dots_in(dots: Sequence[tuple[float, float]], x0: float, y0: float,
            x1: float, y1: float) -> list[tuple[float, float]]:
    """Dots inside the box, ordered along its long side (left->right, or
    top->bottom for a tall box) so k-th means the same thing every time."""
    lo_x, hi_x = min(x0, x1), max(x0, x1)
    lo_y, hi_y = min(y0, y1), max(y0, y1)
    inside = [(dx, dy) for dx, dy in dots
              if lo_x <= dx <= hi_x and lo_y <= dy <= hi_y]
    tall = (hi_y - lo_y) > (hi_x - lo_x)
    inside.sort(key=(lambda d: -d[1]) if tall else (lambda d: d[0]))
    return inside


def _vertical_run(m: np.ndarray, px: int, py: int) -> int:
    """Length of the dark run through (px, py) along the column."""
    ih = m.shape[0]
    if not m[py, px]:
        return 0
    a = py
    while a > 0 and m[a - 1, px]:
        a -= 1
    b = py
    while b < ih - 1 and m[b + 1, px]:
        b += 1
    return b - a + 1


def _horizontal_run(m: np.ndarray, px: int, py: int) -> int:
    iw = m.shape[1]
    if not m[py, px]:
        return 0
    a = px
    while a > 0 and m[py, a - 1]:
        a -= 1
    b = px
    while b < iw - 1 and m[py, b + 1]:
        b += 1
    return b - a + 1


def vline_near(img, x: float, y: float, r: float) -> tuple[float, float] | None:
    """Centre of the vertical bar line crossing row y nearest x (within r)."""
    m = _mask(img)
    ih, iw = m.shape
    px, py = _px(img, x, y)
    rpx = max(1, int(r * iw))
    best = None
    for dx in range(0, rpx + 1):
        for cx in ((px + dx, px - dx) if dx else (px,)):
            if not (0 <= cx < iw):
                continue
            if _vertical_run(m, cx, py) >= _LINE_MIN_RUN:
                # walk to the middle of this stroke's width
                a = cx
                while a > 0 and m[py, a - 1] and _vertical_run(m, a - 1, py) >= _LINE_MIN_RUN:
                    a -= 1
                b = cx
                while b < iw - 1 and m[py, b + 1] and _vertical_run(m, b + 1, py) >= _LINE_MIN_RUN:
                    b += 1
                best = ((a + b) // 2, py)
                break
        if best:
            break
    return _frac(img, *best) if best else None


def hline_near(img, x: float, y: float, r: float) -> tuple[float, float] | None:
    """Centre of the horizontal bar line crossing column x nearest y (within r)."""
    m = _mask(img)
    ih, iw = m.shape
    px, py = _px(img, x, y)
    rpx = max(1, int(r * ih))
    best = None
    for dy in range(0, rpx + 1):
        for cy in ((py + dy, py - dy) if dy else (py,)):
            if not (0 <= cy < ih):
                continue
            if _horizontal_run(m, px, cy) >= _LINE_MIN_RUN:
                a = cy
                while a > 0 and m[a - 1, px] and _horizontal_run(m, px, a - 1) >= _LINE_MIN_RUN:
                    a -= 1
                b = cy
                while b < ih - 1 and m[b + 1, px] and _horizontal_run(m, px, b + 1) >= _LINE_MIN_RUN:
                    b += 1
                best = (px, (a + b) // 2)
                break
        if best:
            break
    return _frac(img, *best) if best else None


def ink_near(img, x: float, y: float, r: float) -> tuple[float, float] | None:
    """The dark pixel nearest (x, y) within r, or None."""
    m = _mask(img)
    ih, iw = m.shape
    px, py = _px(img, x, y)
    rpx = max(1, int(r * max(iw, ih)))
    y0, y1 = max(0, py - rpx), min(ih, py + rpx + 1)
    x0, x1 = max(0, px - rpx), min(iw, px + rpx + 1)
    ys, xs = np.nonzero(m[y0:y1, x0:x1])
    if not len(ys):
        return None
    d2 = (ys + y0 - py) ** 2 + (xs + x0 - px) ** 2
    k = int(np.argmin(d2))
    if d2[k] > rpx * rpx:
        return None
    return _frac(img, int(xs[k] + x0), int(ys[k] + y0))


# -- the resolver -------------------------------------------------------------

DEFAULT_R = 0.03


def resolve(img, dots: Sequence[tuple[float, float]], spec: tuple):
    """A spec -> (x, y) on the ink, or None when the base has no such bar."""
    spec = _strip(spec)
    kind = spec[0]
    if kind == "fixed":
        return (float(spec[1]), float(spec[2]))
    if kind == "dot":
        r = spec[3] if len(spec) > 3 else DEFAULT_R
        return nearest_dot(dots, spec[1], spec[2], r)
    if kind == "dot_in":
        x0, y0, x1, y1, k = spec[1:6]
        found = dots_in(dots, x0, y0, x1, y1)
        if not found:
            return None
        if k == "mid":
            return found[len(found) // 2]
        try:
            return found[k]
        except IndexError:
            return None
    if kind == "vline":
        r = spec[3] if len(spec) > 3 else DEFAULT_R
        return vline_near(img, spec[1], spec[2], r)
    if kind == "hline":
        r = spec[3] if len(spec) > 3 else DEFAULT_R
        return hline_near(img, spec[1], spec[2], r)
    if kind == "row_line":
        x0, y0, x1, y1, k = spec[1:6]
        found = dots_in(dots, x0, y0, x1, y1)
        if k == "mid":
            k = len(found) // 2 - 1
        if len(found) < 2 or not (-len(found) <= k < len(found) - 1 or k == -2):
            return None
        a, b = found[k], found[k + 1]
        return ink_near(img, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.01)
    if kind == "ink":
        r = spec[3] if len(spec) > 3 else DEFAULT_R
        return ink_near(img, spec[1], spec[2], r)
    raise ValueError(f"unknown anchor kind {kind!r}")


def approach_of(spec: tuple) -> str | None:
    """The "from:..." hint on a spec, if any."""
    last = spec[-1]
    if isinstance(last, str) and last.startswith("from:"):
        return last[5:]
    return None


def _strip(spec: tuple) -> tuple:
    return spec[:-1] if approach_of(spec) else spec


def kind_of(spec: tuple) -> str:
    """What the resolved point sits on: "dot", "hline", "vline" or "ink"."""
    k = spec[0]
    if k in ("dot", "dot_in"):
        return "dot"
    if k == "row_line":
        return "hline"
    if k in ("vline", "hline"):
        return k
    return "ink"


def is_spec(z) -> bool:
    """Zone entries are (name, x, y) legacy tuples or (name, spec)."""
    return len(z) == 2 and isinstance(z[1], tuple)


def classify(img, dots: Sequence[tuple[float, float]], x: float, y: float,
             *, dot_px: int = 5, ink_px: int = 3) -> str:
    """What is drawn under (x, y): "DOT", "LINE" or "BLANK"."""
    a = np.asarray(img)
    ih, iw = a.shape[:2]
    px, py = _px(img, x, y)
    for dx, dy in dots:
        if abs(dx * (iw - 1) - px) <= dot_px and abs((1 - dy) * (ih - 1) - py) <= dot_px:
            return "DOT"
    m = _mask(img)
    y0, y1 = max(0, py - ink_px), min(ih, py + ink_px + 1)
    x0, x1 = max(0, px - ink_px), min(iw, px + ink_px + 1)
    return "LINE" if m[y0:y1, x0:x1].any() else "BLANK"
