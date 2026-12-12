"""
Rule functions for the Rectangular Concrete Collar template (DRAFT v0.1).

A rectangular reinforced block cast around ONE pipe (pipe joint, angle point,
or connection). Every dimension and callout is an INPUT read off the
project's collar detail; nothing here is looked up from a standard.

── Evidence ────────────────────────────────────────────────────────────────
Anchor job: Piru Canyon Rd Drainage, Bid Item 21 (Dane Rios detail 7-22-25)
against the engineer's "CONCRETE COLLAR DETAIL 1" + Section A-A. Private
inventory and mismatch report: _private_benchmark/cb_collar_2026-11-07/.

What the anchor shows, and where each formula comes from
(D = drawing, S = shop convention seen on Vista lists, ? = unconfirmed):

  outer U-bars, top & bottom (lapped full height = closed ring)
      body = W − 2·cover, tails = H − 2·cover                     D + S
      qty  = 2 × n_pos                                            S
  inner-face verticals (both sides)  len = H − 2·cover, qty 2·n_pos  D + S
  inner-face horizontals (top & bottom) len = W − 2·cover, qty 2·n_pos D + S
  longitudinals @s around the ring    len = L − 2·end_cover       D
      qty = outer ring + inner ring (corner bars shared)          ?  (A-C3)

  n_pos (transverse positions along L) = ceil((L − 2·end_cover) / s) + 1
      — reproduces Piru (3), Soledad LA4530 (12 before end bars) and
        Simi VT1894-18X (5). floor+1 misses two of the three.           S
  Bar lengths rounded DOWN to the whole inch (Piru 46.75" → 3'-10").    S
  Cut length = sum of out-to-out legs (LA4530 mk 510: 2-6+4-7+2-6 = 9-7). S

The longitudinal COUNT is the one family that does not reproduce Dane's
Piru number (he lists 38; this ring rule gives 44). The rule is kept
deterministic and every longitudinal row is review-flagged until Dane says
how he counts them (DANE question CC-3). We do not tune it to hit 38.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, Params, fmt_inches

_DRAFT = "DRAFT rect collar"


# ---------------------------------------------------------------------------
# Pure geometry solver (no logging) — shared by the rules and the drawings
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RectCollarSpec:
    width_in: float            # W, out-to-out across the pipe (horizontal)
    height_in: float           # H, out-to-out (vertical)
    length_in: float           # L, along the pipe
    bar_size: str = "#4"
    spacing_in: float = 9.0
    cover_in: float = 3.0      # exterior clear (sides, top, bottom)
    end_cover_in: float = 3.0  # clear at the two collar ends
    inner_layer: bool = True   # second face of steel next to the pipe
    wall_min_in: float = 12.0  # min concrete between pipe and outer face
    pipe_clear_in: float = 2.0 # clear from pipe to inner-face steel
    pipe_od_in: float | None = None   # drawing only + wall check
    end_bars_per_end: int = 0  # extra transverse sets at each end (drawing-specified)
    long_spacing_in: float | None = None  # longitudinal spacing when the detail calls it separately


@dataclass
class Placement:
    """Where one bar family sits, in collar coordinates (inches).

    Section plane: x across W (0 = left face), y up H (0 = bottom face).
    Along the pipe: z from 0 (near end) to L.
    """
    rule_mark: str
    z_positions: list[float] = field(default_factory=list)       # transverse sets
    section_points: list[tuple[float, float]] = field(default_factory=list)  # longitudinals
    section_path: list[tuple[float, float]] = field(default_factory=list)    # bent shape


@dataclass
class RectCollarSolution:
    spec: RectCollarSpec
    n_pos: int
    z_positions: list[float]
    outer_rect: tuple[float, float, float, float]   # x0, y0, x1, y1 (bar centre line)
    inner_rect: tuple[float, float, float, float] | None
    bars: list[BarRow]
    placements: dict[str, Placement]
    warnings: list[str]


def _floor_in(x: float) -> float:
    """Round a bar dimension DOWN to the whole inch (Piru: 46.75 → 46)."""
    return float(math.floor(x + 1e-9))


def _ring_points(x0: float, y0: float, x1: float, y1: float,
                 s: float) -> list[tuple[float, float]]:
    """Bars at ≤ s around a rectangle, one at every corner (corners shared).

    Each face gets ceil(face / s) + 1 bars including its two corners — the
    same ceil convention as the transverse positions.
    """
    def run(a: float, b: float) -> list[float]:
        n = max(1, math.ceil((b - a) / s - 1e-9))
        return [a + (b - a) * i / n for i in range(n + 1)]

    xs, ys = run(x0, x1), run(y0, y1)
    pts: list[tuple[float, float]] = []
    pts += [(x, y0) for x in xs]                 # bottom, both corners
    pts += [(x, y1) for x in xs]                 # top, both corners
    pts += [(x0, y) for y in ys[1:-1]]           # left, no corners
    pts += [(x1, y) for y in ys[1:-1]]           # right, no corners
    return pts


def solve_rect_collar(spec: RectCollarSpec) -> RectCollarSolution:
    W, H, L = spec.width_in, spec.height_in, spec.length_in
    c, ce, s, sz = spec.cover_in, spec.end_cover_in, spec.spacing_in, spec.bar_size
    warnings: list[str] = []

    if min(W, H) <= 2 * c or L <= 2 * ce:
        raise ValueError("Collar is smaller than its covers — check W, H, L and covers.")

    clear_L = L - 2 * ce
    n_pos = math.ceil(clear_L / s - 1e-9) + 1
    z = [ce + clear_L * i / (n_pos - 1) for i in range(n_pos)] if n_pos > 1 else [L / 2]
    # Extra sets the drawing calls at each end (LA4530 "(2)-#5 TYP" / "ADD ONE
    # EA END") sit beside the end set; they add quantity, not new positions.
    n_sets = n_pos + 2 * spec.end_bars_per_end
    body = _floor_in(W - 2 * c)
    tail = _floor_in(H - 2 * c)
    long_len = _floor_in(L - 2 * ce)

    outer = (c, c, W - c, H - c)
    inner = None
    if spec.inner_layer:
        off = spec.wall_min_in - spec.pipe_clear_in
        ix0, iy0, ix1, iy1 = off, off, W - off, H - off
        if ix1 - ix0 <= 0 or iy1 - iy0 <= 0:
            warnings.append("Inner layer does not fit: W or H < 2 × (wall min − pipe clear).")
        else:
            inner = (ix0, iy0, ix1, iy1)

    if spec.pipe_od_in:
        side = (min(W, H) - spec.pipe_od_in) / 2
        if side < spec.wall_min_in - 1e-6:
            warnings.append(
                f"Concrete around the pipe is {fmt_inches(side)} < "
                f"{fmt_inches(spec.wall_min_in)} min shown on the detail.")

    bars: list[BarRow] = []
    placements: dict[str, Placement] = {}

    # ── Outer U-bars, top and bottom ─────────────────────────────────────
    u_qty = 2 * n_sets
    u_len = body + 2 * tail
    bars.append(BarRow(
        mark="CU", size=sz, qty=u_qty, length_in=u_len, shape="U", bend_type="2",
        leg_a_in=tail, leg_b_in=body, leg_g_in=tail,
        notes=(f"OUTER U T&B @{s:g}oc: body W(={fmt_inches(W)})−2×{c:g}\" = "
               f"{fmt_inches(body)}, tails H−2×{c:g}\" = {fmt_inches(tail)}; "
               f"{n_sets} sets × 2"),
        source_rule="rule_rc_outer_u_bars",
        review_flag=(f"{_DRAFT} — full-height tails (lap = whole leg) per Piru; "
                     "other jobs lap shorter (CC-2)"),
    ))
    x0, y0, x1, y1 = outer
    placements["CU"] = Placement(
        "CU", z_positions=list(z),
        section_path=[(x0, y1), (x0, y0), (x1, y0), (x1, y1)])  # bottom U; top U mirrors

    # ── Inner-face straights ─────────────────────────────────────────────
    if inner:
        ix0, iy0, ix1, iy1 = inner
        bars.append(BarRow(
            mark="CV", size=sz, qty=2 * n_sets, length_in=tail, shape="Str",
            notes=f"INNER VERTS @{s:g}oc: H−2×{c:g}\" = {fmt_inches(tail)}, 2 per set",
            source_rule="rule_rc_inner_verticals",
            review_flag=f"{_DRAFT} — inner-face layer per Piru section (CC-1)",
        ))
        placements["CV"] = Placement(
            "CV", z_positions=list(z),
            section_path=[(ix0, y0), (ix0, y1), (ix1, y1), (ix1, y0)])
        bars.append(BarRow(
            mark="CH", size=sz, qty=2 * n_sets, length_in=body, shape="Str",
            notes=f"INNER HORZ @{s:g}oc: W−2×{c:g}\" = {fmt_inches(body)}, 2 per set",
            source_rule="rule_rc_inner_horizontals",
            review_flag=f"{_DRAFT} — inner-face layer per Piru section (CC-1)",
        ))
        placements["CH"] = Placement(
            "CH", z_positions=list(z),
            section_path=[(x0, iy0), (x1, iy0), (x0, iy1), (x1, iy1)])

    # ── Longitudinals around the ring(s) ─────────────────────────────────
    sl = spec.long_spacing_in or s
    pts = _ring_points(*outer, sl)
    if inner:
        pts += _ring_points(*inner, sl)
    bars.append(BarRow(
        mark="CL", size=sz, qty=len(pts), length_in=long_len, shape="Str",
        notes=(f"LONGL @{sl:g}oc: L(={fmt_inches(L)})−2×{ce:g}\" = {fmt_inches(long_len)}; "
               f"outer ring {len(_ring_points(*outer, sl))}"
               + (f" + inner ring {len(pts) - len(_ring_points(*outer, sl))}" if inner else "")),
        source_rule="rule_rc_longitudinals",
        review_flag=(f"{_DRAFT} — longitudinal COUNT rule unconfirmed (CC-3): "
                     "on Dane's Piru Canyon Rd collar this rule gives 44 where his barlist has 38"),
    ))
    placements["CL"] = Placement("CL", section_points=pts)

    return RectCollarSolution(spec, n_pos, list(z), outer, inner, bars, placements, warnings)


def spec_from_params(p: Params) -> RectCollarSpec:
    od = getattr(p, "pipe_od_in", None)
    return RectCollarSpec(
        width_in=p.collar_width_ft * 12.0,
        height_in=p.collar_height_ft * 12.0,
        length_in=p.collar_length_ft * 12.0,
        bar_size=p.bar_size,
        spacing_in=p.spacing_in,
        cover_in=p.cover_in,
        end_cover_in=p.end_cover_in,
        inner_layer=str(p.inner_layer).lower() in ("yes", "true", "1"),
        wall_min_in=p.wall_min_in,
        pipe_clear_in=p.pipe_clear_in,
        pipe_od_in=float(od) if od else None,
        end_bars_per_end=int(p.end_bars_per_end or 0),
        long_spacing_in=getattr(p, "long_spacing_in", None) or None,
    )


# ---------------------------------------------------------------------------
# Rules — one solve, each rule returns its family
# ---------------------------------------------------------------------------

def _family(p: Params, rule: str) -> list[BarRow]:
    sol = solve_rect_collar(spec_from_params(p))
    return [b for b in sol.bars if b.source_rule == rule]


def _emit(p: Params, log: ReasoningLogger, rule: str, what: str) -> list[BarRow]:
    rows = _family(p, rule)
    for b in rows:
        log.step(f"{what}: {b.notes}", source="RectCollarRules")
        log.result(b.mark, f"{b.size} × {b.qty} @ {fmt_inches(b.length_in)}",
                   source="RectCollarRules")
    return rows


def rule_rc_outer_u_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    return _emit(p, log, "rule_rc_outer_u_bars", "Outer U-bars T&B")


def rule_rc_inner_verticals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    return _emit(p, log, "rule_rc_inner_verticals", "Inner verticals")


def rule_rc_inner_horizontals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    return _emit(p, log, "rule_rc_inner_horizontals", "Inner horizontals")


def rule_rc_longitudinals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    return _emit(p, log, "rule_rc_longitudinals", "Longitudinals")


def rule_validate_rect_collar(p: Params, log: ReasoningLogger) -> list[BarRow]:
    sol = solve_rect_collar(spec_from_params(p))
    log.step(
        f"Transverse sets: ceil(({fmt_inches(sol.spec.length_in)} − 2×"
        f"{sol.spec.end_cover_in:g}\") / {sol.spec.spacing_in:g}\") + 1 = {sol.n_pos}",
        source="RectCollarRules")
    for w in sol.warnings:
        log.warn(w)
    log.warn("TEMPLATE IS DRAFT (v0.1): every row is review-flagged; "
             "longitudinal count and U-bar lap pending Dane (CC-1…CC-5).")
    return []
