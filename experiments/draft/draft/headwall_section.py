"""
Straight Headwall (D89A / D89B) TYPICAL SECTION, drawn parametrically.

Everything on the sheet is derived from four engine inputs plus the D89 table
row they select. Nothing is a traced image and nothing is a screen coordinate.

    wall_height_ft  ->  H, and the D89 row (T, W, C, B, F, bar sizes/spacings)
    wall_width_ft   ->  L, which drives every bar QUANTITY through the engine
    loading_case    ->  which table (D89A / D89B)
    ftg_w / ftg_thk ->  optional overrides of the table's W and F

Section frame (inches, matching web/rebar3d.py so the two can be cross-checked):
    x  across the footing, 0 at the toe end, +x toward the heel
    z  up, 0 at the bottom of the footing

Bar placement is stated once, here, in _place(). Where it departs from
rebar3d._headwall_geometry the reason is on the line; those cases were settled
against the traced D89A reference (static/diagrams/TypicalSectiond89a.png).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from vistadetail.engine.schema import fmt_inches

# Bar diameters (in) for stacking one layer of steel against another.
_DB = {"#3": 0.375, "#4": 0.500, "#5": 0.625, "#6": 0.750,
       "#7": 0.875, "#8": 1.000, "#9": 1.128, "#10": 1.270, "#11": 1.410}

# Cover, all from the D89A reference sheet's own notes.
COV_STEM    = 2.0    # "2" Clr Typ" at both stem faces
COV_FTG_BOT = 3.0    # "3" Clr" under the bottom mat
COV_FTG_TOP = 2.0    # "2" Clr" over the top mat
COV_FTG_END = 2.0    # "2" Clr" at the footing ends (TF length = W - 4)

# D89A: the wall is built 1'-0" Min above the design H limit. See build().
H1_EXTENSION = 12.0

# D89A Note 8, as SECTION A-A dimensions it: the pipe crown sits at least 2'-0"
# below the GROUND LINE, which is the design-H line, NOT below the top of wall
# (the wall stands 1'-0" higher than that line). A-A also wants 2" clear from
# the invert to the top of footing.
#
# One implementation, here, because the elevation and A-A both draw this pipe
# and the first pass had them 12" apart: the elevation measured the cover down
# from the top of wall. The cross-view test caught it.
PIPE_COVER_BELOW_GROUND = 24.0
PIPE_CLR_ABOVE_FOOTING = 2.0


def pipe_levels(sec, dia_in: float):
    """(crown_z, invert_z, fit_note) for a pipe of this diameter in this wall."""
    crown = sec.design_z - PIPE_COVER_BELOW_GROUND
    invert = crown - dia_in
    floor = sec.F + PIPE_CLR_ABOVE_FOOTING
    note = ""
    if invert < floor:
        short = floor - invert
        invert, crown = floor, floor + dia_in
        if crown > sec.design_z - 1.0:
            note = (f'A-A: a {dia_in:g}" pipe does not fit this wall. Note 8 '
                    f'wants the crown 2\'-0" below the ground line and A-A wants '
                    f'2" clear over the footing; the two overlap by {short:g}". '
                    "The crown is drawn on the footing clearance and the cover "
                    "requirement is not met.")
        else:
            note = (f'A-A: the crown is set by the 2" footing clearance, not by '
                    f"Note 8's 2'-0\" cover, which would put the invert "
                    f'{short:g}" into the footing.')
    return crown, invert, note


@dataclass
class SectionBar:
    """One bar mark as it appears in THIS cut.

    ``kind`` is not a style choice: a bar whose axis lies in the cutting plane
    is drawn as its path, a bar running through the plane is drawn as dots.
    """
    gid: str                       # stable id, used for the SVG element id
    mark: str                      # engine mark
    size: str
    qty: int
    length_in: float
    kind: str                      # "path" | "dots"
    note: str = ""
    path: list = field(default_factory=list)   # [("L",x,z) | ("A",r,sweep,x,z)]
    dots: list = field(default_factory=list)   # [(x, z), ...]
    anchors: dict = field(default_factory=dict)  # name -> (x, z)
    confidence: str = "derived"    # derived | reference | assumed
    b_leg: float = 0.0             # CB only: the scheduled top leg, see below

    @property
    def tag(self) -> str:
        return f"{self.gid}  {self.qty}~{self.size}  {fmt_inches(self.length_in)}"


@dataclass
class Section:
    case: str
    row: dict
    L_in: float
    H_in: float
    W: float
    F: float
    T: float
    C: float
    zt: float                      # top of wall, above the footing bottom
    h1: float = 0.0                # DESIGN H + 1'-0", top of footing to top of wall
    design_z: float = 0.0          # the design-H line, F + H
    bars: list = field(default_factory=list)
    st_overrun: float = 0.0        # inches the scheduled standee exceeds W by
    cb_leg_overrun: float = 0.0    # inches the scheduled CB C leg exceeds W by

    def bar(self, gid: str) -> SectionBar | None:
        return next((b for b in self.bars if b.gid == gid), None)

    @property
    def cover_bot(self) -> float:
        return COV_FTG_BOT

    def open_conventions(self) -> list[str]:
        """Engineering conventions this DRAWING had to assume, still unsettled.

        Reported by the CLI so they stay visible without being decided here.
        Resolving any of them is an engine question, not a rendering one, and
        nothing in this package changes a rule or a production geometry.
        """
        out = []
        cb = self.bar("CB")
        if cb is not None:
            b_leg = float(cb_b) if (cb_b := getattr(cb, "b_leg", None)) else \
                self.T + 3.0
            if b_leg > self.T:
                out.append(
                    f"CB: the schedule's B leg is {b_leg:g}\" (T+3) but T is "
                    f"{self.T:g}\", so it cannot lie inside the wall. The traced "
                    f"D89A section shows no top leg, so this drawing omits it.")
        if self.bar("VW") is not None:
            out.append(
                'VW: the +7" in H+F+7 is drawn as a hook at the BOTTOM turning '
                "into the footing. rebar3d hooks at the top, where it would run "
                "straight through the TW bars; the reference shows neither.")
        out.append(
            'H1: diagram_gen defines it two ways (F+H in the elevation, H+12 in '
            "its own label). This section sidesteps it and dimensions only what "
            "is drawn: F, H and the overall.")
        if self.cb_leg_overrun:
            out.append(
                f"CB: the scheduled 1'-3\" C leg runs {self.cb_leg_overrun:g}\" "
                f"past the TOE end of the {self.W:g}\" footing at 2\" cover. The "
                "drawing clips it to the concrete; the barlist is unchanged.")
        if self.st_overrun:
            out.append(
                f"ST: the scheduled standee is {self.st_overrun:g}\" wider than "
                f"the {self.W:g}\" footing allows at 2\" cover. The drawing clips "
                "it to the concrete; the barlist length is unchanged.")
        return out


def _by_rule(bars) -> dict:
    out = {}
    for r in bars:
        out.setdefault(r.source_rule, []).append(r)
    return out


def _spread(a: float, b: float, n: int) -> list[float]:
    """n points inclusive of both ends; a single point lands at the midpoint."""
    if n <= 0:
        return []
    if n == 1:
        return [(a + b) / 2.0]
    return [a + (b - a) * i / (n - 1) for i in range(n)]


def build(bars, params_raw: dict) -> Section:
    """Engine barlist + raw inputs -> the placed section."""
    from vistadetail.engine.rules.headwall_rules import _d89_by_height

    L = float(params_raw["wall_width_ft"]) * 12.0
    H = float(params_raw["wall_height_ft"]) * 12.0
    case = str(params_raw.get("loading_case", "D89A") or "D89A").upper()
    row = _d89_by_height(H, case)

    T, C = float(row["T"]), float(row["C"])
    W = float(params_raw.get("ftg_w_in") or row["W"])
    F = float(params_raw.get("ftg_thk_in") or row["F"])

    # H1 = DESIGN H + the 1'-0" Min extension, measured TOP OF FOOTING to TOP OF
    # WALL. Straight off Standard Plan D89A (2025, sheet page 270): the typical
    # section stacks "1'-0" Min", then H1, then DESIGN "H" inboard of it, and
    # both H1 and DESIGN "H" bottom out on the top of footing, with F dimensioned
    # separately below. The quantity table's own footnote agrees: "Quantities
    # include 1'-0" extension above the design H limit."
    #
    # The engine's bar lengths are the second, independent confirmation:
    #   VW = H+F+7 = 79" is exactly (F + H1) - 3" btm cover - 2" top cover
    #   CB body = ceil((H+9)/2)*2 = 70" is exactly (F + H1) - 2" cover - F
    # Neither works against a stem only H tall. So the PHYSICAL wall above the
    # footing is H1, not H, and the first two passes of this drawing were 1'-0"
    # short.
    h1 = H + H1_EXTENSION
    design_z = F + H                              # the design-H line
    zt = F + h1                                   # top of wall

    s = Section(case=case, row=row, L_in=L, H_in=H, W=W, F=F, T=T, C=C, zt=zt,
                h1=h1, design_z=design_z)
    _place(s, _by_rule(bars))
    return s


def _place(s: Section, rules: dict) -> None:
    W, F, T, C, zt = s.W, s.F, s.T, s.C, s.zt
    x_front, x_earth = C, C + T                   # stem faces

    def first(rule):
        got = rules.get(rule)
        return got[0] if got else None

    # ── CB, the C-bar (type 11) ────────────────────────────────────────────
    # The reference settles the shape: body down the EARTH face of the stem, a
    # true R=9" bend at the inside corner, and the bottom leg running along the
    # footing TOWARD THE TOE, i.e. away from the wall the body climbs.
    #
    # The bend direction was mirrored in the first two passes (Waldo, corrected
    # against the D89A junction detail). It matters: mirrored, the bar hooks
    # under its own wall instead of anchoring back into the footing, which is
    # the whole reason the bar is bent. rebar3d additionally draws the legs as
    # square corners and puts the top leg outside the concrete.
    r = first("rule_hw_c_bars")
    if r:
        db = _DB.get(r.size, 0.5)
        bx = x_earth - COV_STEM - db / 2.0        # body, earth face
        z_leg = COV_FTG_BOT + db / 2.0            # bottom leg, on 3" clr
        R = 9.0
        # A bar END is its end: cover applies to it directly, not to a
        # centreline. Only the bar's TRANSVERSE position carries the db/2.
        # This is what makes the drawn body come out at the scheduled 70".
        z_top = zt - COV_STEM
        cb = SectionBar("CB", r.mark, r.size, r.qty, r.length_in, "path",
                        note=r.notes, confidence="reference")
        # UNRESOLVED, deliberately not decided here: the schedule's B leg is
        # T+3 (13" for a 10" wall), which cannot lie inside the stem. The traced
        # D89A section draws no top leg at all, so this drawing omits it and
        # says so through Section.open_conventions(). Do not "fix" it by
        # inventing a leg, and do not touch rule_hw_c_bars.
        cb.b_leg = float(r.leg_b_in or 0.0)
        # The C leg runs toward the TOE, so the end to protect is x = 0. On a
        # narrow D89B footing the scheduled 1'-3" reaches past the concrete, so
        # the DRAWING is clipped to the pour (never shorter than the bend
        # itself) and the shortfall is reported. The schedule is not touched.
        #
        # Sweep flag 1, not 0: the arc now turns the other way. In paper space
        # (y down) the centre sits above-left of the start, so the swept angle
        # increases.
        c_leg = float(r.leg_c_in or 15.0)
        leg_end = max(bx - c_leg, COV_FTG_END)
        s.cb_leg_overrun = max(0.0, COV_FTG_END - (bx - c_leg))
        leg_end = min(leg_end, bx - R)
        cb.path = [("M", bx, z_top),
                   ("L", bx, z_leg + R),
                   ("A", R, 1, bx - R, z_leg),                 # the R=9" bend
                   ("L", leg_end, z_leg)]                      # C leg, 1'-3"
        cb.anchors = {"body_mid": (bx, z_leg + (z_top - z_leg) * 0.74),
                      "bend": (bx - R * 0.3, z_leg + R * 0.3),
                      "leg_end": (leg_end, z_leg)}
        s.bars.append(cb)

    # ── VW, vertical wall bar, exposed (front) face ────────────────────────
    r = first("rule_hw_vert_wall")
    if r:
        db = _DB.get(r.size, 0.5)
        bx = x_front + COV_STEM + db / 2.0
        z_bot = COV_FTG_BOT
        z_top = zt - COV_STEM
        # STRAIGHT. Once the wall is its true H1 height, the schedule's own
        # length settles the argument about the "+7" in H+F+7: 79" is exactly
        # (F + H1) - 3" bottom cover - 2" top cover, to the inch. There is no
        # hook. rebar3d puts one at the top (where it would run through the TW
        # bars) and the first passes of this drawing put one at the bottom; the
        # D89A typical section shows the stem verticals running plain, and the
        # arithmetic agrees with the plan, not with either guess.
        vw = SectionBar("VW", r.mark, r.size, r.qty, r.length_in, "path",
                        note=r.notes, confidence="reference")
        vw.path = [("M", bx, z_bot), ("L", bx, z_top)]
        vw.anchors = {"body_mid": (bx, F + (zt - F) * 0.62),
                      "top": (bx, z_top),
                      "bottom": (bx, z_bot)}
        s.bars.append(vw)

    # ── LW, wall horizontals: dots INSIDE the vertical cage, both faces ────
    # rebar3d puts them outboard of VW/CB; the reference shows them inboard,
    # which is also how a wall is actually tied (verticals against the form).
    r = first("rule_hw_long_wall")
    if r:
        db = _DB.get(r.size, 0.5)
        xf = x_front + COV_STEM + _DB["#4"] + db / 2.0
        xe = x_earth - COV_STEM - _DB["#4"] - db / 2.0
        n_face = max(1, r.qty // 2)
        zs = _spread(F + 6.0, zt - 6.0, n_face)
        lw = SectionBar("LW", r.mark, r.size, r.qty, r.length_in, "dots",
                        note=r.notes)
        lw.dots = [(xf, z) for z in zs] + [(xe, z) for z in zs[:r.qty - n_face]]
        # The exposed-face anchor sits a row BELOW mid-height so its leader
        # diverges from VW's instead of converging on the same piece of steel.
        lw.anchors = {"face_air": (xf, zs[max(0, len(zs) // 2 - 1)]),
                      "face_earth": (xe, zs[len(zs) // 2])}
        s.bars.append(lw)

    # ── TW, top of wall: 1 on the exposed face, a bundled pair on the earth
    # face. Straight off the reference and off _draw_hw_section, which agree.
    r = first("rule_hw_top_wall")
    if r:
        db = _DB.get(r.size, 0.625)
        xf = x_front + COV_STEM + _DB["#4"] + db / 2.0
        xe = x_earth - COV_STEM - _DB["#4"] - db / 2.0
        z0 = zt - COV_STEM - db / 2.0
        tw = SectionBar("TW", r.mark, r.size, r.qty, r.length_in, "dots",
                        note=r.notes, confidence="reference")
        tw.dots = [(xf, z0), (xe, z0), (xe, z0 - 1.6)]
        tw.anchors = {"pair_top": (xe, z0), "face_air": (xf, z0)}
        s.bars.append(tw)

    # ── WS, wall spreaders: a U tying the two curtains ─────────────────────
    r = first("rule_hw_spreaders")
    if r:
        db = _DB.get(r.size, 0.5)
        # Inboard of the verticals, on the LW curtain. A spreader ties the two
        # mats, so it hooks the horizontals; put its legs on the vertical bars
        # and they draw as one line on top of VW and CB.
        xf = x_front + COV_STEM + _DB["#4"] + db / 2.0
        xe = x_earth - COV_STEM - _DB["#4"] - db / 2.0
        # Hung just under the LW row nearest mid-height, so it reads as hooking
        # a horizontal rather than floating, and its legs land between two rows
        # instead of skewering one. The row it hangs from is real; the choice of
        # WHICH row is a drawing convention, hence confidence "assumed".
        leg = float(r.leg_a_in or 6.0)
        lw = s.bar("LW")
        rows = sorted({z for _x, z in lw.dots} if lw else set())
        mid = F + (zt - F) * 0.55
        zc = (min(rows, key=lambda z: abs(z - mid)) - 0.6) if rows else mid
        ws = SectionBar("WS", r.mark, r.size, r.qty, r.length_in, "path",
                        note=r.notes, confidence="assumed")
        ws.path = [("M", xf, zc - leg), ("L", xf, zc),
                   ("L", xe, zc), ("L", xe, zc - leg)]
        ws.anchors = {"body_mid": ((xf + xe) / 2.0, zc),
                      "leg_earth": (xe, zc - leg * 0.5)}
        s.bars.append(ws)

    # ── TF, footing bottom mat, transverse ────────────────────────────────
    r = first("rule_hw_trans_footing")
    if r:
        db = _DB.get(r.size, 0.5)
        z = COV_FTG_BOT + _DB["#4"] + db / 2.0    # sits over the CB bottom leg
        tf = SectionBar("TF", r.mark, r.size, r.qty, r.length_in, "path",
                        note=r.notes)
        tf.path = [("M", COV_FTG_END, z), ("L", W - COV_FTG_END, z)]
        tf.anchors = {"mid": (W * 0.16, z), "toe": (COV_FTG_END + 5.0, z)}
        s.bars.append(tf)
        z_bot_mat = z
    else:
        z_bot_mat = COV_FTG_BOT + 1.0

    # ── D1, footing top mat, transverse ───────────────────────────────────
    r = first("rule_hw_d_bars")
    if r:
        db = _DB.get(r.size, 0.625)
        z = F - COV_FTG_TOP - db / 2.0
        d1 = SectionBar("D1", r.mark, r.size, r.qty, r.length_in, "path",
                        note=r.notes)
        d1.path = [("M", COV_FTG_END, z), ("L", W - COV_FTG_END, z)]
        d1.anchors = {"mid": (W * 0.84, z), "heel": (W - COV_FTG_END - 5.0, z)}
        s.bars.append(d1)
        z_top_mat = z
    else:
        z_top_mat = F - COV_FTG_TOP - 0.3

    # ── LI, footing longitudinals: dots on both mats ──────────────────────
    r = first("rule_hw_long_invert")
    if r:
        db = _DB.get(r.size, 0.5)
        n_low = r.qty // 2
        xs_low = _spread(COV_FTG_END + 1.0, W - COV_FTG_END - 1.0, n_low)
        xs_top = _spread(COV_FTG_END + 1.0, W - COV_FTG_END - 1.0, r.qty - n_low)
        z_low = z_bot_mat + _DB["#4"] / 2.0 + db / 2.0
        z_hi = z_top_mat - _DB["#5"] / 2.0 - db / 2.0
        li = SectionBar("LI", r.mark, r.size, r.qty, r.length_in, "dots",
                        note=r.notes)
        li.dots = [(x, z_low) for x in xs_low] + [(x, z_hi) for x in xs_top]
        # Toe end of the TOP row: 5" above TF's anchor and 4" to the left of it,
        # so the two footing marks on this side cannot land on the same steel.
        li.anchors = {"top_row": (xs_top[0], z_hi),
                      "top_row_heel": (xs_top[-1], z_hi),
                      "bot_row": (xs_low[1] if len(xs_low) > 1 else xs_low[0], z_low)}
        s.bars.append(li)

    # ── ST, standees carrying the top mat ─────────────────────────────────
    r = first("rule_hw_standees")
    if r:
        foot = float(r.leg_b_in or 18.0)
        top = float(r.leg_d_in or 5.0)
        z_foot = z_bot_mat + 1.1          # clear of the TF line it stands on
        span = 2 * foot + top
        # A standee cannot be wider than the slab it stands in. On a narrow
        # D89B footing the scheduled 2B+D genuinely exceeds W, and drawing it
        # to the schedule puts steel outside the pour. Clip the DRAWING to the
        # concrete and record the conflict; the schedule itself is not touched.
        avail = W - 2 * COV_FTG_END
        s.st_overrun = max(0.0, span - avail)
        if s.st_overrun:
            span = avail
            foot = max(1.0, (span - top) / 2.0)
        x0 = W / 2.0 - span / 2.0
        st = SectionBar("ST", r.mark, r.size, r.qty, r.length_in, "path",
                        note=r.notes, confidence="assumed")
        st.path = [("M", x0, z_foot), ("L", x0 + foot, z_foot),
                   ("L", x0 + foot, z_top_mat), ("L", x0 + foot + top, z_top_mat),
                   ("L", x0 + foot + top, z_foot), ("L", x0 + span, z_foot)]
        st.anchors = {"riser": (x0 + foot, (z_foot + z_top_mat) / 2.0),
                      "riser_r": (x0 + foot + top, (z_foot + z_top_mat) / 2.0),
                      # The right-hand foot END: nearest the heel, and BELOW the
                      # top mat, so a leader from the right margin reaches it
                      # without running the length of the D1 bar.
                      "foot_r": (x0 + span, z_foot),
                      "seat": (x0 + foot + top / 2.0, z_top_mat)}
        s.bars.append(st)
