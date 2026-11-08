"""
collar_sheet.py — parametric review sheet for the Rectangular Concrete Collar.

One landscape sheet, four views + barlist, all drawn from the SAME solve that
produced the barlist (rect_collar_rules.solve_rect_collar):

  SECTION A-A   transverse cut: outer U-bars T&B, inner face bars, longl dots
  SIDE ELEV.    near-face steel: U-bar tails at their solved z positions,
                side-face longitudinals running the collar length
  PLAN          top view: top U-bar bodies at z, top-face longitudinals
  BAR DETAILS   each mark's shape with its leg dimensions
  BARLIST       mark / size / qty / length / weight

Tag rule: a mark is tagged in a view ONLY when that view drew its steel, and
the leader ends on a drawn bar point. Marks come from the engine run
(rule_mark → numeric mark), so the sheet and the barlist cannot disagree.
"""

from __future__ import annotations

import io
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt

from vistadetail.engine.hooks import BAR_WEIGHT_LB_FT
from vistadetail.engine.rules.rect_collar_rules import (
    RectCollarSolution, solve_rect_collar, spec_from_params,
)
from vistadetail.engine.schema import fmt_inches

_CONC, _OUT, _BAR, _DIM, _PIPE = "#d9d9d9", "#1a1a1a", "#c0392b", "#333333", "#ffffff"
_TAG_FC = "#d6f0ff"


# ── primitives ──────────────────────────────────────────────────────────────

def _dim(ax, p0, p1, off, text, *, vertical=False, fs=7):
    """Dimension with extension lines and arrows. off = offset of the dim line."""
    (x0, y0), (x1, y1) = p0, p1
    if vertical:
        xd = x0 + off
        ax.plot([x0, xd + math.copysign(1.5, off)], [y0, y0], color=_DIM, lw=0.5)
        ax.plot([x1, xd + math.copysign(1.5, off)], [y1, y1], color=_DIM, lw=0.5)
        ax.annotate("", (xd, y0), (xd, y1),
                    arrowprops=dict(arrowstyle="<|-|>", color=_DIM, lw=0.7, mutation_scale=7))
        ax.text(xd + math.copysign(1.2, off), (y0 + y1) / 2, text, rotation=90,
                ha="right" if off < 0 else "left", va="center", fontsize=fs, color=_DIM)
    else:
        yd = y0 + off
        ax.plot([x0, x0], [y0, yd + math.copysign(1.5, off)], color=_DIM, lw=0.5)
        ax.plot([x1, x1], [y1, yd + math.copysign(1.5, off)], color=_DIM, lw=0.5)
        ax.annotate("", (x0, yd), (x1, yd),
                    arrowprops=dict(arrowstyle="<|-|>", color=_DIM, lw=0.7, mutation_scale=7))
        ax.text((x0 + x1) / 2, yd + math.copysign(1.0, off), text, ha="center",
                va="bottom" if off > 0 else "top", fontsize=fs, color=_DIM)


def _tag(ax, mark, target, text_xy, extra=""):
    """Leader from a boxed mark to a point ON a drawn bar."""
    ax.annotate(f"MK {mark}{extra}", xy=target, xytext=text_xy, fontsize=7,
                ha="center", va="center", zorder=9,
                bbox=dict(boxstyle="square,pad=0.25", fc=_TAG_FC, ec=_OUT, lw=0.6),
                arrowprops=dict(arrowstyle="-|>", color=_OUT, lw=0.6, mutation_scale=7,
                                shrinkA=0, shrinkB=0))
    ax.plot(*target, "o", ms=2.2, color=_OUT, zorder=8)


def _frame(ax, title, sub=""):
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title, fontsize=9, fontweight="bold", pad=4, loc="center")
    if sub:
        ax.text(0.5, -0.04, sub, transform=ax.transAxes, ha="center", va="top",
                fontsize=6.5, color="#555")


# ── views ───────────────────────────────────────────────────────────────────

def _pipe_od(sol: RectCollarSolution) -> float:
    s = sol.spec
    return s.pipe_od_in or max(6.0, min(s.width_in, s.height_in) - 2 * s.wall_min_in)


