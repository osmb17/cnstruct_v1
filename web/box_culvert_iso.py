"""
box_culvert_iso.py -- Isometric ("3D-fold") section view of Caltrans box culverts.

Single box (D80) and double box (D81): a short barrel segment shown in 3D with the
cell bore(s) recessed into the front face, so the roof / wall / invert thicknesses
(T1 / T2 / T3) and the clear span S and height H read at a glance — richer than the
flat cross-section in diagram_gen._diag_box_culvert().

Built on the shared engine in web/iso_common.py (same projection + B&W style as the
L-headwall iso). NOT wired into the app yet — gallery staged under
static/diagrams/box_culvert_views/.

Axes:
    x -> span direction (cell width)      y -> barrel length (into page)
    z -> vertical (invert at 0, roof on top)
"""

from __future__ import annotations

import os
import sys

# Run-as-script / import-by-app both work (see l_headwall_iso for rationale).
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import matplotlib.patches as mpatches
from matplotlib.path import Path
from matplotlib.patches import PathPatch

from web.iso_common import (
    CONCRETE, FACE_TOP, FACE_L, FACE_R, VOID, OUTLINE, REBAR, DIM,
    P, fig_ax, face, box, dim_line, leader, finish, to_png, ft, inch_in,
    contact_shadow, zone3,
)


def cell_polygon(xl, xr, zb, zt, hh):
    """Opening profile in (x, z): a rectangle, or an octagon with 45° haunches
    (chamfers) at ALL FOUR corners when hh > 0. CCW order. Returns
    (points, edge_shades) — one interior-wall shade per edge."""
    if hh <= 0.01:
        pts = [(xl, zb), (xr, zb), (xr, zt), (xl, zt)]
        shades = ["#cfcfcf", "#b4b4b4", "#dcdcdc", "#bcbcbc"]   # floor R-wall ceil L-wall
        return pts, shades
    pts = [(xl, zb + hh),       # left wall bottom
           (xl + hh, zb),       # bottom-left haunch
           (xr - hh, zb),       # floor
           (xr, zb + hh),       # bottom-right haunch
           (xr, zt - hh),       # right wall
           (xr - hh, zt),       # top-right haunch
           (xl + hh, zt),       # ceiling
           (xl, zt - hh)]       # top-left haunch
    shades = ["#c4c4c4",   # bottom-left haunch
              "#cfcfcf",   # floor
              "#c4c4c4",   # bottom-right haunch
              "#b4b4b4",   # right wall
              "#c4c4c4",   # top-right haunch
              "#dcdcdc",   # ceiling
              "#cccccc",   # top-left haunch
              "#bcbcbc"]   # left wall
    return pts, shades


def _front_frame(ax, W, Htot, polys, z=9):
    """Front (y=0) concrete face as a filled frame with one hole per cell opening
    (rectangle or haunched octagon), plus clean outer + opening outlines."""
    outer = [P(0, 0, 0), P(W, 0, 0), P(W, 0, Htot), P(0, 0, Htot)]   # CCW in screen
    verts = outer + [outer[0]]
    codes = [Path.MOVETO, Path.LINETO, Path.LINETO, Path.LINETO, Path.CLOSEPOLY]
    for poly in polys:
        hole = [P(x, 0, zz) for (x, zz) in reversed(poly)]          # reversed -> CW
        verts += hole + [hole[0]]
        codes += [Path.MOVETO] + [Path.LINETO] * (len(hole) - 1) + [Path.CLOSEPOLY]
    ax.add_patch(PathPatch(Path(verts, codes), fc=CONCRETE, ec="none", zorder=z))
    ax.add_patch(mpatches.Polygon(outer, fill=False, ec=OUTLINE, lw=1.8, zorder=z + 1))
    for poly in polys:
        ring = [P(x, 0, zz) for (x, zz) in poly]
        ax.add_patch(mpatches.Polygon(ring, fill=False, ec=OUTLINE, lw=1.4, zorder=z + 1))


