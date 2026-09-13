"""
Straight Headwall SECTION A-A — the wall cut at the pipe opening.

Third view of the same structure. Like the elevation, it HOLDS the Section
object and reads T, W, C, F, zt, h1 and design_z off it, so there is exactly one
interpretation of the geometry across all three drawings.

WHAT THE REFERENCE SHOWS. Standard Plan D89A (2025, sheet page 270). The A-A cut
markers sit on the REINFORCEMENT MODIFICATION elevation, running vertically
through the pipe opening and viewed toward the right. SECTION A-A itself is the
TYPICAL SECTION with the pipe added, and it carries:

  * the same T outline, and the same C / B / W / F / T / DESIGN H / H1 stack
  * the pipe through the stem: crown and invert as cut edges across the wall,
    then the barrel running out to the earth side, truncated by a break symbol
  * "2'-0" Min SEE NOTE 8" from the ground line down to the pipe crown
  * "2" Clr" from the pipe invert down to the top of footing
  * "#4 BARS BUNDLED", drawn as circled PAIRS at BOTH stem faces, at BOTH the
    crown level and the invert level: four bundle positions in all. This is the
    Note 4 additional reinforcement, and it is the whole point of the view.
  * "Const Jt" at the headwall/pipe interface
  * everything the typical section carries: "c" BARS, #4 @ 12 verticals,
    #5 Tot 3 along the top, "d" BARS #4 @ 12, R=9", 2" Clr, 3" Clr

Note 4 reads: "Adjacent to each side of the opening, place additional
reinforcement equivalent to half the interrupted main reinforcement."
"""
from __future__ import annotations

from dataclasses import dataclass, field

from vistadetail.engine.schema import fmt_inches

from .headwall_section import (COV_STEM, PIPE_CLR_ABOVE_FOOTING,
                               PIPE_COVER_BELOW_GROUND, _DB, Section,
                               pipe_levels)

# Bundle of two, per "#4 BARS BUNDLED".
BUNDLE_N = 2
BUNDLE_GAP = 1.3          # inches between the two bars of a drawn bundle


@dataclass
class AABar:
    gid: str
    size: str
    qty: int
    length_in: float
    kind: str                      # "path" | "dots"
    path: list = field(default_factory=list)
    dots: list = field(default_factory=list)
    anchors: dict = field(default_factory=dict)
    note: str = ""
    confidence: str = "derived"

    @property
    def tag(self) -> str:
        base = f"{self.gid}  {self.qty}~{self.size}  {fmt_inches(self.length_in)}"
        return f"{base}  {self.note}" if self.note else base


@dataclass
class SectionAA:
    sec: Section
    pipe_dia: float                # OD, from the input path
    hoop_od: float                 # PH leg_o_in, = D + 6"
    crown_z: float
    invert_z: float
    bars: list = field(default_factory=list)
    omitted: dict = field(default_factory=dict)
    clashes: list = field(default_factory=list)
    fit_note: str = ""

    # Shared, never recomputed.
    @property
    def F(self):
        return self.sec.F

    @property
    def T(self):
        return self.sec.T

    @property
    def W(self):
        return self.sec.W

    @property
    def C(self):
        return self.sec.C

    @property
    def zt(self):
        return self.sec.zt

    @property
    def h1(self):
        return self.sec.h1

    @property
    def design_z(self):
        return self.sec.design_z

    def bar(self, gid: str) -> AABar | None:
        return next((b for b in self.bars if b.gid == gid), None)

    def open_conventions(self) -> list[str]:
        out = list(self.sec.open_conventions())
        out.append(
            "A-A: the pipe's VERTICAL POSITION is not an engine output. It is "
            "placed from the plan's own rule (crown 2'-0\" min below the ground "
            "line per Note 8, invert 2\" clear above the footing per A-A) and "
            "clamped between the two. Nothing in the barlist encodes it.")
        out.append(
            "A-A: the concrete OPENING is drawn at the pipe OD. The engine "
            "carries the pipe OD and the hoop OD (D+6\") but no separate "
            "opening size, so any block-out allowance is unmodelled.")
        if self.fit_note:
            out.append(self.fit_note)
        for c in self.clashes:
            out.append(c)
        if self.bar("PO") is None:
            out.append(
                "PO: the engine emits pipe-opening bars (qty = L in feet, "
                "length = W-4, so a FOOTING-width transverse bar), but D89A's "
                "SECTION A-A labels no such bar. rebar3d guesses them into the "
                "footing top mat. Not drawn here; placement rule unresolved.")
        return out


