"""
ret_wall_iso.py -- Isometric ("3D-fold") view of a Caltrans Retaining Wall
Type 1 (Standard Plans B3-1A/B/C).

Unlike the box-culvert wingwall (which tapers or steps down over its length),
the standalone retaining wall is a CONSTANT-height prism: a battered stem of
height H running the full wall length LOW, on a footing of width W, with an
optional shear key under the footing. All section dims come from the verified
B3-1 tables by load case + design height.

Built on web/iso_common.py, same house style as wingwall_iso.py.

Axes:
    x -> length along the wall (0 .. LOW)
    y -> section depth: toe front at 0, heel end at W (footing width)
    z -> vertical: bottom of footing at 0, top of wall at F + H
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


def _section(case, H):
    """Real B3-1 section dims by load case + height. Returns ft values + design
    H, or None (caller falls back to a representative estimate)."""
    try:
        from vistadetail.engine.wingwall_tables import lookup_case_row
        r = lookup_case_row(int(case), H)
    except Exception:
        return None
    # B3-1 plan convention: toe C + heel-side B = total footing width W exactly.
    assert round(r["C"]) + round(r["B"]) == round(r["W"]), (
        f"B3-1 case {case} H={H}: C ({r['C']}\") + B ({r['B']}\") "
        f"!= W ({r['W']}\") — table row desynced from C + B = W")
    T = r["T"] / 12.0
    Tb = T + _parse_batter(r.get("batter")) * H       # base thickness (batter x H)
    return dict(T=T, F=r["F"] / 12.0, C=r["C"] / 12.0, B=r["B"] / 12.0,
                W=r["W"] / 12.0, Tb=Tb, batter=str(r.get("batter", "")),
                design_h=r["design_h_ft"])


def _key_depth_ft(case, design_h_ft):
    """Optional shear-key depth (ft) from the per-case 2025 section bands."""
    try:
        from vistadetail.engine.rules.caltrans_ret_wall_rules import (
            _KEY_DEPTH_BANDS, _h_band,
        )
        return _h_band(_KEY_DEPTH_BANDS[int(case)], design_h_ft) / 12.0
    except Exception:
        return 12.0 / 12.0


def ret_wall_iso(design_h_ft=10.0, wall_len_ft=50.0, case=1, shear_key=False,
                 title=True) -> bytes:
    """Isometric of a Caltrans Retaining Wall Type 1 (B3-1A/B/C).

    design_h_ft  design height H (ft)     wall_len_ft  wall length LOW (ft)
    case         1/2/3 -> B3-1A/B/C       shear_key    draw the optional key
    """
    H = float(design_h_ft)
    # Wall length is drawn foreshortened so a long wall still reads as 3D; the
    # LOW dimension prints the true length regardless.
    LOW_true = float(wall_len_ft)
    LOW = max(6.0, min(LOW_true, max(2.2 * H, 12.0)))

    sec = _section(case, H)
    if sec:
        T, F, C, B, W, Tb = (sec["T"], sec["F"], sec["C"], sec["B"],
                             sec["W"], sec["Tb"])
        batter, design_h = sec["batter"], sec["design_h"]
    else:                                             # representative fallback
        T = max(1.0, 0.09 * H); F = max(1.0, 0.10 * H); C = max(0.75, 0.15 * H)
        Tb = T + 0.11 * H; W = C + Tb + max(1.0, 0.22 * H)
        B = W - C; batter = ""; design_h = H

    z_top = F + H
    fig, ax = fig_ax(12.0, 8.5)

    # ── Footing slab (W wide x F thick x LOW long) ─────────────────────────
    contact_shadow(ax, 0, 0, LOW, W)
    box(ax, 0, 0, 0, LOW, W, F, top=FACE_TOP, left=FACE_L, right=FACE_R,
        lw=1.6, zbase=2)

    # ── Optional shear key: a block hung under the footing at W/3 from heel ──
    if shear_key:
        kd = _key_depth_ft(case, design_h)
        kw = min(1.5, max(0.9, W * 0.14))             # key width in section
        ky0 = max(0.2, W * (2.0 / 3.0) - kw / 2.0)    # W/3 from the heel end
        ky1 = ky0 + kw
        box(ax, 0, ky0, -kd, LOW, kw, kd, top=FACE_TOP, left=FACE_L,
            right=FACE_R, lw=1.2, zbase=1)
        # Callout at the NEAR end (x=0), routed down-left so it clears the W
        # dimension that sits off the far end.
        kp = P(0, (ky0 + ky1) / 2.0, -kd)
        leader(ax, xy=kp, xytext=(kp[0] - 1.6, kp[1] - 0.9),
               text=f"key {inch_in(kd * 12)} deep (W/3)", ha="right")

    # ── Battered stem: front vertical at y=C, back leans from C+T (top) to
    #    C+Tb (base). A constant-height prism reads as a SOLID block only if we
    #    draw the three faces a front-left view actually sees — front, top, and
    #    the near-end section. Drawing the far back face too makes the thin wall
    #    look like a hollow open channel (Waldo 2026-07-06), so it is omitted;
    #    the top cap's far edge carries the back outline. ─────────────────────
    prof = [(0, F), (LOW, F), (LOW, z_top), (0, z_top)]     # front elevation (y=C)
    front = [(x, C, z) for (x, z) in prof]
    top_strip = [(0, C, z_top), (LOW, C, z_top),
                 (LOW, C + T, z_top), (0, C + T, z_top)]
    # near-end section (the "cut" face): a wedge showing the batter, drawn as a
    # clearly-toned solid so the wall reads filled, not open.
    heel_end = [(0, C, F), (0, C + Tb, F), (0, C + T, z_top), (0, C, z_top)]

    # ── Bar-tag zones ────────────────────────────────────────────────────────
    # The two stem curtains, the two footing halves, and the height bands the
    # splice tiers use. C is the toe face, C+Tb the heel side of the base.
    zone3(ax, "stem_face_air",   LOW * 0.5, C, F + H * 0.55)
    zone3(ax, "stem_face_earth", LOW * 0.5, C + T, F + H * 0.55)
    zone3(ax, "stem_upper",      LOW * 0.72, C, F + H * 0.80)
    zone3(ax, "stem_lower",      LOW * 0.72, C, F + H * 0.28)
    zone3(ax, "stem_base",       LOW * 0.28, C, F + H * 0.06)
    zone3(ax, "footing_toe",     LOW * 0.5, C * 0.5, F)
    zone3(ax, "footing_heel",    LOW * 0.5, (C + Tb + W) / 2.0, F)
    zone3(ax, "floor",           LOW * 0.5, W * 0.5, F * 0.35)

    face(ax, heel_end, FACE_R, lw=1.0, z=4)               # near-end cut section
    face(ax, top_strip, FACE_L, lw=0.8, z=5)              # wall top (thin = T)
    face(ax, front, CONCRETE, lw=1.4, z=6)                # front (toe) face
    # closed silhouette: front elevation + the top cap's far (back-top) edge
    sil = ([P(*(x, C, z)) for (x, z) in [(0, F), (LOW, F), (LOW, z_top)]]
           + [P(LOW, C + T, z_top), P(0, C + T, z_top), P(0, C, z_top)])
    ax.add_patch(mpatches.Polygon(sil, closed=True, fill=False, ec=OUTLINE,
                                  lw=1.6, zorder=7))
    # front-face top edge, drawn over the cap so the fold reads crisp
    fa, fb = P(0, C, z_top), P(LOW, C, z_top)
    ax.plot([fa[0], fb[0]], [fa[1], fb[1]], color=OUTLINE, lw=1.4, zorder=7)

    # ── Subtle steel hint: D bars lying flat on the footing top over the heel
    #    (dashed transverse). Stem verticals are intentionally NOT drawn — lines
    #    inside the wall read as a hollow void (Waldo 2026-07-06). ────────────
    for j in range(1, 4):
        yj = C + Tb + (W - (C + Tb)) * j / 4.0
        a, b = P(0.6, yj, F + 0.02), P(LOW - 0.6, yj, F + 0.02)
        ax.plot([a[0], b[0]], [a[1], b[1]], color="#8f8f8f", lw=0.7,
                ls=(0, (4, 3)), zorder=3)

    # ════════════════════════ DIMENSIONS ════════════════════════════════════
    # Left ladder at the near end: F (footing) then H (wall), tied to y=C so the
    # H ticks land on top-of-footing and top-of-wall exactly.
    hx = min(P(0, 0, 0)[0], P(0, C, 0)[0]) - 1.5
    for (yref, z0, z1, lbl, fs) in [
            (0, 0, F, f"F = {inch_in(F * 12)}", 7.5),
            (C, F, z_top, f"H = {ft(H)}", 9)]:
        p0, p1 = P(0, yref, z0), P(0, yref, z1)
        ax.plot([p0[0], hx], [p0[1], p0[1]], color=DIM, lw=0.4, zorder=8)
        ax.plot([p1[0], hx], [p1[1], p1[1]], color=DIM, lw=0.4, zorder=8)
        dim_line(ax, (hx, p0[1]), (hx, p1[1]), lbl, off=(-0.62, 0), fs=fs)
    # LOW — front-bottom edge
    a, b = P(0, 0, 0), P(LOW, 0, 0)
    for pt in (a, b):
        ax.plot([pt[0], pt[0]], [pt[1], pt[1] - 1.0], color=DIM, lw=0.4, zorder=8)
    low_lbl = f"LOW = {ft(LOW_true)}"
    dim_line(ax, (a[0], a[1] - 1.0), (b[0], b[1] - 1.0), low_lbl,
             off=(0, -0.32), fs=9)
    # W (footing width) — far end, receding, pushed clear to the right
    cc, dd = P(LOW, 0, 0), P(LOW, W, 0)
    for pt in (cc, dd):
        ax.plot([pt[0], pt[0] + 1.5], [pt[1], pt[1] - 0.95], color=DIM, lw=0.4, zorder=8)
    dim_line(ax, (cc[0] + 1.5, cc[1] - 0.95), (dd[0] + 1.5, dd[1] - 0.95),
             f"W = {ft(W)}", off=(0.55, -0.2), fs=8)

    # ── Callouts ───────────────────────────────────────────────────────────
    pst = P(0, C + T * 0.5, z_top)
    leader(ax, xy=pst, xytext=(pst[0] - 1.7, pst[1] + 0.5),
           text=f"T = {inch_in(T * 12)} (top)", ha="right")
    if batter:
        pbk = P(LOW, C + (T + Tb) / 2.0, F + H * 0.5)
        leader(ax, xy=pbk, xytext=(pbk[0] + 1.5, pbk[1] + 0.4),
               text=f"batter {batter}", ha="left")
    ptoe = P(LOW * 0.32, C * 0.5, F)
    leader(ax, xy=ptoe, xytext=(ptoe[0] - 1.9, ptoe[1] - 1.0),
           text=f"toe C = {ft(C)}", ha="right")
    # B — plan dim: stem front face at base -> heel end (C + B = W), on the
    # footing top at the far end, offset past the toe like W.
    ba, bb = P(LOW, C, F), P(LOW, W, F)
    ba2, bb2 = P(LOW + 1.6, C, F), P(LOW + 1.6, W, F)
    for p, q in ((ba, ba2), (bb, bb2)):
        ax.plot([p[0], q[0]], [p[1], q[1]], color=DIM, lw=0.4, zorder=8)
    dim_line(ax, ba2, bb2, f"B = {ft(B)}", off=(0.62, 0.18), fs=8)

    b31 = {1: "B3-1A", 2: "B3-1B", 3: "B3-1C"}.get(int(case), "")
    dh = f", design H {ft(design_h)}" if abs(design_h - H) > 0.05 else ""
    src = "B3-1 table" if sec else "est."
    key_txt = " + shear key" if shear_key else ""
    ax.text(0.5, 0.95,
            f"Case {int(case)} ({b31}){dh}{key_txt}  —  stem/footing per {src}",
            transform=ax.transAxes, ha="center", va="top", fontsize=8.5,
            color="#666", style="italic")
    finish(ax, "RETAINING WALL TYPE 1 — ISOMETRIC  (B3-1A/B/C)" if title else None)
    return to_png(fig)


if __name__ == "__main__":
    out = "/private/tmp/claude-501/-Users-osmb-VistaSteel-RebarGenerator/3b54f79e-6808-44c6-a4a7-04b5c1610c82/scratchpad/iso"
    os.makedirs(out, exist_ok=True)
    for fname, kw in [
        ("RW_case1_h10.png", dict(design_h_ft=10, wall_len_ft=50, case=1)),
        ("RW_case2_h20_key.png", dict(design_h_ft=20, wall_len_ft=30, case=2, shear_key=True)),
        ("RW_case3_h30.png", dict(design_h_ft=30, wall_len_ft=40, case=3)),
    ]:
        open(f"{out}/{fname}", "wb").write(ret_wall_iso(**kw))
        print("wrote", fname)
