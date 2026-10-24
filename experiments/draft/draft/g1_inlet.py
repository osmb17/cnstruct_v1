"""
G Inlet, Type G1 (Caltrans D72B) — one geometry object, two views.

The engine barlist is the engineering contract, D72B is the drafting
authority, and where the engine gives a COUNT but not a POSITION the drawing
says so instead of pretending.

Frames (inches):
    PLAN         x along the 3'-0" interior (L), y along the 2'-0" interior (W)
    SECTION A-A  x across the 2'-0" width, z up, 0 at the bottom of the slab.
                 D72B's A-A looks along the 3'-0" length, so it cuts the two
                 LONG walls and sees the W-direction bars in-plane.

WHAT D72B SHOWS (2025 book page 229, "PLAN TYPE G1" and "SECTION A-A"):
  * a box, walls T, interior 2'-0" x 2'-11 3/8", grate Type 24 in a frame
  * A-A: two walls, an 8" bottom slab, "#4 @ 9" bottom mat, "#4 [ @ 6 ALL
    AROUND TOP 2'-0" Min", "WALL Reinf, SEE TABLE C" below that, H from top
    of wall to flowline (6'-6" Max), an optional const jt at the flowline,
    ONE column of horizontal-bar dots per wall with the vertical bar line
    beside it, the vertical's foot turning into the slab, and a pipe stub
    (1:1 / 4:1 fill, 6" Max above the flowline)
  * D72F Note 3: bars centred in the wall, horizontal bars on the exterior
    face; bottom slab 3" clear at the interior face

WHAT THE ENGINE SAYS (rule_g1_*): interior FIXED at 36" x 24" (Dane's 7-16
barlist; the plan's 2'-11 3/8" is not carried), only H and T vary; bar
lengths = interior + 2T - 6 (3" clear each end); horizontal U-bars with 12"
corner legs, #4 in the top 2'-0" (4 courses per wall) and #3 below
(floor((H-24)/6) + 2 courses per wall); #3 verticals all around, L with a 12"
foot, leg H + 3; #4 mat 5 + 4. No slab thickness, no pipe, no grate frame.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from vistadetail.engine.bend_types import l_bar_legs, u_bar_legs

from .g2_inlet import G2Bar
from .headwall_section import _DB, _spread

# D72B SECTION A-A. Not engine values.
SLAB_T = 8.0               # "8"" bottom slab
COV = 2.0                  # top-of-wall cover for the vertical (D72F Note 3 top slab 2")
COV_SLAB = 3.0             # slab, interior face (D72F Note 3)
END_CLR = 3.0              # engine: "interior + 2T - 6 = 3" clear each end"
TOP_ZONE = 24.0            # "#4 [ @ 6 ALL AROUND TOP 2'-0" Min"
WALL_SP = 6.0              # @ 6 (Table C and the top zone)
GRATE_FRAME = 2.0          # frame seat drawn in plan, a presentation constant
L_INT, W_INT = 36.0, 24.0  # the engine's fixed interior (rule constants)


@dataclass
class G1Inlet:
    T: float
    H: float                        # grate to flowline (the engine's H)
    L: float                        # exterior along the 3' interior
    W: float                        # exterior along the 2' interior
    l_cl: float                     # engine "ring CL long"  = L - 6
    w_cl: float                     # engine "ring CL short" = W - 6
    aa_bars: list = field(default_factory=list)
    plan_bars: list = field(default_factory=list)
    omitted_aa: dict = field(default_factory=dict)
    omitted_plan: dict = field(default_factory=dict)
    flags: list = field(default_factory=list)

    @property
    def zt(self) -> float:          # top of wall above the slab bottom
        return SLAB_T + self.H

    @property
    def z_fl(self) -> float:        # flowline = top of slab
        return SLAB_T

    def aa_bar(self, gid):
        return next((b for b in self.aa_bars if b.gid == gid), None)

    def plan_bar(self, gid):
        return next((b for b in self.plan_bars if b.gid == gid), None)

    def open_conventions(self) -> list[str]:
        out = [
            'G1: the 8" bottom slab is drawn from D72B SECTION A-A. The engine '
            "carries no slab thickness; the bottom mat and the verticals' 12\" "
            "feet are placed in it by the drawing (mat 3\" clear of the "
            "flowline, D72F Note 3).",
            "G1: the interior is the engine's fixed 3'-0\" x 2'-0\" (Dane's "
            "model). D72B prints 2'-11 3/8\" for the long side; the 5/8\" is "
            "not carried by the engine and is not drawn.",
            "G1: the pipe stub, its 1:1 / 4:1 fill and the grate frame recess "
            "on D72B A-A are NOT drawn. None exists in the engine (no pipe "
            "input on G1).",
            "G1: verticals are drawn on the wall centreline and the horizontal "
            "dots touch them on the exterior side (D72F Note 3: bars centred, "
            "horizontals on the exterior face). In plan TW is nested one bar "
            "diameter inside TL where the two families share a corner.",
        ]
        out += self.flags
        return out


def build(bars, params_raw: dict) -> G1Inlet:
    T = max(6.0, float(params_raw.get("wall_thick_in", 6) or 6))
    H = float(params_raw["y_dim_ft"]) * 12.0
    L, W = L_INT + 2 * T, W_INT + 2 * T
    g = G1Inlet(T=T, H=H, L=L, W=W, l_cl=L - 2 * END_CLR, w_cl=W - 2 * END_CLR)
    by_rule: dict = {}
    for r in bars:
        by_rule.setdefault(r.source_rule, []).append(r)
    _place_aa(g, by_rule)
    _place_plan(g, by_rule)
    return g


def _find(rules, rule, mark):
    return next((r for r in rules.get(rule, []) if r.rule_mark == mark), None)


# ── SECTION A-A ─────────────────────────────────────────────────────────────

def _place_aa(g: G1Inlet, rules: dict) -> None:
    """The two long walls in section, the slab, and every bar A-A shows."""
    T, W, zt = g.T, g.W, g.zt
    db3, db4 = _DB["#3"], _DB["#4"]
    xc_l, xc_r = T / 2.0, W - T / 2.0             # wall centrelines

    # ── BM1: the 2'-6" mat bars lie IN the page (W direction) ─────────────
    r = _find(rules, "rule_g1_bottom_mat", "BM1")
    z_bm1 = SLAB_T - COV_SLAB - db4 / 2.0         # top of bar 3" below the flowline
    if r:
        b = G2Bar("BM1", r.size, r.qty, r.length_in, "path", note='@ 9" OC')
        x0 = (W - r.length_in) / 2.0              # engine: W - 6, centred
        b.path = [("M", x0, z_bm1), ("L", x0 + r.length_in, z_bm1)]
        b.anchors = {"left": (x0 + 1.5, z_bm1), "mid": (W / 2.0, z_bm1)}
        g.aa_bars.append(b)

    # ── BM2: the 3'-6" mat bars cross the page as dots ────────────────────
    r = _find(rules, "rule_g1_bottom_mat", "BM2")
    if r:
        z = z_bm1 - db4                           # under the in-plane course
        xs = _spread(COV_SLAB + 1.0, W - COV_SLAB - 1.0, r.qty)
        b = G2Bar("BM2", r.size, r.qty, r.length_in, "dots", note='@ 9" OC')
        b.dots = [(x, z) for x in xs]
        b.anchors = {"right": (xs[-1], z)}
        g.aa_bars.append(b)
        sp = (xs[-1] - xs[0]) / max(1, r.qty - 1)
        if abs(sp - 9.0) > 0.5:
            g.flags.append(
                f"BM2: {r.qty} bars (ceil(24/9) + 1) across the {W:g}\" slab "
                f"sit at {sp:.1f}\" here, not the 9\" the note names; the "
                "engine gives the count only. Which course is on top is "
                "unstated; BM2 is drawn under BM1.")

    # ── VB: one vertical per wall, L with a 12" foot into the slab ────────
    r = _find(rules, "rule_g1_wall_bars", "VB")
    z_foot = SLAB_T - COV_SLAB + db3 / 2.0        # foot on the mat's cover plane
    if r:
        long_leg, short_leg = l_bar_legs(r)
        leg, foot = float(long_leg or g.H + 3.0), float(short_leg or 12.0)
        cap = zt - COV
        b = G2Bar("VB", r.size, r.qty, r.length_in, "path", note='@ 6" OC')
        path = []
        for xc, inward in ((xc_l, +1.0), (xc_r, -1.0)):
            z_top = z_foot + leg
            path += [("M", xc + inward * foot, z_foot), ("L", xc, z_foot),
                     ("L", xc, min(z_top, cap))]
        if z_foot + leg > cap + 1e-6:
            over = z_foot + leg - cap
            g.flags.append(
                f"VB: leg a = H + 3 = {leg:g}\" from a foot 3\" below the "
                f"flowline reaches {z_foot + leg - zt:+.2f}\" of the top of "
                f"wall, {over:.2f}\" past the 2\" cover line. Drawn to the "
                "cover line; where the bar actually stops is a Dane question.")
        b.path = path
        b.anchors = {"left_mid": (xc_l, z_foot + (cap - z_foot) * 0.42),
                     "right_mid": (xc_r, z_foot + (cap - z_foot) * 0.3),
                     "foot": (xc_l + foot * 0.55, z_foot)}
        g.aa_bars.append(b)

    # ── TL / HL: horizontals in the long walls, one dot column per wall ───
    # Dots sit on the exterior side of the vertical, touching it.
    off = db3 / 2.0 + db4 / 2.0
    xd_l, xd_r = xc_l - off, xc_r + off
    r = _find(rules, "rule_g1_wall_bars", "TL")
    z_top0 = zt - COV - db4 / 2.0
    zs_top: list[float] = []
    if r and r.qty:
        per = r.qty // 2
        zs_top = [z_top0 - i * WALL_SP for i in range(per)]
        b = G2Bar("TL", r.size, r.qty, r.length_in, "dots", note='@ 6" OC, TOP 2\'-0"')
        b.dots = [(xd_l, z) for z in zs_top] + [(xd_r, z) for z in zs_top]
        b.anchors = {"left_top": (xd_l, zs_top[0]), "right_top": (xd_r, zs_top[0]),
                     "right_2": (xd_r, zs_top[min(1, per - 1)])}
        g.aa_bars.append(b)
        if zs_top[-1] < SLAB_T + COV_SLAB:
            g.flags.append(
                f"TL: {per} courses @ 6\" from the top cover need {(per - 1) * WALL_SP + COV + db4:g}\" "
                f"of wall; H = {g.H:g}\" leaves the lowest course {SLAB_T + COV_SLAB - zs_top[-1]:.1f}\" "
                "below the 3\" mat cover plane. Drawn where 6\" oc puts them.")

    r = _find(rules, "rule_g1_wall_bars", "HL")
    if r and r.qty:
        per = r.qty // 2
        zone_top = (zs_top[-1] if zs_top else z_top0 + WALL_SP) - WALL_SP
        zone_bot = SLAB_T + COV_SLAB
        if zone_top - zone_bot < -1e-6:
            g.omitted_aa["HL"] = (
                f"engine gives {r.qty} below the top 2'-0\" but H = {g.H:g}\" "
                "leaves no wall below that zone; not drawn")
            g.flags.append(
                f"HL/HW: the engine emits {per} courses per wall below the top "
                f"2'-0\" (floor((H-24)/6) + 2) at H = {g.H:g}\", where the top "
                "zone is the whole wall. There is no place for them; not drawn.")
        else:
            zs = _spread(zone_top, zone_bot, per) if per > 1 else [(zone_top + zone_bot) / 2]
            sp = (zone_top - zone_bot) / max(1, per - 1)
            b = G2Bar("HL", r.size, r.qty, r.length_in, "dots", note="BELOW TOP 2'-0\"")
            b.dots = [(xd_l, z) for z in zs] + [(xd_r, z) for z in zs]
            b.anchors = {"left_mid": (xd_l, zs[len(zs) // 2]),
                         "left_low": (xd_l, zs[-1]), "right_mid": (xd_r, zs[len(zs) // 2])}
            g.aa_bars.append(b)
            if abs(sp - WALL_SP) > 0.5:
                g.flags.append(
                    f"HL: the engine gives {per} courses per wall below the top "
                    f"2'-0\" (floor((H-24)/6) + 2). Over the {zone_top - zone_bot:g}\" "
                    f"left between the last top course and the mat cover that is "
                    f"{sp:.1f}\" oc, not the 6\" Table C names. Spread evenly here; "
                    "the engine states no positions.")

    g.omitted_aa.update({
        "TW": "top horizontal in the 2' walls; those walls are the far/near "
              "faces of this cut. See the plan",
        "HW": g.omitted_aa.get("HW", "below-top horizontal in the 2' walls; "
                                     "no cut crosses those walls"),
    })


# ── PLAN ────────────────────────────────────────────────────────────────────

def _place_plan(g: G1Inlet, rules: dict) -> None:
    """Plan carries the top course of horizontals (TL, TW) as the U-bars they
    are, and the vertical ring as dots. The mats and the lower courses are
    under them and are noted, not drawn."""
    T, L, W = g.T, g.L, g.W
    db3, db4 = _DB["#3"], _DB["#4"]
    yc_b, yc_t = T / 2.0, W - T / 2.0           # long walls (run along x)
    xc_l, xc_r = T / 2.0, L - T / 2.0           # short walls (run along y)

    # TL: in the long walls, mid = L - 6 along x, 12" legs up the short walls.
    r = _find(rules, "rule_g1_wall_bars", "TL")
    if r:
        tail, body, _ = u_bar_legs(r)
        mid, leg = float(body or g.l_cl), float(tail or 12.0)
        x0, x1 = (L - mid) / 2.0, (L + mid) / 2.0
        b = G2Bar("TL", r.size, r.qty, r.length_in, "lines", note='@ 6" OC, TOP 2\'-0"')
        for yc, s in ((yc_b, +1.0), (yc_t, -1.0)):
            b.lines += [((x0, yc), (x1, yc)),
                        ((x0, yc), (x0, yc + s * leg)),
                        ((x1, yc), (x1, yc + s * leg))]
        b.anchors = {"top_mid": (L * 0.62, yc_t), "bot_right": (L * 0.78, yc_b)}
        g.plan_bars.append(b)
        if abs(x0 - xc_l) > 0.01:
            g.flags.append(
                f"TL/TW: the engine's U-bar mid (interior + 2T - 6) puts the 12\" "
                f"corner legs {END_CLR:g}\" from the exterior face, i.e. "
                f"{xc_l - x0:.1f}\" off the centreline of a {T:g}\" wall. Drawn "
                "as scheduled; the T=6\" barlist could not show this.")

    # TW: in the short walls, mid = W - 6 along y, 12" legs along the long walls.
    r = _find(rules, "rule_g1_wall_bars", "TW")
    if r:
        tail, body, _ = u_bar_legs(r)
        mid, leg = float(body or g.w_cl), float(tail or 12.0)
        y0, y1 = (W - mid) / 2.0, (W + mid) / 2.0
        n = db4                                  # nest inside TL by one diameter
        b = G2Bar("TW", r.size, r.qty, r.length_in, "lines", note='@ 6" OC, TOP 2\'-0"')
        for xc, s in ((xc_l, +1.0), (xc_r, -1.0)):
            xx = xc + s * n
            b.lines += [((xx, y0 + n), (xx, y1 - n)),
                        ((xx, y0 + n), (xx + s * leg, y0 + n)),
                        ((xx, y1 - n), (xx + s * leg, y1 - n))]
        b.anchors = {"left_low": (xc_l + n, W * 0.36), "right_mid": (xc_r - n, W * 0.45)}
        g.plan_bars.append(b)

    # VB: the vertical ring, dots on the wall centreline, count from the engine.
    r = _find(rules, "rule_g1_wall_bars", "VB")
    if r and r.qty:
        ring = [(xc_l, yc_b), (xc_r, yc_b), (xc_r, yc_t), (xc_l, yc_t)]
        perim = 2.0 * ((xc_r - xc_l) + (yc_t - yc_b))
        pitch = perim / r.qty
        pts = []
        for i in range(r.qty):
            s = i * pitch
            for j in range(4):
                a, bpt = ring[j], ring[(j + 1) % 4]
                seg = abs(bpt[0] - a[0]) + abs(bpt[1] - a[1])
                if s <= seg + 1e-9:
                    t = s / seg
                    pts.append((a[0] + (bpt[0] - a[0]) * t, a[1] + (bpt[1] - a[1]) * t))
                    break
                s -= seg
        b = G2Bar("VB", r.size, r.qty, r.length_in, "dots", note='@ 6" OC')
        b.dots = pts
        left = [p_ for p_ in pts if abs(p_[0] - xc_l) < 1e-6]
        left.sort(key=lambda p_: p_[1])
        b.anchors = {"left_high": left[-2] if len(left) > 1 else left[-1], "bot": pts[1]}
        g.plan_bars.append(b)
        if abs(pitch - WALL_SP) > 0.5:
            g.flags.append(
                f"VB: {r.qty} verticals (round(ring/6) + 2) on a {perim:g}\" "
                f"centreline ring is {pitch:.2f}\" oc, not the 6\" the note names. "
                "Spread evenly around the ring here; the engine states no positions.")

    g.omitted_plan = {
        "HL": "below-top horizontal, under TL in the long walls; drawn in A-A",
        "HW": "below-top horizontal, under TW in the short walls; no cut crosses them",
        "BM1": "bottom mat; drawn in Section A-A",
        "BM2": "bottom mat; drawn in Section A-A",
    }
