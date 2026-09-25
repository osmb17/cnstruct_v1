"""
inlet_iso.py -- Isometric ("3D-fold") view of Caltrans G-type drainage inlets (G1/G2).

A catch-basin box: solid concrete walls with a GRATE over the top opening (Type 24 /
Type 18) and an optional outlet pipe through a wall. The G2 EXPANDED inlet is a
single longer body (X by Y_expanded, full height) with the grate CENTERED in the
expanded Y (per D72B: E = Y_exp/2 - 18"(grate half) - 5"(clr)).

Built on the shared engine in web/iso_common.py. NOT wired into the app yet —
gallery staged under static/diagrams/g2_inlet_views/.

Axes:
    x -> exterior width X      y -> exterior depth Y (into page)
    z -> vertical (floor at 0, grate/top at H)
"""

from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import matplotlib.patches as mpatches

from web.iso_common import (
    CONCRETE, FACE_TOP, FACE_L, FACE_R, OUTLINE, DIM, REBAR, VOID,
    P, fig_ax, face, box, dim_line, leader, finish, to_png, inch_in,
    pipe_opening, zone3,
)


# ── Finished-product helpers ─────────────────────────────────────────────────
# This view is the UNIT as it looks cast, the way a precast catalogue shows it:
# solid concrete, the grate seated in its frame, pipe stubs standing proud of
# the walls. Not a cage view -- the flat sections carry the steel.

def _shade(hexc, k):
    """Scale a hex colour toward black (k<1) or white (k>1)."""
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    if k <= 1:
        r, g, b = r * k, g * k, b * k
    else:
        r, g, b = (c + (255 - c) * (k - 1) for c in (r, g, b))
    return "#%02x%02x%02x" % (max(0, min(255, int(r))), max(0, min(255, int(g))),
                              max(0, min(255, int(b))))


_TUBE = [2 * math.pi * k / 96 for k in range(97)]   # fine enough not to band


def _pipe_stub(ax, centre, axis, u, v, r, length, z=8,
               body="#b9b6b1", bore="#3d3d3d"):
    """A pipe standing proud of a wall: shaded barrel plus the open bore.

    centre : 3D point on the wall face   axis : unit vector out of the wall
    u, v   : in-plane unit axes of the circle
    """
    def ring(c, rad):
        return [tuple(c[i] + rad * math.cos(a) * u[i] + rad * math.sin(a) * v[i]
                      for i in range(3)) for a in _TUBE]

    tip = tuple(centre[i] + axis[i] * length for i in range(3))
    near, far = ring(centre, r), ring(tip, r)
    # barrel, one quad per step, shaded off the ring angle so it reads round
    for k in range(len(_TUBE) - 1):
        a = _TUBE[k]
        lit = 0.62 + 0.38 * max(0.0, math.cos(a - math.radians(215)))
        quad = [near[k], near[k + 1], far[k + 1], far[k]]
        c = _shade(body, lit)
        ax.add_patch(mpatches.Polygon([P(*p) for p in quad], closed=True,
                                      fc=c, ec=c, lw=0.6, zorder=z))
    # rim and bore at the open end
    ax.add_patch(mpatches.Polygon([P(*p) for p in far], closed=True,
                                  fc=body, ec=OUTLINE, lw=1.1, zorder=z + 1))
    inner = [tuple(tip[i] + (r * 0.80) * math.cos(a) * u[i]
                   + (r * 0.80) * math.sin(a) * v[i] for i in range(3))
             for a in _TUBE]
    ax.add_patch(mpatches.Polygon([P(*p) for p in inner], closed=True,
                                  fc=bore, ec="#222", lw=0.8, zorder=z + 2))


def _shadow(ax, X, Y, z=1):
    """Soft contact shadow so the unit sits on something."""
    pad = 0.18
    pts = [(-pad, -pad, 0), (X + pad, -pad, 0), (X + pad, Y + pad, 0),
           (-pad, Y + pad, 0)]
    ax.add_patch(mpatches.Polygon([P(*p) for p in pts], closed=True,
                                  fc="#000000", ec="none", alpha=0.10, zorder=z))


