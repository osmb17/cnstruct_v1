"""
iso_common.py -- Shared isometric ("3D-fold") drawing engine for template section views.

A small axonometric toolkit (pure-2D matplotlib, painter's-algorithm depth) that keeps
every template's isometric in the same clean B&W engineering style as diagram_gen.py.
First used by the L-headwall iso; reused by box culvert, junction, wingwall, etc.

Projection axes (shared by every iso so the whole set reads consistently):
    x -> width / span      (screen: right + up)
    y -> depth into page   (screen: left + up)
    z -> vertical          (screen: straight up)

Typical use:
    from web.iso_common import fig_ax, box, dim_line, project as P, finish, to_png, ft, inch
    fig, ax = fig_ax()
    box(ax, 0, 0, 0, S, T, H)
    ...
    finish(ax, title='SINGLE BOX CULVERT — ISOMETRIC  (D80)')
    return to_png(fig)
"""

from __future__ import annotations

import io
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt

# -- Style constants (kept in sync with diagram_gen.py) ------------------------
# Cast-concrete palette, lit from the upper left. Warmer and a little softer
# than flat CAD greys so a unit reads as a poured product rather than a block.
CONCRETE = "#d9d6d0"
FOOTING  = "#c2bfb9"
FACE_TOP = "#eceae6"   # sunlit top faces
FACE_L   = "#d9d6d0"   # left-lit faces
FACE_R   = "#c2bfb9"   # right/shaded faces
VOID     = "#ffffff"   # hollow interior / openings
REBAR    = "#333333"
OUTLINE  = "#1a1a1a"
DIM      = "#333333"
LABEL    = "#1a1a1a"
BG       = "white"

# Shared isometric projection angle (one angle for the whole view family)
ISO = math.radians(28.0)
_COS, _SIN = math.cos(ISO), math.sin(ISO)
ISO_DEG = math.degrees(ISO)


def project(x, y, z):
    """Project a 3D point to 2D screen coords (axonometric)."""
    return (x - y) * _COS, (x + y) * _SIN + z


# Short alias used in template modules
P = project


def _depth(pts):
    """Painter's-algorithm sort key: larger = farther back (draw first)."""
    return sum(x + y for (x, y, _z) in pts) / len(pts) - \
           sum(z for (_x, _y, z) in pts) / len(pts) * 0.01


def fig_ax(w=9.5, h=8.5):
    """Standard square-aspect, axis-off figure on a white background."""
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_aspect("equal")
    ax.axis("off")
    fig.patch.set_facecolor(BG)
    return fig, ax


def face(ax, pts3d, fc, ec=OUTLINE, lw=1.3, z=2, alpha=1.0):
    """Draw one quad/poly face from a list of 3D points."""
    xy = [project(*pt) for pt in pts3d]
    ax.add_patch(mpatches.Polygon(xy, closed=True, fc=fc, ec=ec,
                                  lw=lw, zorder=z, alpha=alpha, joinstyle="round"))


def box(ax, x0, y0, z0, dx, dy, dz, top=FACE_TOP, left=FACE_L,
        right=FACE_R, lw=1.3, zbase=2):
    """Draw a 3D rectangular box (only the visible faces) with depth ordering."""
    x1, y1, z1 = x0 + dx, y0 + dy, z0 + dz
    faces = [
        ([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], top),    # top
        ([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], left),   # front (-y)
        ([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], right),  # right (+x)
        ([(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)], right),  # left (-x)
        ([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], left),   # back (+y)
    ]
    faces.sort(key=lambda f: _depth(f[0]), reverse=True)
    for pts, fc in faces:
        face(ax, pts, fc, lw=lw, z=zbase + (1 if fc is top else 0))


def ring_on_face(ax, xc, zc, r, y=0.0, fc=VOID, ec=OUTLINE, lw=1.6, z=8,
                 hoop=False):
    """A circular opening drawn as the TRUE projection of a circle on a constant-y
    face (reads round, not a flat oval). Optionally adds a concentric rebar hoop."""
    steps = [j * math.pi / 24 for j in range(48)]
    pts = [project(xc + r * math.cos(a), y, zc + r * math.sin(a)) for a in steps]
    ax.add_patch(mpatches.Polygon(pts, closed=True, fc=fc, ec=ec, lw=lw, zorder=z))
    if hoop:
        hp = [project(xc + (r + 0.07) * math.cos(a), y, zc + (r + 0.07) * math.sin(a))
              for a in steps]
        ax.add_patch(mpatches.Polygon(hp, closed=True, fill=False,
                                      ec=REBAR, lw=0.9, zorder=z + 1))


