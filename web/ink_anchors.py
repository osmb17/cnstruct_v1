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
    ("hline_in", x0, y0, x1, y1, "pick:...", "end:...")
    ("vline_in", x0, y0, x1, y1, "pick:...", "end:...")
                                    a repeated FAMILY of in-plane bars (a mat
                                    course drawn as parallel lines): every
                                    horizontal (vertical) bar line inside the
                                    box is a candidate, and the flags choose
                                    WHICH instance and WHERE on it the tip
                                    sits. The box is the family's region on
                                    the sheet, so a stroke that runs on past
                                    it (a concrete edge, a dimension line) is
                                    not one of them.
        pick:outermost_from_right   the bar whose right end reaches farthest
        pick:outermost_from_left    right (left); ties, which is the normal
                                    case for a course whose bars all stop at
                                    the same wall, go to the row on the side
                                    the tag approaches from ("from:above"
                                    takes the top row)
        pick:outermost_from_above   (vline_in) likewise for the top / bottom
        pick:outermost_from_below   end of vertical bars
        pick:under_note             the bar nearest the middle of the box on
                                    the axis the bars are stacked along: the
                                    one directly under (beside) a note that
                                    approaches the course end-on, the way a
                                    detailer runs the leader straight up from
                                    the note to the first bar it meets
        pick:<k>                    the k-th line, top->bottom (left->right)
        end:right / end:left        the tip near that END of the chosen bar,
        end:top / end:bottom        stepped in so the head sits on the steel
        end:mid                     (default) its midpoint

    This is what a detailer does with a repeated course: the note names the
    family, and the leader touches the first clean bar of it beside the note
    rather than reaching through five others to an interior one (Waldo's
    junction plan, 2026-09-16). Identity is still the spec's: the box names the
    course, the flags only choose an instance of it.

A spec may end with an approach hint: "from:left" / "from:right" /
"from:above" / "from:below", or a quadrant "from:above-left" /
"from:above-right" / "from:below-left" / "from:below-right". It says which
side (or corner) the TAG should hang on; the endpoint is still the bar. Use it
where the drawing knows better than the placer's outward rule: the back-face
bar of a wall is reached from behind the wall, an outer roof course from above
the slab, the way a detailer lays a print out.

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


def _stroke_extent_h(m: np.ndarray, px: int, py: int) -> tuple[int, int]:
    """[left, right] px of the dark run along the row through (px, py)."""
    iw = m.shape[1]
    a = px
    while a > 0 and m[py, a - 1]:
        a -= 1
    b = px
    while b < iw - 1 and m[py, b + 1]:
        b += 1
    return a, b


def _stroke_extent_v(m: np.ndarray, px: int, py: int) -> tuple[int, int]:
    """[top, bottom] px of the dark run along the column through (px, py)."""
    ih = m.shape[0]
    a = py
    while a > 0 and m[a - 1, px]:
        a -= 1
    b = py
    while b < ih - 1 and m[b + 1, px]:
        b += 1
    return a, b


# A stroke is one of the course's bars only if it stays inside the family's
# box (up to this much, in fractions, past either side) and runs along most of
# it. That is what keeps a concrete edge or a dimension line, which cross the
# whole box and beyond, out of the candidate set.
_FAMILY_SLACK = 0.012
_FAMILY_MIN_SPAN = 0.5


