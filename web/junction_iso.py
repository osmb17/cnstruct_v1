"""
junction_iso.py -- Isometric ("3D-fold") view of a Caltrans D91 Junction Structure.

A precast/CIP junction box: a solid concrete chamber with round PIPE PENETRATIONS
through its walls (D2 outlet on the front face, D1 inlet on the side face), an
optional manhole riser on the top slab, and overhanging top + base slabs — matching
the precast junction-box reference photos.

Built on the shared engine in web/iso_common.py. NOT wired into the app yet —
gallery staged under static/diagrams/junction_views/.

Axes:
    x -> inside span S (front-face width)     y -> inside length L (into page)
    z -> vertical (base slab at 0, top slab on top)
"""

from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import matplotlib.patches as mpatches

from web.iso_common import (
    CONCRETE, FACE_TOP, FACE_L, FACE_R, OUTLINE, DIM, LABEL,
    P, fig_ax, face, box, dim_line, leader, finish, to_png, ft, inch_in,
    pipe_opening as _pipe_opening, pipe_stub, contact_shadow, zone3,
)

_ANG = [2 * math.pi * k / 48 for k in range(48)]


def _riser(ax, cx, cy, z0, r, h, top_fc="#dcdcdc", side_fc="#c2c2c2"):
    """Vertical manhole riser cylinder sitting on the top slab."""
    bot = [(cx + r * math.cos(a), cy + r * math.sin(a), z0) for a in _ANG]
    top = [(cx + r * math.cos(a), cy + r * math.sin(a), z0 + h) for a in _ANG]
    # side quads, painter-sorted (far = larger x+y drawn first)
    quads = []
    for i in range(len(_ANG)):
        j = (i + 1) % len(_ANG)
        quads.append([bot[i], bot[j], top[j], top[i]])
    quads.sort(key=lambda q: sum(x + y for (x, y, _z) in q), reverse=True)
    for q in quads:
        face(ax, q, side_fc, lw=0.0, z=11)
    # top rim + dark manhole opening
    face(ax, top, top_fc, lw=1.0, z=13)
    inner = [(cx + 0.66 * r * math.cos(a), cy + 0.66 * r * math.sin(a), z0 + h)
             for a in _ANG]
    face(ax, inner, "#8a8a8a", lw=0.8, z=14)


