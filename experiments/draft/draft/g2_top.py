"""
G2 Inlet Top — the vertical EXTENSION (riser) on an existing G2 box.

Not a deck on the base G2, whatever the name suggests: the template's own hint
says H is "height from top of existing box to top of grade", the rule comment
says "no bottom mat", and the product is Vista's "G2 inlet Top 9in walls.xlsx".
It is four walls of thickness T standing on the existing box, carrying the
grate deck at the top. Same X/Y footprint as the box below.

WHAT IS SHARED WITH BASE G2 (verified in the rule set, not assumed):
  rule_g2_horizontals, rule_g2_ab_bars, rule_g2_hoops       -> H1-H4, A1, B1, HP1
WHAT IS THE TOP'S OWN:
  rule_g2top_geometry     x/y inside, h_adj = H + 4, gut_dim, NO fixed Y
  rule_g2top_verticals    V1 L (10" foot, body H + 12), V2 STRAIGHT H + 12
  rule_g2top_right_angle  RA1 L, deck leg = gut_dim, vert leg = H - 2
NOT PRESENT: BM1/BM2 (no slab), num_pipes.

WHAT D72B GIVES (SECTION H-H, 2025 book page 229): the deck is 12" thick, sits
on top of the wall flush with its outside face, spans the L1 zone to the grate
frame with a 3" fillet under it, carries HOOP TYPE A in its section (a 30"-ish
rectangle: that is HP1, legs b = d = gut_dim), UPPER and LOWER "A" bars as two
dot rows, "#4 [] @ 6" B bars at the top, and the "#5 L 1.5L1/L1 @ 6" outside
right angle. The wall verticals run up into the deck-level wall.

Frame for SECTION H-H: x along X, z up, z = 0 at the JOINT (top of the existing
box). The existing box below the joint is not this template's geometry; a stub
of it is drawn in the existing-concrete style so the joint reads as a joint.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from vistadetail.engine.bend_types import l_legs_as_written

from .g2_inlet import COV, G2Bar, _DB, _spread

DECK_T = 12.0              # D72B SECTION H-H. Not an engine value.
DECK_FILLET = 3.0          # D72B "3" FILLET" under the deck
FRAME_SEAT = 5.0           # the 5" in gut_dim = x_in + T - (grate + 5)
EXIST_STUB = 12.0          # how much existing box is shown under the joint
TOP_ZONE = 24.0


@dataclass
class G2Top:
    X: float
    Y: float
    T: float
    H: float                        # joint to top of grade (template hint)
    x_in: float
    y_in: float
    grate_ded: float
    grate_type: str
    L1: float
    gut_dim: float
    cc_bars: list = field(default_factory=list)
    plan_bars: list = field(default_factory=list)
    omitted_cc: dict = field(default_factory=dict)
    omitted_plan: dict = field(default_factory=dict)
    flags: list = field(default_factory=list)

    @property
    def zt(self) -> float:
        return self.H

    @property
    def deck_z0(self) -> float:      # deck soffit
        return max(0.0, self.H - DECK_T)

    @property
    def deck_x1(self) -> float:
        """Where the deck concrete ends: the gut PLUS the 5" frame seat, which
        is the deck edge the grate frame bears on (D72B H-H, the chamfered
        edge at the grate). Drawing it to the gut alone left RA1's deck leg
        2" in the air."""
        return max(self.T, min(self.gut_dim + FRAME_SEAT, self.X - self.T))

    def cc_bar(self, gid):
        return next((b for b in self.cc_bars if b.gid == gid), None)

    def plan_bar(self, gid):
        return next((b for b in self.plan_bars if b.gid == gid), None)

    def open_conventions(self) -> list[str]:
        out = [
            'G2 TOP: the 12" deck is drawn from D72B SECTION H-H. The engine '
            "carries no deck thickness. H is read as the template hint states "
            "it, joint to top of grade, so the deck occupies the top 12\" of H.",
            "G2 TOP: the existing box below the joint is not this template's "
            f'geometry; a {EXIST_STUB:g}" stub is drawn in the existing style so '
            "the joint reads as a joint. Nothing is drawn into it.",
        ]
        return out + self.flags


