"""
l_headwall_iso.py -- Isometric (3D-fold) schematic of the Caltrans D89 "L" headwall.

Complements the flat ELEVATION + PLAN in diagram_gen._diag_l_headwall() by showing
the geometry the origami model conveys: an L-shaped footing with two wall faces
(L1 front face + L2 side wing) meeting at a 90 deg inside corner.

Pure-2D matplotlib using an axonometric projection (painter's algorithm for depth),
so it keeps the same clean B&W engineering look as the rest of diagram_gen.py.

Wiring plan (NOT wired in yet — gallery is staged under static/diagrams/l_headwall_views/):
    One shared renderer for BOTH templates.
    * "L Headwall"        -> switches on the live L2 value (L2 = 0 renders straight).
    * "Straight Headwall" -> calls the same function forcing L2 = 0.
    L2 <= 0.05 already auto-drops the wing + 90 deg corner tag and retitles
    "STRAIGHT HEADWALL", so no separate straight-specific drawing code is needed.

Axes:
    x -> along the L1 front face (pipe-opening side)
    y -> along the L2 side wing (into the page)
    z -> vertical (footing thickness F below 0; wall height H above)
"""

from __future__ import annotations

import math
import os
import sys

# Allow running as a script (python3 web/l_headwall_iso.py) as well as being
# imported by the app (from web.l_headwall_iso import ...): ensure repo root is
# on sys.path so the `web` package resolves either way.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt

# Shared isometric engine (projection, box/face drawing, dims, formatters).
from web.iso_common import (
    CONCRETE as _CONCRETE, FOOTING as _FOOTING, FACE_TOP as _FACE_TOP,
    FACE_L as _FACE_L, FACE_R as _FACE_R, REBAR as _REBAR, OUTLINE as _OUTLINE,
    DIM as _DIM, LABEL as _LABEL, BG as _BG, ISO as _ISO,
    project as _p, box as _box, face as _face, dim_line as _dim_line,
    to_png as _to_png, ft as _ft, inch as _in,
    contact_shadow as _shadow, zone3 as _zone3,
)

_COS, _SIN = math.cos(_ISO), math.sin(_ISO)