def junction_iso(span_ft=5.0, length_ft=5.0, hb_ft=5.5, t_in=8.0, ts_in=8.0,
                 bs_in=8.0, d1_in=36, d2_in=48, has_manhole=True,
                 side_pipe_in=None, cover_ft=10, plan="D91B", title=True) -> bytes:
    """
    Isometric of a junction structure.

    span/length/hb  inside box (ft)        t/ts/bs_in  wall/top/bottom slab (in)
    d1_in  inlet pipe  -> SIDE face        d2_in  outlet pipe -> FRONT face
    side_pipe_in  optional 2nd front pipe  has_manhole  riser on top slab
    """
    S, L, HB = span_ft, length_ft, hb_ft
    t, ts, bs = t_in / 12.0, ts_in / 12.0, bs_in / 12.0
    W = S + 2 * t                 # outer width  (x)
    Dy = L + 2 * t                # outer depth  (y)
    Htot = bs + HB + ts           # outer height (z)

    fig, ax = fig_ax(10.0, 9.0)

    # ── Full SOLID monolithic box (CIP — flush walls/slabs, one closed block) ─
    contact_shadow(ax, 0, 0, W, Dy)
    box(ax, 0, 0, 0, W, Dy, Htot,
        top=FACE_TOP, left=CONCRETE, right=FACE_R, lw=1.7, zbase=2)
    # faint score lines marking the top-slab (ts) and bottom-slab (bs) on the front
    for zl in (bs, bs + HB):
        ax.plot([P(0, 0, zl)[0], P(W, 0, zl)[0]],
                [P(0, 0, zl)[1], P(W, 0, zl)[1]],
                color="#9a9a9a", lw=0.6, ls=(0, (5, 4)), zorder=5)

    # ── Pipe penetrations ───────────────────────────────────────────────────
    # The FRONT (-y) and LEFT (-x) faces fan apart from the near corner (a V), so
    # openings on them never crowd each other (unlike front+right, where the side
    # face recedes back over the front). D2 (+ optional side pipe) -> front; D1 -> left.
    front_face = [(0, 0, bs), (W, 0, bs), (W, 0, bs + HB), (0, 0, bs + HB)]
    left_face  = [(0, 0, bs), (0, Dy, bs), (0, Dy, bs + HB), (0, 0, bs + HB)]

    # Radii clamped to leave solid wall all around (schematic — labelled true D).
    r1 = min(d1_in / 24.0, L * 0.34, HB * 0.34)
    zc = bs + HB * 0.47
    # D2 outlet — FRONT (centre, or shifted left to share the face with a side pipe)
    r2 = min(d2_in / 24.0, S * (0.26 if side_pipe_in else 0.34), HB * 0.34)
    x2 = W * 0.34 if side_pipe_in else W * 0.5
    pipe_stub(ax, (x2, 0.0, zc), (0, -1, 0), (1, 0, 0), (0, 0, 1),
              r2, max(0.7, r2 * 1.05))
    if side_pipe_in:                                     # side pipe — FRONT, right of D2
        rs = min(float(side_pipe_in) / 24.0, S * 0.15, HB * 0.26)
        pipe_stub(ax, (W * 0.75, 0.0, bs + rs + 0.5), (0, -1, 0), (1, 0, 0),
                  (0, 0, 1), rs, max(0.6, rs * 1.05))
    # D1 inlet — LEFT face (centre)
    y1 = Dy * 0.5
    pipe_stub(ax, (0.0, y1, zc), (-1, 0, 0), (0, 1, 0), (0, 0, 1),
              r1, max(0.7, r1 * 1.05))

    # ── Bar-tag zones ────────────────────────────────────────────────────────
    # Faces and features of the finished unit: the two slabs, the wall curtains
    # (C-C on D91A shows them as the two faces of one wall), the two pipe
    # penetrations and the riser.
    zone3(ax, "deck",           W * 0.30, Dy * 0.30, Htot)
    zone3(ax, "floor",          W * 0.55, Dy * 0.55, bs * 0.5)
    zone3(ax, "wall_face_out",  W * 0.62, 0.0, bs + HB * 0.72)
    zone3(ax, "wall_face_in",   W * 0.62, t, bs + HB * 0.72)
    zone3(ax, "wall_top",       0.0, Dy * 0.78, bs + HB * 0.88)
    zone3(ax, "pipe_opening",   0.0, y1, zc)
    zone3(ax, "pipe_opening_2", x2, 0.0, zc)
    if has_manhole:
        zone3(ax, "manhole", W * 0.5, Dy * 0.5, Htot + max(1.2, HB * 0.28))

    # ── Manhole riser on the top slab ───────────────────────────────────────
    if has_manhole:
        rr = min(1.25, S * 0.28)
        _riser(ax, W * 0.5, Dy * 0.5, Htot, rr, max(1.2, HB * 0.28))

    # ════════════════════════ DIMENSIONS ════════════════════════════════════
    # Span S — across the front, below the box
    a, b = P(0, 0, 0), P(W, 0, 0)
    dim_line(ax, (a[0], a[1] - 0.7), (b[0], b[1] - 0.7),
             f"Span = {ft(S)}", off=(0, -0.30), fs=9)
    for (sx, sy) in (a, b):
        ax.plot([sx, sx], [sy, sy - 0.7], color=DIM, lw=0.4, zorder=3)
    # Length L — along the right-bottom edge (receding), pushed well clear down-right
    c, d = P(W, 0, 0), P(W, Dy, 0)
    for pt in (c, d):
        ax.plot([pt[0], pt[0] + 1.5], [pt[1], pt[1] - 0.95], color=DIM, lw=0.4, zorder=3)
    dim_line(ax, (c[0] + 1.5, c[1] - 0.95), (d[0] + 1.5, d[1] - 0.95),
             f"Length = {ft(L)}", off=(1.15, -0.55), fs=8)
    # Right-side height ladder: bs (bottom slab) / HB (inside) / ts (top slab)
    hx = P(W, 0, 0)[0] + 1.9
    ladder = [(0, bs, f"bs = {inch_in(bs_in)}", 7.5),
              (bs, bs + HB, f"HB = {ft(HB)}", 9),
              (bs + HB, Htot, f"ts = {inch_in(ts_in)}", 7.5)]
    for (z0, z1, lbl, fs) in ladder:
        a2, b2 = P(W, 0, z0), P(W, 0, z1)
        ax.plot([a2[0], hx], [a2[1], a2[1]], color=DIM, lw=0.4, zorder=3)
        ax.plot([b2[0], hx], [b2[1], b2[1]], color=DIM, lw=0.4, zorder=3)
        dim_line(ax, (hx, a2[1]), (hx, b2[1]), lbl, off=(0.66, 0), fs=fs)

    # Pipe + thickness callouts
    p2 = P(x2, 0, zc)
    leader(ax, xy=p2, xytext=(p2[0] - 2.3, p2[1] - 1.4), text=f'D2 = {d2_in}"', ha="right")
    p1 = P(0, y1, zc)
    leader(ax, xy=p1, xytext=(p1[0] - 1.4, p1[1] + 1.5), text=f'D1 = {d1_in}"', ha="right")
    pt_t = P(W, Dy * 0.5, bs + HB * 0.72)
    leader(ax, xy=pt_t, xytext=(pt_t[0] + 1.4, pt_t[1] + 1.1),
           text=f"t = {inch_in(t_in)}", ha="left")

    # subtitle
    ax.text(0.5, 0.95, f"Max Earth Cover = {cover_ft}'-0\"", transform=ax.transAxes,
            ha="center", va="top", fontsize=8.5, color="#666", style="italic")
    if title:
        finish(ax, f"JUNCTION STRUCTURE — ISOMETRIC  ({plan})")
    else:
        finish(ax, None)
    return to_png(fig)