def _grate(ax, tx0, tx1, ty0, ty1, ztop, dd=0.5, run=0.55, gtype="Type 24"):
    """Flush grate panel sitting in the plane of the top slab (no depression).

    Reads like a real cast grate (see Vista Steel reference photo, 2026-07-06):
    a steel angle frame with closely-spaced parallel bearing bars running one
    way and a few thin cross ties. dd/run are accepted for signature stability
    but unused (the panel is flush, not recessed).

    tx0..ty1 : the grate opening rectangle in the top slab (frame outer edge).
    """
    frame = [(tx0, ty0, ztop), (tx1, ty0, ztop), (tx1, ty1, ztop), (tx0, ty1, ztop)]
    clip = mpatches.Polygon([P(*p) for p in frame], closed=True,
                            transform=ax.transData, fc="none", ec="none", zorder=0)
    ax.add_patch(clip)

    def cl(patch):
        ax.add_patch(patch)
        patch.set_clip_path(clip)

    # steel angle frame ring: dark panel, then the bar field inset by fw
    fw = 0.16
    gx0, gx1, gy0, gy1 = tx0 + fw, tx1 - fw, ty0 + fw, ty1 - fw
    cl(mpatches.Polygon([P(*p) for p in frame], closed=True, fc="#9a9a9a",
                        ec="none", zorder=6))                      # frame face
    field = [(gx0, gy0, ztop), (gx1, gy0, ztop), (gx1, gy1, ztop), (gx0, gy1, ztop)]
    cl(mpatches.Polygon([P(*p) for p in field], closed=True, fc="#343434",
                        ec="none", zorder=7))                      # dark bar gaps

    # dominant bearing bars: parallel, closely spaced, running along X (project
    # up-and-to-the-right, the "vertical-ish" read Waldo asked for). ~2.5" pitch.
    nb = max(6, int((gy1 - gy0) / 0.21))
    for j in range(nb + 1):
        yj = gy0 + (gy1 - gy0) * j / nb
        a, b = P(gx0, yj, ztop), P(gx1, yj, ztop)
        ln = ax.plot([a[0], b[0]], [a[1], b[1]], color="#c4c4c4", lw=1.7,
                     solid_capstyle="butt", zorder=9)[0]
        ln.set_clip_path(clip)
    # a few thin cross ties the other way (subordinate)
    for i in range(1, 4):
        xi = gx0 + (gx1 - gx0) * i / 4.0
        a, b = P(xi, gy0, ztop), P(xi, gy1, ztop)
        ln = ax.plot([a[0], b[0]], [a[1], b[1]], color="#6f6f6f", lw=0.7, zorder=9)[0]
        ln.set_clip_path(clip)

    # outlines: frame outer edge + bar-field inner edge
    ax.add_patch(mpatches.Polygon([P(*p) for p in frame], closed=True, fill=False,
                                  ec=OUTLINE, lw=1.7, zorder=10))
    ax.add_patch(mpatches.Polygon([P(*p) for p in field], closed=True, fill=False,
                                  ec="#3a3a3a", lw=1.0, zorder=10))


