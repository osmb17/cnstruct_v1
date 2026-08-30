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

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import matplotlib.patches as mpatches

from web.iso_common import (
    CONCRETE, FACE_TOP, FACE_L, FACE_R, OUTLINE, DIM, REBAR, VOID,
    P, fig_ax, face, box, dim_line, leader, finish, to_png, ft, inch_in,
    pipe_opening, zone3,
)


# ── Cage drawing helpers ──────────────────────────────────────────────────────
# The iso is a shop view: what a detailer wants to see is the CAGE inside the
# box, not a sealed lump of concrete. These draw bar runs in the same 3D frame
# as the concrete so the two line up without a second projection.

def _bar(ax, p0, p1, lw=0.9, z=6, alpha=1.0, color=REBAR):
    a, b = P(*p0), P(*p1)
    ax.plot([a[0], b[0]], [a[1], b[1]], color=color, lw=lw, zorder=z,
            alpha=alpha, solid_capstyle="round")


def _ring(ax, x0, x1, y0, y1, zc, lw=0.9, z=6, alpha=1.0):
    """One closed horizontal course, drawn as the bar line in plan."""
    pts = [(x0, y0, zc), (x1, y0, zc), (x1, y1, zc), (x0, y1, zc), (x0, y0, zc)]
    xy = [P(*p) for p in pts]
    ax.plot([q[0] for q in xy], [q[1] for q in xy], color=REBAR, lw=lw,
            zorder=z, alpha=alpha, solid_capstyle="round")


