"""
Cut-List Optimizer — 1D cutting stock for rebar.

Given required piece lengths and available stock, computes a material-efficient
cutting plan. Entirely deterministic — no LLM involved.

Two entry points:

    optimize_bundles(...)   PRIMARY. Single stock length (Dane's shop: 60' only),
                            bundle-aware output. Uses sequential value correction.

    optimize_cuts(...)      Legacy/general. Accepts several stock lengths.
                            Single-stock calls route to the same SVC solver;
                            multi-stock calls use best-fit decreasing.

Bundle model
------------
The shear stacks several 60' stock bars and cuts them in one stroke, so every
bar in a bundle receives an IDENTICAL cut pattern. Bars per bundle depends on
bar size (a tonnage limit) — see BUNDLE_CAPACITY.

The capacity does NOT constrain the material optimum. A pattern can be applied
to any number of stock bars; the cap only sets how many bars fit under the
shear per load, so a pattern needed on 47 #3 bars is two loads (30 + 17), never
a different pattern. Bundling is therefore a LABOR concern: it decides how the
plan is sequenced and reported, and breaks ties between solutions that use the
same number of bars.

Objective, in order:
    1. minimise stock bars   (identical to minimising scrap, since
                              scrap = stock_len x bars - total demand)
    2. minimise distinct patterns   (each distinct pattern costs a setup)

Kerf convention
---------------
Cutting a bar into n pieces takes n-1 severing cuts when the pieces consume the
whole bar, so kerf is charged as kerf_in x (n - 1) and is ACTUALLY DEDUCTED from
the reported drop. A shear removes no material, so kerf defaults to 0.0 for
optimize_bundles(). The legacy optimize_cuts() keeps its 1/8" saw default.

Usage:
    from vistadetail.engine.cut_optimizer import CutRequest, optimize_bundles

    plan = optimize_bundles([
        CutRequest("#5", 165.0, 12),   # 12 x 13'-9"
        CutRequest("#5",  85.5, 26),   # 26 x 7'-1 1/2"
        CutRequest("#4",  48.0,  4),   # 4 x 4'-0"
    ])
    plan.print_summary()
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import NamedTuple

from vistadetail.engine.hooks import BAR_WEIGHT_LB_FT
from vistadetail.engine.schema import BarRow, fmt_inches


# ---------------------------------------------------------------------------
# Shop constants
# ---------------------------------------------------------------------------

# Max 60' stock bars the shear can stack and cut in one stroke, by bar size.
# Source: Dane, 2026-07-31. Bigger bar = fewer per bundle (tonnage limit).
BUNDLE_CAPACITY: dict[str, int] = {
    "#3": 30,
    "#4": 20,
    "#5": 20,
    "#6": 10,
    "#7": 10,
    "#8": 6,
    "#9": 4,
    "#10": 4,
    "#11": 3,
}

# Fallback for a size not in the table. 1 = "cut them one at a time", which is
# conservative: it never claims a bundling capability the shear may not have.
DEFAULT_BUNDLE_CAPACITY = 1

# Leftover longer than this goes back on the rack as usable stock; only a piece
# this short or shorter is actually scrapped. Source: Dane, 2026-08-01.
#
# This matters to the headline number, not the cut: a 51' leftover off a 60' bar
# is not 85% "waste", it is a bar that gets used again. Reporting it as waste
# overstates what the job costs in steel.
REMNANT_MIN_IN = 12.0

# Standard mill stock lengths in feet.
STANDARD_STOCK_FT = [20, 40, 60]

# Internal resolution. All lengths are converted to integer eighths of an inch
# so the knapsack never sees a float and 1/8" fractions stay exact.
_UNITS_PER_INCH = 8


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------

class CutRequest(NamedTuple):
    size: str          # e.g. "#5"
    length_in: float   # required piece length
    qty: int           # number of pieces needed


@dataclass
class StockBar:
    """One physical stock bar being cut."""
    size: str
    stock_len_in: float
    cuts: list[float] = field(default_factory=list)   # piece lengths cut from this bar
    kerf_in: float = 0.0

    @property
    def kerf_total_in(self) -> float:
        """Material consumed by the saw. n pieces take n-1 severing cuts."""
        return self.kerf_in * max(0, len(self.cuts) - 1)

    @property
    def remaining_in(self) -> float:
        return self.stock_len_in - sum(self.cuts) - self.kerf_total_in

    @property
    def waste_in(self) -> float:
        return self.remaining_in  # drop left after all pieces are cut

    def pattern_key(self) -> tuple[float, ...]:
        """Identity of the cut arrangement, order-independent."""
        return tuple(sorted(self.cuts, reverse=True))


@dataclass
class Pattern:
    """One cut arrangement, and every stock bar that receives it."""
    size: str
    stock_len_in: float
    cuts: tuple[float, ...]      # piece lengths, one bar's worth, descending
    bars: int                    # how many stock bars are cut this way
    kerf_in: float = 0.0
    bundle_capacity: int = DEFAULT_BUNDLE_CAPACITY

    @property
    def used_in(self) -> float:
        return sum(self.cuts) + self.kerf_in * max(0, len(self.cuts) - 1)

    @property
    def drop_in(self) -> float:
        """Drop left on each bar cut with this pattern."""
        return self.stock_len_in - self.used_in

    @property
    def total_drop_in(self) -> float:
        return self.drop_in * self.bars

    def is_remnant(self, remnant_min_in: float = REMNANT_MIN_IN) -> bool:
        """True when the leftover is long enough to return to the rack."""
        return self.drop_in > remnant_min_in

    @property
    def bundle_loads(self) -> int:
        """Times this pattern must be loaded into the shear."""
        cap = max(1, self.bundle_capacity)
        return math.ceil(self.bars / cap)

    def loads(self) -> list[int]:
        """Bars in each successive load, e.g. 47 bars at cap 30 -> [30, 17]."""
        cap = max(1, self.bundle_capacity)
        out, left = [], self.bars
        while left > 0:
            take = min(cap, left)
            out.append(take)
            left -= take
        return out

    def grouped_cuts(self) -> list[tuple[float, int]]:
        """[(length_in, count_per_bar), ...] descending by length."""
        counts: dict[float, int] = {}
        for c in self.cuts:
            counts[c] = counts.get(c, 0) + 1
        return sorted(counts.items(), key=lambda kv: -kv[0])

    def describe(self) -> str:
        """'12 pieces of 4'-6", 2 pieces of 2'-0"' — one bar's worth of cuts.

        Spelled out rather than "12 @ 4'-6". When every cut on a bar is the same
        bar size, a row of bare "N @ L" pairs stops reading as quantities and
        lengths and starts looking like a list of sizes.
        """
        return ", ".join(
            f"{n} {'piece' if n == 1 else 'pieces'} of {fmt_inches(ln)}"
            for ln, n in self.grouped_cuts()
        )


@dataclass
class BundleLoad:
    """One physical trip to the shear: N bars stacked, cut to one pattern."""
    size: str
    bars: int
    pattern: Pattern
    seq: int          # 1-based load number within this size

    @property
    def strokes(self) -> int:
        """Shear strokes for this load: one per cut, plus one to sever the drop."""
        n = len(self.pattern.cuts)
        return n if self.pattern.drop_in > 1e-6 else max(0, n - 1)

    def steps(self) -> list[tuple[float, int, int]]:
        """The cut sequence for this load: (length, cuts at it, pieces it yields).

        Every bar in the bundle is cut together, so ONE stroke at a length drops
        one piece per bar in the stack. The operator counts strokes; the yard
        counts pieces. Reporting the pattern's per-bar counts alone reads as
        "1 piece of 6'-7" on a 4-bar load that actually produces four, so both
        numbers are carried here.
        """
        return [
            (ln, n, n * self.bars) for ln, n in self.pattern.grouped_cuts()
        ]

    def describe(self) -> str:
        """Shop instruction: what to stack, what to cut, what comes off."""
        seq = ", ".join(
            f"{fmt_inches(ln)} x{n} = {pieces}"
            for ln, n, pieces in self.steps()
        )
        return (
            f"Stack {self.bars} x {self.size} @ "
            f"{fmt_inches(self.pattern.stock_len_in)}; cut {seq}; "
            f"waste {fmt_inches(self.pattern.drop_in)} each"
        )


@dataclass
class CutPlan:
    """Complete cutting plan for all bar sizes."""
    by_size: dict[str, list[StockBar]] = field(default_factory=dict)
    # Material lower bound on stock bars, per size. Populated by the solvers.
    lower_bound: dict[str, int] = field(default_factory=dict)
    # Leftover above this length is a returnable remnant, not waste.
    remnant_min_in: float = REMNANT_MIN_IN

    # ── Summary metrics ─────────────────────────────────────────────────

    def total_bars_used(self) -> dict[str, int]:
        return {size: len(bars) for size, bars in self.by_size.items()}

    def total_leftover_in(self) -> dict[str, float]:
        """Everything left on the bars, returnable or not."""
        return {
            size: sum(b.waste_in for b in bars)
            for size, bars in self.by_size.items()
        }

    def total_waste_in(self) -> dict[str, float]:
        """Leftover that is genuinely scrapped (at or under remnant_min_in)."""
        return {
            size: sum(b.waste_in for b in bars if b.waste_in <= self.remnant_min_in)
            for size, bars in self.by_size.items()
        }

    def total_remnant_in(self) -> dict[str, float]:
        """Leftover long enough to go back on the rack as stock."""
        return {
            size: sum(b.waste_in for b in bars if b.waste_in > self.remnant_min_in)
            for size, bars in self.by_size.items()
        }

    def waste_pct(self) -> dict[str, float]:
        """Share of stock actually scrapped. Remnants are not counted: they
        are still stock, so charging them as waste overstates the job."""
        result = {}
        waste = self.total_waste_in()
        for size, bars in self.by_size.items():
            total_stock = sum(b.stock_len_in for b in bars)
            result[size] = round(100.0 * waste.get(size, 0.0) / max(total_stock, 0.001), 1)
        return result

    def total_weight_lb(self) -> float:
        total = 0.0
        wt = BAR_WEIGHT_LB_FT
        for size, bars in self.by_size.items():
            lb_per_ft = wt.get(size, 0.0)
            for bar in bars:
                total += lb_per_ft * (bar.stock_len_in / 12.0)
        return round(total, 1)

    def scrap_weight_lb(self) -> float:
        """Weight actually thrown away — the number that costs money."""
        total = 0.0
        wt = BAR_WEIGHT_LB_FT
        for size, bars in self.by_size.items():
            lb_per_ft = wt.get(size, 0.0)
            for bar in bars:
                if bar.waste_in <= self.remnant_min_in:
                    total += lb_per_ft * (bar.waste_in / 12.0)
        return round(total, 1)

    def remnant_weight_lb(self) -> float:
        """Weight going back on the rack. Not a cost — recovered stock."""
        total = 0.0
        wt = BAR_WEIGHT_LB_FT
        for size, bars in self.by_size.items():
            lb_per_ft = wt.get(size, 0.0)
            for bar in bars:
                if bar.waste_in > self.remnant_min_in:
                    total += lb_per_ft * (bar.waste_in / 12.0)
        return round(total, 1)

    # ── Bundle view ─────────────────────────────────────────────────────

    def patterns(self, size: str) -> list[Pattern]:
        """Group identical stock bars into patterns, most-used first."""
        bars = self.by_size.get(size, [])
        if not bars:
            return []
        cap = BUNDLE_CAPACITY.get(size, DEFAULT_BUNDLE_CAPACITY)
        groups: dict[tuple, list[StockBar]] = {}
        for b in bars:
            groups.setdefault((b.pattern_key(), b.stock_len_in), []).append(b)
        out = [
            Pattern(
                size=size,
                stock_len_in=stock_len,
                cuts=key,
                bars=len(members),
                kerf_in=members[0].kerf_in,
                bundle_capacity=cap,
            )
            for (key, stock_len), members in groups.items()
        ]
        # Most-repeated first, then least drop — the order an operator would work.
        out.sort(key=lambda p: (-p.bars, p.drop_in))
        return out

    def bundle_loads(self, size: str) -> list[BundleLoad]:
        """Flatten patterns into the actual sequence of shear loads."""
        out: list[BundleLoad] = []
        seq = 1
        for pat in self.patterns(size):
            for n in pat.loads():
                out.append(BundleLoad(size=size, bars=n, pattern=pat, seq=seq))
                seq += 1
        return out

    def total_bundle_loads(self) -> dict[str, int]:
        return {size: len(self.bundle_loads(size)) for size in self.by_size}

    def distinct_patterns(self) -> dict[str, int]:
        return {size: len(self.patterns(size)) for size in self.by_size}

    def is_material_optimal(self, size: str) -> bool:
        """True when this size uses exactly as many bars as the lower bound."""
        lb = self.lower_bound.get(size)
        if lb is None:
            return False
        return len(self.by_size.get(size, [])) <= lb

    # ── Output ──────────────────────────────────────────────────────────

    def print_summary(self) -> None:
        """Print a human-readable cut plan to stdout."""
        print("\n" + "=" * 72)
        print("CUT PLAN")
        print("=" * 72)
        for size, bars in sorted(self.by_size.items()):
            if not bars:
                continue
            stock_len = bars[0].stock_len_in
            cap = BUNDLE_CAPACITY.get(size, DEFAULT_BUNDLE_CAPACITY)
            pats = self.patterns(size)
            print(
                f"\n  {size}  |  {len(bars)} stock bars @ {fmt_inches(stock_len)}"
                f"  |  {cap} per bundle  |  {len(pats)} pattern(s)"
            )
            for load in self.bundle_loads(size):
                print(f"    {load.describe()}")
            wp = self.waste_pct().get(size, 0.0)
            lb = self.lower_bound.get(size)
            tail = ""
            if lb is not None:
                # A bound is a floor, not a promise: when we do not reach it we
                # say so without implying those bars are actually achievable.
                tail = (
                    "  (provably minimal)" if len(bars) <= lb
                    else f"  (theoretical floor {lb})"
                )
            waste = self.total_waste_in().get(size, 0.0)
            remnant = self.total_remnant_in().get(size, 0.0)
            line = f"    Waste: {fmt_inches(waste)} ({wp:.1f}%)"
            if remnant > 0:
                line += f"  |  Back to rack: {fmt_inches(remnant)}"
            print(line + tail)
        print("\n" + "=" * 72)
        print(f"  Total stock weight: {self.total_weight_lb():.0f} lb")
        print(f"  Scrap weight:       {self.scrap_weight_lb():.0f} lb"
              f"   (remnants back to rack: {self.remnant_weight_lb():.0f} lb)")
        print("=" * 72 + "\n")

    def generate_notes(
        self,
        requests: list[CutRequest] | None = None,
        stock_lengths_ft: list[int] | None = None,
    ) -> list[str]:
        """
        Deterministic estimator notes based on the cut plan results.
        Each note is a plain string starting with '•'.
        """
        notes: list[str] = []
        if stock_lengths_ft is None:
            stock_lengths_ft = STANDARD_STOCK_FT

        req_map: dict[str, CutRequest] = {}
        if requests:
            for r in requests:
                req_map[r.size] = r   # last wins per size

        waste_pcts = self.waste_pct()
        bars_used = self.total_bars_used()

        for size, bars in sorted(self.by_size.items()):
            if not bars:
                continue
            wp = waste_pcts.get(size, 0)
            used = bars_used.get(size, 0)
            stock_len_ft = bars[0].stock_len_in / 12.0
            lb = self.lower_bound.get(size)

            if lb is not None and used <= lb:
                notes.append(
                    f"• {size}: {used} bar{'s' if used != 1 else ''} at {wp:.1f}% waste —"
                    f" no arrangement of these lengths uses fewer 60' bars."
                )
                continue

            if wp > 50:
                for alt_ft in sorted(stock_lengths_ft, reverse=True):
                    if alt_ft > stock_len_ft:
                        req = req_map.get(size)
                        if req and req.length_in > 0:
                            pieces_per_alt = int(alt_ft * 12 / req.length_in)
                            if pieces_per_alt > 1:
                                saving = round(100 * (1 - 1 / pieces_per_alt), 0)
                                notes.append(
                                    f"• {size} bars ({req.length_in / 12:.2g}ft) cannot be"
                                    f" paired from {int(stock_len_ft)}ft stock."
                                    f" Consider {alt_ft}ft stock for {saving:.0f}% better yield."
                                )
                                break
            elif wp < 10:
                notes.append(
                    f"• {size} bars pair efficiently from {int(stock_len_ft)}ft stock."
                    f" Current plan is near-optimal at {wp:.1f}% waste."
                )
            elif 10 <= wp <= 35:
                req = req_map.get(size)
                if req and (req.length_in / 12) < 5 and req.length_in > 0:
                    per_bar = int(stock_len_ft * 12 / req.length_in)
                    notes.append(
                        f"• {size} bars are short ({req.length_in / 12:.3g}ft)."
                        f" Bundle order: request pre-cut or cut {per_bar} per {int(stock_len_ft)}ft bar."
                    )
                else:
                    notes.append(
                        f"• {size}: {wp:.1f}% waste on {int(stock_len_ft)}ft stock"
                        f" using {used} bar{'s' if used != 1 else ''}."
                    )

        if not notes:
            notes.append("• Cut plan optimized. No significant waste reduction opportunities found.")

        return notes

    def to_rows(self) -> list[list]:
        """
        Flat list-of-lists for CSV / Excel. One row per shear load, so nothing
        is truncated no matter how many cuts a pattern holds.
        """
        header = ["Size", "Load", "Bars", "Stock Length", "Cut sequence",
                  "Pieces", "Left (each)", "Returnable", "Waste (each)",
                  "Waste (load)", "Waste %"]
        rows: list[list] = [header]
        for size in sorted(self.by_size):
            for load in self.bundle_loads(size):
                p = load.pattern
                drop_pct = (p.drop_in / p.stock_len_in * 100.0) if p.stock_len_in else 0.0
                # "cut 10'-7" x4 = 16 pieces": strokes AND yield, because the
                # per-bar count alone misreads on a multi-bar bundle.
                seq = ", ".join(
                    f"cut {fmt_inches(ln)} x{n} = {pieces} "
                    f"{'piece' if pieces == 1 else 'pieces'}"
                    for ln, n, pieces in load.steps()
                )
                # A leftover over the remnant threshold is stock, not scrap.
                remnant = p.is_remnant(self.remnant_min_in)
                waste_each = 0.0 if remnant else p.drop_in
                rows.append([
                    size,
                    load.seq,
                    load.bars,
                    fmt_inches(p.stock_len_in),
                    seq,
                    len(p.cuts) * load.bars,
                    fmt_inches(p.drop_in),
                    "yes" if remnant else "",
                    fmt_inches(waste_each),
                    fmt_inches(waste_each * load.bars),
                    "0.0%" if remnant else f"{drop_pct:.1f}%",
                ])
        return rows


# ---------------------------------------------------------------------------
# Lower bound
# ---------------------------------------------------------------------------

def _lower_bound_bars(pieces_u: list[int], stock_u: int) -> int:
    """
    Lower bound on stock bars needed, in integer units.

    Takes the max of:

      L1  ceil(total length / stock) — the pure material bound. Assumes perfect
          packing, so it is often unreachable.

      L3  cardinality bounds. For any threshold L, a bar holds at most
          floor(stock / L) pieces of length >= L, so the pieces at or above L
          alone force ceil(count / floor(stock / L)) bars. The pieces below L
          then only fit in whatever slack those bars have left; anything that
          overflows needs more bars still.

          This is what catches the case L1 misses: 108 pieces of 180.5" fit
          3 to a 720" bar (720/180.5 = 3.98), so they force 36 bars even though
          L1 sees only 30.9 bars of material. Evaluated at every distinct piece
          length, which includes the classic "over half the bar" case where the
          per-bar capacity drops to 1.
    """
    if not pieces_u:
        return 0

    counts: dict[int, int] = {}
    for p in pieces_u:
        counts[p] = counts.get(p, 0) + 1
    lengths = sorted(counts, reverse=True)

    total = sum(p * n for p, n in counts.items())
    best = math.ceil(total / stock_u)

    big_count = 0
    big_len = 0
    for L in lengths:                      # descending: pieces >= L accumulate
        big_count += counts[L]
        big_len += L * counts[L]
        per_bar = stock_u // L
        if per_bar < 1:                    # cannot fit at all; caller rejects it
            continue
        bars = math.ceil(big_count / per_bar)
        slack = bars * stock_u - big_len
        small_len = total - big_len
        overflow = max(0, small_len - slack)
        best = max(best, bars + math.ceil(overflow / stock_u))

    return best


def _lp_lower_bound(
    lens_u: list[int],
    demands: list[int],
    stock_u: int,
    iterations: int | None = None,
) -> int:
    """
    Gilmore-Gomory LP lower bound, reached by Farley's formula.

    The LP relaxation of cutting stock is famously tight — for practical
    instances the integer optimum is almost always the LP bound rounded up.
    Its dual is

        maximise  d . y     subject to   a . y <= 1  for every pattern a,  y >= 0

    and the key fact this rests on: for ANY non-negative y,

        (d . y) / max_a (a . y)

    is a valid lower bound on the LP optimum, hence on the integer optimum.
    That is Farley's bound. Because it holds for any y, a poor search for y can
    only produce a WEAK bound, never an invalid one — the bound's correctness
    rests solely on the knapsack that computes max_a (a . y), not on how good
    the y we found is.

    Search: cutting-plane / column generation. The dual is solved over a growing
    subset of patterns, the knapsack finds the most violated missing pattern,
    that pattern becomes a new constraint, repeat until nothing is violated.
    Each dual LP is tiny — one variable per distinct piece length — and every
    right-hand side is 1, so y = 0 is a feasible start and a plain primal
    simplex needs no phase-one.

    Restricting patterns to a_i <= d_i is without loss of generality: cutting
    more pieces than were ordered never reduces the bar count, since any pattern
    can be trimmed and still cover demand.
    """
    n = len(lens_u)
    if n == 0 or stock_u <= 0:
        return 0

    if iterations is None:
        # Every round costs one knapsack, and the branch and bound over item
        # TYPES grows sharply past ~20 distinct lengths (measured: 22 lengths
        # 0.4s, 34 lengths 2.7s). Farley's bound is valid at ANY stopping point,
        # so spending fewer rounds on a big instance can only make the bound
        # WEAKER — never wrong. A weaker bound just means we decline to claim
        # the plan is provably minimal.
        iterations = 120 if n <= 20 else max(20, 1200 // n)

    # Seed with the "all one length" patterns so every y_i is bounded above and
    # the dual LP cannot run away.
    patterns: list[list[int]] = []
    for i in range(n):
        if lens_u[i] <= 0 or lens_u[i] > stock_u:
            continue
        row = [0] * n
        row[i] = min(demands[i], stock_u // lens_u[i])
        if row[i] > 0:
            patterns.append(row)
    if not patterns:
        return 0

    best = 0.0
    for _ in range(max(1, iterations)):
        y = _solve_dual_lp(patterns, demands, n)
        z, pattern, proven = _best_pattern(lens_u, y, demands, stock_u)
        if z <= 1e-9:
            break
        # Farley: y/z is dual-feasible for ANY y >= 0, so (d.y)/z is a valid
        # lower bound however good or bad the LP solve was. The one thing that
        # must be exact is z itself — an under-reported maximum would divide by
        # too little and push the "bound" ABOVE the true optimum. So a truncated
        # knapsack is never allowed to move the bound.
        if proven:
            best = max(best, sum(demands[i] * y[i] for i in range(n)) / z)
        if z <= 1.0 + 1e-9:
            break                       # no violated pattern: LP optimum reached
        if pattern in patterns:
            break                       # no progress available; stop cleanly
        patterns.append(pattern)

    return math.ceil(best - 1e-9)


def _solve_dual_lp(
    patterns: list[list[int]],
    demands: list[int],
    n: int,
    max_pivots: int = 5000,
) -> list[float]:
    """
    maximise  d . y   subject to   a . y <= 1 for each pattern a,   y >= 0

    Dense primal simplex with Bland's rule. Every right-hand side is 1, so the
    slack basis is feasible and no phase-one is needed. Bland's rule guarantees
    termination at the cost of a few extra pivots, which is free at this size.

    Returns y. On any numerical trouble it returns the incumbent, which is still
    non-negative and therefore still yields a valid Farley bound.
    """
    m = len(patterns)
    if m == 0 or n == 0:
        return [0.0] * n

    # tableau columns: [ y_0..y_{n-1} | s_0..s_{m-1} | rhs ]
    width = n + m + 1
    tab: list[list[float]] = []
    for r, pat in enumerate(patterns):
        row = [0.0] * width
        for i in range(n):
            row[i] = float(pat[i])
        row[n + r] = 1.0
        row[width - 1] = 1.0
        tab.append(row)
    # objective row: minimise -d.y  =>  reduced costs start at -d
    obj = [0.0] * width
    for i in range(n):
        obj[i] = -float(demands[i])

    basis = [n + r for r in range(m)]

    for _ in range(max_pivots):
        # Bland: lowest-index column with a negative reduced cost.
        enter = -1
        for j in range(width - 1):
            if obj[j] < -1e-9:
                enter = j
                break
        if enter < 0:
            break                                   # optimal

        # ratio test, Bland tie-break on lowest basis index
        leave = -1
        best_ratio = float("inf")
        for r in range(m):
            a = tab[r][enter]
            if a > 1e-9:
                ratio = tab[r][width - 1] / a
                if ratio < best_ratio - 1e-12 or (
                    abs(ratio - best_ratio) <= 1e-12
                    and (leave < 0 or basis[r] < basis[leave])
                ):
                    best_ratio = ratio
                    leave = r
        if leave < 0:
            break                                   # unbounded; keep incumbent

        piv = tab[leave][enter]
        tab[leave] = [v / piv for v in tab[leave]]
        for r in range(m):
            if r != leave and abs(tab[r][enter]) > 1e-12:
                f = tab[r][enter]
                tab[r] = [tab[r][c] - f * tab[leave][c] for c in range(width)]
        if abs(obj[enter]) > 1e-12:
            f = obj[enter]
            obj = [obj[c] - f * tab[leave][c] for c in range(width)]
        basis[leave] = enter

    y = [0.0] * n
    for r in range(m):
        if basis[r] < n:
            y[basis[r]] = max(0.0, tab[r][width - 1])
    return y


# ---------------------------------------------------------------------------
# Bounded knapsack — branch and bound over item TYPES
# ---------------------------------------------------------------------------

def _best_pattern(
    lens_u: list[int],
    values: list[float],
    bounds: list[int],
    cap_u: int,
    max_pieces: int | None = None,
    node_limit: int = 200_000,
) -> tuple[float, list[int], bool]:
    """
    Bounded knapsack: choose counts maximising sum(value) with sum(len) <= cap.

    Branch and bound over item types, ordered by value density, pruned with the
    LP relaxation bound. With the handful of distinct lengths a real tag batch
    produces (typically under 15), this is far faster than a DP over capacity
    and needs no numpy.

    Returns (best_value, counts, proven), where `proven` is False if the search
    hit node_limit and stopped early. A truncated search still returns a real,
    feasible pattern, but its value is only a LOWER estimate of the true maximum.
    Callers that need a guarantee must check `proven` — the LP bound in
    particular is only valid when the maximum is exact, since it divides by it.
    """
    n = len(lens_u)
    if n == 0 or cap_u <= 0:
        return 0.0, [0] * n, True

    # Densest first, so the LP bound at each node is tight.
    order = sorted(range(n), key=lambda i: -(values[i] / lens_u[i]) if lens_u[i] else 0.0)

    best_val = -1.0
    best_counts = [0] * n
    counts = [0] * n
    nodes = 0
    exhausted = False

    def rec(idx: int, rem_cap: int, cur_val: float, cur_pieces: int) -> None:
        nonlocal best_val, best_counts, nodes, exhausted
        if exhausted:
            return
        nodes += 1
        if nodes > node_limit:
            exhausted = True   # keep the incumbent; it is still a valid pattern
            return
        if cur_val > best_val:
            best_val = cur_val
            best_counts = counts[:]
        if idx >= n:
            return
        i = order[idx]
        # LP bound: fill all remaining capacity at the best remaining density.
        if lens_u[i] > 0:
            ub = cur_val + rem_cap * (values[i] / lens_u[i])
            if ub <= best_val + 1e-9:
                return
        room = rem_cap // lens_u[i] if lens_u[i] > 0 else 0
        max_k = min(bounds[i], room)
        if max_pieces is not None:
            max_k = min(max_k, max_pieces - cur_pieces)
        for k in range(max_k, -1, -1):
            counts[i] = k
            rec(idx + 1, rem_cap - k * lens_u[i], cur_val + k * values[i], cur_pieces + k)
            counts[i] = 0

    rec(0, cap_u, 0.0, 0)
    return max(best_val, 0.0), best_counts, not exhausted


# ---------------------------------------------------------------------------
# Sequential Value Correction
# ---------------------------------------------------------------------------

def _svc_solve(
    lens_u: list[int],
    demands: list[int],
    stock_u: int,
    kerf_u: int = 0,
    max_pieces: int | None = None,
    iterations: int = 60,
    seed: int = 20260731,
    target: int | None = None,
    remnant_min_u: int = 0,
) -> list[tuple[list[int], int]]:
    """
    Solve one bar size by sequential value correction.

    Each round builds a complete solution greedily: repeatedly solve a bounded
    knapsack against the remaining demand, then repeat that pattern on as many
    bars as the demand allows. Item pseudo-values are then corrected — a piece
    that landed in a wasteful pattern gets a higher value so the next round
    packs it earlier — plus a little jitter to escape local optima. The best
    solution across all rounds wins.

    Kerf is folded in by inflating each piece by one kerf and the stock by one
    kerf, so a pattern of n pieces is charged n-1 kerfs. Exact, and it keeps the
    knapsack in pure integers.

    Among solutions tied on bar count, the one with the least SCRAP wins. Total
    leftover is fixed once bar count is (stock x bars - demand), so this does not
    trade material — it only moves leftover out of the (0, remnant_min] window
    where it is thrown away, into a zero remainder or a returnable remnant.
    Bar count stays the first key, so this can never cost a bar.

    Returns [(counts_per_bar, bars_using_that_pattern), ...].
    """
    n = len(lens_u)
    if n == 0:
        return []

    eff_lens = [l + kerf_u for l in lens_u]
    eff_stock = stock_u + kerf_u
    # Anything that cannot fit at all is the caller's problem, not ours.
    if any(l > eff_stock for l in eff_lens):
        raise ValueError("piece longer than stock length")

    rng = random.Random(seed)
    values = [float(l) for l in eff_lens]

    def _scrap(sol: list[tuple[list[int], int]]) -> int:
        """Leftover that gets binned, in units. A remainder of exactly zero, or
        one long enough to return to the rack, costs nothing."""
        total = 0
        for counts, reps in sol:
            drop = eff_stock - sum(counts[i] * eff_lens[i] for i in range(n))
            if 0 < drop <= remnant_min_u:
                total += drop * reps
        return total

    best: list[tuple[list[int], int]] | None = None
    best_key: tuple[int, int, int] | None = None

    if target is None:
        expanded = []
        for i, d in enumerate(demands):
            expanded.extend([eff_lens[i]] * d)
        target = max(
            _lower_bound_bars(expanded, eff_stock),
            _lp_lower_bound(eff_lens, demands, eff_stock),
        )
    bound = target

    for _ in range(max(1, iterations)):
        remaining = list(demands)
        solution: list[tuple[list[int], int]] = []
        guard = 0
        while any(r > 0 for r in remaining):
            guard += 1
            if guard > 10_000:      # cannot happen with a sane instance
                break
            # A truncated search here is harmless: the pattern is still valid,
            # it just may not be the best one, and SVC will try again next round.
            _, counts, _proven = _best_pattern(
                eff_lens, values, remaining, eff_stock, max_pieces=max_pieces
            )
            if not any(counts):
                # No piece fits — impossible given the check above, but never loop.
                break
            reps = min(
                remaining[i] // counts[i] for i in range(n) if counts[i] > 0
            )
            reps = max(1, reps)
            for i in range(n):
                if counts[i]:
                    remaining[i] -= reps * counts[i]
            solution.append((counts, reps))

        bars = sum(r for _, r in solution)
        scrap = _scrap(solution)
        # Lexicographic: bars, then scrap, then setups. Bars first means the
        # scrap objective can never buy a reduction by opening another bar.
        key = (bars, scrap, len(solution))
        if best_key is None or key < best_key:
            best, best_key = solution, key
        if best_key[0] <= bound and best_key[1] == 0:
            break               # fewest bars AND nothing binned; cannot improve

        # ── correct the values ──────────────────────────────────────────
        weighted: list[float] = [0.0] * n
        seen: list[int] = [0] * n
        for counts, reps in solution:
            used = sum(counts[i] * eff_lens[i] for i in range(n))
            drop_ratio = (eff_stock - used) / eff_stock if eff_stock else 0.0
            for i in range(n):
                if counts[i]:
                    placed = counts[i] * reps
                    weighted[i] += placed * eff_lens[i] * (1.0 + drop_ratio)
                    seen[i] += placed
        for i in range(n):
            if seen[i]:
                values[i] = weighted[i] / seen[i]
            values[i] *= 1.0 + rng.uniform(-0.03, 0.03)
            values[i] = max(values[i], 1e-6)

    return best or []


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------

def _to_units(x: float) -> int:
    return int(round(x * _UNITS_PER_INCH))


def _from_units(u: int) -> float:
    return u / _UNITS_PER_INCH


def _group_requests(requests: list[CutRequest]) -> dict[str, dict[float, int]]:
    """Collapse to {size: {length_in: qty}}, merging duplicate lengths."""
    out: dict[str, dict[float, int]] = {}
    for req in requests:
        if req.qty <= 0 or req.length_in <= 0:
            continue
        bucket = out.setdefault(req.size, {})
        bucket[req.length_in] = bucket.get(req.length_in, 0) + req.qty
    return out


def optimize_bundles(
    requests: list[CutRequest],
    stock_len_ft: float = 60.0,
    kerf_in: float = 0.0,
    max_pieces_per_bar: int | None = None,
    iterations: int = 60,
    seed: int = 20260731,
    remnant_min_in: float = REMNANT_MIN_IN,
) -> CutPlan:
    """
    Optimise against a single stock length, bundle-aware.

    Args:
        requests:            list of CutRequest (size, length_in, qty)
        stock_len_ft:        the one stock length available (default 60')
        kerf_in:             material removed per severing cut. 0.0 for a shear.
        max_pieces_per_bar:  optional cap on pieces cut from ONE stock bar. Leave
                             None for a bundling shear, where the limit is bars
                             per load (BUNDLE_CAPACITY), not pieces per bar.
        iterations:          SVC rounds. Stops early once a size hits its bound.
        seed:                fixed so the same input always yields the same plan.

    Returns:
        CutPlan, with .lower_bound populated per size.

    Raises:
        ValueError: a requested piece is longer than the stock bar.
    """
    stock_in = stock_len_ft * 12.0
    stock_u = _to_units(stock_in)
    kerf_u = _to_units(kerf_in)

    plan = CutPlan(remnant_min_in=remnant_min_in)
    for size, lengths in _group_requests(requests).items():
        items = sorted(lengths.items(), key=lambda kv: -kv[0])
        lens_u = [_to_units(ln) for ln, _ in items]
        demands = [q for _, q in items]

        too_long = [ln for ln, _ in items if _to_units(ln) > stock_u]
        if too_long:
            raise ValueError(
                f"{size}: piece {fmt_inches(max(too_long))} exceeds "
                f"{fmt_inches(stock_in)} stock — needs a splice, not a cut."
            )

        # Bound against kerf-inflated lengths, matching what the solver packs.
        eff_lens = [lu + kerf_u for lu in lens_u]
        eff_stock = stock_u + kerf_u
        expanded = []
        for lu, d in zip(eff_lens, demands):
            expanded.extend([lu] * d)
        bound = max(
            _lower_bound_bars(expanded, eff_stock),
            _lp_lower_bound(eff_lens, demands, eff_stock),
        )
        plan.lower_bound[size] = bound

        solution = _svc_solve(
            lens_u, demands, stock_u,
            kerf_u=kerf_u,
            max_pieces=max_pieces_per_bar,
            iterations=iterations,
            seed=seed,
            target=bound,
            remnant_min_u=_to_units(remnant_min_in),
        )

        bars: list[StockBar] = []
        for counts, reps in solution:
            cuts = []
            for i, c in enumerate(counts):
                cuts.extend([_from_units(lens_u[i])] * c)
            cuts.sort(reverse=True)
            for _ in range(reps):
                bars.append(StockBar(
                    size=size,
                    stock_len_in=stock_in,
                    cuts=list(cuts),
                    kerf_in=kerf_in,
                ))
        plan.by_size[size] = bars

    return plan


def optimize_cuts(
    requests: list[CutRequest],
    stock_lengths_ft: list[int] | None = None,
    kerf_in: float = 0.125,   # saw blade kerf
) -> CutPlan:
    """
    General cut plan across one or more stock lengths.

    A single stock length routes to the SVC solver in optimize_bundles(), which
    is the case that matters in the shop. Several stock lengths fall back to
    best-fit decreasing: mixing stock lengths optimally is a different problem
    and no caller needs it today.

    Args:
        requests:          list of CutRequest (size, length_in, qty)
        stock_lengths_ft:  available stock lengths in feet (default [20, 40, 60])
        kerf_in:           kerf per severing cut (default 1/8 in)

    Returns:
        CutPlan with per-size cutting assignments.
    """
    if stock_lengths_ft is None:
        stock_lengths_ft = STANDARD_STOCK_FT

    if len(stock_lengths_ft) == 1:
        return optimize_bundles(
            requests,
            stock_len_ft=float(stock_lengths_ft[0]),
            kerf_in=kerf_in,
        )

    stock_lengths_in = sorted(float(l) * 12 for l in stock_lengths_ft)
    plan = CutPlan()

    for size, lengths in _group_requests(requests).items():
        pieces: list[float] = []
        for ln, qty in lengths.items():
            pieces.extend([ln] * qty)
        pieces.sort(reverse=True)

        open_bars: list[StockBar] = []
        for piece_len in pieces:
            # Best-fit: the bar with the least room that still takes this piece.
            best: StockBar | None = None
            best_remaining = float("inf")
            for bar in open_bars:
                need = piece_len + (kerf_in if bar.cuts else 0.0)
                space = bar.remaining_in
                if space >= need and space < best_remaining:
                    best = bar
                    best_remaining = space

            if best is None:
                stock_len = next(
                    (s for s in stock_lengths_in if s >= piece_len),
                    stock_lengths_in[-1],
                )
                if stock_len < piece_len:
                    raise ValueError(
                        f"{size}: piece {fmt_inches(piece_len)} exceeds the longest "
                        f"stock ({fmt_inches(stock_lengths_in[-1])})."
                    )
                best = StockBar(size=size, stock_len_in=stock_len, kerf_in=kerf_in)
                open_bars.append(best)

            best.cuts.append(piece_len)

        for bar in open_bars:
            bar.cuts.sort(reverse=True)
        plan.by_size[size] = open_bars
        # Bound is only meaningful against a single stock length; with a mixed
        # rack there is no single divisor, so leave it unset rather than wrong.

    return plan


def optimize_cuts_from_barlist(
    bars: list[BarRow],
    stock_lengths_ft: list[int] | None = None,
) -> CutPlan:
    """Convenience wrapper: build CutRequests from a generated BarRow list."""
    reqs = [
        CutRequest(b.size, b.length_in, b.qty)
        for b in bars
        if b.qty > 0 and b.length_in > 0
    ]
    return optimize_cuts(reqs, stock_lengths_ft=stock_lengths_ft)