def _bore(ax, poly, shades, depth, back_color="#f4f4f4"):
    """Cell bore for an arbitrary opening polygon: one wall per edge receding from
    the near mouth to the far end, plus a bright far face read as the open tunnel
    end (like a real culvert).

    The whole bore is CLIPPED to the near-opening outline — you only ever see the
    tunnel *through* its own window, so the receding interior can never spill over
    the solid box (no overflow above the roof / beside the walls)."""
    clip_xy = [P(x, 0, zz) for (x, zz) in poly]                 # near opening, projected
    clip = mpatches.Polygon(clip_xy, closed=True, transform=ax.transData,
                            fc="none", ec="none", zorder=0)
    ax.add_patch(clip)

    def _wall(pts3d, color, z):
        xy = [P(*p) for p in pts3d]
        pg = mpatches.Polygon(xy, closed=True, fc=color, ec=OUTLINE, lw=0.8, zorder=z)
        ax.add_patch(pg)
        pg.set_clip_path(clip)

    _wall([(x, depth, zz) for (x, zz) in poly], back_color, 4)  # bright far end
    n = len(poly)
    for i in range(n):
        (x0, z0), (x1, z1) = poly[i], poly[(i + 1) % n]
        _wall([(x0, 0, z0), (x1, 0, z1), (x1, depth, z1), (x0, depth, z0)], shades[i], 5)


def box_culvert_iso(span_ft=8.0, height_ft=6.0, T1_in=9.5, T2_in=8.5, T3_in=8.5,
                    ncells=1, cover_ft=10, plan="D80", title=True) -> bytes:
    """
    Isometric of a single (ncells=1) or double (ncells=2) box culvert.

    span_ft / height_ft  clear cell S x H        T1/T2/T3_in  roof/wall/invert (in)
    ncells               1 = D80, 2 = D81        cover_ft     max earth cover label
    """
    S, H = span_ft, height_ft
    T1, T2, T3 = T1_in / 12.0, T2_in / 12.0, T3_in / 12.0
    W = ncells * S + (ncells + 1) * T2          # total outer width
    Htot = H + T1 + T3                          # total outer height
    Dbox = max(2.6, 0.50 * S)                   # SOLID box depth (closed block)
    rd = Dbox - 0.45                            # bore runs nearly through (open far end)
    hh = max(0.5, min(0.9, 0.15 * H))           # 45° corner haunch size

    # cell openings (xl, xr, zb, zt) + their opening polygons (with haunches)
    cells, polys, shade_sets = [], [], []
    for i in range(ncells):
        xl = (i + 1) * T2 + i * S
        cell = (xl, xl + S, T3, T3 + H)
        cells.append(cell)
        pts, shades = cell_polygon(*cell, hh)
        polys.append(pts)
        shade_sets.append(shades)

    fig, ax = fig_ax(11.0 if ncells == 2 else 9.5, 8.5)

    # ── Full SOLID box (closed prism — top/front/sides all solid concrete) ──
    contact_shadow(ax, 0, 0, W, Dbox)
    box(ax, 0, 0, 0, W, Dbox, Htot,
        top=FACE_TOP, left=CONCRETE, right=FACE_R, lw=1.7, zbase=2)

    # ── Shallow openings cut into the FRONT only, then the front frame ──────
    for poly, shades in zip(polys, shade_sets):
        _bore(ax, poly, shades, rd)
    _front_frame(ax, W, Htot, polys)

    # ── Bar-tag zones ────────────────────────────────────────────────────────
    # Named off the finished barrel: the two slabs and their soffits, and the
    # wall curtains. On D80 "b" is the outer face and "e" the inner one.
    c0 = cells[0]
    zone3(ax, "deck",           W * 0.30, Dbox * 0.30, Htot)
    zone3(ax, "deck_soffit",    (c0[0] + c0[1]) / 2, 0.0, c0[3])
    zone3(ax, "floor",          (c0[0] + c0[1]) / 2, 0.0, T3 * 0.5)
    zone3(ax, "wall_face_out",  T2 * 0.18, 0.0, T3 + H * 0.55)
    zone3(ax, "wall_face_in",   c0[0], 0.0, T3 + H * 0.55)
    zone3(ax, "wall_mid",       T2 * 0.5, 0.0, T3 + H * 0.30)
    zone3(ax, "wall_perimeter", W - T2 * 0.5, 0.0, T3 + H * 0.55)
    if ncells == 2:
        zone3(ax, "wall_center", cells[0][1] + T2 * 0.5, 0.0, T3 + H * 0.55)

    # ── Rebar hint: a-bars following the cell profile, slightly inset ───────
    for poly in polys:
        cx = sum(x for x, _z in poly) / len(poly)
        cz = sum(z for _x, z in poly) / len(poly)
        ring = [P(x + (cx - x) * 0.06, 0, z + (cz - z) * 0.06) for (x, z) in poly]
        ax.add_patch(mpatches.Polygon(ring, closed=True, fill=False,
                                      ec=REBAR, lw=0.8, ls=(0, (4, 3)), zorder=10))

    # ════════════════════════ DIMENSIONS ════════════════════════════════════
    # S — clear span across the near (right-most) cell, just below the haunch line
    xl, xr, zb, zt = cells[-1]
    s_z = zt - hh - 0.15
    dim_line(ax, P(xl, 0, s_z), P(xr, 0, s_z), f"S = {ft(S)}", off=(0, 0.30), fs=9)

    # Right-side height ladder: T3 (invert) / H (clear) / T1 (roof), stacked
    rx = P(W, 0, 0)[0] + 1.1
    ladder = [(0, T3, f"T3 = {inch_in(T3_in)}", 7.5),
              (T3, T3 + H, f"H = {ft(H)}", 9),
              (T3 + H, Htot, f"T1 = {inch_in(T1_in)}", 7.5)]
    for (z0, z1, lbl, fs) in ladder:
        a, b = P(W, 0, z0), P(W, 0, z1)
        ax.plot([a[0], rx], [a[1], a[1]], color=DIM, lw=0.4, zorder=3)
        ax.plot([b[0], rx], [b[1], b[1]], color=DIM, lw=0.4, zorder=3)
        dim_line(ax, (rx, a[1]), (rx, b[1]), lbl, off=(0.70, 0), fs=fs)

    # T2 — wall thickness callout (leader to the right outer wall band)
    midw = (cells[-1][1] + W) / 2
    pt = P(midw, 0, T3 + H * 0.5)
    leader(ax, xy=pt, xytext=(pt[0] + 1.6, pt[1] + 1.7), text=f"T2 = {inch_in(T2_in)}")

    # cover note — as a subtitle under the title (always clear of the geometry)
    kind = "DOUBLE BOX CULVERT" if ncells == 2 else "SINGLE BOX CULVERT"
    ax.text(0.5, 0.945, f"Max Earth Cover = {cover_ft}'-0\"", transform=ax.transAxes,
            ha="center", va="top", fontsize=8.5, color="#666", style="italic")

    if title:
        finish(ax, f"{kind} — ISOMETRIC  ({plan})")
    else:
        finish(ax, None)
    return to_png(fig)