def build(bars, params_raw: dict) -> G2Top:
    from vistadetail.engine.rules.inlet_wall_rules import _GRATE_DEDUCTION
    X = float(params_raw["x_dim_ft"]) * 12.0
    Y = float(params_raw["y_dim_ft"]) * 12.0
    T = float(params_raw.get("wall_thick_in", 9) or 9)
    H = float(params_raw["wall_height_ft"]) * 12.0
    gtype = str(params_raw.get("grate_type", "Type 24"))
    gded = float(_GRATE_DEDUCTION.get(gtype, 24.0))
    x_in, y_in = X - 2 * T, Y - 2 * T
    gut = round(x_in + T - (gded + FRAME_SEAT), 4)      # rule_g2top_geometry
    g = G2Top(X=X, Y=Y, T=T, H=H, x_in=x_in, y_in=y_in, grate_ded=gded,
              grate_type=gtype, L1=x_in - gded, gut_dim=gut)
    if g.L1 < 0:
        g.flags.append(
            f'G2 TOP: the {gtype} grate ({gded:g}") is wider than the {x_in:g}" '
            "X interior, so L1 is negative. Drawn clipped.")
    if H < DECK_T:
        g.flags.append(
            f'G2 TOP: H = {H:g}" is less than the 12" deck. The deck is drawn '
            "as the whole extension.")
    by_rule = {}
    for r in bars:
        by_rule.setdefault(r.source_rule, []).append(r)
    _place_hh(g, by_rule)
    _place_plan(g, by_rule)
    return g


def _find(rules, rule, mark):
    return next((r for r in rules.get(rule, []) if r.rule_mark == mark), None)


# ── SECTION H-H (the deck cut) ──────────────────────────────────────────────