_RING = [2 * math.pi * k / 48 for k in range(48)]


def _add3(*vs):
    return tuple(sum(c) for c in zip(*vs))


def pipe_opening(ax, center, u, v, into, r, t, clip_face,
                 chamber="#6f6f6f", wall="#a8a8a8"):
    """Circular pipe penetration through a wall, CLIPPED to that wall's face so it
    can never spill onto adjacent faces. Drawn as a concrete cut edge (the wall-
    thickness crescent) around a dark recessed bore into the hollow interior.

    center : 3D centre of the hole on the OUTER face
    u, v   : in-plane unit axes of the circle      into : unit vector into the wall
    r : pipe radius (ft)   t : wall thickness (ft)  clip_face : 3D pts of the wall face
    """
    clip2 = [project(*p) for p in clip_face]
    clip = mpatches.Polygon(clip2, closed=True, transform=ax.transData,
                            fc="none", ec="none", zorder=0)
    ax.add_patch(clip)
    near3 = [_add3(center, tuple(r * math.cos(a) * ui for ui in u),
                  tuple(r * math.sin(a) * vi for vi in v)) for a in _RING]
    off = tuple(t * c for c in into)
    near2 = [project(*p) for p in near3]
    far2 = [project(*_add3(p, off)) for p in near3]

    def _cl(patch):
        ax.add_patch(patch)
        patch.set_clip_path(clip)

    _cl(mpatches.Polygon(near2, closed=True, fc=wall, ec="none", zorder=6))
    _cl(mpatches.Polygon(far2, closed=True, fc=chamber, ec="none", zorder=7))
    _cl(mpatches.Polygon(far2, closed=True, fill=False, ec="#555", lw=0.8, zorder=8))
    _cl(mpatches.Polygon(near2, closed=True, fill=False, ec=OUTLINE, lw=1.7, zorder=8))


# Dimensions/callouts always render above the geometry (faces use zorder <= ~12).
_DIM_Z = 20


def dim_line(ax, p0, p1, label, off=(0, 0), fs=9, color=DIM, zorder=_DIM_Z):
    """Dimension arrow between two already-projected 2D points, with a boxed label."""
    (x0, y0), (x1, y1) = p0, p1
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0), zorder=zorder,
                arrowprops=dict(arrowstyle="<->", color=color, lw=1.0,
                                mutation_scale=10, shrinkA=0, shrinkB=0))
    mx, my = (x0 + x1) / 2 + off[0], (y0 + y1) / 2 + off[1]
    ax.text(mx, my, label, ha="center", va="center", fontsize=fs, zorder=zorder + 1,
            color=LABEL, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.92))


def leader(ax, xy, xytext, text, fs=8, ha="left", zorder=_DIM_Z):
    """Boxed leader-line callout (arrow from text to a point)."""
    ax.annotate(text, xy=xy, xytext=xytext, fontsize=fs, color=LABEL, zorder=zorder,
                fontweight="bold", ha=ha, va="center",
                arrowprops=dict(arrowstyle="->", color=DIM, lw=0.7),
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec=DIM, lw=0.5))


def title(ax, text):
    ax.text(0.5, 0.99, text, transform=ax.transAxes, ha="center", va="top",
            fontsize=11, color="#111", fontweight="bold")


def finish(ax, title_text=None, margin=0.20, pad_right=1.6):
    """Common end-of-draw: optional title, autoscale, margins, right-edge pad so
    dimension text living outside the data limits isn't clipped."""
    if title_text:
        title(ax, title_text)
    ax.autoscale_view()
    ax.margins(margin)
    if pad_right:
        x0, x1 = ax.get_xlim()
        ax.set_xlim(x0, x1 + pad_right)


def shade(hexc, k):
    """Scale a hex colour toward black (k<1) or white (k>1)."""
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    if k <= 1:
        r, g, b = r * k, g * k, b * k
    else:
        r, g, b = (c + (255 - c) * (k - 1) for c in (r, g, b))
    return "#%02x%02x%02x" % (max(0, min(255, int(r))), max(0, min(255, int(g))),
                              max(0, min(255, int(b))))


