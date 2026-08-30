"""
wingwall_iso.py -- Isometric ("3D-fold") view of a Caltrans Box Culvert Wingwall.

A tapered retaining wall that wings out from the box-culvert face: full height H at
the box face, sloping down over length LOW to the toe of slope, on a footing.
Types A/B/C (D84) and D (D85) taper smoothly; Type E (D85) steps down.

Built on the shared engine in web/iso_common.py. NOT wired into the app yet —
gallery staged under static/diagrams/wingwall_views/.

Axes:
    x -> length along the wall (box face at 0, toe at LOW)
    y -> thickness/depth (front face at 0, heel at Wf)
    z -> vertical (bottom of footing at 0, top of wall at F+H)
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import matplotlib.patches as mpatches

from web.iso_common import (
    CONCRETE, FACE_TOP, FACE_L, FACE_R, OUTLINE, DIM,
    P, fig_ax, face, box, dim_line, leader, finish, to_png, ft, inch_in,
    contact_shadow, zone3,
)


def _depth_key(pts3d):
    return sum(x + y for (x, y, _z) in pts3d) / len(pts3d)


def _parse_batter(s):
    """'0.5:12' -> 0.5/12 (in per in, the stem back-face batter)."""
    try:
        a, b = str(s).split(":")
        return float(a) / float(b)
    except Exception:
        return 0.5 / 12.0


def _b3_1_section(load_case, H):
    """Real B3-1 retaining-wall section dims for the flared A/B/C stem, from the
    Caltrans table (by load case + height). Returns ft values + design H, or None
    if unavailable (caller falls back to representative estimates)."""
    try:
        from vistadetail.engine.wingwall_tables import lookup_case_row
        r = lookup_case_row(int(load_case), H)
    except Exception:
        return None
    # Plan convention (B3-1): B runs from the stem FRONT face at the base to the
    # heel end, so toe C + B = total footing width W exactly. Guard the drawing
    # against a future table edit desyncing the printed dims.
    assert round(r["C"]) + round(r["B"]) == round(r["W"]), (
        f"B3-1 case {load_case} H={H}: C ({r['C']}\") + B ({r['B']}\") "
        f"!= W ({r['W']}\") — table row desynced from C + B = W")
    T = r["T"] / 12.0                       # stem thickness at top
    F = r["F"] / 12.0                        # footing thickness
    C = r["C"] / 12.0                        # toe
    B = r["B"] / 12.0                        # stem front face (base) -> heel end
    W = r["W"] / 12.0                        # total footing width (= C + B)
    Tb = T + _parse_batter(r.get("batter")) * H   # base thick (batter over H)
    heel = max(0.4, W - C - Tb)             # CLEAR footing behind the stem (geometry)
    return dict(T=T, F=F, C=C, B=B, W=W, Tb=Tb, heel=heel,
                design_h=r["design_h_ft"])


def _straight_wingwall(H, low_ft, box_span, box_height, wtype, plan, title):
    """D85 Type D/E STRAIGHT wingwall: a flat wall across the box face with the box
    culvert opening centred, wings sloping (D) or stepping (E) down to the toe."""
    S = box_span
    Hb = min(box_height, H - 1.0)        # box opening height (below the wall top)
    wing = low_ft                        # wing length each side
    Ltot = S + 2 * wing                  # total wall length
    T = max(0.67, 0.10 * Hb)             # wall thickness (~ adjacent RCB wall)
    F = max(1.0, 0.10 * H)               # footing thickness
    he = max(1.5, 0.25 * H)              # wall height above footing at the ends
    ys = 0.6                             # wall set back from footing front (toe)
    heel = max(1.2, 0.5 * Hb)            # footing behind the wall
    Wf = ys + T + heel                   # footing depth
    zt, ze, zbox = F + H, F + he, F + Hb

    fig, ax = fig_ax(13.0, 8.0)
    contact_shadow(ax, 0, 0, Ltot, Wf)
    box(ax, 0, 0, 0, Ltot, Wf, F, top=FACE_TOP, left=FACE_L, right=FACE_R,
        lw=1.6, zbase=2)

    # ── Bar-tag zones ────────────────────────────────────────────────────────
    # This view had NONE, and because get_iso_live did not reset the buffer it
    # was silently served the flat section's anchors instead -- points in a
    # different frame, so every tag landed nowhere. Declared properly now.
    zone3(ax, "stem_face_air",   Ltot * 0.5, ys, F + H * 0.55)
    zone3(ax, "stem_face_earth", Ltot * 0.5, ys + T, F + H * 0.55)
    zone3(ax, "stem_upper",      Ltot * 0.72, ys, F + H * 0.82)
    zone3(ax, "stem_base",       Ltot * 0.28, ys, F + H * 0.08)
    zone3(ax, "stem_top",        Ltot * 0.62, ys + T * 0.5, zt)
    zone3(ax, "wall_face",       Ltot * 0.16, ys, F + he * 0.55)
    zone3(ax, "wall_face_out",   Ltot * 0.84, ys, F + he * 0.55)
    zone3(ax, "wall_face_in",    Ltot * 0.84, ys + T, F + he * 0.55)
    zone3(ax, "wall_mid",        Ltot * 0.40, ys + T * 0.5, F + H * 0.40)
    zone3(ax, "wall_slope",      Ltot * 0.09, ys + T * 0.5, F + he)
    zone3(ax, "parapet",         Ltot * 0.5, ys + T * 0.5, zt)
    zone3(ax, "footing_toe",     Ltot * 0.5, ys * 0.5, F)
    zone3(ax, "footing_heel",    Ltot * 0.5, ys + T + heel * 0.5, F)
    zone3(ax, "cutoff_wall",     Ltot * 0.5, Wf * 0.94, F * 0.4)
    zone3(ax, "floor",           Ltot * 0.5, Wf * 0.5, F * 0.35)

    # ── Front profile (x, z): outer outline with the central box notch ──────
    def seg(x0, z0, x1, z1):             # straight (D) or stepped (E) wing top
        if wtype != "E":
            return [(x1, z1)]
        ns, out, cz = 3, [], z0
        for i in range(1, ns + 1):
            xi = x0 + (x1 - x0) * i / ns
            zi = z0 + (z1 - z0) * i / ns
            out += [(xi, cz), (xi, zi)]
            cz = zi
        return out

    lower = [(0, F), (wing, F), (wing, zbox), (wing + S, zbox), (wing + S, F), (Ltot, F)]
    if wtype == "D":
        # FLAT rectangular top — the elevation's sloping line is the dirt/fill
        # bank (earth hatching), NOT the concrete wall top.
        top = [(Ltot, zt), (0, zt)]
    else:
        # Type E genuinely steps its concrete top down on the wings.
        top = ([(Ltot, ze)] + seg(Ltot, ze, wing + S, zt) + [(wing, zt)]
               + seg(wing, zt, 0, ze))
    prof = lower + top

    # box-culvert interior (dark recess) seen through the opening — drawn first
    face(ax, [(wing, ys + T, F), (wing + S, ys + T, F),
              (wing + S, ys + T, zbox), (wing, ys + T, zbox)], "#777", lw=0.8, z=2)
    face(ax, [(wing, ys, F), (wing + S, ys, F),
              (wing + S, ys + T, F), (wing, ys + T, F)], "#a4a4a4", lw=0.6, z=3)

    # wall solid: back face, rim, front face (notched), outline
    back = [(x, ys + T, z) for (x, z) in prof]
    front = [(x, ys, z) for (x, z) in prof]
    face(ax, back, "#bcbcbc", lw=0.8, z=3)
    rim = []
    n = len(prof)
    for i in range(n):
        (x0, z0), (x1, z1) = prof[i], prof[(i + 1) % n]
        rim.append([(x0, ys, z0), (x1, ys, z1), (x1, ys + T, z1), (x0, ys + T, z0)])
    rim.sort(key=_depth_key, reverse=True)
    for q in rim:
        horiz = abs(q[0][2] - q[1][2]) < 0.05
        face(ax, q, FACE_TOP if horiz else FACE_R, lw=0.7, z=4)
    face(ax, front, CONCRETE, lw=1.3, z=5)
    ax.add_patch(mpatches.Polygon([P(*(x, ys, z)) for (x, z) in prof], closed=True,
                                  fill=False, ec=OUTLINE, lw=1.5, zorder=6))

    # ════════════════════════ DIMENSIONS ════════════════════════════════════
    # S — box span, across the opening
    a, b = P(wing, ys, F), P(wing + S, ys, F)
    dim_line(ax, (a[0], a[1] - 0.6), (b[0], b[1] - 0.6), f"S = {ft(S)}",
             off=(0, -0.28), fs=8)
    for pt in (a, b):
        ax.plot([pt[0], pt[0]], [pt[1], pt[1] - 0.6], color=DIM, lw=0.4, zorder=8)
    # H (wall) + Hb (box) ladder on the left of the box opening
    lx = P(wing, ys, 0)[0] - 0.4
    for (z0, z1, lbl, fs) in [(F, zbox, f"box H = {ft(Hb)}", 7.5),
                              (F, zt, f"H = {ft(H)}", 9)]:
        p0, p1 = P(wing, ys, z0), P(wing, ys, z1)
        off = -0.6 if z1 == zt else 0.0
        ax.plot([p0[0], lx + off], [p0[1], p0[1]], color=DIM, lw=0.4, zorder=8)
        ax.plot([p1[0], lx + off], [p1[1], p1[1]], color=DIM, lw=0.4, zorder=8)
        dim_line(ax, (lx + off, p0[1]), (lx + off, p1[1]), lbl, off=(-0.5, 0), fs=fs)
    # LOW (each wing) along the front-bottom
    e, f2 = P(0, ys, 0), P(wing, ys, 0)
    for pt in (e, f2):
        ax.plot([pt[0], pt[0]], [pt[1], pt[1] - 1.1], color=DIM, lw=0.4, zorder=8)
    dim_line(ax, (e[0], e[1] - 1.1), (f2[0], f2[1] - 1.1),
             f"wing LOW = {ft(wing)}", off=(0, -0.3), fs=8)
    # callouts
    leader(ax, xy=P(wing + S, ys, zbox + (zt - zbox) * 0.5),
           xytext=(P(wing + S, ys, zt)[0] + 1.2, P(wing + S, ys, zt)[1] + 0.4),
           text=f"wall T = {inch_in(T * 12)}", ha="left")
    leader(ax, xy=P(Ltot, Wf * 0.5, 0), xytext=(P(Ltot, Wf, 0)[0] + 1.2,
           P(Ltot, Wf, 0)[1] + 0.2), text=f"footing F = {inch_in(F * 12)}", ha="left")

    sub = ("wings step down (concrete)" if wtype == "E"
           else "flat rectangular wall (fill slopes against it)")
    ax.text(0.5, 0.95, f"Type {wtype} straight — box opening, {sub}",
            transform=ax.transAxes, ha="center", va="top", fontsize=8.5,
            color="#666", style="italic")
    finish(ax, f"BOX CULVERT WINGWALL — ISOMETRIC  ({plan})" if title else None)
    return to_png(fig)


def wingwall_iso(H=8.0, low_ft=12.0, wtype="A", load_case=1, plan="D84",
                 box_span=8.0, box_height=5.0, title=True) -> bytes:
    """
    Isometric of a box-culvert wingwall.

    A/B/C (D84): FLARED single wing — tapered retaining wall (this function).
    D/E   (D85): STRAIGHT wall across the box face with the box opening + wings
                 sloping (D) / stepping (E) down — delegated to _straight_wingwall.

    H        wall height over the box (ft)      low_ft  wing length each side (ft)
    box_span/box_height  RCB opening (D/E)      load_case  1/2/3 (label only)
    """
    if wtype in ("D", "E"):
        return _straight_wingwall(H, low_ft, box_span, box_height, wtype, plan, title)

    LOW = low_ft
    sec = _b3_1_section(load_case, H)            # real B3-1 table dims (or None)
    if sec:
        T, F, C, W, Tb = sec["T"], sec["F"], sec["C"], sec["W"], sec["Tb"]
        heel, B, design_h = sec["heel"], sec["B"], sec["design_h"]
    else:                                        # representative fallback
        T = max(1.0, 0.09 * H); F = max(1.0, 0.10 * H); C = max(0.75, 0.15 * H)
        Tb = T + 0.11 * H; heel = max(1.0, 0.22 * H); W = C + Tb + heel
        B = W - C; design_h = H                  # keep C + B = W in fallback too
    h_toe = max(1.2, 0.15 * H)        # wall height at the toe end

    fig, ax = fig_ax(12.0, 8.0)

    # ── Footing slab (toe C + stem base Tb + heel B) ───────────────────────
    contact_shadow(ax, 0, 0, LOW, W)
    box(ax, 0, 0, 0, LOW, W, F, top=FACE_TOP, left=FACE_L, right=FACE_R,
        lw=1.6, zbase=2)

    # ── Bar-tag zones ────────────────────────────────────────────────────────
    # A/B/C stems ARE Retaining Wall Type 1 by load case, so they carry the same
    # curtain and footing names. The wall tapers from the box end to the toe, so
    # the two height bands are taken at the tall end where they separate.
    zone3(ax, "stem_face_air",   LOW * 0.45, C, F + H * 0.50)
    zone3(ax, "stem_face_earth", LOW * 0.45, C + T, F + H * 0.50)
    zone3(ax, "stem_upper",      LOW * 0.18, C, F + H * 0.80)
    zone3(ax, "stem_lower",      LOW * 0.18, C, F + H * 0.26)
    zone3(ax, "stem_base",       LOW * 0.70, C, F + h_toe * 0.30)
    zone3(ax, "stem_top",        LOW * 0.30, C + T * 0.5, F + H * 0.92)
    zone3(ax, "wall_mid",        LOW * 0.58, C + T * 0.5, F + H * 0.34)
    zone3(ax, "footing_toe",     LOW * 0.5, C * 0.5, F)
    zone3(ax, "footing_heel",    LOW * 0.5, C + Tb + (W - C - Tb) * 0.5, F)
    zone3(ax, "floor",           LOW * 0.5, W * 0.5, F * 0.35)

    # ── Stem top-edge profile (x, z), box face -> toe ───────────────────────
    z_box, z_toe = F + H, F + h_toe
    if wtype == "E":                 # stepped top
        ns = 4
        pts = [(LOW * i / ns, F + H - (H - h_toe) * i / ns) for i in range(ns + 1)]
        edge = [pts[0]]
        for i in range(1, len(pts)):
            edge.append((pts[i][0], edge[-1][1]))   # run
            edge.append((pts[i][0], pts[i][1]))     # drop
    else:                            # smooth taper
        edge = [(0, z_box), (LOW, z_toe)]

    # ── Battered stem: front vertical at y=C; back leans from C+T (top) to
    #    C+Tb (base) — the classic retaining-wall wedge section ──────────────
    prof = [(0, F), (LOW, F)] + list(reversed(edge))        # front elevation profile
    front = [(x, C, z) for (x, z) in prof]
    front_top = [(x, C, z) for (x, z) in edge]
    back_top = [(x, C + T, z) for (x, z) in edge]
    back_face = back_top + [(LOW, C + Tb, F), (0, C + Tb, F)]
    top_strip = front_top + list(reversed(back_top))
    box_end = [(0, C, F), (0, C + Tb, F), (0, C + T, z_box), (0, C, z_box)]
    toe_end = [(LOW, C, F), (LOW, C + Tb, F), (LOW, C + T, z_toe), (LOW, C, z_toe)]

    face(ax, back_face, FACE_R, lw=1.0, z=3)               # battered back (far)
    face(ax, top_strip, FACE_TOP, lw=0.8, z=4)             # wall top (thin = T)
    face(ax, box_end, FACE_L, lw=1.0, z=4)                 # box-end wedge section
    face(ax, toe_end, FACE_R, lw=0.8, z=4)                 # toe-end section
    face(ax, front, CONCRETE, lw=1.4, z=5)                 # front face (near)
    ax.add_patch(mpatches.Polygon([P(*(x, C, z)) for (x, z) in prof], closed=True,
                                  fill=False, ec=OUTLINE, lw=1.6, zorder=6))

    # ════════════════════════ DIMENSIONS ════════════════════════════════════
    # Left ladder at the box-face end: F (footing) then H (wall above footing).
    # H is tied to the STEM FRONT FACE (y=C) so its ticks land exactly on the
    # top of footing and top of wall (at y=0 the top tick floated below the
    # visible wall top by C*sin(ISO)).
    hx = min(P(0, 0, 0)[0], P(0, C, 0)[0]) - 1.5
    for (yref, z0, z1, lbl, fs) in [
            (0, 0, F, f"F = {inch_in(F * 12)}", 7.5),
            (C, F, F + H, f"H = {ft(H)}", 9)]:
        p0, p1 = P(0, yref, z0), P(0, yref, z1)
        ax.plot([p0[0], hx], [p0[1], p0[1]], color=DIM, lw=0.4, zorder=8)
        ax.plot([p1[0], hx], [p1[1], p1[1]], color=DIM, lw=0.4, zorder=8)
        dim_line(ax, (hx, p0[1]), (hx, p1[1]), lbl, off=(-0.62, 0), fs=fs)
    # LOW — along the front-bottom edge (box -> toe)
    a, b = P(0, 0, 0), P(LOW, 0, 0)
    for pt in (a, b):
        ax.plot([pt[0], pt[0]], [pt[1], pt[1] - 1.0], color=DIM, lw=0.4, zorder=8)
    dim_line(ax, (a[0], a[1] - 1.0), (b[0], b[1] - 1.0),
             f"LOW = {ft(LOW)}", off=(0, -0.32), fs=9)
    # W (footing width) — at the toe end, receding, pushed well clear to the right
    cc, dd = P(LOW, 0, 0), P(LOW, W, 0)
    for pt in (cc, dd):
        ax.plot([pt[0], pt[0] + 1.5], [pt[1], pt[1] - 0.95], color=DIM, lw=0.4, zorder=8)
    dim_line(ax, (cc[0] + 1.5, cc[1] - 0.95), (dd[0] + 1.5, dd[1] - 0.95),
             f"W = {ft(W)}", off=(0.55, -0.2), fs=8)

    # ── Callouts — each kept on its own side, short single leaders ─────────
    # T (stem top thickness) — box-end top, label upper-left
    pst = P(0, C + T * 0.5, F + H)
    leader(ax, xy=pst, xytext=(pst[0] - 1.7, pst[1] + 0.5),
           text=f"T = {inch_in(T * 12)} (top)", ha="right")
    # toe C — front footing ledge, label lower-left (clear of LOW)
    ptoe = P(LOW * 0.3, C * 0.5, F)
    leader(ax, xy=ptoe, xytext=(ptoe[0] - 1.9, ptoe[1] - 1.0),
           text=f"toe C = {ft(C)}", ha="right")
    # B — plan dimension: stem FRONT face at the base -> heel end (C + B = W).
    # Drawn on the footing top at the toe end, offset out past the toe like W.
    ba, bb = P(LOW, C, F), P(LOW, W, F)
    ba2, bb2 = P(LOW + 1.6, C, F), P(LOW + 1.6, W, F)
    for p, q in ((ba, ba2), (bb, bb2)):
        ax.plot([p[0], q[0]], [p[1], q[1]], color=DIM, lw=0.4, zorder=8)
    dim_line(ax, ba2, bb2, f"B = {ft(B)}", off=(0.62, 0.18), fs=8)

    b31 = {1: "B3-1A", 2: "B3-1B", 3: "B3-1C"}.get(load_case, "")
    dh = f", design H {ft(design_h)}" if abs(design_h - H) > 0.05 else ""
    src = "B3-1 table" if sec else "est."
    ax.text(0.5, 0.95,
            f"Type {wtype}  Case {load_case} ({b31}){dh}  —  stem/footing per {src}",
            transform=ax.transAxes, ha="center", va="top", fontsize=8.5,
            color="#666", style="italic")
    if title:
        finish(ax, f"BOX CULVERT WINGWALL — ISOMETRIC  ({plan})")
    else:
        finish(ax, None)
    return to_png(fig)


# -- Saved view gallery --------------------------------------------------------
GALLERY_VIEWS = [
    ("ww_typeA_h8.png",   dict(H=8.0,  low_ft=12.0, wtype="A", load_case=1, plan="D84")),
    ("ww_typeB_h12.png",  dict(H=12.0, low_ft=18.0, wtype="B", load_case=2, plan="D84")),
    ("ww_typeD_straight.png", dict(H=7.0, low_ft=6.0, wtype="D", plan="D85",
                                   box_span=8.0, box_height=5.0)),
    ("ww_typeE_stepped.png",  dict(H=9.0, low_ft=8.0, wtype="E", plan="D85",
                                   box_span=8.0, box_height=6.0)),
]


def save_gallery(out_dir: str) -> list[str]:
    os.makedirs(out_dir, exist_ok=True)
    written = []
    for fname, kw in GALLERY_VIEWS:
        png = wingwall_iso(**kw)
        path = os.path.join(out_dir, fname)
        with open(path, "wb") as f:
            f.write(png)
        written.append(path)
        print(f"wrote {path}  ({len(png)} bytes)")
    return written


if __name__ == "__main__":
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..",
                                        "static", "diagrams"))
    save_gallery(os.path.join(base, "wingwall_views"))