def hlines_in(img, x0: float, y0: float, x1: float, y1: float) -> list[tuple[float, float, float]]:
    """The horizontal bar lines of a course inside the box: [(y, xa, xb)],
    top to bottom, in image fractions (y up). Probed along the box's middle
    column; each distinct stroke crossing it counts once."""
    m = _mask(img)
    ih, iw = m.shape
    lo_x, hi_x = min(x0, x1), max(x0, x1)
    lo_y, hi_y = min(y0, y1), max(y0, y1)
    px = int(round((lo_x + hi_x) / 2 * (iw - 1)))
    ya, yb = _px(img, 0, hi_y)[1], _px(img, 0, lo_y)[1]
    out = []
    py = ya
    while py <= yb:
        if m[py, px] and _horizontal_run(m, px, py) >= _LINE_MIN_RUN:
            a, b = _stroke_extent_v(m, px, py)
            cy = (a + b) // 2
            l, r = _stroke_extent_h(m, px, cy)
            fx0, fx1 = l / (iw - 1), r / (iw - 1)
            span = (fx1 - fx0) / max(hi_x - lo_x, 1e-6)
            if (fx0 >= lo_x - _FAMILY_SLACK and fx1 <= hi_x + _FAMILY_SLACK
                    and span >= _FAMILY_MIN_SPAN):
                out.append((_frac(img, px, cy)[1], fx0, fx1))
            py = b + 1
        else:
            py += 1
    return out


def vlines_in(img, x0: float, y0: float, x1: float, y1: float) -> list[tuple[float, float, float]]:
    """The vertical bar lines of a course inside the box: [(x, ya, yb)], left
    to right, y up. The mirror of hlines_in."""
    m = _mask(img)
    ih, iw = m.shape
    lo_x, hi_x = min(x0, x1), max(x0, x1)
    lo_y, hi_y = min(y0, y1), max(y0, y1)
    py = _px(img, 0, (lo_y + hi_y) / 2)[1]
    xa, xb = int(round(lo_x * (iw - 1))), int(round(hi_x * (iw - 1)))
    out = []
    px = xa
    while px <= xb:
        if m[py, px] and _vertical_run(m, px, py) >= _LINE_MIN_RUN:
            a, b = _stroke_extent_h(m, px, py)
            cx = (a + b) // 2
            t, btm = _stroke_extent_v(m, cx, py)
            fy1, fy0 = _frac(img, cx, t)[1], _frac(img, cx, btm)[1]
            span = (fy1 - fy0) / max(hi_y - lo_y, 1e-6)
            if (fy0 >= lo_y - _FAMILY_SLACK and fy1 <= hi_y + _FAMILY_SLACK
                    and span >= _FAMILY_MIN_SPAN):
                out.append((_frac(img, cx, py)[0], fy0, fy1))
            px = b + 1
        else:
            px += 1
    return out


# How far in from a bar's end the tip sits, so the arrowhead lands on steel
# and not on the last pixel of it.
_END_INSET = 0.006
# Ends within this of the farthest are "equally outer": a course whose bars all
# stop at the same wall differs by a pixel or two of trace, not by intent.
_OUTER_TOL = 0.004