def _place_hh(g: G2Top, rules: dict) -> None:
    X, T, H = g.X, g.T, g.H
    z_top = H
    dz0 = g.deck_z0
    xl_bar = COV + _DB["#5"] / 2.0            # outside-face bar line, left wall
    xr_bar = X - COV - _DB["#5"] / 2.0        # outside-face bar line, right wall

    # ── V1: deck-side vertical, L with a 10" foot, body H + 12 ─────────────
    # Drawn from the joint to the top cover ONLY. The scheduled body is 12"
    # longer than the extension is tall, and the 10" foot has to sit somewhere
    # the template does not describe. Two readings, neither taken:
    #   (a) H includes the deck (the hint says so): the extra 12" and the foot
    #       are a dowel into the existing box below the joint
    #   (b) H excludes the deck: the bar fits the wall + deck exactly
    r = _find(rules, "rule_g2top_verticals", "V1")
    if r:
        b = G2Bar("V1", r.size, r.qty, r.length_in, "path", note='@ 5" OC')
        b.path = [("M", xl_bar, 0.0), ("L", xl_bar, z_top - COV)]
        b.anchors = {"body_mid": (xl_bar, (z_top - COV) * 0.55)}
        g.cc_bars.append(b)
        body = float(l_legs_as_written(r)[1] or 0)
        over = body - (z_top - COV)
        g.flags.append(
            f'V1: body {body:g}" plus a 10" foot, against {z_top - COV:g}" '
            "of wall above the joint. Drawn joint to top cover; the "
            f'{over:g}" overrun and the foot are not drawn. Whether they dowel '
            "into the existing box or H excludes the deck is not stated.")

    # ── V2: grate-side vertical, straight H + 12 ───────────────────────────
    r = _find(rules, "rule_g2top_verticals", "V2")
    if r:
        b = G2Bar("V2", r.size, r.qty, r.length_in, "path", note='@ 5" OC')
        b.path = [("M", xr_bar, 0.0), ("L", xr_bar, z_top - COV)]
        b.anchors = {"body_mid": (xr_bar, (z_top - COV) * 0.55)}
        g.cc_bars.append(b)
        over = r.length_in - (z_top - COV)
        g.flags.append(
            f'V2: straight {r.length_in:g}" against {z_top - COV:g}" of wall. '
            f'Drawn joint to top cover; the {over:g}" overrun is not drawn.')

    # ── H1 / H3: Y-direction horizontals, dots in both walls ───────────────
    # Same placement base G2 uses: one column per wall, top zone at 4" oc from
    # the top cover, the rest spread. The Top counts them from H + 4 (h_adj).
    xl_dot = COV + _DB["#5"] + _DB["#6"] / 2.0
    xr_dot = X - COV - _DB["#5"] - _DB["#6"] / 2.0
    r = _find(rules, "rule_g2_horizontals", "H1")
    if r:
        n = max(1, r.qty // 2)
        zs = [z_top - COV - 4.0 * i for i in range(n)]
        zs = [z for z in zs if z > COV]
        b = G2Bar("H1", r.size, r.qty, r.length_in, "dots",
                  note='@ 4" OC, TOP 2\'-0"')
        b.dots = [(xl_dot, z) for z in zs] + [(xr_dot, z) for z in zs]
        b.anchors = {"right_top": (xr_dot, zs[0]), "left_top": (xl_dot, zs[0])}
        g.cc_bars.append(b)
    r = _find(rules, "rule_g2_horizontals", "H3")
    if r:
        n = max(1, r.qty // 2)
        z_hi = max(COV, z_top - COV - TOP_ZONE - 2.0)
        z_lo = COV + 2.0
        zs = _spread(z_lo, z_hi, n) if z_hi > z_lo else [z_lo]
        b = G2Bar("H3", r.size, r.qty, r.length_in, "dots", note='BELOW TOP 2\'-0"')
        b.dots = [(xl_dot, z) for z in zs] + [(xr_dot, z) for z in zs]
        b.anchors = {"left_mid": (xl_dot, zs[len(zs) // 2])}
        g.cc_bars.append(b)
        g.flags.append(
            f"H3: {r.qty} bars over a {z_hi - z_lo:g}\" zone, spread evenly; the "
            "rule states the count, not positions.")

    # ── RA1: outside right angle, deck leg in the deck, vert leg outside face
    # D72B H-H draws it with a 1.5 L1 vertical leg. The engine gives H - 2
    # (Waldo's 2026-08-16 call, review-flagged). Drawn to the engine.
    r = _find(rules, "rule_g2top_right_angle", "RA1")
    if r:
        deck_leg, vert_leg = (float(v) for v in l_legs_as_written(r))
        z_leg = z_top - COV
        z_bot = max(0.0, z_leg - vert_leg)
        b = G2Bar("RA1", r.size, r.qty, r.length_in, "path", note='@ 6" OC')
        b.path = [("M", xl_bar, z_bot), ("L", xl_bar, z_leg),
                  ("L", min(xl_bar + deck_leg, X), z_leg)]
        b.anchors = {"deck_leg": (xl_bar + min(deck_leg, X - xl_bar) * 0.6, z_leg),
                     "vert_mid": (xl_bar, (z_bot + z_leg) / 2.0)}
        g.cc_bars.append(b)
        if z_leg - vert_leg < 0:
            g.flags.append(
                f'RA1: the {vert_leg:g}" vertical leg reaches {vert_leg - z_leg:g}" '
                "below the joint from the deck-leg level; drawn to the joint.")
        g.flags.append(
            f'RA1: vertical leg is H - 2 = {vert_leg:g}" (engine). D72B H-H draws '
            f"1.5 L1 = {1.5 * g.L1:g}\". Drawn to the engine; conflict recorded.")

    # ── HP1: HOOP TYPE A, in the deck, legs b = d = gut_dim ────────────────
    # D72B H-H shows it as a rounded rectangle in the deck section: horizontal
    # legs the gut width, short vertical legs the deck depth less cover. In the
    # engine b = d = gut_dim exactly, so it is drawn to those legs.
    r = _find(rules, "rule_g2_hoops", "HP1")
    if r and g.H >= DECK_T * 0.5:
        w = float(r.leg_b_in)
        hz0 = dz0 + COV + _DB["#5"] / 2.0
        hz1 = z_top - COV - _DB["#5"] / 2.0
        x0 = COV + _DB["#5"] / 2.0
        x1 = min(x0 + w, X)
        b = G2Bar("HP1", r.size, r.qty, r.length_in, "path", note='@ 5" OC')
        b.path = [("M", x0, hz0), ("L", x1, hz0), ("L", x1, hz1), ("L", x0, hz1),
                  ("L", x0, hz0)]
        b.anchors = {"right_leg": (x1, (hz0 + hz1) / 2.0), "top_mid": ((x0 + x1) / 2.0, hz1)}
        b.confidence = "reference"
        g.cc_bars.append(b)

    # ── A1 / B1: the deck's Y-running bars, dots across the gut ────────────
    # D72B H-H: "B" bars at the top, "A" bars upper AND lower. The engine has
    # one A mark; it is drawn on the lower layer and the split is recorded.
    for mark, z, note in (("B1", z_top - COV - _DB["#4"] / 2.0 - 0.75, "TOP LAYER"),
                          ("A1", dz0 + COV + _DB["#5"] / 2.0 + 0.75, "LOWER LAYER")):
        r = _find(rules, "rule_g2_ab_bars", mark)
        if r and g.gut_dim > 0 and g.H >= DECK_T * 0.5:
            xs = _spread(COV + 2.0, min(g.gut_dim, X) - 2.0, r.qty)
            b = G2Bar(mark, r.size, r.qty, r.length_in, "dots", note=note)
            b.dots = [(x, z) for x in xs]
            b.anchors = {"mid": (xs[len(xs) // 2], z)}
            b.confidence = "reference" if mark == "B1" else "assumed"
            g.cc_bars.append(b)
    if g.cc_bar("A1"):
        g.flags.append(
            "A1: D72B H-H shows UPPER and LOWER A bars; the engine has one A "
            "mark. Drawn on the lower layer only; the split is unstated.")

    g.omitted_cc = {
        "H2": "X-direction horizontals; this cut runs along X and never crosses them",
        "H4": "X-direction horizontals; same",
    }


# ── PLAN ────────────────────────────────────────────────────────────────────

def _place_plan(g: G2Top, rules: dict) -> None:
    X, Y, T = g.X, g.Y, g.T
    xi0, xi1, yi0, yi1 = T, X - T, T, Y - T
    r = _find(rules, "rule_g2top_right_angle", "RA1")
    if r:
        leg = min(float(l_legs_as_written(r)[0]), g.x_in)
        b = G2Bar("RA1", r.size, r.qty, r.length_in, "lines", note='@ 6" OC')
        for (cx, cy, sx, sy) in ((xi0, yi0, 1, 1), (xi1, yi0, -1, 1),
                                 (xi1, yi1, -1, -1), (xi0, yi1, 1, -1)):
            b.lines += [((cx, cy), (cx + sx * leg, cy)), ((cx, cy), (cx, cy + sy * leg))]
        b.anchors = {"corner_ur": (xi1 - leg * 0.5, yi1), "corner_ll": (xi0, yi0 + leg * 0.5)}
        g.plan_bars.append(b)

    # HP1 in the DECK zone (D72B H-H), across the gut, at their spacing along Y.
    r = _find(rules, "rule_g2_hoops", "HP1")
    if r and g.gut_dim > 0:
        x0, x1 = COV, min(g.gut_dim, X)
        ys = _spread(yi0 + 2.0, yi1 - 2.0, r.qty)
        b = G2Bar("HP1", r.size, r.qty, r.length_in, "lines", note='@ 5" OC, IN DECK')
        b.lines = [((x0, y), (x1, y)) for y in ys]
        b.anchors = {"mid": ((x0 + x1) / 2.0, ys[len(ys) // 2])}
        b.confidence = "reference"
        g.plan_bars.append(b)

    for mark in ("A1", "B1"):
        r = _find(rules, "rule_g2_ab_bars", mark)
        if r and g.gut_dim > 0:
            xs = _spread(COV + 2.0, min(g.gut_dim, X) - 2.0, r.qty)
            y0, y1 = (Y - float(r.leg_b_in)) / 2.0, (Y + float(r.leg_b_in)) / 2.0
            b = G2Bar(mark, r.size, r.qty, r.length_in, "lines",
                      note='@ 5" OC' if mark == "A1" else '@ 6" OC')
            b.lines = [((x, y0), (x, y1)) for x in xs]
            # A from the left onto a bar's LOW end, B from the right onto a
            # bar's HIGH end: same steel, opposite ends, so the two leaders
            # diverge instead of meeting in the middle of the deck.
            i = len(xs) // 2
            b.anchors = {"mid_bar": (xs[i], (y0 + y1) / 2.0),
                         "low_end": (xs[max(0, i - 1)], y0 + (y1 - y0) * 0.22),
                         "high_end": (xs[min(len(xs) - 1, i + 1)], y1 - (y1 - y0) * 0.22)}
            g.plan_bars.append(b)

    g.omitted_plan = {
        "H1": "wall horizontal; in the wall, seen in Section H-H",
        "H2": "wall horizontal; in the X walls, no view cuts them",
        "H3": "as H1", "H4": "as H2",
        "V1": "vertical; seen in Section H-H", "V2": "as V1",
    }
