"""
Straight Headwall (D89A / D89B) FRONT ELEVATION, drawn parametrically.

The companion to headwall_section.py, and deliberately built the same way: it
takes the same engine barlist and the same D89 row, and it reuses the Section
for every shared quantity rather than re-deriving one. That is what stops the
two views telling different engineering stories.

Elevation frame (inches):
    x  along the wall, 0 at the left end, +x toward the right end
    z  up, 0 at the bottom of the footing

The section's frame is a cut through this one at some x; its own x runs across
the footing. The two share z exactly, which is what the cross-view checks lean
on.

WHAT THE REFERENCE SHOWS. Standard Plan D89A's "ELEVATION STRAIGHT HEADWALL"
carries NO reinforcement at all: an outline, the pipe opening, two chamfer
notes, and the dimensions L, 1.5H Min, 2'-0", H1, 8" and F. Reinforcement lives
in the TYPICAL SECTION. A shop drawing is not a plan sheet, though, and the bars
that run ALONG the wall are only ever visible here, so this view draws those and
says so. See docstrings on _place() for what is carried and what is dropped.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from vistadetail.engine.schema import fmt_inches

from .headwall_section import (COV_FTG_BOT, COV_FTG_END, COV_STEM, _DB,
                               _spread, Section, pipe_levels)

# End cover along the wall, from the engine's own lengths: LW and TW are L-4,
# so 2" at each end. LI is L-6, so 3".
COV_END_2 = 2.0
COV_END_3 = 3.0

# The pipe's vertical placement is NOT owned here. It comes from
# headwall_section.pipe_levels(), which reads D89A Note 8 as SECTION A-A
# dimensions it: 2'-0" below the GROUND LINE, not below the top of wall. This
# view measured it from the top of wall until the cross-view test caught the
# resulting 12" disagreement with A-A.


@dataclass
class ElevationBar:
    """One bar mark as it appears in the ELEVATION.

    ``kind`` again follows the geometry, not taste: a bar running along the wall
    shows as a line, a bar running through the cut shows as a dot.
    """
    gid: str
    mark: str
    size: str
    qty: int
    length_in: float
    kind: str                      # "lines" | "dots"
    lines: list = field(default_factory=list)   # [((x0,z0),(x1,z1)), ...]
    dots: list = field(default_factory=list)    # [(x, z), ...]
    anchors: dict = field(default_factory=dict)
    spacing_note: str = ""         # "@ 12\" OC", from the engine
    confidence: str = "derived"
    drawn_of: tuple = ()           # (lines drawn, lines the run really has)

    @property
    def tag(self) -> str:
        base = f"{self.gid}  {self.qty}~{self.size}  {fmt_inches(self.length_in)}"
        return f"{base}  {self.spacing_note}" if self.spacing_note else base


@dataclass
class Elevation:
    sec: Section                   # the single source of shared geometry
    L: float                       # wall length
    pipe_qty: int
    pipe_dia: float
    bars: list = field(default_factory=list)
    omitted: dict = field(default_factory=dict)   # gid -> why
    pipe_clash: float = 0.0        # inches a pipe overruns the wall end by
    pipe_fit_note: str = ""        # from the shared pipe_levels()

    # Shared with the section, never recomputed here.
    @property
    def F(self) -> float:
        return self.sec.F

    @property
    def zt(self) -> float:
        return self.sec.zt

    @property
    def h1(self) -> float:
        return self.sec.h1

    @property
    def design_z(self) -> float:
        return self.sec.design_z

    def bar(self, gid: str) -> ElevationBar | None:
        return next((b for b in self.bars if b.gid == gid), None)

    def open_conventions(self) -> list[str]:
        out = list(self.sec.open_conventions())
        out.append(
            "ELEVATION: Standard Plan D89A draws this view with NO reinforcement "
            "at all. The bars that run along the wall are only visible here, so "
            "a shop elevation carries them; the plan sheet does not.")
        if self.pipe_fit_note:
            out.append(self.pipe_fit_note)
        if self.pipe_clash:
            out.append(
                f"PIPE: the opening runs {self.pipe_clash:g}\" past the end of "
                f"the wall. Note 1 wants 1.5H Min from pipe centreline to end of "
                "wall, which this L cannot give.")
        return out


def build(bars, params_raw: dict, sec: Section) -> Elevation:
    """Engine barlist + raw inputs + the built Section -> the placed elevation."""
    L = float(params_raw["wall_width_ft"]) * 12.0
    n_pipe = int(float(params_raw.get("pipe_qty", 0) or 0))
    dia = float(str(params_raw.get("pipe_dia_in", '24"')).replace('"', "").strip()
                or 24)

    e = Elevation(sec=sec, L=L, pipe_qty=n_pipe, pipe_dia=dia)
    by_rule = {}
    for r in bars:
        by_rule.setdefault(r.source_rule, []).append(r)
    _place(e, by_rule)
    return e


def _place(e: Elevation, rules: dict) -> None:
    """Which bars this view carries, and where.

    CARRIED (they run along the wall, so this is the only view that shows them):
        VW  verticals at their spacing            lines
        LW  wall horizontals, both faces          lines (the faces superimpose)
        TW  top of wall, 3 total                  one line, marked Tot 3
        LI  footing longitudinals, both mats      two lines
        D1  footing transverse, seen end-on       dots at their spacing

    DROPPED, each for a reason recorded in e.omitted:
        CB  coincident with VW in this projection
        TF  coincident with the D1 dot row
        WS  between the wall faces; nothing to see from the front
        ST  a footing bar; candidate for its own detail
    """
    sec, L, zt, F = e.sec, e.L, e.zt, e.sec.F
    row = sec.row

    def first(rule):
        got = rules.get(rule)
        return got[0] if got else None

    def mk(gid, r, kind, **kw):
        return ElevationBar(gid, r.mark, r.size, r.qty, r.length_in, kind, **kw)

    # ── VW, wall verticals ────────────────────────────────────────────────
    # Every bar drawn: at 12" oc over an 8'-0" wall that is nine lines, which is
    # what an elevation actually shows. The COUNT comes from the engine; the
    # drawing just walks it.
    r = first("rule_hw_vert_wall")
    if r:
        z0, z1 = COV_FTG_BOT, zt - COV_STEM
        xs = _spread(COV_END_3, L - COV_END_3, r.qty)
        vw = mk("VW", r, "lines", spacing_note='@ 12" OC')
        vw.lines = [((x, z0), (x, z1)) for x in xs]
        # Left of centre and high, so this leader cannot arrive at the same
        # spot as LW's, which comes in right of centre.
        mid = max(0, len(xs) // 3)
        vw.anchors = {"mid_bar": (xs[mid], z0 + (z1 - z0) * 0.72),
                      "first_bar": (xs[0], z0 + (z1 - z0) * 0.5),
                      "top": (xs[mid], z1)}
        e.bars.append(vw)

    # ── LW, wall horizontals ──────────────────────────────────────────────
    # ABBREVIATED, on purpose. Both curtains project onto the same lines here,
    # and drawing the whole run against the VW comb turns the wall face into
    # graph paper for no gain: D89A draws no reinforcement in this view at all.
    # Three representative bars carry the run; the tag carries the engine's real
    # count and the spacing note carries the rest. Drawing convention and
    # engineering quantity are separate things.
    r = first("rule_hw_long_wall")
    if r:
        n_face = max(1, r.qty // 2)
        zs = _spread(F + 6.0, zt - 6.0, n_face)
        shown = [zs[0], zs[len(zs) // 2], zs[-1]] if len(zs) >= 3 else zs
        x0, x1 = COV_END_2, L - COV_END_2
        lw = mk("LW", r, "lines", spacing_note="EA FACE")
        lw.lines = [((x0, z), (x1, z)) for z in shown]
        lw.drawn_of = (len(shown), n_face)
        lw.anchors = {"mid_bar": (L * 0.62, shown[len(shown) // 2]),
                      "upper": (L * 0.62, shown[-1])}
        e.bars.append(lw)

    # ── TW, top of wall ───────────────────────────────────────────────────
    r = first("rule_hw_top_wall")
    if r:
        db = _DB.get(r.size, 0.625)
        z = zt - COV_STEM - db / 2.0
        tw = mk("TW", r, "lines", spacing_note=f"TOT {r.qty}")
        tw.lines = [((COV_END_2, z), (L - COV_END_2, z))]
        tw.anchors = {"mid_bar": (L * 0.62, z)}
        tw.confidence = "reference"
        e.bars.append(tw)

    # ── LI, footing longitudinals ─────────────────────────────────────────
    r = first("rule_hw_long_invert")
    if r:
        db = _DB.get(r.size, 0.5)
        z_low = COV_FTG_BOT + _DB["#4"] / 2.0 + db / 2.0
        z_hi = F - COV_FTG_END - _DB["#5"] / 2.0 - db / 2.0
        x0, x1 = COV_END_3, L - COV_END_3
        li = mk("LI", r, "lines")
        li.lines = [((x0, z_low), (x1, z_low)), ((x0, z_hi), (x1, z_hi))]
        li.anchors = {"top_mat": (L * 0.28, z_hi), "bot_mat": (L * 0.28, z_low)}
        e.bars.append(li)
        z_top_mat = z_hi
    else:
        z_top_mat = F - COV_FTG_END - 0.3

    # ── D1, footing transverse, seen end-on ───────────────────────────────
    r = first("rule_hw_d_bars")
    if r:
        d_sp = int(row["d_p"])
        xs = _spread(COV_END_2, L - COV_END_2, r.qty)
        d1 = mk("D1", r, "dots", spacing_note=f'@ {d_sp}" OC')
        d1.dots = [(x, z_top_mat) for x in xs]
        d1.anchors = {"heel_dot": (xs[-2] if len(xs) > 1 else xs[0], z_top_mat),
                      "mid_dot": (xs[len(xs) // 2], z_top_mat)}
        e.bars.append(d1)

    e.omitted = {
        "CB": "projects onto the VW verticals in this view; see the section",
        "TF": "projects onto the D1 dot row; see the section",
        "WS": "sits between the wall faces; nothing to show from the front",
        "ST": "a footing bar, and a candidate for its own detail",
    }

    # ── pipe openings ─────────────────────────────────────────────────────
    # Crown a standard 2'-0" below the top of wall, clamped so the invert stays
    # off the footing. Spacing is even across L.
    if e.pipe_qty > 0 and e.pipe_dia > 0:
        r_pipe = e.pipe_dia / 2.0
        crown, invert, fit = pipe_levels(sec, e.pipe_dia)
        zc = (crown + invert) / 2.0
        e.pipe_fit_note = fit
        edge = r_pipe + 6.0
        xs = _spread(edge, L - edge, e.pipe_qty)
        e.pipe_centres = [(x, zc) for x in xs]
        e.pipe_clash = max(0.0, edge - xs[0]) if xs else 0.0
    else:
        e.pipe_centres = []