def _pick_line(lines: list, pick, approach: str | None, *, horizontal: bool,
               centre: float | None = None):
    """Choose one (pos, a, b) from a course. ``lines`` are ordered top->bottom
    (horizontal) or left->right (vertical). ``centre`` is the box's middle
    along the axis the bars are stacked on, for the under-the-note tie."""
    if not lines:
        return None
    if isinstance(pick, int):
        try:
            return lines[pick]
        except IndexError:
            return None
    if pick == "under_note":
        return (min(lines, key=lambda ln: abs(ln[0] - centre)) if centre is not None
                else lines[len(lines) // 2])
    side = (pick or "").removeprefix("outermost_from_")
    if side not in ("right", "left", "above", "below"):
        return lines[len(lines) // 2]
    # Which end reaches farthest toward that side.
    if side == "right" or side == "above":
        far = max(ln[2] for ln in lines)
        tied = [ln for ln in lines if ln[2] >= far - _OUTER_TOL]
    else:
        far = min(ln[1] for ln in lines)
        tied = [ln for ln in lines if ln[1] <= far + _OUTER_TOL]
    if len(tied) == 1:
        return tied[0]
    # Ties: the bar on the side the tag comes from. For a horizontal course
    # "above" is the top row, "below" the bottom; for a vertical one "left" is
    # the leftmost, "right" the rightmost. When the approach is along the bars
    # instead (a note under a vertical course, beside a horizontal one), every
    # end is equally reachable and the bar UNDER THE NOTE takes it: the one
    # nearest the middle of the box, which is where the note was placed.
    a = approach or ""
    if horizontal:
        if "above" in a:
            return tied[0]
        if "below" in a:
            return tied[-1]
    else:
        if "left" in a:
            return tied[0]
        if "right" in a:
            return tied[-1]
    if centre is not None:
        return min(tied, key=lambda ln: abs(ln[0] - centre))
    return tied[len(tied) // 2]


def _flag(spec: tuple, key: str):
    for s in spec:
        if isinstance(s, str) and s.startswith(key + ":"):
            v = s[len(key) + 1:]
            return int(v) if v.lstrip("-").isdigit() else v
    return None


def resolve_family(img, spec: tuple, approach: str | None):
    """hline_in / vline_in -> ((x, y), (x0, y0, x1, y1)) for the chosen bar,
    or None. The second tuple is the whole chosen stroke, for the audit's
    debug view to show which instance the tip landed on."""
    kind, x0, y0, x1, y1 = spec[:5]
    pick = _flag(spec, "pick")
    end = _flag(spec, "end") or "mid"
    if kind == "hline_in":
        line = _pick_line(hlines_in(img, x0, y0, x1, y1), pick, approach, horizontal=True,
                          centre=(y0 + y1) / 2)
        if line is None:
            return None
        y, xa, xb = line
        x = (xb - _END_INSET if end == "right"
             else xa + _END_INSET if end == "left"
             else (xa + xb) / 2)
        return (x, y), (xa, y, xb, y)
    line = _pick_line(vlines_in(img, x0, y0, x1, y1), pick, approach, horizontal=False,
                      centre=(x0 + x1) / 2)
    if line is None:
        return None
    x, ya, yb = line
    y = (yb - _END_INSET if end == "top"
         else ya + _END_INSET if end == "bottom"
         else (ya + yb) / 2)
    return (x, y), (x, ya, x, yb)


# -- the resolver -------------------------------------------------------------

DEFAULT_R = 0.03


def resolve(img, dots: Sequence[tuple[float, float]], spec: tuple):
    """A spec -> (x, y) on the ink, or None when the base has no such bar."""
    raw = spec
    spec = _strip(spec)
    kind = spec[0]
    if kind in ("hline_in", "vline_in"):
        found = resolve_family(img, raw, approach_of(raw))
        return found[0] if found else None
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


def resolve_segment(img, spec: tuple):
    """For a family spec, the whole chosen stroke (x0, y0, x1, y1); None for
    every other kind. Lets a debug view draw the instance, not just the tip."""
    if spec[0] in ("hline_in", "vline_in"):
        found = resolve_family(img, spec, approach_of(spec))
        return found[1] if found else None
    return None


def approach_of(spec: tuple) -> str | None:
    """The "from:..." hint on a spec, if any (it may sit among other flags)."""
    for s in reversed(spec):
        if isinstance(s, str) and s.startswith("from:"):
            return s[5:]
    return None


def label_shift_of(spec: tuple) -> float | None:
    """The "label:<pt>" flag on a spec: a detailer's nudge of the LABEL BOX
    along the leader's near edge, in sheet points (negative = left / down),
    after placement. The tip and the leader's direction do not move; the
    placer clamps the nudge so a plumb or level leader stays one."""
    for s in reversed(spec):
        if isinstance(s, str) and s.startswith("label:"):
            try:
                return float(s[6:])
            except ValueError:
                return None
    return None


def _strip(spec: tuple) -> tuple:
    """The spec without any trailing flag strings ("from:", "pick:", "end:")."""
    out = tuple(spec)
    while out and isinstance(out[-1], str) and ":" in out[-1]:
        out = out[:-1]
    return out


def kind_of(spec: tuple) -> str:
    """What the resolved point sits on: "dot", "hline", "vline" or "ink"."""
    k = spec[0]
    if k in ("dot", "dot_in"):
        return "dot"
    if k in ("row_line", "hline_in"):
        return "hline"
    if k == "vline_in":
        return "vline"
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