# -- Table-driven helper -------------------------------------------------------
def iso_from_inputs(span_ft, length_ft, hb_ft, d1_in, d2_in, has_manhole=True,
                    side_pipe_in=None, cover_ft=10):
    """Build the iso pulling real t/ts/bs from the D91B table."""
    from vistadetail.engine.rules.junction_structure_rules import _D91B, _KNOWN_HB
    ck = 20 if cover_ft > 10 else 10
    key = (round(hb_ft * 2) / 2, int(round(span_ft)), ck)
    row = _D91B.get(key)
    if not row:
        nhb = min(_KNOWN_HB, key=lambda h: abs(h - hb_ft))
        spans = sorted({k[1] for k in _D91B if k[0] == nhb and k[2] == ck})
        nsp = min(spans, key=lambda s: abs(s - span_ft))
        row = _D91B.get((nhb, nsp, ck), dict(ts=8, t=8, bs=8))
    return junction_iso(span_ft, length_ft, hb_ft, row["t"], row["ts"], row["bs"],
                        d1_in, d2_in, has_manhole, side_pipe_in, cover_ft)


# -- Saved view gallery --------------------------------------------------------
GALLERY_VIEWS = [
    ("junc_5x5_d36_48.png",   dict(span_ft=5, length_ft=5, hb_ft=5.5, d1_in=36, d2_in=48,
                                   has_manhole=True, cover_ft=10)),
    ("junc_6x6_sidepipe.png", dict(span_ft=6, length_ft=6, hb_ft=6.0, d1_in=42, d2_in=48,
                                   has_manhole=True, side_pipe_in=24, cover_ft=10)),
    ("junc_8x8_nomh.png",     dict(span_ft=8, length_ft=8, hb_ft=8.0, d1_in=48, d2_in=60,
                                   has_manhole=False, cover_ft=10)),
    ("junc_5x7_mh.png",       dict(span_ft=5, length_ft=7, hb_ft=6.0, d1_in=30, d2_in=42,
                                   has_manhole=True, cover_ft=20)),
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
    save_gallery(os.path.join(base, "junction_views"))