def g2_inlet_iso(x_ft=5.667, y_ft=5.667, h_ft=5.0, t_in=9, grate_type="Type 24",
                 y_expanded_ft=None, outlet_in=18, plan="D72B", title=True,
                 total_h_ft=None, kind=None) -> bytes:
    """
    Isometric of a G2 inlet (catch basin).

    x_ft/y_ft  exterior plan (ft)     h_ft  wall height (ft)   t_in  wall thickness
    grate_type  Type 24 / Type 18     y_expanded_ft  expansion-room depth (None = plain)
    outlet_in   outlet pipe dia (in), through the front wall (None = no pipe)
    total_h_ft  top variants: bottom of the existing box to top of grade. When
                it is taller than H, the existing box is ghosted (dashed) under
                the new top and a Total dimension runs the full height.
    kind        title override (e.g. "G2 EXPANDED INLET TOP")
    """
    # Match the form and plan labels to the nearest eighth inch.
    from web.diagram_gen import _fmt_dim_value
    def ft(value):
        return _fmt_dim_value("dimension_ft", value)

    X, H = x_ft, h_ft
    T = t_in / 12.0
    Ymain = y_ft
    Yexp = y_expanded_ft if (y_expanded_ft and y_expanded_ft > y_ft + 0.05) else None
    Y = Yexp if Yexp else Ymain                      # overall outer depth

    fig, ax = fig_ax(10.0, 9.0)

    # ── The unit as cast ─────────────────────────────────────────────────────
    # Solid concrete, lit from the upper left. Warmer and softer than the old
    # flat greys so it reads as a cast product rather than a CAD block.
    TOPC, LEFTC, RIGHTC = "#eceae6", "#d9d6d0", "#c2bfb9"

    yg0 = yg1 = None
    if Yexp:
        yg0 = (Y - Ymain) / 2.0
        yg1 = yg0 + Ymain

    _shadow(ax, X, Y)
    box(ax, 0, 0, 0, X, Y, H, top=TOPC, left=LEFTC, right=RIGHTC,
        lw=1.6, zbase=2)

    # ── Grate, seated in a rebate in the lid ────────────────────────────────
    fm = 0.35
    if Yexp:
        gx0, gx1 = T + fm, X - T - fm
        gy0, gy1 = yg0 + T + fm, yg1 - T - fm
    else:
        # Placed the way the 2D plan places it (diagram_gen._diag_g2_inlet):
        # the gutter run L1 takes the left of the clear opening and the grate
        # takes what is left, flush to the right wall and the full interior
        # depth. Its width is the grate deduction, not a fraction of the box.
        ded = {"Type 24": 24.0, "Type 18": 18.0}.get(grate_type, 24.0) / 12.0
        ix, iy = X - 2 * T, Y - 2 * T
        gwid = min(max(ded, 0.5), ix)          # never wider than the opening
        gx1, gx0 = X - T, X - T - gwid
        gy0, gy1 = T, Y - T

    # the seat: a shallow rebate the frame drops into, drawn a shade darker
    seat = 0.10
    face(ax, [(gx0 - seat, gy0 - seat, H), (gx1 + seat, gy0 - seat, H),
              (gx1 + seat, gy1 + seat, H), (gx0 - seat, gy1 + seat, H)],
         "#b6b3ae", ec=OUTLINE, lw=1.0, z=5)
    _grate(ax, gx0, gx1, gy0, gy1, H, gtype=grate_type)

    # ── Bar-tag zones ────────────────────────────────────────────────────────
    # The unit is solid here, so the anchors sit on the faces and edges that
    # hold each bar family rather than on drawn steel. Still declared in the
    # 3D frame, so they follow the box when X/Y/H/T change.
    bx0, bx1 = T / 2.0, X - T / 2.0
    by0, by1 = T / 2.0, Y - T / 2.0
    top_zone = min(2.0, H)
    zone3(ax, "wall_left",       0.0, Y * 0.60, H * 0.55)
    zone3(ax, "wall_top",        X * 0.30, Y, H * 0.55)
    zone3(ax, "wall_bottom",     X * 0.55, 0.0, H * 0.55)
    zone3(ax, "wall_grate_side", X, Y * 0.42, H * 0.55)
    zone3(ax, "wall_right",      X, Y * 0.42, H * 0.78)
    zone3(ax, "wall_perimeter",  0.0, 0.0, H * 0.45)
    zone3(ax, "wall_upper",      X * 0.78, 0.0, H - top_zone * 0.45)
    zone3(ax, "wall_lower",      X * 0.78, 0.0, H * 0.28)
    zone3(ax, "corner_outside",  0.0, 0.0, 0.12)
    zone3(ax, "floor",           X * 0.50, Y * 0.50, 0.06)
    zone3(ax, "grate_level",     (gx0 + gx1) / 2, (gy0 + gy1) / 2, H)
    zone3(ax, "deck",            X * 0.22, Y * 0.28, H)
    zone3(ax, "gutter",          X * 0.34, Y * 0.42, H)
    if Yexp:
        zone3(ax, "expanded_strip", X * 0.5, yg0 * 0.5, H)

    # ── Pipe stubs, standing proud of the two visible walls ─────────────────
    if outlet_in:
        r = min(outlet_in / 24.0, X * 0.30, H * 0.30)
        zc = max(r + 0.45, H * 0.34)
        stub = max(0.75, r * 1.1)
        # out through the front wall (-y) and the left wall (-x)
        _pipe_stub(ax, (X * 0.52, 0.0, zc), (0, -1, 0), (1, 0, 0), (0, 0, 1),
                   r, stub, z=8)
        _pipe_stub(ax, (0.0, Y * 0.52, zc), (-1, 0, 0), (0, 1, 0), (0, 0, 1),
                   r, stub, z=8)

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
    # Y — on the LEFT-bottom receding edge (balances H).
    # Regular: exterior Y + inside clear. Expanded: "Y grate" across the centered
    # grate zone (inner run) + "Y exp" across the full body (outer run).
    c, d = P(0, 0, 0), P(0, Y, 0)
    oyx, oyy = -1.5, -0.95
    for pt in (c, d):
        ax.plot([pt[0], pt[0] + oyx], [pt[1], pt[1] + oyy], color=DIM, lw=0.4, zorder=3)
    if Yexp:
        dim_line(ax, (c[0] + oyx, c[1] + oyy), (d[0] + oyx, d[1] + oyy),
                 f"Y exp = {ft(Yexp)}", off=(-0.5, -0.18), fs=8)
        cg, dg = P(0, yg0, 0), P(0, yg1, 0)
        iyx, iyy = -0.7, -0.45
        for pt in (cg, dg):
            ax.plot([pt[0], pt[0] + iyx], [pt[1], pt[1] + iyy], color=DIM, lw=0.4,
                    zorder=3)
        dim_line(ax, (cg[0] + iyx, cg[1] + iyy), (dg[0] + iyx, dg[1] + iyy),
                 f"Y grate = {ft(Ymain)}", off=(-0.42, -0.14), fs=7)
    else:
        dim_line(ax, (c[0] + oyx, c[1] + oyy), (d[0] + oyx, d[1] + oyy),
                 f"Y = {ft(Ymain)}", off=(-0.5, -0.18), fs=8)
        ci, di = P(0, T, 0), P(0, Y - T, 0)
        iyx, iyy = -0.7, -0.45
        for pt in (ci, di):
            ax.plot([pt[0], pt[0] + iyx], [pt[1], pt[1] + iyy], color=DIM, lw=0.4,
                    zorder=3)
        dim_line(ax, (ci[0] + iyx, ci[1] + iyy), (di[0] + iyx, di[1] + iyy),
                 f"inside {ft(inY)}", off=(-0.42, -0.14), fs=7)
    # H — far right, pushed clear of the Y dimension
    hx = P(X, 0, 0)[0] + 2.7
    h0, h1 = P(X, 0, 0), P(X, 0, H)
    for pt in (h0, h1):
        ax.plot([pt[0], hx], [pt[1], pt[1]], color=DIM, lw=0.4, zorder=3)
    dim_line(ax, (hx, h0[1]), (hx, h1[1]), f"H = {ft(H)}", off=(0.62, 0), fs=9)

    # Total height (top variants): the existing box sits under the new top, so
    # ghost its visible edges below z = 0 and dimension the whole height.
    if total_h_ft and total_h_ft > H + 1e-6:
        zb = H - total_h_ft
        ghost = dict(color=DIM, lw=0.8, ls=(0, (4, 3)), zorder=1)
        # the three visible corners: front (0,0), right (X,0), left (0,Y)
        for (gx, gy) in ((0, 0), (X, 0), (0, Y)):
            q0, q1 = P(gx, gy, zb), P(gx, gy, 0)
            ax.plot([q0[0], q1[0]], [q0[1], q1[1]], **ghost)
        for (ga, gb) in (((0, 0), (X, 0)), ((0, 0), (0, Y))):
            q0, q1 = P(*ga, zb), P(*gb, zb)
            ax.plot([q0[0], q1[0]], [q0[1], q1[1]], **ghost)
        eb = P(X * 0.5, 0, zb * 0.5)
        ax.text(eb[0], eb[1], "EXISTING BOX", ha="center", va="center",
                fontsize=7, color=DIM, style="italic")
        tx = hx + 1.9
        t0 = P(X, 0, zb)
        ax.plot([t0[0], tx], [t0[1], t0[1]], color=DIM, lw=0.4, zorder=3)
        ax.plot([h1[0], tx], [h1[1], h1[1]], color=DIM, lw=0.4, zorder=3)
        dim_line(ax, (tx, t0[1]), (tx, h1[1]), f"Total = {ft(total_h_ft)}",
                 off=(0.85, 0), fs=9)

    # ── Callouts: short leaders, each kept on its own side ─────────────────
    # GRATE — straight up from the grate (centered in Yexp when expanded)
    pg = P(X * 0.5, (yg0 + yg1) / 2.0 if Yexp else Ymain * 0.5, H)
    leader(ax, xy=pg, xytext=(pg[0] - 0.3, pg[1] + 1.5), text=f"GRATE {grate_type}",
           ha="center")
    # T — short leader to the right wall (upper area), label on the right
    pt_t = P(X, Y * 0.32, H * 0.82)
    leader(ax, xy=pt_t, xytext=(pt_t[0] + 1.5, pt_t[1] + 0.5), text=f"T = {inch_in(t_in)}")
    # PIPE — leader from the FRONT opening out to the open lower-right gap
    # (clear of the wall face, between the front-right corner and the H dimension)
    if outlet_in:
        pf = P(X * 0.52, -stub, zc)
        leader(ax, xy=pf, xytext=(P(X, 0, 0)[0] + 0.6, pf[1] - 1.5),
               text=f'PIPE {outlet_in}" (typ)', ha="left")

    kind = kind or ("G2 EXPANDED INLET" if Yexp else "G2 INLET")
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
                                   outlet_in=18, plan="D72B")),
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