def l_headwall_iso(L1=8.0, L2=4.0, H=5.0, T=0.83, F=1.0,
                   pipe_qty=2, pipe_od_ft=2.0, case="D89A",
                   title=True) -> bytes:
    """
    Isometric of the L headwall.

    L1  front-face width (ft)        L2  side-wing width (ft)
    H   wall height above footing    T   wall thickness (ft)
    F   footing thickness (ft)       pipe_qty / pipe_od_ft  pipes through L1 face
    """
    fig, ax = plt.subplots(figsize=(9.5, 8.5))
    ax.set_aspect("equal")
    ax.axis("off")
    fig.patch.set_facecolor(_BG)

    foot_over = 0.6        # footing oversail beyond wall faces
    _shadow(ax, -foot_over, -foot_over, L1 + foot_over, max(T, L2) + foot_over)
    # ── Footing: an L-shaped slab (drawn as two overlapping boxes) ──────────
    # Arm under L1 (runs along x)
    _box(ax, -foot_over, -foot_over, -F,
         L1 + 2 * foot_over, T + 2 * foot_over, F,
         top=_FOOTING, left="#c9c6c0", right="#b5b2ac", lw=1.4, zbase=1)
    if L2 > 0.05:
        # Arm under L2 (runs along y) — overlaps the corner
        _box(ax, -foot_over, -foot_over, -F,
             T + 2 * foot_over, L2 + 2 * foot_over, F,
             top=_FOOTING, left="#c9c6c0", right="#b5b2ac", lw=1.4, zbase=1)

    # ── Walls: L1 front face + L2 side wing, sharing the corner ─────────────
    # L1 wall runs along x at y in [0, T]
    _box(ax, 0, 0, 0, L1, T, H,
         top=_FACE_TOP, left=_CONCRETE, right=_FACE_R, lw=1.6, zbase=4)
    if L2 > 0.05:
        # L2 wing runs along y at x in [0, T]
        _box(ax, 0, 0, 0, T, L2, H,
             top=_FACE_TOP, left=_CONCRETE, right=_FACE_R, lw=1.6, zbase=4)

    # ── Bar-tag zones ────────────────────────────────────────────────────────
    # The two stem faces and the footing halves, plus the per-leg names the
    # L headwall uses (the straight headwall has L2 = 0 and simply never asks
    # for the leg-2 pair).
    _zone3(ax, "stem_face_air",   L1 * 0.55, 0.0, H * 0.55)
    _zone3(ax, "stem_face_earth", L1 * 0.55, T, H * 0.55)
    _zone3(ax, "stem_top",        L1 * 0.30, T * 0.5, H)
    _zone3(ax, "wall_face",       L1 * 0.78, 0.0, H * 0.35)
    _zone3(ax, "stem_base",       L1 * 0.22, 0.0, H * 0.06)
    _zone3(ax, "footing_toe",     L1 * 0.5, -foot_over * 0.6, -F * 0.5)
    _zone3(ax, "footing_heel",    L1 * 0.5, T + foot_over * 0.6, -F * 0.5)
    _zone3(ax, "floor",           L1 * 0.5, T * 0.5, -F * 0.5)
    _zone3(ax, "wall_leg_1",      L1 * 0.68, 0.0, H * 0.45)
    _zone3(ax, "wall_leg_1_top",  L1 * 0.68, T * 0.5, H)
    if L2 > 0.05:
        _zone3(ax, "corner_inside",   T, T, H * 0.55)
        _zone3(ax, "wall_leg_2",      0.0, L2 * 0.62, H * 0.45)
        _zone3(ax, "wall_leg_2_top",  T * 0.5, L2 * 0.62, H)

    # ── Pipe openings through the L1 front face (-y face) ───────────────────
    # Drawn as the true projection of a circle on the face: project the circle's
    # points directly so each opening reads round (not a flat/squeezed oval),
    # marching evenly up the wall rake.
    if pipe_qty > 0:
        # even spacing with clear margins so openings never touch each other/ends
        pitch = L1 / (pipe_qty + 1)
        od = min(pipe_od_ft, H * 0.55, pitch * 0.80)
        r = od / 2.0
        pcz = H * 0.46                       # invert/center height on the face
        steps = [j * math.pi / 24 for j in range(48)]
        for i in range(pipe_qty):
            xc = L1 * (i + 1) / (pipe_qty + 1)
            ring = [_p(xc + r * math.cos(a), 0, pcz + r * math.sin(a)) for a in steps]
            ax.add_patch(mpatches.Polygon(ring, closed=True, fc="white",
                                          ec=_OUTLINE, lw=1.6, zorder=8))
            # pipe hoop hint (EF), concentric
            hoop = [_p(xc + (r + 0.07) * math.cos(a), 0, pcz + (r + 0.07) * math.sin(a))
                    for a in steps]
            ax.add_patch(mpatches.Polygon(hoop, closed=True, fill=False,
                                          ec=_REBAR, lw=0.9, zorder=9))

    # ── Inside-corner emphasis line (the 90 deg fold) — only when a wing exists
    cx1, cy1 = _p(T, T, H)
    if L2 > 0.05:
        cx0, cy0 = _p(T, T, 0)
        ax.plot([cx0, cx1], [cy0, cy1], color=_OUTLINE, lw=1.4, ls="-", zorder=7)

    # ════════════════════════ DIMENSIONS ════════════════════════════════════
    # Reference the front-right corner of the wall and place the height dims
    # well clear of all geometry (footing oversails to the right in screen-x).
    fbr = _p(L1, 0, 0)            # front-bottom-right of wall
    ftr = _p(L1, 0, H)           # front-top-right of wall
    foot_r = _p(L1 + foot_over, -foot_over, -F)[0]  # rightmost footing corner
    dim_x = foot_r + 0.9

    # H — vertical, clear to the right
    ax.plot([fbr[0], dim_x], [fbr[1], fbr[1]], color=_DIM, lw=0.4, zorder=3)
    ax.plot([ftr[0], dim_x], [ftr[1], ftr[1]], color=_DIM, lw=0.4, zorder=3)
    _dim_line(ax, (dim_x, fbr[1]), (dim_x, ftr[1]),
              f"H = {_ft(H)}", off=(0.62, 0), fs=9)

    # F — footing thickness, below the H dim
    fb = _p(L1 + foot_over, -foot_over, -F); ft2 = _p(L1 + foot_over, -foot_over, 0)
    ax.plot([fb[0], dim_x], [fb[1], fb[1]], color=_DIM, lw=0.4, zorder=3)
    _dim_line(ax, (dim_x, fb[1]), (dim_x, ft2[1]),
              f"F = {_ft(F)}", off=(0.58, 0), fs=7.5)

    # L1 — along the front top edge (lifted clear of the back-top edge)
    a = _p(0, 0, H); b = _p(L1, 0, H)
    LD = 1.05
    _dim_line(ax, (a[0], a[1] + LD), (b[0], b[1] + LD),
              f"L1 = {_ft(L1)}", off=(0, 0.30), fs=9)
    for (sx, sy) in [a, b]:
        ax.plot([sx, sx], [sy, sy + LD], color=_DIM, lw=0.4, zorder=3)

    # L2 — along the wing top edge
    if L2 > 0.05:
        c = _p(0, 0, H); d = _p(0, L2, H)
        _dim_line(ax, (c[0] - 0.55, c[1] + 0.30), (d[0] - 0.55, d[1] + 0.30),
                  f"L2\n{_ft(L2)}", off=(-0.30, 0.18), fs=9)

    # T — wall thickness callout on top of L1 wall
    t0 = _p(L1 * 0.5, 0, H); t1 = _p(L1 * 0.5, T, H)
    ax.annotate(f"T = {_in(T)}", xy=((t0[0] + t1[0]) / 2, (t0[1] + t1[1]) / 2),
                xytext=(t0[0] + 1.4, t0[1] + 1.0), fontsize=8,
                color=_LABEL, fontweight="bold", ha="left",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.7),
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec=_DIM, lw=0.5))

    # ── Face labels (lifted near the top so it never sits on a pipe) ────────
    face_label = "L1 FRONT FACE\n(pipe openings)" if pipe_qty > 0 else "L1 FRONT FACE"
    flx, fly = _p(L1 * 0.5, 0, H * 0.78)
    ax.text(flx, fly, face_label, ha="center", va="center",
            fontsize=7.5, color="#444", style="italic", zorder=10,
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.8))
    if L2 > 0.05:
        wlx, wly = _p(T, L2 * 0.6, H * 0.5)
        ax.text(wlx, wly, "L2\nSIDE\nWING", ha="center", va="center",
                fontsize=7.5, color="#444", style="italic", zorder=10,
                bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.8))

    # 90 deg corner tag — only when a wing exists
    if L2 > 0.05:
        ax.annotate("90° inside corner", xy=(cx1, cy1),
                    xytext=(cx1 - 0.4, cy1 + 1.4), fontsize=7.5, color=_LABEL,
                    ha="center", va="bottom",
                    arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.7))

    if title:
        kind = '"L" HEADWALL' if L2 > 0.05 else "STRAIGHT HEADWALL"
        ax.text(0.5, 0.99, f"{kind}  ISOMETRIC  ({case})",
                transform=ax.transAxes, ha="center", va="top",
                fontsize=11, color="#111", fontweight="bold")

    ax.autoscale_view()
    ax.margins(0.20)
    # Pad the right edge so the H/F dimension text isn't clipped (text lives
    # outside the data limits, which autoscale ignores).
    x0, x1 = ax.get_xlim()
    ax.set_xlim(x0, x1 + 1.6)
    return _to_png(fig)


