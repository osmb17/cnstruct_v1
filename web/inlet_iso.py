"""
inlet_iso.py -- Isometric ("3D-fold") view of Caltrans G-type drainage inlets (G1/G2).

A catch-basin box: solid concrete walls with a GRATE over the top opening (Type 24 /
Type 18) and an optional outlet pipe through a wall. The G2 EXPANDED inlet adds a
deeper "expansion room" on the back (Y_expanded > Y) — drawn as a stepped plan.

Built on the shared engine in web/iso_common.py. NOT wired into the app yet —
gallery staged under static/diagrams/g2_inlet_views/.

Axes:
    x -> exterior width X      y -> exterior depth Y (into page)
    z -> vertical (floor at 0, grate/top at H)
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import matplotlib.patches as mpatches

from web.iso_common import (
    CONCRETE, FACE_TOP, FACE_R, OUTLINE, DIM,
    P, fig_ax, face, box, dim_line, leader, finish, to_png, ft, inch_in, pipe_opening,
)


def _grate(ax, tx0, tx1, ty0, ty1, ztop, dd=0.5, run=0.55, gtype="Type 24"):
    """Gutter-depression top with the grid grate at the bottom. Per D72B the top
    slopes DOWN into the grate ("variable gutter flowline depression, same slope
    as gutter") — drawn as a representative shallow funnel: a wider top opening at
    z=ztop sloping down to the recessed grate panel at z=ztop-dd.

    tx0..ty1 : the depression's TOP opening rectangle (frame inner edge)
    dd : depression depth   run : horizontal slope run to the grate
    """
    gz = ztop - dd
    gx0, gx1, gy0, gy1 = tx0 + run, tx1 - run, ty0 + run, ty1 - run
    top = [(tx0, ty0, ztop), (tx1, ty0, ztop), (tx1, ty1, ztop), (tx0, ty1, ztop)]
    clip = mpatches.Polygon([P(*p) for p in top], closed=True,
                            transform=ax.transData, fc="none", ec="none", zorder=0)
    ax.add_patch(clip)

    def cl(patch):
        ax.add_patch(patch)
        patch.set_clip_path(clip)

    # four sloped depression faces (top opening edge -> grate edge), shaded by side
    slopes = [
        ([(tx0, ty0, ztop), (tx1, ty0, ztop), (gx1, gy0, gz), (gx0, gy0, gz)], "#d8d8d8"),  # front
        ([(tx1, ty0, ztop), (tx1, ty1, ztop), (gx1, gy1, gz), (gx1, gy0, gz)], "#bcbcbc"),  # right
        ([(tx0, ty1, ztop), (tx1, ty1, ztop), (gx1, gy1, gz), (gx0, gy1, gz)], "#cccccc"),  # back
        ([(tx0, ty0, ztop), (tx0, ty1, ztop), (gx0, gy1, gz), (gx0, gy0, gz)], "#c4c4c4"),  # left
    ]
    slopes.sort(key=lambda s: sum(a + b for a, b, _c in s[0]), reverse=True)
    for pts, fc in slopes:
        cl(mpatches.Polygon([P(*p) for p in pts], closed=True, fc=fc,
                            ec="#8c8c8c", lw=0.4, zorder=6))

    # dark grate panel + cross-bar grid at the bottom of the depression
    grate = [(gx0, gy0, gz), (gx1, gy0, gz), (gx1, gy1, gz), (gx0, gy1, gz)]
    cl(mpatches.Polygon([P(*p) for p in grate], closed=True, fc="#3d3d3d",
                        ec="none", zorder=7))
    nx = max(4, int((gx1 - gx0) / 0.38))
    ny = max(4, int((gy1 - gy0) / 0.38))
    for i in range(1, nx):
        xi = gx0 + (gx1 - gx0) * i / nx
        a, b = P(xi, gy0, gz), P(xi, gy1, gz)
        ln = ax.plot([a[0], b[0]], [a[1], b[1]], color="#9c9c9c", lw=1.0, zorder=9)[0]
        ln.set_clip_path(clip)
    for j in range(1, ny):
        yj = gy0 + (gy1 - gy0) * j / ny
        a, b = P(gx0, yj, gz), P(gx1, yj, gz)
        ln = ax.plot([a[0], b[0]], [a[1], b[1]], color="#9c9c9c", lw=1.0, zorder=9)[0]
        ln.set_clip_path(clip)
    # outlines: top opening (frame edge) + grate edge
    ax.add_patch(mpatches.Polygon([P(*p) for p in top], closed=True, fill=False,
                                  ec=OUTLINE, lw=1.7, zorder=10))
    ax.add_patch(mpatches.Polygon([P(*p) for p in grate], closed=True, fill=False,
                                  ec="#555", lw=0.9, zorder=10))


def g2_inlet_iso(x_ft=5.667, y_ft=5.667, h_ft=5.0, t_in=9, grate_type="Type 24",
                 y_expanded_ft=None, outlet_in=18, plan="D73A", title=True) -> bytes:
    """
    Isometric of a G2 inlet (catch basin).

    x_ft/y_ft  exterior plan (ft)     h_ft  wall height (ft)   t_in  wall thickness
    grate_type  Type 24 / Type 18     y_expanded_ft  expansion-room depth (None = plain)
    outlet_in   outlet pipe dia (in), through the front wall (None = no pipe)
    """
    X, H = x_ft, h_ft
    T = t_in / 12.0
    Ymain = y_ft
    Yexp = y_expanded_ft if (y_expanded_ft and y_expanded_ft > y_ft + 0.05) else None
    Y = Yexp if Yexp else Ymain                      # overall outer depth

    fig, ax = fig_ax(10.0, 9.0)

    # ── Solid box. Expanded inlet = main box (full X) + a deeper expansion room
    #    on the back-left portion, drawn as a second box (stepped plan). ────────
    fm = 0.35                                        # frame border around the grate
    # ONE solid box of the full (expanded) depth — the expanded inlet is a single
    # longer box, NOT a stepped shape. The grate sits over the main-box footprint
    # (front Ymain); the back portion (Ymain..Yexp) is the open expansion room.
    box(ax, 0, 0, 0, X, Y, H, top=FACE_TOP, left=CONCRETE, right=FACE_R,
        lw=1.7, zbase=2)
    if Yexp:
        _grate(ax, T + fm, X - T - fm, T + fm, Ymain - T - fm, H, gtype=grate_type)
        # score line marking the main-box / expansion-room boundary on the top
        a, b = P(0, Ymain, H), P(X, Ymain, H)
        ax.plot([a[0], b[0]], [a[1], b[1]], color="#9a9a9a", lw=0.7,
                ls=(0, (5, 4)), zorder=5)
    else:
        _grate(ax, T + fm, X - T - fm, T + fm, Y - T - fm, H, gtype=grate_type)

    # ── "Custom holes": large outlet pipes LOW on the walls (front + left) ───
    if outlet_in:
        r = min(outlet_in / 24.0, X * 0.30, H * 0.32)
        zc = max(r + 0.4, H * 0.30)                  # low on the wall, near invert
        front_face = [(0, 0, 0), (X, 0, 0), (X, 0, H), (0, 0, H)]
        left_face = [(0, 0, 0), (0, Y, 0), (0, Y, H), (0, 0, H)]
        pipe_opening(ax, (X * 0.5, 0.0, zc), (1, 0, 0), (0, 0, 1), (0, 1, 0),
                     r, T, front_face)
        pipe_opening(ax, (0.0, Y * 0.5, zc), (0, 1, 0), (0, 0, 1), (1, 0, 0),
                     r, T, left_face)

    # ════════════════ DIMENSIONS (placed to avoid crossing faces/pipes) ═════
    inX, inY = X - 2 * T, Y - 2 * T              # inside (clear) dimensions
    # X — exterior (full) + inside (clear) stacked at the front-bottom
    a, b = P(0, 0, 0), P(X, 0, 0)
    for (sx, sy) in (a, b):
        ax.plot([sx, sx], [sy, sy - 1.45], color=DIM, lw=0.4, zorder=3)
    dim_line(ax, (a[0], a[1] - 1.45), (b[0], b[1] - 1.45), f"X = {ft(X)}",
             off=(0, -0.32), fs=9)
    ai, bi = P(T, 0, 0), P(X - T, 0, 0)
    for (sx, sy) in (ai, bi):
        ax.plot([sx, sx], [sy, sy - 0.65], color=DIM, lw=0.4, zorder=3)
    dim_line(ax, (ai[0], ai[1] - 0.65), (bi[0], bi[1] - 0.65),
             f"inside {ft(inX)}", off=(0, -0.26), fs=7)
    # Y — exterior + inside on the LEFT-bottom receding edge (balances H)
    c, d = P(0, 0, 0), P(0, Y, 0)
    oyx, oyy = -1.5, -0.95
    for pt in (c, d):
        ax.plot([pt[0], pt[0] + oyx], [pt[1], pt[1] + oyy], color=DIM, lw=0.4, zorder=3)
    ylbl = f"Y = {ft(Ymain)}" + (f" / Yexp = {ft(Yexp)}" if Yexp else "")
    dim_line(ax, (c[0] + oyx, c[1] + oyy), (d[0] + oyx, d[1] + oyy), ylbl,
             off=(-0.5, -0.18), fs=8)
    ci, di = P(0, T, 0), P(0, Y - T, 0)
    iyx, iyy = -0.7, -0.45
    for pt in (ci, di):
        ax.plot([pt[0], pt[0] + iyx], [pt[1], pt[1] + iyy], color=DIM, lw=0.4, zorder=3)
    dim_line(ax, (ci[0] + iyx, ci[1] + iyy), (di[0] + iyx, di[1] + iyy),
             f"inside {ft(inY)}", off=(-0.42, -0.14), fs=7)
    # H — far right, pushed clear of the Y dimension
    hx = P(X, 0, 0)[0] + 2.7
    h0, h1 = P(X, 0, 0), P(X, 0, H)
    for pt in (h0, h1):
        ax.plot([pt[0], hx], [pt[1], pt[1]], color=DIM, lw=0.4, zorder=3)
    dim_line(ax, (hx, h0[1]), (hx, h1[1]), f"H = {ft(H)}", off=(0.62, 0), fs=9)

    # ── Callouts: short leaders, each kept on its own side ─────────────────
    # GRATE — straight up from the grate
    pg = P(X * 0.5, Ymain * 0.5, H)
    leader(ax, xy=pg, xytext=(pg[0] - 0.3, pg[1] + 1.5), text=f"GRATE {grate_type}",
           ha="center")
    # T — short leader to the right wall (upper area), label on the right
    pt_t = P(X, Y * 0.32, H * 0.82)
    leader(ax, xy=pt_t, xytext=(pt_t[0] + 1.5, pt_t[1] + 0.5), text=f"T = {inch_in(t_in)}")
    # PIPE — leader from the FRONT opening out to the open lower-right gap
    # (clear of the wall face, between the front-right corner and the H dimension)
    if outlet_in:
        pf = P(X * 0.5, 0, zc)
        leader(ax, xy=pf, xytext=(P(X, 0, 0)[0] + 0.6, pf[1] - 1.7),
               text=f'PIPE {outlet_in}" (typ)', ha="left")

    kind = "G2 EXPANDED INLET" if Yexp else "G2 INLET"
    if title:
        finish(ax, f"{kind} — ISOMETRIC  ({plan})")
    else:
        finish(ax, None)
    return to_png(fig)


# -- Saved view gallery --------------------------------------------------------
GALLERY_VIEWS = [
    ("g2_inlet_basic.png",    dict(x_ft=5.667, y_ft=5.667, h_ft=5.0, t_in=9,
                                   grate_type="Type 24", outlet_in=18, plan="D74")),
    ("g2_inlet_type18.png",   dict(x_ft=4.5, y_ft=5.667, h_ft=4.0, t_in=9,
                                   grate_type="Type 18", outlet_in=18, plan="D74")),
    ("g2_inlet_tall.png",     dict(x_ft=5.667, y_ft=5.667, h_ft=8.0, t_in=11,
                                   grate_type="Type 24", outlet_in=24, plan="D74")),
    ("g2_expanded.png",       dict(x_ft=5.667, y_ft=5.667, h_ft=5.0, t_in=9,
                                   grate_type="Type 24", y_expanded_ft=8.0,
                                   outlet_in=18, plan="D73A")),
]


def save_gallery(out_dir: str) -> list[str]:
    os.makedirs(out_dir, exist_ok=True)
    written = []
    for fname, kw in GALLERY_VIEWS:
        png = g2_inlet_iso(**kw)
        path = os.path.join(out_dir, fname)
        with open(path, "wb") as f:
            f.write(png)
        written.append(path)
        print(f"wrote {path}  ({len(png)} bytes)")
    return written


if __name__ == "__main__":
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..",
                                        "static", "diagrams"))
    save_gallery(os.path.join(base, "g2_inlet_views"))
