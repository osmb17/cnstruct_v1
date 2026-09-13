"""
Straight Headwall REINFORCEMENT MODIFICATION — the wall face at the pipe.

Fourth view. It holds the ELEVATION object (which holds the Section), so the
structure, the pipe diameter, the crown/invert and the pipe's position along the
wall all come from the same places the other three views read.

WHAT THE REFERENCE SHOWS. Standard Plan D89A (2025, sheet page 270), the
"REINFORCEMENT MODIFICATION" panel, captioned "'L' headwall shown. Straight
headwall similar. Circular pipe shown. CMP arch similar."

  * the circular opening, dimensioned D
  * "2-#6" on a ring just outside it: the pipe hoops
  * "4-#4 <> BARS Ea FACE" with a DIAMOND symbol ticked at four corners. The
    four bars are the four sides of a diamond (a square turned 45 degrees) set
    around the opening, and "90 deg, Typ" labels the angle where two of them
    meet. The sides run on past each corner, which is what makes the corners
    read as crossings on the sheet.
  * "1'-0" Typ" on a diagonal: read here as that run-past, see DIAG_EXTEND
  * bundled bars ABOVE and BELOW the opening, carrying the bundle symbol, and
    bundled bars LEFT and RIGHT of it. "ADDITIONAL BARS EACH FACE, SEE NOTE 4"
  * "WEEP HOLE, Typ": a small circle out to the side of the opening
  * "VERTICAL BARS SEE TYPICAL SECTION", top and bottom
  * "DEVELOPMENT LENGTH" across the bottom right
  * the A-A cut markers, vertical through the opening, viewed to the right

Note 4: "Adjacent to each side of the opening, place additional reinforcement
equivalent to half the interrupted main reinforcement."
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from vistadetail.engine.schema import fmt_inches

from .headwall_section import _DB, _spread

# The diagonal bars run this far past each corner of the diamond. Read off
# "1'-0" Typ", which is dimensioned along the diagonal. INTERPRETATION: the
# sheet is no-scale, so the alternative reading (a 1'-0" offset from the
# opening) cannot be ruled out by measuring it. Reported.
DIAG_EXTEND = 12.0
DIAG_PER_FACE = 4              # "4-#4 ... Ea FACE"

# Weep hole. SCHEMATIC: the engine carries nothing about it, and D89A gives no
# dimension for it in this view. Size and offset are reference-derived only.
WEEP_DIA = 3.0
WEEP_GAP = 8.0                 # clear of the diamond's side corner

AA_MARK_R = 7.0                # section-marker bubble radius, inches of world


@dataclass
class RMBar:
    gid: str
    size: str
    qty: int
    length_in: float
    kind: str                  # "lines" | "dots" | "circle"
    lines: list = field(default_factory=list)
    dots: list = field(default_factory=list)
    circles: list = field(default_factory=list)   # [(cx, cz, r), ...]
    anchors: dict = field(default_factory=dict)
    note: str = ""
    confidence: str = "derived"

    @property
    def tag(self) -> str:
        base = f"{self.gid}  {self.qty}~{self.size}  {fmt_inches(self.length_in)}"
        return f"{base}  {self.note}" if self.note else base


@dataclass
class ReinfMod:
    elev: object                # the Elevation, which holds the Section
    pipe_cx: float
    pipe_cz: float
    bars: list = field(default_factory=list)
    omitted: dict = field(default_factory=dict)
    clashes: list = field(default_factory=list)
    weep: tuple = ()            # (cx, cz, r)
    win_x0: float = 0.0         # the detail WINDOW along the wall
    win_x1: float = 0.0
    win_clamped: tuple = (False, False)   # (left hit the wall end, right did)

    @property
    def sec(self):
        return self.elev.sec

    @property
    def L(self):
        return self.elev.L

    @property
    def F(self):
        return self.sec.F

    @property
    def zt(self):
        return self.sec.zt

    @property
    def pipe_dia(self):
        return self.elev.pipe_dia

    @property
    def crown_z(self):
        return self.pipe_cz + self.pipe_dia / 2.0

    @property
    def invert_z(self):
        return self.pipe_cz - self.pipe_dia / 2.0

    def bar(self, gid: str) -> RMBar | None:
        return next((b for b in self.bars if b.gid == gid), None)

    def open_conventions(self) -> list[str]:
        out = list(self.elev.open_conventions())
        out.append(
            "DIAG: D89A calls for 4-#4 diagonal bars EACH FACE around every "
            "opening, so 8 per pipe. THE ENGINE PRODUCES NO SUCH BAR. This view "
            "draws them from the plan; they are absent from the barlist.")
        out.append(
            "DIAG: \"1'-0\" Typ\" is read as the run-past beyond each corner of "
            "the diamond. The sheet is no-scale, so an offset-from-opening "
            "reading cannot be ruled out by measurement.")
        out.append(
            "WEEP HOLE: schematic only. The engine carries no weep-hole size or "
            "position and D89A gives none in this view; the 3\" hole shown is "
            "placed off the diamond corner purely to record that it exists.")
        for c in self.clashes:
            out.append(c)
        return out


def build(bars, params_raw: dict, elev) -> ReinfMod:
    """Engine barlist + inputs + the built Elevation -> the placed detail."""
    centres = list(getattr(elev, "pipe_centres", []))
    if not centres:
        raise ValueError("Reinforcement Modification is a pipe detail; "
                         "it needs pipe_qty >= 1")
    # The detail is drawn at ONE opening. Take the first, and say so when there
    # are more.
    cx, cz = centres[0]
    rm = ReinfMod(elev=elev, pipe_cx=cx, pipe_cz=cz)
    if len(centres) > 1:
        rm.clashes.append(
            f"PIPE: this wall carries {len(centres)} pipes. D89A draws the "
            "modification at one opening and calls it typical; this view does "
            "the same, at the first.")

    by_rule = {}
    for r in bars:
        by_rule.setdefault(r.source_rule, []).append(r)
    _place(rm, by_rule)
    return rm


def _place(rm: ReinfMod, rules: dict) -> None:
    sec, elev = rm.sec, rm.elev
    cx, cz = rm.pipe_cx, rm.pipe_cz
    r_open = rm.pipe_dia / 2.0

    def first(rule):
        got = rules.get(rule)
        return got[0] if got else None

    # ── PH, the pipe hoops. First view in which they have a home. ─────────
    ph = first("rule_hw_pipe_hoops")
    r_hoop = r_open + 3.0
    if ph is not None:
        r_hoop = float(ph.leg_o_in or (rm.pipe_dia + 6.0)) / 2.0
        h = RMBar("PH", ph.size, ph.qty, ph.length_in, "circle",
                  note="EA FACE", confidence="reference")
        h.circles = [(cx, cz, r_hoop)]
        h.anchors = {"top": (cx, cz + r_hoop), "bottom": (cx, cz - r_hoop),
                     "right": (cx + r_hoop, cz)}
        rm.bars.append(h)
        if abs(float(ph.leg_o_in or 0) - (rm.pipe_dia + 6.0)) > 1e-6:
            rm.clashes.append(
                f"PH: the engine's hoop OD is {ph.leg_o_in}\" where D+6\" would "
                f"be {rm.pipe_dia + 6.0:g}\".")

    # ── DIAG, the 4-#4 diamond. Tangent to the hoop, corners at 90. ────────
    # Four straight bars, the sides of a square turned 45 degrees whose inradius
    # is the hoop radius. Each runs DIAG_EXTEND past both corners, which is what
    # makes the corners cross on the sheet. Entirely parametric: change D and
    # the whole diamond follows.
    half = r_hoop * math.sqrt(2.0)                # centre to corner
    corners = [(cx, cz + half), (cx + half, cz), (cx, cz - half), (cx - half, cz)]
    diag = RMBar("DIAG", "#4", DIAG_PER_FACE * 2, 2 * r_hoop + 2 * DIAG_EXTEND,
                 "lines", note="EA FACE", confidence="reference")
    e = DIAG_EXTEND / math.sqrt(2.0)              # run-past, per axis
    for i in range(4):
        (x0, z0), (x1, z1) = corners[i], corners[(i + 1) % 4]
        ux, uz = (x1 - x0), (z1 - z0)
        n = math.hypot(ux, uz) or 1.0
        ux, uz = ux / n, uz / n
        diag.lines.append(((x0 - ux * e * math.sqrt(2.0),
                            z0 - uz * e * math.sqrt(2.0)),
                           (x1 + ux * e * math.sqrt(2.0),
                            z1 + uz * e * math.sqrt(2.0))))
    diag.anchors = {
        "upper_left": _mid(diag.lines[3]),
        "upper_right": _mid(diag.lines[0]),
        "lower_right": _mid(diag.lines[1]),
    }
    rm.bars.append(diag)

    # ── the background wall steel, clipped at the opening ─────────────────
    # Reused from the elevation's own placement, so the two agree bar for bar.
    for eb in elev.bars:
        if eb.gid not in ("VW", "LW"):
            continue
        keep, cut = [], 0
        for (x0, z0), (x1, z1) in eb.lines:
            segs, n = _clip_line(rm, (x0, z0), (x1, z1))
            keep += segs
            cut += n
        b = RMBar(eb.gid, eb.size, eb.qty, eb.length_in, "lines",
                  note=eb.spacing_note)
        b.lines = keep
        b.anchors = {k: v for k, v in eb.anchors.items()
                     if not _inside(rm, *v)}
        if cut:
            rm.clashes.append(
                f"{eb.gid}: {cut} bar(s) run into the opening and are cut at it. "
                "Note 4 replaces the interrupted steel with the bundles; the "
                "engine encodes no such substitution.")
        if b.lines:
            rm.bars.append(b)

    # ── BUN, the Note 4 bundles ───────────────────────────────────────────
    # Horizontals at the SAME crown/invert offsets Section A-A uses, so the two
    # views cannot describe the same steel differently. Verticals on the wall's
    # own VW grid, at the first position clear of the opening each side, which
    # is Note 4's "adjacent to each side of the opening" read literally.
    lw = elev.bar("LW")
    vw = elev.bar("VW")
    db = _DB.get(lw.size if lw else "#4", 0.5)
    off = (1.3 + db) / 2.0
    z_hi, z_lo = rm.crown_z + off, rm.invert_z - off
    dev = 2 * half + 2 * DIAG_EXTEND               # development each side
    x0, x1 = max(2.0, cx - dev / 2.0), min(rm.L - 2.0, cx + dev / 2.0)

    bun = RMBar("BUN", lw.size if lw else "#4", 8, lw.length_in if lw else 0.0,
                "lines", note="BUNDLED, EA FACE", confidence="reference")
    bun.lines = [((x0, z_hi), (x1, z_hi)), ((x0, z_hi + 1.3), (x1, z_hi + 1.3)),
                 ((x0, z_lo), (x1, z_lo)), ((x0, z_lo - 1.3), (x1, z_lo - 1.3))]
    v_left = v_right = None
    if vw is not None:
        vxs = sorted({x for (x, _z0), (_x1, _z1) in vw.lines})
        left = [x for x in vxs if x < cx - r_open]
        right = [x for x in vxs if x > cx + r_open]
        v_left = left[-1] if left else cx - r_open - 6.0
        v_right = right[0] if right else cx + r_open + 6.0
        zb0, zb1 = max(rm.F, z_lo - dev / 4.0), min(rm.zt - 2.0, z_hi + dev / 4.0)
        # The second bar of each bundle goes on the side AWAY from the opening.
        # Offsetting both inward put the left bundle's partner inside the void.
        for x, away in ((v_left, -1.0), (v_right, 1.0)):
            bun.lines += [((x, zb0), (x, zb1)),
                          ((x + away * 1.3, zb0), (x + away * 1.3, zb1))]
    bun.anchors = {"crown": ((x0 + x1) / 2.0 + dev * 0.18, z_hi),
                   "invert": ((x0 + x1) / 2.0 + dev * 0.18, z_lo)}
    if v_left is not None:
        bun.anchors["left"] = (v_left, cz + half * 0.55)
        bun.anchors["right"] = (v_right, cz - half * 0.55)
    rm.bars.append(bun)

    # ── weep hole, schematic ──────────────────────────────────────────────
    rm.weep = (cx + half + WEEP_GAP, cz, WEEP_DIA / 2.0)

    # ── the detail WINDOW ─────────────────────────────────────────────────
    # D89A draws this as a partial detail, not as the whole wall, and that is
    # not cosmetic: drawn over a 24'-0" wall the diamond shrinks to nothing and
    # its run-past corners read as one big X across the face. The window is
    # sized off the reinforcement it has to show, then clamped to the wall.
    win = half + DIAG_EXTEND + 18.0
    rm.win_x0, rm.win_x1 = cx - win, cx + win
    rm.win_clamped = (rm.win_x0 <= 0.0, rm.win_x1 >= rm.L)
    rm.win_x0, rm.win_x1 = max(0.0, rm.win_x0), min(rm.L, rm.win_x1)

    rm.omitted = {
        "TW": "top of wall; outside the modification zone, see the elevation",
        "LI": "footing longitudinals; below the zone, see the elevation",
        "D1": "footing transverse; below the zone, see the elevation",
        "TF": "footing transverse; below the zone, see the elevation",
        "CB": "projects onto the VW verticals in this view, as in the elevation",
        "WS": "between the wall faces; nothing to show from the front",
        "ST": "a footing bar; kept in the engine, drawn in its own detail",
        "PO": "engine bar with no home on D89A; see the diagnostics",
    }


def _mid(line):
    (x0, z0), (x1, z1) = line
    return ((x0 + x1) / 2.0, (z0 + z1) / 2.0)


def _inside(rm: ReinfMod, x: float, z: float) -> bool:
    return math.hypot(x - rm.pipe_cx, z - rm.pipe_cz) < rm.pipe_dia / 2.0 - 1e-6


def _clip_line(rm: ReinfMod, p0, p1):
    """Cut a straight bar where it enters the circular opening.

    Same principle A-A uses, applied to a round hole instead of a rectangular
    one: nothing is drawn inside the void, and the caller is told how many bars
    were affected so it can be reported rather than absorbed.
    """
    (x0, z0), (x1, z1) = p0, p1
    r = rm.pipe_dia / 2.0
    dx, dz = x1 - x0, z1 - z0
    fx, fz = x0 - rm.pipe_cx, z0 - rm.pipe_cz
    a = dx * dx + dz * dz
    b = 2 * (fx * dx + fz * dz)
    cc = fx * fx + fz * fz - r * r
    disc = b * b - 4 * a * cc
    if a == 0 or disc <= 0:
        return [(p0, p1)], 0
    s = math.sqrt(disc)
    t1, t2 = (-b - s) / (2 * a), (-b + s) / (2 * a)
    t1, t2 = max(0.0, min(1.0, t1)), max(0.0, min(1.0, t2))
    if t2 - t1 <= 1e-9:
        return [(p0, p1)], 0
    out = []
    if t1 > 1e-9:
        out.append((p0, (x0 + dx * t1, z0 + dz * t1)))
    if t2 < 1 - 1e-9:
        out.append(((x0 + dx * t2, z0 + dz * t2), p1))
    return out, 1