# -- Saved view gallery --------------------------------------------------------
# The two view TYPES the user wants kept, each across pipe counts:
#   * "L"      — L-shaped headwall WITH the L2 side wing
#   * straight — single front face, L2 = 0 (no wing)
# Regenerate the whole set with:  python3 web/l_headwall_iso.py
GALLERY_VIEWS = [
    # L-shaped (with L2 wing)
    ("l_iso_L_0pipe.png",  dict(L1=8.0,  L2=4.0, H=5.0, pipe_qty=0, case="D89A")),
    ("l_iso_L_1pipe.png",  dict(L1=8.0,  L2=4.0, H=5.0, pipe_qty=1, pipe_od_ft=2.5, case="D89A")),
    ("l_iso_L_2pipe.png",  dict(L1=8.0,  L2=4.0, H=5.0, pipe_qty=2, pipe_od_ft=2.0, case="D89A")),
    ("l_iso_L_3pipe.png",  dict(L1=10.0, L2=4.0, H=6.0, pipe_qty=3, pipe_od_ft=2.5, case="D89A")),
    ("l_iso_L_4pipe.png",  dict(L1=12.0, L2=5.0, H=6.0, pipe_qty=4, pipe_od_ft=2.5, case="D89A")),
    # Straight (no wing, L2 = 0)
    ("l_iso_straight_0pipe.png", dict(L1=8.0,  L2=0.0, H=5.0, pipe_qty=0, case="D89A")),
    ("l_iso_straight_1pipe.png", dict(L1=8.0,  L2=0.0, H=5.0, pipe_qty=1, pipe_od_ft=2.5, case="D89A")),
    ("l_iso_straight_2pipe.png", dict(L1=8.0,  L2=0.0, H=5.0, pipe_qty=2, pipe_od_ft=2.0, case="D89A")),
    ("l_iso_straight_3pipe.png", dict(L1=10.0, L2=0.0, H=6.0, pipe_qty=3, pipe_od_ft=2.5, case="D89A")),
    ("l_iso_straight_4pipe.png", dict(L1=12.0, L2=0.0, H=6.0, pipe_qty=4, pipe_od_ft=2.5, case="D89A")),
]


def save_gallery(out_dir: str) -> list[str]:
    """Render every GALLERY_VIEWS entry into out_dir; return the paths written."""
    import os
    os.makedirs(out_dir, exist_ok=True)
    written = []
    for fname, kw in GALLERY_VIEWS:
        png = l_headwall_iso(**kw)
        path = os.path.join(out_dir, fname)
        with open(path, "wb") as f:
            f.write(png)
        written.append(path)
        print(f"wrote {path}  ({len(png)} bytes)")
    return written


if __name__ == "__main__":
    import os
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..",
                                        "static", "diagrams"))
    save_gallery(os.path.join(base, "l_headwall_views"))