def _section_aa(ax, sol: RectCollarSolution, marks: dict[str, str]):
    s = sol.spec
    W, H = s.width_in, s.height_in
    ax.add_patch(mpatches.Rectangle((0, 0), W, H, fc=_CONC, ec=_OUT, lw=1.4))
    od = _pipe_od(sol)
    ax.add_patch(mpatches.Circle((W / 2, H / 2), od / 2, fc=_PIPE, ec=_OUT, lw=1.0))
    ax.text(W / 2, H / 2, f"PIPE\nOD {fmt_inches(od)}" + ("" if s.pipe_od_in else "\n(assumed)"),
            ha="center", va="center", fontsize=6, color="#666")

    x0, y0, x1, y1 = sol.outer_rect
    g = 0.9  # draw the top U a hair inside so the full-height lap reads
    ax.plot([x0, x0, x1, x1], [y1, y0, y0, y1], color=_BAR, lw=1.6)            # bottom U
    ax.plot([x0 + g, x0 + g, x1 - g, x1 - g], [y0, y1, y1, y0], color=_BAR, lw=1.6, ls=(0, (5, 1.5)))  # top U
    tags = []
    if "CU" in marks:
        tags.append(("CU", ((x0 + x1) / 2, y0), (W * 0.30, -H * 0.16), " (T&B)"))
    if sol.inner_rect and "CV" in marks:
        ix0, iy0, ix1, iy1 = sol.inner_rect
        for xv in (ix0, ix1):
            ax.plot([xv, xv], [y0, y1], color=_BAR, lw=1.1)
        for yh in (iy0, iy1):
            ax.plot([x0, x1], [yh, yh], color=_BAR, lw=1.1)
        tags.append(("CV", (ix1, (y0 + y1) * 0.62), (W * 1.30, H * 0.80), ""))
        tags.append(("CH", ((x0 + ix0) / 2, iy1), (-W * 0.32, H * 0.86), ""))
    pts = sol.placements["CL"].section_points
    ax.plot([p[0] for p in pts], [p[1] for p in pts], "o", ms=3.0, color=_OUT, zorder=6)
    if "CL" in marks:
        tags.append(("CL", pts[0], (-W * 0.32, H * 0.10), f" ({len(pts)})"))
    for m, tgt, txt, extra in tags:
        _tag(ax, marks[m], tgt, txt, extra)

    _dim(ax, (0, H), (W, H), H * 0.10 + 4, f"W = {fmt_inches(W)}")
    _dim(ax, (W, 0), (W, H), W * 0.10 + 4, f"H = {fmt_inches(H)}", vertical=True)
    _dim(ax, (0, 0), (x0, 0), -5, f"{s.cover_in:g}\" CLR", fs=6)
    if s.inner_layer:
        ax.annotate("", (0, H * 0.5), ((W - od) / 2, H * 0.5),
                    arrowprops=dict(arrowstyle="<|-|>", color=_DIM, lw=0.6, mutation_scale=6))
        ax.text(-1.5, H * 0.5, f"{fmt_inches((W - od) / 2)}\n(≥{fmt_inches(s.wall_min_in)} MIN)",
                ha="right", va="center", fontsize=5.5, color=_DIM)
    ax.set_xlim(-W * 0.55, W * 1.6)
    ax.set_ylim(-H * 0.30, H * 1.30)
    _frame(ax, "SECTION A-A",
           f"#{s.bar_size.lstrip('#')} @ {s.spacing_in:g}\" EW — solid = bottom U, dashed = top U (lapped full height)")