# -- Table-driven helpers (pull real T1/T2/T3 from the engine) ------------------
def _row_single(span, height, cover):
    from vistadetail.engine.rules.box_culvert_rules import _D80
    ck = 20 if cover > 10 else 10
    return _D80.get((int(span), int(height), ck))


def _row_double(span, height, cover):
    from vistadetail.engine.rules.double_box_culvert_rules import _D81_TABLE
    ck = 20 if cover > 10 else 10
    return _D81_TABLE.get((int(span), int(height), ck))


def iso_from_inputs(span_ft, height_ft, cover_ft=10, ncells=1):
    """Build the iso using real table thicknesses for the given span/height/cover."""
    row = (_row_double if ncells == 2 else _row_single)(span_ft, height_ft, cover_ft)
    if row:
        t1, t2, t3 = row["T1"], row["T2"], row["T3"]
    else:  # fall back to typical proportions if the combo isn't tabulated
        t1, t2, t3 = 9.5, 8.5, 8.5
    return box_culvert_iso(span_ft, height_ft, t1, t2, t3, ncells=ncells,
                           cover_ft=cover_ft, plan="D81" if ncells == 2 else "D80")


# -- Saved view gallery --------------------------------------------------------
GALLERY_VIEWS = [
    # Single box (D80) — a few span/height combos
    ("box_D80_4x4.png",  dict(span_ft=4, height_ft=4, cover_ft=10, ncells=1)),
    ("box_D80_6x4.png",  dict(span_ft=6, height_ft=4, cover_ft=10, ncells=1)),
    ("box_D80_8x6.png",  dict(span_ft=8, height_ft=6, cover_ft=10, ncells=1)),
    ("box_D80_10x8.png", dict(span_ft=10, height_ft=8, cover_ft=20, ncells=1)),
    # Double box (D81)
    ("box_D81_6x4.png",  dict(span_ft=6, height_ft=4, cover_ft=10, ncells=2)),
    ("box_D81_8x6.png",  dict(span_ft=8, height_ft=6, cover_ft=10, ncells=2)),
]


def save_gallery(out_dir: str) -> list[str]:
    os.makedirs(out_dir, exist_ok=True)
    written = []
    for fname, kw in GALLERY_VIEWS:
        png = iso_from_inputs(**kw)
        path = os.path.join(out_dir, fname)
        with open(path, "wb") as f:
            f.write(png)
        written.append(path)
        print(f"wrote {path}  ({len(png)} bytes)")
    return written


if __name__ == "__main__":
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..",
                                        "static", "diagrams"))
    save_gallery(os.path.join(base, "box_culvert_views"))