def build(bars, params_raw: dict, sec: Section) -> SectionAA:
    """Engine barlist + inputs + the built Section -> the placed A-A cut."""
    n_pipe = int(float(params_raw.get("pipe_qty", 0) or 0))
    if n_pipe < 1:
        raise ValueError("Section A-A is the pipe cut; it needs pipe_qty >= 1")

    dia = float(str(params_raw.get("pipe_dia_in", '24"')).replace('"', "").strip()
                or 24)
    by_rule = {}
    for r in bars:
        by_rule.setdefault(r.source_rule, []).append(r)
    ph = (by_rule.get("rule_hw_pipe_hoops") or [None])[0]
    hoop_od = float(getattr(ph, "leg_o_in", None) or dia + 6.0)

    # Placement comes from the shared rule so the elevation and this cut
    # cannot disagree about where the pipe sits.
    crown, invert, fit_note = pipe_levels(sec, dia)

    aa = SectionAA(sec=sec, pipe_dia=dia, hoop_od=hoop_od,
                   crown_z=crown, invert_z=invert, fit_note=fit_note)
    _place(aa, by_rule)
    return aa


def _in_void(aa: SectionAA, z: float) -> bool:
    return aa.invert_z - 1e-6 < z < aa.crown_z + 1e-6


def _place(aa: SectionAA, rules: dict) -> None:
    """Carry the section's steel through, with the opening taken out of it.

    Everything except the bundles is copied from the SECTION's own placement, so
    the two cuts cannot disagree about where a bar sits. What changes here is
    only what the opening does to it.
    """
    sec = aa.sec
    x_front, x_earth = sec.C, sec.C + sec.T

    # ── the section's bars, clipped where the opening interrupts them ──────
    for sb in sec.bars:
        if sb.gid == "ST":
            aa.omitted["ST"] = "a footing bar; kept in the engine, drawn in its own detail"
            continue
        # The engine's own note is NOT carried into the tag: the section does not
        # print it either, and "C-bar (type 11) @12" oc" on a leader buries the
        # mark. Only a note this view sets deliberately is shown.
        b = AABar(sb.gid, sb.size, sb.qty, sb.length_in,
                  sb.kind, confidence=sb.confidence)
        if sb.kind == "path":
            segs, cut, dropped = _clip_path(aa, sb.path)
            if cut:
                aa.clashes.append(
                    f"{sb.gid}: crosses the {aa.pipe_dia:g}\" opening. Drawn "
                    "stopped at the crown and restarted at the invert, because "
                    "no rule in the engine says where it actually goes. D89A's "
                    "A-A appears to show the stem verticals running through, "
                    "which cannot be literal at the pipe centreline.")
            if dropped and not segs:
                aa.clashes.append(
                    f"{sb.gid}: lies entirely within the opening and is not "
                    "drawn in this cut at all.")
            b.path = segs
        else:
            b.dots = [(x, z) for x, z in sb.dots if not _in_void(aa, z)]
            dropped = len(sb.dots) - len(b.dots)
            if dropped:
                aa.clashes.append(
                    f"{sb.gid}: {dropped} bar(s) fall inside the opening and are "
                    "not drawn. Note 4 replaces them with the bundles below; the "
                    "engine does not say which ones.")
        b.anchors = {k: v for k, v in sb.anchors.items()
                     if not _in_void(aa, v[1])}
        if b.path or b.dots:
            aa.bars.append(b)

    # ── the bundles: the reason this view exists ──────────────────────────
    # Four positions, straight off A-A: both stem faces, crown and invert. Each
    # is a bundle of two, drawn as a pair so the bundling is visible.
    lw = sec.bar("LW")
    if lw is not None:
        xs = sorted({x for x, _z in lw.dots})
        faces = (xs[0], xs[-1]) if len(xs) >= 2 else (
            x_front + COV_STEM + 0.75, x_earth - COV_STEM - 0.75)
        db = _DB.get(lw.size, 0.5)
        bd = AABar("BUN", lw.size, len(faces) * 2 * BUNDLE_N, lw.length_in,
                   "dots", note="BUNDLED, EA FACE", confidence="reference")
        for x in faces:
            for z in (aa.crown_z, aa.invert_z):
                off = (BUNDLE_GAP + db) / 2.0
                sign = 1.0 if z == aa.crown_z else -1.0
                bd.dots += [(x, z + sign * off), (x, z + sign * (off + BUNDLE_GAP))]
        bd.anchors = {
            "crown_earth": (faces[-1], aa.crown_z + (BUNDLE_GAP + db) / 2.0),
            "invert_earth": (faces[-1], aa.invert_z - (BUNDLE_GAP + db) / 2.0),
            "crown_air": (faces[0], aa.crown_z + (BUNDLE_GAP + db) / 2.0),
        }
        aa.bars.append(bd)

    aa.omitted.setdefault(
        "PH", "the 2-#6 pipe hoops lie in the wall face; edge-on here, and D89A "
              "draws them in the Reinforcement Modification elevation instead")