def _side_elevation(ax, sol: RectCollarSolution, marks: dict[str, str]):
    """Looking at one side face, concrete shown transparent: only the steel in
    the NEAR face is drawn — U-bar tails at each set, side-face longitudinals."""
    s = sol.spec
    L, H = s.length_in, s.height_in
    od = _pipe_od(sol)
    ax.add_patch(mpatches.Rectangle((0, 0), L, H, fc=_CONC, ec=_OUT, lw=1.4))
    py0, py1 = H / 2 - od / 2, H / 2 + od / 2
    for yp in (py0, py1):   # pipe is behind the near face → hidden line
        ax.plot([-L * 0.35, L * 1.35], [yp, yp], color=_OUT, lw=0.8, ls="--", zorder=3)
    ax.text(-L * 0.18, H / 2, "PIPE\n(hidden)", ha="center", va="center", fontsize=6, color="#666")
    x0, y0, x1, y1 = sol.outer_rect
    for z in sol.z_positions:   # near-face U tails (bottom U and top U overlap)
        ax.plot([z, z], [y0, y1], color=_BAR, lw=1.4, zorder=4)
    ce = s.end_cover_in
    ys = sorted({round(p[1], 3) for p in sol.placements["CL"].section_points
                 if abs(p[0] - x0) < 1e-6})
    for yv in ys:
        ax.plot([ce, L - ce], [yv, yv], color=_OUT, lw=1.0, zorder=5)
    if "CU" in marks and sol.z_positions:
        _tag(ax, marks["CU"], (sol.z_positions[0], (y0 + py0) / 2), (L * 1.55, H * 0.12), " (tails)")
    if "CL" in marks and len(ys) > 2:
        _tag(ax, marks["CL"], ((ce + L - ce) / 2, ys[-2]), (L * 1.55, H * 1.12))
    zs = sol.z_positions
    _dim(ax, (0, H), (L, H), H * 0.10 + 4, f"L = {fmt_inches(L)}")
    if len(zs) > 1:
        _dim(ax, (zs[0], 0), (zs[1], 0), -6,
             f"{fmt_inches(zs[1] - zs[0])} ({len(zs)} sets ≤ {s.spacing_in:g}\")", fs=6)
    _dim(ax, (0, 0), (zs[0], 0), -14, f"{ce:g}\"", fs=6)
    ax.set_xlim(-L * 0.45, L * 2.2)
    ax.set_ylim(-H * 0.32, H * 1.30)
    _frame(ax, "SIDE ELEVATION", "near-face steel only; transverse sets at solved positions")


def _plan(ax, sol: RectCollarSolution, marks: dict[str, str]):
    s = sol.spec
    W, L = s.width_in, s.length_in
    od = _pipe_od(sol)
    ax.add_patch(mpatches.Rectangle((0, 0), W, L, fc=_CONC, ec=_OUT, lw=1.4))
    ax.plot([W / 2 - od / 2] * 2, [-L * 0.4, L * 1.4], color=_OUT, lw=0.8, ls="--")
    ax.plot([W / 2 + od / 2] * 2, [-L * 0.4, L * 1.4], color=_OUT, lw=0.8, ls="--")
    ax.text(W / 2, -L * 0.30, "PIPE (hidden)", ha="center", fontsize=6, color="#666")
    x0, _, x1, y1 = sol.outer_rect
    for z in sol.z_positions:   # top U body
        ax.plot([x0, x1], [z, z], color=_BAR, lw=1.4, zorder=4)
    ce = s.end_cover_in
    xs = sorted({round(p[0], 3) for p in sol.placements["CL"].section_points
                 if abs(p[1] - y1) < 1e-6})
    for xv in xs:
        ax.plot([xv, xv], [ce, L - ce], color=_OUT, lw=0.9, zorder=5)
    if "CU" in marks and sol.z_positions:
        _tag(ax, marks["CU"], ((x0 + x1) * 0.70, sol.z_positions[-1]), (W * 1.45, L * 1.25), " (TOP)")
    if "CL" in marks and xs:
        _tag(ax, marks["CL"], (xs[0], L / 2), (-W * 0.35, L * 1.25))
    _dim(ax, (0, 0), (W, 0), -L * 0.18 - 4, f"W = {fmt_inches(W)}")
    _dim(ax, (W, 0), (W, L), W * 0.08 + 4, f"L = {fmt_inches(L)}", vertical=True)
    ax.set_xlim(-W * 0.6, W * 1.75)
    ax.set_ylim(-L * 0.75, L * 1.55)
    _frame(ax, "PLAN", "top layer shown")


def _bar_details(ax, bars):
    ax.axis("off")
    ax.set_title("BAR DETAILS", fontsize=9, fontweight="bold", pad=4)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    y = 88
    for b in bars:
        ax.text(2, y, f"MK {b.mark}", fontsize=7.5, fontweight="bold", va="center",
                bbox=dict(boxstyle="square,pad=0.25", fc=_TAG_FC, ec=_OUT, lw=0.6))
        if b.shape == "U":
            from vistadetail.engine.bend_types import u_bar_legs
            t1, body, t2 = u_bar_legs(b)
            ax.plot([30, 30, 60, 60], [y + 8, y - 4, y - 4, y + 8], color=_BAR, lw=1.6)
            ax.text(27, y + 2, fmt_inches(t1), ha="right", va="center", fontsize=6.5)
            ax.text(63, y + 2, fmt_inches(t2), ha="left", va="center", fontsize=6.5)
            ax.text(45, y - 7, fmt_inches(body), ha="center", va="top", fontsize=6.5)
            ax.text(80, y, f"Type {b.bend_type}\n{b.size} × {b.qty}", fontsize=6.5, va="center")
            y -= 26
        else:
            ax.plot([30, 60], [y, y], color=_BAR, lw=1.6)
            ax.text(45, y + 2, fmt_inches(b.length_in), ha="center", va="bottom", fontsize=6.5)
            ax.text(80, y, f"STR\n{b.size} × {b.qty}", fontsize=6.5, va="center")
            y -= 18