_TUBE = [2 * math.pi * k / 96 for k in range(97)]


def pipe_stub(ax, centre, axis, u, v, r, length, z=8,
              body="#b9b6b1", bore="#3d3d3d"):
    """A pipe standing proud of a wall: shaded barrel plus the open bore.

    Reads as a real stub where a flat ellipse on the face reads as a smudge.
    centre : 3D point on the wall face   axis : unit vector out of the wall
    u, v   : in-plane unit axes of the circle
    """
    def ring(c, rad):
        return [tuple(c[i] + rad * math.cos(a) * u[i] + rad * math.sin(a) * v[i]
                      for i in range(3)) for a in _TUBE]

    tip = tuple(centre[i] + axis[i] * length for i in range(3))
    near, far = ring(centre, r), ring(tip, r)
    for k in range(len(_TUBE) - 1):
        lit = 0.62 + 0.38 * max(0.0, math.cos(_TUBE[k] - math.radians(215)))
        c = shade(body, lit)
        quad = [near[k], near[k + 1], far[k + 1], far[k]]
        ax.add_patch(mpatches.Polygon([project(*p) for p in quad], closed=True,
                                      fc=c, ec=c, lw=0.6, zorder=z))
    ax.add_patch(mpatches.Polygon([project(*p) for p in far], closed=True,
                                  fc=body, ec=OUTLINE, lw=1.1, zorder=z + 1))
    inner = [tuple(tip[i] + (r * 0.80) * math.cos(a) * u[i]
                   + (r * 0.80) * math.sin(a) * v[i] for i in range(3))
             for a in _TUBE]
    ax.add_patch(mpatches.Polygon([project(*p) for p in inner], closed=True,
                                  fc=bore, ec="#222", lw=0.8, zorder=z + 2))


def contact_shadow(ax, x0, y0, x1, y1, z=1, pad=0.18, alpha=0.10):
    """Soft ground shadow so a unit sits on something instead of floating."""
    pts = [(x0 - pad, y0 - pad, 0), (x1 + pad, y0 - pad, 0),
           (x1 + pad, y1 + pad, 0), (x0 - pad, y1 + pad, 0)]
    ax.add_patch(mpatches.Polygon([project(*p) for p in pts], closed=True,
                                  fc="#000000", ec="none", alpha=alpha, zorder=z))


def zone3(ax, name: str, x: float, y: float, z: float) -> None:
    """Register a bar-tag zone at a 3D point in the iso frame.

    Same named-point mechanism the flat views use (diagram_gen.zone), projected
    first so the anchor tracks the geometry rather than a hand-placed pixel.
    Imported late: diagram_gen pulls in iso_dispatch, which pulls in this file.
    """
    from web import diagram_gen
    sx, sy = project(x, y, z)
    diagram_gen.zone(ax, name, sx, sy)


def to_png(fig) -> bytes:
    # Harvest any zones this view registered before the figure is closed, using
    # the same tight-bbox correction the flat views get.
    try:
        from web import diagram_gen
        diagram_gen._collect_zones(fig)
    except Exception:
        pass                      # an iso without zones still renders fine
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor=BG)
    plt.close(fig)
    buf.seek(0)
    return buf.read()


# -- value formatters (ft-in) --------------------------------------------------
def ft(val_ft: float) -> str:
    """Feet (float) -> e.g. 6'-2\"  /  8\"  /  5'-0\"."""
    total_in = round(val_ft * 12)
    f, inch = divmod(total_in, 12)
    if f and inch:
        return f"{f}'-{inch}\""
    if f:
        return f"{f}'-0\""
    return f"{inch}\""


def inch(val_ft: float) -> str:
    """Feet (float) -> inches string, e.g. 0.79 -> 9\"."""
    return f"{round(val_ft * 12)}\""


def inch_in(val_in: float) -> str:
    """Inches (float) -> inches string with halves, e.g. 9.5 -> 9 1/2\"."""
    whole = int(val_in)
    frac = val_in - whole
    eighths = round(frac * 8)
    fmap = {0: "", 1: " 1/8", 2: " 1/4", 3: " 3/8", 4: " 1/2",
            5: " 5/8", 6: " 3/4", 7: " 7/8", 8: ""}
    if eighths == 8:
        whole += 1
        eighths = 0
    return f"{whole}{fmap[eighths]}\""