def _clip_path(aa: SectionAA, path):
    """Take the opening out of a section path.

    Three cases, and the pen position matters in all of them:
      * a segment clear of the void is kept as it is
      * a segment wholly inside the void is dropped
      * a VERTICAL segment crossing the void is split into two stubs, emitted
        in the original travel direction so the path still ends where it ended
        before. Getting that backwards leaves the following arc starting from
        the wrong point, which is exactly what the C-bar's R=9" bend did on the
        first pass: it swung out through the footing.

    Returns (segments, cut, dropped).
    """
    out, cut, dropped = [], False, 0
    cur = None                      # pen position before this segment
    pen = None                      # pen position in the OUTPUT

    def moveto(x, z):
        nonlocal pen
        if pen != (x, z):
            out.append(("M", x, z))
            pen = (x, z)

    for seg in path:
        if seg[0] == "M":
            # Record only. Emitting the moveto here would leave a stray start
            # point sitting inside the void whenever the first segment after it
            # gets clipped away from that point.
            cur = (seg[1], seg[2])
            pen = None
            continue

        if seg[0] == "A":
            _, r, sweep, ex, ez = seg
            if _in_void(aa, ez) and cur and _in_void(aa, cur[1]):
                dropped += 1
                cur = (ex, ez)
                pen = None
                continue
            out.append(seg)
            cur = (ex, ez)
            pen = cur
            continue

        x1, z1 = seg[1], seg[2]
        x0, z0 = cur if cur else (x1, z1)
        lo, hi = min(z0, z1), max(z0, z1)

        if hi <= aa.invert_z or lo >= aa.crown_z:          # clear of the void
            moveto(x0, z0)
            out.append(seg)
            pen = (x1, z1)
        elif lo >= aa.invert_z and hi <= aa.crown_z:       # wholly inside
            dropped += 1
            pen = None
        elif abs(x1 - x0) < 1e-6:                          # vertical, overlapping
            # Subtract the void from [lo, hi]. That leaves up to two pieces, and
            # a segment that only reaches PART WAY into the opening leaves just
            # one. Handling only the full-span case drove a bar that dips 0.6"
            # below the crown all the way down to the invert.
            cut = True
            pieces = []
            if lo < aa.invert_z:
                pieces.append((lo, min(hi, aa.invert_z)))
            if hi > aa.crown_z:
                pieces.append((max(lo, aa.crown_z), hi))
            if not pieces:
                dropped += 1
                pen = None
            else:
                going_down = z0 > z1
                pieces.sort(key=(lambda p: -p[1]) if going_down
                            else (lambda p: p[0]))
                for a, b_ in pieces:
                    start, end = (b_, a) if going_down else (a, b_)
                    pen = None
                    moveto(x0, start)
                    out.append(("L", x0, end))
                    pen = (x0, end)
        else:                                              # oblique, straddling
            dropped += 1
            pen = None
        cur = (x1, z1)

    while out and out[-1][0] == "M":
        out.pop()
    return out, cut, dropped