def _barlist(ax, bars, title_lines):
    ax.axis("off")
    rows = [[b.mark, b.size, str(b.qty), fmt_inches(b.length_in),
             f"{b.qty * b.length_in / 12 * BAR_WEIGHT_LB_FT.get(b.size, 0):.0f}"] for b in bars]
    total = sum(float(r[4]) for r in rows)
    rows.append(["", "", str(sum(b.qty for b in bars)), "TOTAL", f"{total:.0f}"])
    tb = ax.table(cellText=rows, colLabels=["Mark", "Size", "Qty", "Length", "Lbs"],
                  loc="upper center", cellLoc="center", colWidths=[0.2, 0.15, 0.15, 0.25, 0.2])
    tb.auto_set_font_size(False)
    tb.set_fontsize(7)
    tb.scale(1, 1.25)
    ax.set_title("BARLIST", fontsize=9, fontweight="bold", pad=4)
    ax.text(0.0, 0.02, "\n".join(title_lines), transform=ax.transAxes, fontsize=6,
            va="bottom", color="#a00")


# ── entry points ────────────────────────────────────────────────────────────

def render_rect_collar_sheet(params: dict, bars=None, *, dpi: int = 150) -> bytes:
    """PNG bytes of the full review sheet for one set of template inputs."""
    from vistadetail.engine.calculator import generate_barlist
    from vistadetail.engine.reasoning_logger import ReasoningLogger
    from vistadetail.engine.templates import TEMPLATE_REGISTRY

    t = TEMPLATE_REGISTRY["Rectangular Concrete Collar (Draft)"]
    p = t.parse_and_validate(params)
    sol = solve_rect_collar(spec_from_params(p))
    if bars is None:
        bars = generate_barlist(t, params, ReasoningLogger(sheet=None), call_ai=False)
    marks = {b.rule_mark: b.mark for b in bars if b.rule_mark}

    fig = plt.figure(figsize=(17, 11))
    gs = fig.add_gridspec(2, 3, height_ratios=[1.15, 1], hspace=0.18, wspace=0.08,
                          left=0.02, right=0.98, top=0.93, bottom=0.03)
    _section_aa(fig.add_subplot(gs[0, 0]), sol, marks)
    _side_elevation(fig.add_subplot(gs[0, 1]), sol, marks)
    _plan(fig.add_subplot(gs[0, 2]), sol, marks)
    _bar_details(fig.add_subplot(gs[1, 0]), bars)
    _barlist(fig.add_subplot(gs[1, 1]), bars,
             ["DRAFT — NOT FOR FABRICATION. Every row review-flagged (CC-1…CC-5)."]
             + [f"⚠ {w}" for w in sol.warnings])
    ax = fig.add_subplot(gs[1, 2])
    ax.axis("off")
    s = sol.spec
    ax.text(0, 0.95, "BASIS", fontsize=9, fontweight="bold", va="top", transform=ax.transAxes)
    ax.text(0, 0.86, "\n".join([
        "Every dimension is an input read from the project collar detail.",
        f"Transverse sets = ceil((L − 2×{s.end_cover_in:g}\") / {s.spacing_in:g}\") + 1 = {sol.n_pos}",
        "U-bar: body W − 2×cover, tails H − 2×cover (rounded down to 1\").",
        "Inner verts/horz: same clear spans, at the pipe face.",
        "Longitudinals: L − 2×end clear; count = bars ≤ s around the outer",
        "and inner rings, corners shared  ← UNCONFIRMED (CC-3).",
        "Cut length = sum of out-to-out legs.",
    ]), fontsize=7, va="top", transform=ax.transAxes, family="monospace")
    fig.suptitle("RECTANGULAR CONCRETE COLLAR (DRAFT v0.1) — PARAMETRIC REVIEW SHEET",
                 fontsize=12, fontweight="bold")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor="white")
    plt.close(fig)
    return buf.getvalue()
