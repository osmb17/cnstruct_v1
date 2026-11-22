"""
G2 Inlet (Caltrans D72B) — one geometry object, two views.

Same discipline as the headwall: the engine barlist is the engineering
contract, the standard plan is the drafting authority, and where the engine
gives a COUNT but not a POSITION the drawing says so instead of pretending.

Frames (inches):
    PLAN         x along X (the variable dimension), y along Y (fixed interior)
    SECTION C-C  x along X, z up, 0 at the bottom of the slab. Looks along Y,
                 so it cuts the two walls that run along Y (the short walls) and
                 sees the X-direction bars in-plane.

WHAT D72B SHOWS (2025 book page 229, "PLAN STANDARD TYPE G2 OR G4" and
"SECTION C-C"):
  * a box, walls T, X interior "2'-11 3/8" Min OR pipe penetration + 3"",
    Y interior "2'-11 3/8"" fixed; the grate (Type 24 or 18) against the right
    interior wall, L1 from the left interior wall to the grate
  * C-C cuts across X through the grate zone, viewed along Y
  * in C-C: two walls, a 10" bottom slab, "#5 @ 5" bottom mat, "#6 [ @ 4 ALL
    AROUND TOP 2'-0" Min", "WALL Reinf, SEE TABLE C" below that, an "8" Max"
    zone above the slab ("SEE GENERAL NOTE 8", optional const jt), H from top
    of slab to top of wall, ONE column of horizontal-bar dots per wall, and a
    vertical bar line per wall
  * the left wall carries the curb/gutter detail, the right wall the grate frame

WHAT THE ENGINE SAYS (rule_g2_geometry): X exterior is the input, X interior =
X - 2T; Y interior is FIXED at 36.0" (Dane's gold barlists, above the plan's
2'-11 3/8" minimum) so Y exterior = 36 + 2T; no slab thickness, no curb, no
grate-frame, no pipe diameter.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from vistadetail.engine.schema import fmt_inches

from vistadetail.engine.bend_types import l_legs_as_written

from .headwall_section import _DB, _spread

# D72B SECTION C-C. Not an engine value: the engine carries no slab thickness.
SLAB_T = 10.0
# The "8" Max" zone D72B dimensions above the slab (General Note 8, const jt).
NOTE8_ZONE = 8.0
# "#6 [ @ 4 ALL AROUND TOP 2'-0" Min" — the top zone the engine also uses.
TOP_ZONE = 24.0
COV = 2.0                  # wall face cover, both faces (D72B: 2" typ)
COV_SLAB = 3.0             # engine: "clearance = 6" = 3" cover each end"


@dataclass
class G2Bar:
    gid: str
    size: str
    qty: int
    length_in: float
    kind: str                       # "path" | "dots" | "lines"
    path: list = field(default_factory=list)
    dots: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    anchors: dict = field(default_factory=dict)
    note: str = ""
    confidence: str = "derived"     # derived | reference | assumed

    @property
    def tag(self) -> str:
        base = f"{self.gid}  {self.qty}~{self.size}  {fmt_inches(self.length_in)}"
        return f"{base}  {self.note}" if self.note else base


@dataclass
class G2Inlet:
    X: float                        # exterior, along X
    Y: float                        # exterior, along Y
    T: float
    H: float                        # wall height above the slab
    x_in: float
    y_in: float
    grate_ded: float
    grate_type: str
    L1: float
    cc_bars: list = field(default_factory=list)
    plan_bars: list = field(default_factory=list)
    omitted_cc: dict = field(default_factory=dict)
    omitted_plan: dict = field(default_factory=dict)
    flags: list = field(default_factory=list)

    @property
    def zt(self) -> float:          # top of wall above the slab bottom
        return SLAB_T + self.H

    def cc_bar(self, gid):
        return next((b for b in self.cc_bars if b.gid == gid), None)

    def plan_bar(self, gid):
        return next((b for b in self.plan_bars if b.gid == gid), None)

    def open_conventions(self) -> list[str]:
        out = [
            'G2: the 10" bottom slab is drawn from D72B SECTION C-C. The engine '
            "carries no slab thickness; the bottom mat and the vertical bars' "
            '12" slab tails are placed in it by the drawing.',
            "G2: the curb/gutter detail on the left wall and the grate frame "
            "on the right are NOT drawn. Neither exists in the engine (no curb "
            "inputs, no frame), and D72B defers both to the adjacent curb type.",
            "G2: the engine fixes the Y interior at 36.0\" (gold barlists). D72B "
            "prints 2'-11 3/8\" Min, which 36\" satisfies. The old diagram note "
            "quoted the plan minimum; this drawing uses the engine's 36\".",
        ]
        out += self.flags
        return out


def build(bars, params_raw: dict) -> G2Inlet:
    from vistadetail.engine.rules.inlet_wall_rules import (_GRATE_DEDUCTION,
                                                          _MIN_INTERIOR_Y_IN)
    X = float(params_raw["x_dim_ft"]) * 12.0
    T = float(params_raw.get("wall_thick_in", 9) or 9)
    H = float(params_raw["wall_height_ft"]) * 12.0
    y_over = params_raw.get("y_dim_ft")
    if y_over:
        Y = float(y_over) * 12.0
        y_in = Y - 2 * T
    else:
        y_in = float(_MIN_INTERIOR_Y_IN)
        Y = y_in + 2 * T
    gtype = str(params_raw.get("grate_type", "Type 24"))
    gded = float(_GRATE_DEDUCTION.get(gtype, 24.0))
    x_in = X - 2 * T
    g = G2Inlet(X=X, Y=Y, T=T, H=H, x_in=x_in, y_in=y_in, grate_ded=gded,
                grate_type=gtype, L1=x_in - gded)
    if g.L1 < 0:
        g.flags.append(
            f'G2: the {gtype} grate ({gded:g}") is wider than the {x_in:g}" '
            "X interior, so L1 is negative. Drawn clipped; the engine still "
            "prices the full grate deduction.")
    by_rule = {}
    for r in bars:
        by_rule.setdefault(r.source_rule, []).append(r)
    _place_cc(g, by_rule)
    _place_plan(g, by_rule)
    return g


def _find(rules, rule, mark):
    return next((r for r in rules.get(rule, []) if r.rule_mark == mark), None)


# ── SECTION C-C ─────────────────────────────────────────────────────────────

def _place_cc(g: G2Inlet, rules: dict) -> None:
    """The two Y-running walls, the slab, and every bar C-C can honestly show.

    Which wall is which: D72B's plan puts the grate against the RIGHT interior
    wall, so the right wall here is the grate side (V2) and the left is the
    deck side (V1). That is a plan reading, recorded as such.
    """
    X, T, H, zt = g.X, g.T, g.H, g.zt
    xl0, xl1 = 0.0, T                    # left wall faces
    xr0, xr1 = X - T, X                  # right wall faces
    z_slab = SLAB_T

    # ── BM2: X bottom mat, in-plane line across the slab ───────────────────
    r = _find(rules, "rule_g2_bottom_mat", "BM2")
    z_bm2 = COV_SLAB + _DB.get(r.size if r else "#5", 0.625) / 2.0
    if r:
        b = G2Bar("BM2", r.size, r.qty, r.length_in, "path", note='@ 5" OC')
        x0 = (X - r.length_in) / 2.0          # engine: X - 6, centred
        b.path = [("M", x0, z_bm2), ("L", x0 + r.length_in, z_bm2)]
        b.anchors = {"mid": (X * 0.5, z_bm2), "right": (x0 + r.length_in - 4.0, z_bm2)}
        g.cc_bars.append(b)

    # ── BM1: Y bottom mat, dots across the slab ────────────────────────────
    r = _find(rules, "rule_g2_bottom_mat", "BM1")
    if r:
        db = _DB.get(r.size, 0.625)
        z = z_bm2 + db                        # the Y course sits on the X course
        xs = _spread(COV_SLAB + 1.0, X - COV_SLAB - 1.0, r.qty)
        b = G2Bar("BM1", r.size, r.qty, r.length_in, "dots", note='@ 5" OC')
        b.dots = [(x, z) for x in xs]
        b.anchors = {"left": (xs[1] if len(xs) > 1 else xs[0], z)}
        g.cc_bars.append(b)

    # ── H1 / H3: Y horizontals, one dot column per wall (D72B) ────────────
    # The ENGINE gives counts: H1 = 6 per wall in the top 2'-0" at 4" oc (its
    # own formula, 24/4 x 2 walls). H3's count is an Excel match,
    # ceil((H-14)/5) x 2, which at H=4'-0" is 7 per wall over a 24" zone: that
    # is not 5" oc, so the engine does NOT define where those rows sit. They
    # are spread evenly over the below-zone here and that is flagged.
    for gid, zone_top, zone_bot, per_wall_fn in (
            ("H1", zt - COV, zt - min(TOP_ZONE, H), None),
            ("H3", zt - min(TOP_ZONE, H), z_slab + COV + 1.0, None)):
        r = _find(rules, "rule_g2_horizontals", gid)
        if r is None or r.qty == 0:
            continue
        per_wall = r.qty // 2
        if zone_top - zone_bot < 1.0:
            continue
        if gid == "H1":
            zs = [zone_top - i * 4.0 for i in range(per_wall)]
            zs = [z for z in zs if z >= zone_bot - 1e-6]
            note = '@ 4" OC, TOP 2\'-0"'
        else:
            zs = _spread(zone_top - 2.5, zone_bot, per_wall)
            note = "BELOW TOP 2'-0\""
            g.flags.append(
                f"H3: the engine gives {r.qty} bars (ceil((H-14)/5) x 2, an Excel "
                f"match), i.e. {per_wall} per wall over a {zone_top - zone_bot:g}\" "
                "zone. That is not the 5\" oc the note names, so the rows are "
                "spread evenly here; the engine states no positions.")
        b = G2Bar(gid, r.size, r.qty, r.length_in, "dots", note=note)
        xc_l, xc_r = xl0 + T / 2.0, xr0 + T / 2.0
        b.dots = [(xc_l, z) for z in zs] + [(xc_r, z) for z in zs]
        b.anchors = {"left_top": (xc_l, zs[0]), "right_top": (xc_r, zs[0]),
                     "left_mid": (xc_l, zs[len(zs) // 2])}
        g.cc_bars.append(b)

    # ── V1 (deck side, left wall) and V2 (grate side, right wall) ─────────
    # L bars: leg b up the wall, leg a = 12" tail turning INWARD in the slab.
    # The tail sits on the bottom mat; the vertical rises from it. V1's b is
    # H+15": the top 10" is field-bent over (engine note), drawn as a turn at
    # the top of wall. V2's b is H+5" with no top bend.
    for gid, wall_x0, wall_x1, inward in (("V1", xl0, xl1, +1.0),
                                          ("V2", xr0, xr1, -1.0)):
        r = _find(rules, "rule_g2_verticals", gid)
        if r is None:
            continue
        db = _DB.get(r.size, 0.625)
        x_bar = (wall_x1 - COV - db / 2.0) if inward > 0 else (wall_x0 + COV + db / 2.0)
        _a, _b = l_legs_as_written(r)
        tail = float(_a or 12.0)
        leg = float(_b or H)
        z_foot = z_bm2 + _DB.get("#5", 0.625) + db / 2.0
        z_top = z_foot + leg
        b = G2Bar(gid, r.size, r.qty, r.length_in, "path",
                  note='@ 5" OC')
        path = [("M", x_bar + inward * tail, z_foot), ("L", x_bar, z_foot)]
        cap = zt - COV
        if z_top > cap + 1e-6:
            # The scheduled leg outruns the wall. V1's extra is the top 10"
            # that is field-bent over the DECK, and V2's is the +5" the rule
            # adds for development. The deck is not modelled (no thickness in
            # the engine), so the bar is drawn to the top cover line and the
            # overrun is reported, exactly as the headwall's VW was handled.
            # Drawing it would put steel in air.
            over = z_top - cap
            path += [("L", x_bar, cap)]
            why = ("its top 10\" is field-bent over the deck, which is not "
                   "modelled" if gid == "V1" else "the rule adds 5\" for "
                   "development and states nothing about where it goes")
            g.flags.append(
                f"{gid}: leg b = {leg:g}\" rises {over:g}\" past the top-of-wall "
                f"cover line; {why}. Drawn to the cover line, overrun not drawn.")
        else:
            path += [("L", x_bar, z_top)]
        b.path = path
        b.anchors = {"body_mid": (x_bar, z_foot + (min(z_top, cap) - z_foot) * 0.55),
                     "tail": (x_bar + inward * tail * 0.6, z_foot)}
        g.cc_bars.append(b)

    g.omitted_cc = {
        "H2": "X horizontal; lives in the far/near walls, out of this cut",
        "H4": "X horizontal; lives in the far/near walls, out of this cut",
        "A1": "gutter U-bar over the grate; see the plan",
        "B1": "top mat over the gutter; see the plan",
        "RA1": "outside corner bar; a plan-view bar",
        "HP1": "grate-level hoop; a plan-view bar",
    }


# ── PLAN ────────────────────────────────────────────────────────────────────

def _place_plan(g: G2Inlet, rules: dict) -> None:
    """Plan carries the bars that read in plan: the corner right-angles, the
    grate-level hoop, and the A/B bars over the gutter. The mats are noted, not
    drawn bar-for-bar."""
    X, Y, T = g.X, g.Y, g.T

    # RA1: outside right angle at each corner, legs a and b from the schedule,
    # clamped to the walls they run along.
    r = _find(rules, "rule_g2_right_angle", "RA1")
    if r:
        _a, _b = l_legs_as_written(r)
        la = min(float(_a or 28.0), X - COV)
        lb = min(float(_b or 42.0), Y - COV)
        c = COV + _DB.get(r.size, 0.625) / 2.0
        b = G2Bar("RA1", r.size, r.qty, r.length_in, "lines", note='@ 6" OC')
        for (cx, cy), (sx, sy) in (((0, 0), (1, 1)), ((X, 0), (-1, 1)),
                                   ((0, Y), (1, -1)), ((X, Y), (-1, -1))):
            b.lines += [((cx + sx * c, cy + sy * c), (cx + sx * la, cy + sy * c)),
                        ((cx + sx * c, cy + sy * c), (cx + sx * c, cy + sy * lb))]
        b.anchors = {"corner_ll": (c + la * 0.5, c),
                     "corner_ur": (X - c - la * 0.5, Y - c)}
        g.plan_bars.append(b)

    # HP1: the S6 hoop at grate level, a rectangle b x d inside the walls.
    r = _find(rules, "rule_g2_hoops", "HP1")
    if r:
        bw, dh = float(r.leg_b_in or 28.0), float(r.leg_d_in or 28.0)
        cx, cy = T + g.x_in - g.grate_ded / 2.0, Y / 2.0
        x0, x1 = max(T + 1.0, cx - bw / 2.0), min(X - T - 1.0, cx + bw / 2.0)
        y0, y1 = max(T + 1.0, cy - dh / 2.0), min(Y - T - 1.0, cy + dh / 2.0)
        b = G2Bar("HP1", r.size, r.qty, r.length_in, "lines",
                  note='@ 5" OC', confidence="assumed")
        b.lines = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
                   ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
        b.anchors = {"right_side": (x1, (y0 + y1) / 2.0), "top_side": ((x0 + x1) / 2.0, y1)}
        g.plan_bars.append(b)
        g.flags.append(
            "HP1: the hoop is placed under the grate, centred on it. The engine "
            "gives its legs (b x d) and count, not its position in plan.")

    # A1 / B1: U-bars spanning Y over the gutter (the non-grate part of the
    # opening), drawn as their Y runs at their own spacing across L1.
    for gid, sp in (("A1", 5.0), ("B1", 6.0)):
        r = _find(rules, "rule_g2_ab_bars", gid)
        if r is None:
            continue
        span = float(r.leg_b_in or (Y - 2 * T))
        y0 = (Y - span) / 2.0
        n = r.qty
        x_lo, x_hi = T + 2.0, max(T + 2.0, T + g.L1 - 2.0)
        xs = _spread(x_lo, x_hi, n)
        b = G2Bar(gid, r.size, r.qty, r.length_in, "lines",
                  note=f'@ {sp:g}" OC')
        b.lines = [((x, y0), (x, y0 + span)) for x in xs]
        # A1 tags its middle bar, B1 its first, so the two leaders (which
        # target near-coincident bars) arrive at different places.
        pick = xs[len(xs) // 2] if gid == "A1" else xs[0]
        b.anchors = {"mid_bar": (pick, y0 + span * (0.5 if gid == "A1" else 0.3))}
        g.plan_bars.append(b)

    g.flags.append(
        "A1/B1: the deck (top slab over the L1 zone) these bars sit in is not "
        "drawn. The engine has no deck thickness; the bars are placed at their "
        "scheduled Y span (y_ext - 4.5\") which runs into both X walls.")
    g.omitted_plan = {
        "BM1": "bottom mat; drawn in Section C-C, noted here",
        "BM2": "bottom mat; drawn in Section C-C",
        "H1": "wall horizontal; drawn in Section C-C",
        "H2": "wall horizontal (X); no section cuts its wall yet",
        "H3": "wall horizontal; drawn in Section C-C",
        "H4": "wall horizontal (X); no section cuts its wall yet",
        "V1": "wall vertical; drawn in Section C-C",
        "V2": "wall vertical; drawn in Section C-C",
    }