def _spaced(a, b, oc_ft, cap=26):
    """Bar positions from a to b at oc_ft centres, ends included, count capped so
    a tall or wide unit stays legible rather than turning into a solid block."""
    span = b - a
    n = max(1, int(round(span / oc_ft)))
    if n > cap:
        n = cap
    return [a + span * k / n for k in range(n + 1)]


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
                 y_expanded_ft=None, outlet_in=18, plan="D72B", title=True) -> bytes:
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

    # ── Cutaway box ──────────────────────────────────────────────────────────
    # The old view was one solid block: no wall thickness, no interior, no
    # steel. A shop iso has to answer "how thick is the wall and what is in
    # it", so the two NEAR walls (y=0 and x=0, the pair facing the viewer) drop
    # to a low sill and the far two stay full height. That reads as a box, puts
    # T on the cut edge where it can be seen, and opens the cage to view.
    SILL = min(0.45, H * 0.16)          # height the cut walls are left standing
    SLAB = max(T, 0.55)                 # floor slab depth below the invert

    yg0 = yg1 = None
    if Yexp:
        yg0 = (Y - Ymain) / 2.0
        yg1 = yg0 + Ymain

    # floor slab, full footprint
    box(ax, 0, 0, -SLAB, X, Y, SLAB, top=FACE_TOP, left=FACE_L, right=FACE_R,
        lw=1.4, zbase=2)

    # far walls at full height: back (+y) then right (+x)
    box(ax, 0, Y - T, 0, X, T, H, lw=1.4, zbase=3)
    box(ax, X - T, 0, 0, T, Y - T, H, lw=1.4, zbase=3)

    # ── The cage ─────────────────────────────────────────────────────────────
    # Bar line sits at mid-wall, which is where the engine's counts are taken.
    bx0, bx1 = T / 2.0, X - T / 2.0
    by0, by1 = T / 2.0, Y - T / 2.0
    top_zone = min(2.0, H)                       # the top 2'-0" course
    v_oc, h_top_oc, h_low_oc, mat_oc = 5 / 12., 4 / 12., 5 / 12., 5 / 12.

    # bottom mat, both directions, on top of the slab
    for xv in _spaced(bx0, bx1, mat_oc):
        _bar(ax, (xv, by0, 0.02), (xv, by1, 0.02), lw=0.7, z=5, alpha=0.85)
    for yv in _spaced(by0, by1, mat_oc):
        _bar(ax, (bx0, yv, 0.02), (bx1, yv, 0.02), lw=0.7, z=5, alpha=0.85)

    # verticals, all four walls
    for xv in _spaced(bx0, bx1, v_oc):
        for yv in (by0, by1):
            _bar(ax, (xv, yv, 0.02), (xv, yv, H), lw=0.85, z=6,
                 alpha=1.0 if yv == by0 else 0.38)
    for yv in _spaced(by0, by1, v_oc):
        for xv in (bx0, bx1):
            _bar(ax, (xv, yv, 0.02), (xv, yv, H), lw=0.85, z=6,
                 alpha=1.0 if xv == bx0 else 0.38)

    # horizontal courses: tighter through the top 2'-0", wider below
    zs = [z for z in _spaced(0.3, H - top_zone, h_low_oc) if z < H - top_zone]
    zs += _spaced(H - top_zone, H - 0.25, h_top_oc)
    for zc in zs:
        _ring(ax, bx0, bx1, by0, by1, zc, lw=0.7, z=7, alpha=0.75)

    # ── Bar-tag zones ────────────────────────────────────────────────────────
    # Anchored to the cage this view actually draws, in the same 3D frame, so
    # they follow the geometry when X/Y/H/T change. The near walls are the ones
    # cut open, so their bars are the ones a tag can point at cleanly.
    zone3(ax, "wall_left",       bx0, (by0 + by1) / 2, H * 0.55)
    zone3(ax, "wall_grate_side", bx1, (by0 + by1) / 2, H * 0.55)
    # The expanded G2 names its Y-direction horizontals "wall_right"; same wall
    # as the grate side here, so it takes a different height to stay separable.
    zone3(ax, "wall_right",      bx1, (by0 + by1) * 0.34, H * 0.78)
    zone3(ax, "wall_bottom",     (bx0 + bx1) / 2, by0, H * 0.55)
    zone3(ax, "wall_top",        (bx0 + bx1) / 2, by1, H * 0.55)
    zone3(ax, "wall_perimeter",  bx0, by0, H * 0.55)
    zone3(ax, "wall_upper",      (bx0 + bx1) * 0.32, by0, H - top_zone * 0.45)
    zone3(ax, "wall_lower",      (bx0 + bx1) * 0.32, by0, H * 0.30)
    zone3(ax, "floor",           (bx0 + bx1) / 2, (by0 + by1) * 0.42, 0.02)
    zone3(ax, "corner_outside",  bx0, by0, 0.35)
    zone3(ax, "grate_level",     (bx0 + bx1) / 2, (by0 + by1) / 2, H)
    zone3(ax, "deck",            (bx0 + bx1) * 0.72, (by0 + by1) * 0.72, H)
    zone3(ax, "gutter",          (bx0 + bx1) * 0.60, (by0 + by1) * 0.60, H - 0.35)
    if Yexp:
        zone3(ax, "expanded_strip", (bx0 + bx1) / 2, by0 + (yg0 - by0) * 0.5, H)

    # ── The two cut walls, drawn last so they sit in front of the cage ───────
    box(ax, 0, 0, 0, X, T, SILL, lw=1.4, zbase=9)
    box(ax, 0, T, 0, T, Y - 2 * T, SILL, lw=1.4, zbase=9)

    # T on the cut edge: hatch the exposed wall section so the thickness reads
    for pts in (((0, 0, SILL), (X, 0, SILL), (X, T, SILL), (0, T, SILL)),
                ((0, T, SILL), (T, T, SILL), (T, Y - T, SILL), (0, Y - T, SILL))):
        face(ax, list(pts), "#9e9e9e", ec=OUTLINE, lw=1.2, z=10)

    # ── Grate, sitting on the far portion of the lid ─────────────────────────
    fm = 0.35
    if Yexp:
        _grate(ax, T + fm, X - T - fm, yg0 + T + fm, yg1 - T - fm, H,
               gtype=grate_type)
        for yb in (yg0, yg1):
            a, b = P(0, yb, H), P(X, yb, H)
            ax.plot([a[0], b[0]], [a[1], b[1]], color="#9a9a9a", lw=0.7,
                    ls=(0, (5, 4)), zorder=11)
    else:
        gx0, gx1 = T + fm, X - T - fm
        gy0, gy1 = T + fm, Y - T - fm
        gw, gd = (gx1 - gx0) * 0.82, (gy1 - gy0) * 0.82
        gx1 = gx1 - (gx1 - gx0) * 0.06
        gx0 = gx1 - gw
        gy1 = gy1 - (gy1 - gy0) * 0.06
        gy0 = gy1 - gd
        _grate(ax, gx0, gx1, gy0, gy1, H, gtype=grate_type)

    # ── Outlet pipes, through the FAR walls ─────────────────────────────────
    # They used to sit on the two near walls; those are the ones now cut down
    # to a sill, so the openings had nothing to sit in and read as grey blobs
    # floating in the chamber. On the far walls the bore is seen from inside,
    # which is also the view that shows the wall thickness around it.
    if outlet_in:
        r = min(outlet_in / 24.0, X * 0.30, H * 0.32)
        zc = max(r + 0.4, H * 0.30)
        back_inner = [(0, Y - T, 0), (X, Y - T, 0), (X, Y - T, H), (0, Y - T, H)]
        right_inner = [(X - T, 0, 0), (X - T, Y, 0), (X - T, Y, H), (X - T, 0, H)]
        # into = away from the viewer, i.e. into the wall we are looking at
        pipe_opening(ax, (X * 0.5, Y - T, zc), (1, 0, 0), (0, 0, 1), (0, 1, 0),
                     r, T, back_inner)
        pipe_opening(ax, (X - T, Y * 0.52, zc), (0, 1, 0), (0, 0, 1), (1, 0, 0),
                     r, T, right_inner)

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
        pf = P(X - T, Y * 0.52, zc)
        leader(ax, xy=pf, xytext=(P(X, 0, 0)[0] + 0.6, pf[1] - 1.9),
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
