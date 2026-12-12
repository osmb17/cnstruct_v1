"""
Rule functions for G2 Inlet / G2 Expanded Inlet templates.

Every rule function has the signature:
    def rule_xxx(p: Params, log: ReasoningLogger) -> list[BarRow]

Rules are pure: they read from p, write to log, return BarRow list.
rule_g2_inlet_geometry is intentionally run first — it derives wall_thick_in,
wall_length_ft, and l1_in from the X/Y primary inputs, then the downstream
bar rules (rule_horizontal_bars_EF etc.) work normally via those derived attrs.
"""

from __future__ import annotations

import math

from vistadetail.engine.hooks import bend_reduce as _br, hook_add
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, Params, fmt_inches

# ---------------------------------------------------------------------------
# Grate-type deductions (inches subtracted from interior width to get L1)
# ---------------------------------------------------------------------------
_GRATE_DEDUCTION: dict[str, float] = {
    "Type 24": 24.0,
    "Type 18": 18.0,
}

_MIN_INTERIOR_Y_IN: float = 36.0   # 3'-0" — Caltrans G2 standard interior Y (fixed)


# ---------------------------------------------------------------------------
# G2 INLET GEOMETRY  — derives T, interior dims, L1 from X/Y primary inputs
# ---------------------------------------------------------------------------

def rule_g2_inlet_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Derive wall thickness (T) and grate clear opening (L1) from the X/Y
    primary exterior dimensions.

    Auto wall thickness rule (Caltrans standard):
      X ≤ 54 in  →  T = 9 in
      X >  54 in  →  T = 11 in
    If wall_thick_in is provided (> 0) by the user, that value is used as-is.

    L1 = Interior_X − grate_deduction
      grate_deduction: Type 24 = 24 in, Type 18 = 18 in

    Sets derived attributes on p so downstream rules work unchanged:
      p.wall_thick_in  (possibly auto-computed)
      p.wall_length_ft = p.x_dim_ft  (alias used by EF bar rules)
    Also stores:
      p.l1_in          (grate opening, inches)
      p.interior_x_in
      p.interior_y_in
    """
    x_in = getattr(p, "x_dim_ft", 5.5) * 12.0
    y_in = getattr(p, "y_dim_ft", 4.5) * 12.0

    # ── Wall thickness ──────────────────────────────────────────────────
    t_in = float(getattr(p, "wall_thick_in", 0))
    if t_in <= 0:
        t_in = 9.0 if x_in <= 54.0 else 11.0
        setattr(p, "wall_thick_in", t_in)
        log.step(
            f"Auto wall thickness: X = {fmt_inches(x_in)} "
            f"({'≤' if x_in <= 54.0 else '>'} 54\")  →  T = {t_in:.0f}\""
        )
    else:
        log.step(f"User-specified wall thickness T = {t_in:.0f}\"")

    # ── Alias for bar-count rules ───────────────────────────────────────
    setattr(p, "wall_length_ft", getattr(p, "x_dim_ft", x_in / 12))

    # ── Interior dimensions ─────────────────────────────────────────────
    int_x_in = x_in - 2.0 * t_in
    int_y_in = y_in - 2.0 * t_in
    setattr(p, "interior_x_in", int_x_in)
    setattr(p, "interior_y_in", int_y_in)

    log.step(f"X = {fmt_inches(x_in)}  →  interior width  = {fmt_inches(x_in)} − 2×{t_in:.0f}\" = {fmt_inches(int_x_in)}")
    log.step(f"Y = {fmt_inches(y_in)}  →  interior depth  = {fmt_inches(y_in)} − 2×{t_in:.0f}\" = {fmt_inches(int_y_in)}")

    if int_y_in < _MIN_INTERIOR_Y_IN:
        log.warn(
            f"Interior depth {fmt_inches(int_y_in)} < Caltrans G2 minimum "
            f"{fmt_inches(_MIN_INTERIOR_Y_IN)} (3'-0\")"
        )

    # ── Grate opening L1 ────────────────────────────────────────────────
    grate_type = getattr(p, "grate_type", "Type 24")
    grate_ded  = _GRATE_DEDUCTION.get(str(grate_type), 24.0)
    l1_in      = max(0.0, int_x_in - grate_ded)
    setattr(p, "l1_in", l1_in)

    log.step(
        f"Grate: {grate_type}  (deduction = {grate_ded:.0f}\")  →  "
        f"L1 = {fmt_inches(int_x_in)} − {grate_ded:.0f}\" = {fmt_inches(l1_in)}"
    )

    # ── Pipe clearance check ────────────────────────────────────────────
    pipe_diam = float(getattr(p, "pipe_diam_in", 0.0))
    if pipe_diam > 0 and l1_in < pipe_diam + 3.0:
        log.warn(
            f"L1 = {fmt_inches(l1_in)} may be tight for "
            f"{pipe_diam:.0f}\" pipe + 3\" min clearance "
            f"(need ≥ {fmt_inches(pipe_diam + 3.0)})"
        )

    log.result(
        "GEOMETRY",
        f"X={fmt_inches(x_in)}, Y={fmt_inches(y_in)}, "
        f"T={t_in:.0f}\", Interior={fmt_inches(int_x_in)}×{fmt_inches(int_y_in)}, "
        f"L1={fmt_inches(l1_in)}"
    )
    return []


def _aci_max_spacing(wall_thick_in: float) -> float:
    """ACI 318-19 §24.3.2: max spacing for walls/slabs = min(3×thickness, 18 in)."""
    return min(3.0 * wall_thick_in, 18.0)


def _effective_spacing(requested: float, wall_thick_in: float,
                       label: str, log: ReasoningLogger) -> float:
    """
    Return the spacing to use — clamped to ACI max if user input exceeds it.
    Logs a note when auto-correction occurs.
    """
    aci_max = _aci_max_spacing(wall_thick_in)
    if requested > aci_max:
        log.step(
            f"{label} spacing {requested}\" exceeds ACI §24.3.2 max "
            f"{aci_max:.0f}\" for {wall_thick_in}\" wall — auto-adjusted to {aci_max:.0f}\""
        )
        return aci_max
    return requested


# ---------------------------------------------------------------------------
# HORIZONTAL BARS — each face
# ---------------------------------------------------------------------------

def rule_horizontal_bars_EF(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Horizontal bars, each face, full wall length with standard hooks.

    Quantity: floor((usable_height / spacing) + 1) bars per face × 2 faces.
    Length:   wall_length + 2 × hook_add_per_end.
    Spacing auto-adjusted to ACI 318-19 §24.3.2 max if user input exceeds it.
    """
    spacing = _effective_spacing(p.horiz_spacing_in, p.wall_thick_in, "Horiz", log)
    usable_h_in = (p.wall_height_ft * 12) - (2 * p.cover_in)
    qty_per_face = math.floor(usable_h_in / spacing) + 1
    qty_total = qty_per_face * 2   # each face

    hook_add_in = hook_add(p.hook_type, p.horiz_bar_size)
    bar_len_in = (p.wall_length_ft * 12) + (2 * hook_add_in)

    log.step(f"Wall height = {p.wall_height_ft} ft = {p.wall_height_ft * 12:.0f} in")
    log.step(f"Cover each face = {p.cover_in} in  →  usable height = {usable_h_in:.2f} in")
    log.step(
        f"Spacing = {spacing} in  "
        f"→  courses = ⌊{usable_h_in:.2f}/{spacing}⌋ + 1 = {qty_per_face} bars/face"
    )
    log.step(
        f"Hook add = {hook_add_in} in/end ({p.hook_type})  "
        f"→  length = {p.wall_length_ft * 12:.0f} + 2×{hook_add_in} = {bar_len_in:.2f} in "
        f"= {fmt_inches(bar_len_in)}"
    )
    log.result(
        "H1",
        f"{p.horiz_bar_size} × {qty_total} @ {fmt_inches(bar_len_in)} [EF]",
    )

    return [BarRow(
        mark="H1",
        size=p.horiz_bar_size,
        qty=qty_total,
        length_in=bar_len_in,
        shape="U", leg_a_in=hook_add_in, leg_b_in=p.wall_length_ft * 12, leg_g_in=hook_add_in,
        notes="Horiz EF",
        source_rule="rule_horizontal_bars_EF",
    )]


# ---------------------------------------------------------------------------
# VERTICAL BARS — each face
# ---------------------------------------------------------------------------

def rule_vertical_bars_EF(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Vertical bars, each face, from bottom hook to top development.

    Quantity: floor((usable_length / spacing) + 1) bars per face × 2 faces.
    Length:   wall_height + bottom_hook + top_dev_stub.
    Top development stub = 6 in (standard); bottom hook = std_90 add.
    Spacing auto-adjusted to ACI 318-19 §24.3.2 max if user input exceeds it.
    """
    spacing = _effective_spacing(p.vert_spacing_in, p.wall_thick_in, "Vert", log)
    usable_l_in = (p.wall_length_ft * 12) - (2 * p.cover_in)
    qty_per_face = math.floor(usable_l_in / spacing) + 1
    qty_total = qty_per_face * 2

    bottom_hook_in = hook_add("std_90", p.vert_bar_size)   # always 90° at base
    top_stub_in = 6.0   # standard top development stub into cap/footing

    bar_len_in = (p.wall_height_ft * 12) + bottom_hook_in + top_stub_in

    log.step(f"Wall length = {p.wall_length_ft} ft = {p.wall_length_ft * 12:.0f} in")
    log.step(f"Cover each face = {p.cover_in} in  →  usable length = {usable_l_in:.2f} in")
    log.step(
        f"Spacing = {spacing} in  "
        f"→  columns = ⌊{usable_l_in:.2f}/{spacing}⌋ + 1 = {qty_per_face} bars/face"
    )
    log.step(
        f"Bar length = {p.wall_height_ft * 12:.0f} (height) + {bottom_hook_in} (base hook) "
        f"+ {top_stub_in} (top dev) = {bar_len_in:.2f} in = {fmt_inches(bar_len_in)}"
    )
    log.result(
        "V1",
        f"{p.vert_bar_size} × {qty_total} @ {fmt_inches(bar_len_in)} [EF]",
    )

    return [BarRow(
        mark="V1",
        size=p.vert_bar_size,
        qty=qty_total,
        length_in=bar_len_in,
        shape="L", leg_a_in=p.wall_height_ft * 12 + top_stub_in, leg_b_in=bottom_hook_in,
        notes="Vert EF",
        source_rule="rule_vertical_bars_EF",
    )]


# ---------------------------------------------------------------------------
# CORNER L-BARS
# ---------------------------------------------------------------------------

def rule_corner_L_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Corner L-bars at each vertical edge of the wall (2 corners × 2 faces = 4 legs).

    One L-bar per wall face at each corner.
    Leg A (horizontal): min(wall_length/6, 24 in), min 18 in.
    Leg B (vertical):   same as Leg A for symmetry.
    Qty: 4 (one per corner per face side).
    """
    if getattr(p, "corner_bars", "yes") != "yes":
        log.step("Corner bars: disabled by user input")
        return []

    leg_a_in = max(18.0, min((p.wall_length_ft * 12) / 6.0, 24.0))
    leg_b_in = leg_a_in   # symmetric L
    qty = 4

    log.step(f"Corner L-bar leg = max(18, min(length/6, 24)) = {leg_a_in:.1f} in")
    log.step(f"Qty: {qty} (2 corners × 2 faces)")
    log.result(
        "C1",
        f"{p.corner_bar_size} × {qty}  L-bar: {fmt_inches(leg_a_in)} × {fmt_inches(leg_b_in)}",
    )

    return [BarRow(
        mark="C1",
        size=p.corner_bar_size,
        qty=qty,
        length_in=leg_a_in + leg_b_in,   # total bar length (both legs)
        shape="L",
        leg_a_in=leg_a_in,
        leg_b_in=leg_b_in,
        notes="Corner EF",
        source_rule="rule_corner_L_bars",
    )]


# ---------------------------------------------------------------------------
# VALIDATION rules — produce no bars but write warnings
# ---------------------------------------------------------------------------

def rule_validate_min_cover(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Flag if clear cover is below ACI 318-19 minimum for the inferred exposure.
    Soil-contact elements require ≥ 3 in (ACI Table 20.6.1.3.1).
    """
    if p.cover_in < 1.5:
        log.warn(
            f"Cover {p.cover_in} in < 1.5 in absolute minimum (ACI 318-19 §20.6.1.3)."
        )
    if p.cover_in < 2.0:
        log.warn(
            f"Cover {p.cover_in} in may be insufficient for soil-contact exposure. "
            "ACI 318-19 Table 20.6.1.3.1 requires 3 in cast-against-soil."
        )
    return []


def rule_validate_max_spacing_ACI(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """
    Flag if bar spacing exceeds ACI 318-19 Section 24.3.2 maximum.
    Max spacing = min(3×slab_thickness, 18 in) for wall/slab.
    """
    t_in = p.wall_thick_in
    max_sp = min(3 * t_in, 18.0)

    if p.horiz_spacing_in > max_sp:
        log.warn(
            f"Horiz spacing {p.horiz_spacing_in} in > ACI max {max_sp} in "
            f"(= min(3×{t_in}, 18)) per §24.3.2"
        )
    if p.vert_spacing_in > max_sp:
        log.warn(
            f"Vert spacing {p.vert_spacing_in} in > ACI max {max_sp} in "
            f"(= min(3×{t_in}, 18)) per §24.3.2"
        )
    return []


# ═══════════════════════════════════════════════════════════════════════════════
# G2 INLET — Vista Excel-matched rules
#
# These rules reproduce the exact formulas from the Vista Steel G2 Inlet
# spreadsheet ("G2 inlet 9in walls.xlsx").  The old rule_horizontal_bars_EF /
# rule_vertical_bars_EF / rule_corner_L_bars are kept above for the Expanded
# Inlet template which still references them.
# ═══════════════════════════════════════════════════════════════════════════════

def rule_g2_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Derive all G2 inlet dimensions matching the Vista Excel spreadsheet.

    Geometry rules (Caltrans D72B):
      - Y interior is ALWAYS fixed at 3'-0" (36.0") for standard G2.
        Y exterior = Y_interior + 2 × T.
      - X interior = X_exterior − 2 × T.
      - T (wall_thick_in) is always explicitly provided by the user.

    Inputs expected on p:
      x_dim_ft       — exterior width  (ft)
      wall_height_ft — wall height     (ft)
      wall_thick_in  — wall thickness  (in), must be > 0
      grate_type     — "Type 24" / "Type 18"
      num_structures — multiplier (default 1)
    """
    x_ext = p.x_dim_ft * 12.0
    t = float(getattr(p, "wall_thick_in", 9.0))
    if t <= 0:
        t = 9.0

    # ── X: interior derived from exterior and T ─────────────────────────
    x_inside = x_ext - 2.0 * t

    # ── Y: interior FIXED per Caltrans D72B, unless the user overrides Y ──
    y_dim_override = getattr(p, "y_dim_ft", None)
    if y_dim_override:
        y_ext = float(y_dim_override) * 12.0
        y_inside = y_ext - 2.0 * t
    else:
        y_inside = _MIN_INTERIOR_Y_IN   # fixed 3'-0"
        y_ext = y_inside + 2.0 * t

    log.step(f"T = {t:.0f}\"  (user input)")
    log.step(f"X exterior = {fmt_inches(x_ext)}  →  X interior = {fmt_inches(x_ext)} − 2×{t:.0f}\" = {fmt_inches(x_inside)}")
    if y_dim_override:
        log.step(f"Y exterior = {fmt_inches(y_ext)} (override)  →  Y interior = {fmt_inches(y_ext)} − 2×{t:.0f}\" = {fmt_inches(y_inside)}")
    else:
        log.step(f"Y interior = {fmt_inches(y_inside)} (fixed 3'-0\", Caltrans D72B)  →  Y exterior = {fmt_inches(y_inside)} + 2×{t:.0f}\" = {fmt_inches(y_ext)}")

    n = int(getattr(p, "num_structures", 1)) or 1

    grate_type = str(getattr(p, "grate_type", "Type 24"))
    grate_ded = _GRATE_DEDUCTION.get(grate_type, 24.0)

    # ── Height adjustment (Excel adds 5" for development) ──────────────
    h_in = p.wall_height_ft * 12.0
    h_adj = h_in + 5.0

    # ── Bar lengths (clearance = 6" = 3" cover each end) ──────────────
    y_bar = y_ext - 6.0   # horizontal bar spanning Y direction
    x_bar = x_ext - 6.0   # horizontal bar spanning X direction

    # ── Gut dimension (Excel: X_inside + T - grate_ded - 5) ──────────
    gut_dim = round(x_inside + t - (grate_ded + 5.0), 4)  # round to eliminate FP noise

    # ── A & B bar length: U-bars span Y direction, total = y_ext - 4.5 + 2×tail ──
    ab_bar_len = y_ext - 4.5 + 2.0 * _AB_TAIL_IN   # = y_ext + 11.5"

    # ── Store derived values on params for downstream rules ───────────
    setattr(p, "x_ext_in", x_ext)
    setattr(p, "y_ext_in", y_ext)
    setattr(p, "x_inside_in", x_inside)
    setattr(p, "y_inside_in", y_inside)
    setattr(p, "h_adj", h_adj)
    setattr(p, "y_bar", y_bar)
    setattr(p, "x_bar", x_bar)
    setattr(p, "gut_dim", gut_dim)
    setattr(p, "ab_bar_len", ab_bar_len)
    setattr(p, "grate_ded", grate_ded)
    setattr(p, "n_struct", 1)   # rules build PER UNIT; calculator applies n

    # ── Validation ────────────────────────────────────────────────────
    if x_ext > 90.0:   # 7'-6" = 90" — code maximum per Dane Rios
        log.warn(
            f"⚠️ X exterior = {fmt_inches(x_ext)} exceeds 7'-6\" (90\") code maximum — "
            "output generated but verify with project engineer before fabrication"
        )
    if x_inside <= 0:
        log.warn(f"Interior X = {fmt_inches(x_inside)} ≤ 0 — X exterior too small for T={t:.0f}\"")
    if gut_dim <= 0:
        log.warn(f"Gut dimension = {fmt_inches(gut_dim)} ≤ 0 — check X dimension vs grate type")
    if 0 < gut_dim < 8.0:
        log.warn(f"Gut dimension = {fmt_inches(gut_dim)} < 8\" — tight grate opening, verify bar spacing")

    log.result("GEOMETRY",
        f"X={fmt_inches(x_ext)} (int {fmt_inches(x_inside)}), "
        f"Y={fmt_inches(y_ext)} (int {fmt_inches(y_inside)} fixed), "
        f"T={t:.0f}\", H_adj={fmt_inches(h_adj)}, "
        f"Y_bar={fmt_inches(y_bar)}, X_bar={fmt_inches(x_bar)}, "
        f"Gut={fmt_inches(gut_dim)}")
    return []


def rule_g2_bottom_mat(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Bottom mat: BM1 (Y-direction bars spaced across X), BM2 (X-direction)."""
    spacing = 5.0
    n = p.n_struct
    qty_bm1 = math.ceil(p.x_bar / spacing * n)
    qty_bm2 = math.ceil(p.y_bar / spacing * n)

    log.step(f"BM1: CEIL({fmt_inches(p.x_bar)}/{spacing}×{n}) = {qty_bm1} pcs, length {fmt_inches(p.y_bar)}")
    log.step(f"BM2: CEIL({fmt_inches(p.y_bar)}/{spacing}×{n}) = {qty_bm2} pcs, length {fmt_inches(p.x_bar)}")

    return [
        BarRow(mark="BM1", size="#5", qty=qty_bm1, length_in=p.y_bar,
               shape="Str", notes="Y Bottom Mat @5oc",
               source_rule="rule_g2_bottom_mat"),
        BarRow(mark="BM2", size="#5", qty=qty_bm2, length_in=p.x_bar,
               shape="Str", notes="X Bottom Mat @5oc",
               source_rule="rule_g2_bottom_mat"),
    ]


def rule_g2_horizontals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Horizontal wall bars — two zones per Excel:
    Top 2 ft:  #6 @ 4" oc (24/4 = 6 bars per wall-pair, ×2 = 12)
    Below 2 ft: #5 @ 5" oc

    Each horizontal has a 12" (1 ft) hook at each end.
    """
    n = p.n_struct
    # Shallow box (Dane 8-11-26, H=1'-6"): the "top 2 ft" zone cannot be taller
    # than the wall — clamp it to H and drop the below-zone entirely, so a
    # short inlet comes out all-#6 @4oc instead of 2 ft of #6 on an 18" wall.
    h_in = p.wall_height_ft * 12.0
    top_zone = min(24.0, h_in)
    top_spacing = 4.0
    below_spacing = 5.0
    below_size = "#5"
    hook_in = 12.0       # 1 ft hook each end
    # The Top's horizontals do NOT follow D72G Table C's #6 @ 4 row: the
    # verified 5'-8" sq / T 9" / H 5'-11" top (2026-09-25, box over 8') keeps
    # #6 @ 4 in the top 2 ft and #5 @ 5 below. Only the verticals switch rows.

    qty_top = math.ceil(top_zone / top_spacing) * 2   # 6 × 2 walls = 12
    if getattr(p, "is_exp_top", False):
        # Expanded top (Dane 7-9-26 redraft): below-2ft zone runs from 24" down
        # to H with a bar at each end — levels = CEIL((H−24)/5)+1, ×2 walls.
        # H=4' -> (CEIL(24/5)+1)=6 levels ×2 = 12 per direction (24 merged).
        below_zone = max(0.0, p.wall_height_ft * 12.0 - top_zone)
        levels = (math.ceil(below_zone / below_spacing) + 1) if below_zone > 0 else 0
        qty_below = levels * 2 * n
    elif h_in < 24.0:
        # Wall shorter than the top zone — the #6 @4oc course covers it all.
        qty_below = 0
    else:
        # Box templates: two wall faces, 5" oc, 14" base offset (Excel match)
        qty_below = math.ceil((p.wall_height_ft * 12.0 - 14.0) / below_spacing) * 2 * n

    # Bar length = straight span + 2 hooks
    # NOTE: no bend deduction applied — formula matches Vista Excel spreadsheet
    # (sum-of-legs convention; fab shop applies deductions). Verify against gold
    # barlist before changing.
    h1_len = p.y_bar + 2 * hook_in
    h2_len = p.x_bar + 2 * hook_in
    h3_len = p.y_bar + 2 * hook_in
    h4_len = p.x_bar + 2 * hook_in

    log.step(f"H1/H2 top 2ft: 24/{top_spacing}×2 = {qty_top} pcs, #6, 12\" hook EE")
    if getattr(p, "is_exp_top", False):
        log.step(f"H3/H4 below ({below_size}): (CEIL((H×12−24)/{below_spacing:g})+1)×2×{n} = "
                 f"(CEIL(({p.wall_height_ft * 12.0:.0f}−24)/{below_spacing})+1)×2×{n}"
                 f" = {qty_below} pcs, #5, 12\" hook EE")
    else:
        log.step(f"H3/H4 below: CEIL((H×12−14)/{below_spacing})×2×{n} = "
                 f"CEIL(({p.wall_height_ft * 12.0:.0f}−14)/{below_spacing})×2×{n} = {qty_below} pcs, #5, 12\" hook EE")

    # ── Mark deduplication: if X and Y lengths match, merge into one mark ─
    rows: list[BarRow] = []
    if abs(h1_len - h2_len) < 0.01:
        # H1 and H2 identical — one mark, doubled qty
        rows.append(BarRow(mark="H1", size="#6", qty=qty_top * 2, length_in=h1_len,
                           shape="U", leg_a_in=hook_in, leg_b_in=p.y_bar, leg_g_in=hook_in,
                           notes="XY Horz Top 2ft @4oc, 1ft hook EE",
                           source_rule="rule_g2_horizontals"))
        log.step(f"H1/H2 identical (x_bar=y_bar) → merged to H1 qty={qty_top * 2}")
    else:
        rows.append(BarRow(mark="H1", size="#6", qty=qty_top, length_in=h1_len,
                           shape="U", leg_a_in=hook_in, leg_b_in=p.y_bar, leg_g_in=hook_in,
                           notes="Y Horz Top 2ft @4oc, 1ft hook EE",
                           source_rule="rule_g2_horizontals"))
        rows.append(BarRow(mark="H2", size="#6", qty=qty_top, length_in=h2_len,
                           shape="U", leg_a_in=hook_in, leg_b_in=p.x_bar, leg_g_in=hook_in,
                           notes="X Horz Top 2ft @4oc, 1ft hook EE",
                           source_rule="rule_g2_horizontals"))

    if abs(h3_len - h4_len) < 0.01:
        # H3 and H4 identical — one mark, doubled qty
        rows.append(BarRow(mark="H3", size=below_size, qty=qty_below * 2, length_in=h3_len,
                           shape="U", leg_a_in=hook_in, leg_b_in=p.y_bar, leg_g_in=hook_in,
                           notes=f"XY Horz Below 2ft @{below_spacing:g}oc, 1ft hook EE",
                           source_rule="rule_g2_horizontals"))
        log.step(f"H3/H4 identical (x_bar=y_bar) → merged to H3 qty={qty_below * 2}")
    else:
        rows.append(BarRow(mark="H3", size=below_size, qty=qty_below, length_in=h3_len,
                           shape="U", leg_a_in=hook_in, leg_b_in=p.y_bar, leg_g_in=hook_in,
                           notes=f"Y Horz Below 2ft @{below_spacing:g}oc, 1ft hook EE",
                           source_rule="rule_g2_horizontals"))
        rows.append(BarRow(mark="H4", size=below_size, qty=qty_below, length_in=h4_len,
                           shape="U", leg_a_in=hook_in, leg_b_in=p.x_bar, leg_g_in=hook_in,
                           notes=f"X Horz Below 2ft @{below_spacing:g}oc, 1ft hook EE",
                           source_rule="rule_g2_horizontals"))
    return rows


def rule_g2_verticals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Vertical bars — deck-support walls + grate-side wall.

    Dane gold barlists (ds400.ex1–ex10 + g2.inlet.grate18 series, 7-2026):
      V1 (deck support): wall leg = H + 15\", plus 12\" slab tail.
        Delivered as drawn; the top 10\" is field-bent by iron workers after
        the first pour to support the deck ("Bend over 10in after 1st
        concrete pour").
      V2 (grate side):  wall leg = H + 5\", plus 12\" slab tail. No top bend.
    V1 and V2 cut length = legs − one 90° bend deduction (owner 2026-12-08,
    same on all four G2 templates). ds400.ex1: H=6'-0\" →
    V1 7-3/1-0, V2 6-5/1-0 — legs exact match (the sheets print legs only).

    Excel qty formulas (unchanged; V1 formula gives 30 vs 29 on ds400.ex1 —
    Dane's own sheets vary ±2 at the same geometry, open question in
    docs/g_inlet_dane_review.md):
      V1: CEIL((X_bar×2 − 2×grate_ded + Y_bar + 6) / 5)
      V2: CEIL((Y_bar + 2×grate_ded + 4) / 5)
    """
    spacing  = 5.0
    gd2      = 2 * p.grate_ded                    # 48 for Type 24, 36 for Type 18
    h_in     = p.wall_height_ft * 12.0
    slab_in  = 12.0                                # 1 ft tail into bottom slab

    qty_v1   = math.ceil((p.x_bar * 2 - gd2 + p.y_bar + 6) / spacing)
    qty_v2   = math.ceil((p.y_bar + gd2 + 4) / spacing)

    # Same D72G Table C band as the expanded G2: heavy (#6) on H >= 8'-0" OR
    # T >= 11", light (#5) otherwise.  The three standard golds are all light
    # band (T=9", H <= 6'-6"), so they pin the #5 side only; the heavy side
    # comes from the table.
    t_in     = float(getattr(p, "wall_thick_in", 0) or 0)
    v_size   = _wall_band_size(h_in, t_in)
    log.step(f"Vert size: D72G Table C — H(={fmt_inches(h_in)}), "
             f"T(={fmt_inches(t_in)}) → "
             f"{'heavy' if v_size == '#6' else 'light'} band → {v_size}")

    # V1: wall leg = H + 15" (top 10" field-bent), slab tail = 12".
    # Owner 2026-12-08: V1 takes the 90-degree bend deduction on all four G2
    # templates (was sum-of-legs here; the plain G2 Top already deducted).
    v1_b     = h_in + 15.0
    v1_len   = slab_in + v1_b - _br("shape_1", v_size)

    # V2: grate-side wall leg = H + 5", slab tail = 12"
    v2_b     = h_in + 5.0
    v2_len   = slab_in + v2_b - _br("shape_1", v_size)

    log.step(
        f"V1: CEIL(({fmt_inches(p.x_bar)}×2 − {gd2:.0f} + {fmt_inches(p.y_bar)} + 6)/{spacing}) = {qty_v1}, "
        f"wall leg H+15={fmt_inches(v1_b)}  slab tail 12\"  len={fmt_inches(v1_len)}"
    )
    log.step(
        f"V2: CEIL(({fmt_inches(p.y_bar)} + {gd2:.0f} + 4)/{spacing}) = {qty_v2}, "
        f"wall leg H+5={fmt_inches(v2_b)}  slab tail 12\"  len={fmt_inches(v2_len)}"
    )

    return [
        BarRow(mark="V1", size=v_size, qty=qty_v1, length_in=v1_len,
               shape="L", leg_a_in=slab_in, leg_b_in=v1_b,
               notes="Verts @5oc, 12\" slab tail "
                     "(bend over 10\" after 1st pour)",
               source_rule="rule_g2_verticals"),
        BarRow(mark="V2", size=v_size, qty=qty_v2, length_in=v2_len,
               shape="L", leg_a_in=slab_in, leg_b_in=v2_b,
               notes="Verts @5oc, grate side, 12\" slab tail, "
                     "no bend at top",
               source_rule="rule_g2_verticals"),
    ]


_AB_TAIL_IN = 8.0   # A and B bars are U-bars with 8" tails on each side


def rule_g2_ab_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """A and B bars — U-bars with 8\" tails on each side over the gut opening."""
    if p.gut_dim <= 0:
        log.step("A/B bars: skipped (gut_dim ≤ 0)")
        return []

    # Minimums per Dane's A/B-bar training sheet: at least 3 A bars, 2 B bars
    qty_a = max(3, math.ceil(p.gut_dim / 5.0 - 1e-9))
    qty_b = max(2, math.ceil(p.gut_dim / 6.0 - 1e-9))

    # Total bar = 8" tail + span + 8" tail; span = ab_bar_len - 2 × 8"
    a_span = max(0.0, p.ab_bar_len - 2 * _AB_TAIL_IN)

    log.step(f"A1: MAX(3, CEIL({fmt_inches(p.gut_dim)}/5)) = {qty_a}, #5, "
             f"total {fmt_inches(p.ab_bar_len)} (8\" U-tails, span {fmt_inches(a_span)})")
    log.step(f"B1: MAX(2, CEIL({fmt_inches(p.gut_dim)}/6)) = {qty_b}, #4, "
             f"total {fmt_inches(p.ab_bar_len)} (8\" U-tails, span {fmt_inches(a_span)})")

    return [
        BarRow(mark="A1", size="#5", qty=qty_a, length_in=p.ab_bar_len,
               shape="U", leg_a_in=_AB_TAIL_IN, leg_b_in=a_span, leg_g_in=_AB_TAIL_IN,
               notes="A Bars @5oc, 8\" U-tails",
               source_rule="rule_g2_ab_bars"),
        BarRow(mark="B1", size="#4", qty=qty_b, length_in=p.ab_bar_len,
               shape="U", leg_a_in=_AB_TAIL_IN, leg_b_in=a_span, leg_g_in=_AB_TAIL_IN,
               notes="B Bars @6oc, 8\" U-tails",
               source_rule="rule_g2_ab_bars"),
    ]


_RA_SHORT_WALL_COVER_IN = 2.0   # bottom cover when the vertical leg is height-limited


def rule_g2_right_angle(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Outside right-angle L-bars at deck/wall junction ("outside verts").

    Deck (top) leg = gut_dim = L1, always.
    Vertical leg = 1.5 × L1, EXCEPT on short walls: when the wall height is
    smaller than 1.5 × L1 the bar cannot run its full vertical leg, so the
    leg is cut to H − 2\" (2\" cover at the bottom of the wall).  Waldo,
    2026-08-22, from the D72B Section H-H detail (Type G2 or G4).

    The comparison is strict.  ds400.ex2 sits exactly on the boundary
    (H = 5'-0\", 1.5 × L1 = 5'-0\") and its sheet prints the full 2.5 × L1
    total, so equality must NOT cap.

    Qty from grate width @6\" oc: 2 × (grate/6) + 2 — Type 24 → 10,
    Type 18 → 8. Gold: ds400.ex1 (10) and g2.inlet.grate18 series (8 @6oc).
    """
    if p.gut_dim <= 0:
        log.step("Right angle bars: skipped (gut_dim ≤ 0)")
        return []

    deck_leg = p.gut_dim
    full_vert = round(deck_leg * 1.5, 2)
    h_in = p.wall_height_ft * 12.0

    if h_in < full_vert:
        vert_leg = round(h_in - _RA_SHORT_WALL_COVER_IN, 2)
        note = "Outside Right Angle @6oc, vertical leg cut to the wall"
        log.step(f"RA1: short wall — H({fmt_inches(h_in)}) < 1.5×L1"
                 f"({fmt_inches(full_vert)}), vert leg cut to H−2\" = "
                 f"{fmt_inches(vert_leg)}")
    else:
        vert_leg = full_vert
        note = "Outside Right Angle @6oc"

    qty = int(2 * (p.grate_ded / 6.0) + 2) * p.n_struct

    log.step(f"RA1: deck={fmt_inches(deck_leg)}, vert={fmt_inches(vert_leg)}, "
             f"qty=(2×({p.grate_ded:.0f}/6)+2)×{p.n_struct}={qty}")

    return [BarRow(
        mark="RA1", size="#5", qty=qty,
        length_in=deck_leg + vert_leg,
        shape="L", leg_a_in=deck_leg, leg_b_in=vert_leg,
        notes=note,
        source_rule="rule_g2_right_angle",
    )]


_PIPE_BAR_LEG_IN  = 14.0   # 1'-2" legs on straight pipe-opening bars
_PIPE_DIAG_END_IN = 28.0   # 2'-4" end legs on diagonal pipe-opening bars
_PIPE_DIAG_MID_IN = 22.0   # 1'-10" 45° diagonal (24" OD pipe per Dane sheets)


def rule_g2_pipe_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Pipe-opening reinforcement — per Dane's G2 gold sheets
    (g2.inlet.grate18 series + Ex.g2.inlet.exp series, two 24\" OD pipes).

    PB1: #6 bars top and bottom of each pipe opening, spanning the pipe
         wall (span = wall exterior dim − 6\") with 1'-2\" legs each end.
         2 per pipe.
    PB2: #6 diagonal bars around each opening, 2'-4\" + 1'-10\"(45°) + 2'-4\".
         4 per pipe. Dims confirmed for 24\" OD pipes; other diameters
         pending Dane.
    """
    n_pipes = int(getattr(p, "num_pipes", 0) or 0)
    if n_pipes <= 0:
        log.step("Pipe opening bars: none (num_pipes = 0)")
        return []

    n = p.n_struct
    pipe_wall = str(getattr(p, "pipe_wall", "Y"))
    span = p.y_bar if pipe_wall == "Y" else p.x_bar

    qty_pb1 = 2 * n_pipes * n
    qty_pb2 = 4 * n_pipes * n
    pb1_len = span + 2 * _PIPE_BAR_LEG_IN
    pb2_len = 2 * _PIPE_DIAG_END_IN + _PIPE_DIAG_MID_IN   # 78" = 6'-6"

    log.step(f"PB1: 2×{n_pipes} pipes×{n} = {qty_pb1}, #6, "
             f"span {fmt_inches(span)} ({pipe_wall} wall) + 1'-2\" legs EE "
             f"= {fmt_inches(pb1_len)}")
    log.step(f"PB2: 4×{n_pipes} pipes×{n} = {qty_pb2}, #6 diagonal, "
             f"2'-4\" + 1'-10\"(45°) + 2'-4\" = {fmt_inches(pb2_len)}")

    return [
        BarRow(mark="PB1", size="#6", qty=qty_pb1, length_in=pb1_len,
               shape="U", leg_a_in=_PIPE_BAR_LEG_IN, leg_b_in=span,
               leg_g_in=_PIPE_BAR_LEG_IN,
               notes=f"Pipe opening top & bottom, {pipe_wall} wall span, "
                     f"1'-2\" legs EE",
               source_rule="rule_g2_pipe_bars"),
        BarRow(mark="PB2", size="#6", qty=qty_pb2, length_in=pb2_len,
               shape="T9", bend_type="T9",
               leg_a_in=_PIPE_DIAG_END_IN, leg_b_in=_PIPE_DIAG_MID_IN,
               leg_g_in=_PIPE_DIAG_END_IN,
               notes="Pipe opening diagonal (45°), "
                     "4 per pipe (24\" OD)",
               source_rule="rule_g2_pipe_bars"),
    ]


_HP_TAIL_PLAIN = 6.5   # C: plain tail (bottom span of S6)
_HP_TAIL_HOOK  = 5.5   # A and G: hook tails (top extensions of S6)
_HP_BAR_SIZE   = "#5"

# Notched hoop (T14) geometry constants — confirmed by Dane Rios
_NOTCH_GRATE_HALF_WIDTH = 18.0   # 3'-0" standard grate ÷ 2
_NOTCH_CLEARANCE_IN     =  5.0   # clearance from grate edge to notch hoop
_T14_F_IN               =  6.0   # T14 F, shorter left side (Dane 5-8, fixed)
# T14 C on the box = E - 2".  Dane's note of 2026-11-25 (H5, mark 501) says
# "E - 3\" = C", but his own 31 gold sheets (TestG2ExpandedGoldCorpus) all
# print E - 2" (E = 1'-3" -> C = 1'-1").  Kept at E - 2" until he settles it.
_T14_C_OFF_IN           =  2.0

# ── D72G Table C band ────────────────────────────────────────────────────────
# Table C - WALL REINFORCEMENT is split into two bands, and the band picks the
# bar SIZE for both the horizontals and the verticals:
#
#     G2/G4   H <= 8'-0"  (T=9")    horiz #5 @ 5    vert #5 @ 5
#             8' < H <= 20' (T=11") horiz #6 @ 4    vert #6 @ 4.5
#
# The band is nominally a height band, but each cell PRESCRIBES its own T --
# the table prints T=9" in the light G2 cell and T=11" in the heavy one.  So a
# box built thicker than the light band's T has left that band, whatever its
# height, and follows the heavy schedule.
#
# That is what reconciles Dane's "height needs to be 8 foot or taller for them
# to be #6" (2026-08-23) with his own expanded gold, where the H=6'-6" and
# H=7'-0" sheets print #6 both ways: every one of those sheets is T=11" or
# T=12", i.e. the heavy band.  At the standard thicknesses the two readings
# agree, which is why the height alone looked like the rule.
_HEAVY_BAND_MIN_H_IN = 96.0     # 8'-0"; above it the standard calls T=11"
_HEAVY_BAND_MIN_T_IN = 11.0     # the heavy band's own prescribed T


def _wall_band_size(h_in: float, t_in: float) -> str:
    """D72G Table C bar size for the G2/G4 wall steel: #6 in the heavy band,
    #5 in the light one."""
    heavy = h_in >= _HEAVY_BAND_MIN_H_IN or t_in >= _HEAVY_BAND_MIN_T_IN
    return "#6" if heavy else "#5"


def _s6_total(gut: float) -> float:
    """Total developed (stock) length for an S6 hoop.

    S6 bar path: A(tail) → down B(gut) → across C(6.5\") → up D(gut) → G(tail)
    Sum of legs = A + B + C + D + G = 5.5 + gut + 6.5 + gut + 5.5 = 2×gut + 17.5
    Minus shape_4 bend deduction for #5 bar = 6.0\" (4 bends).
    Stock length = 2×gut + 11.5\"
    """
    from vistadetail.engine.hooks import bend_reduce
    legs_sum = _HP_TAIL_HOOK + gut + _HP_TAIL_PLAIN + gut + _HP_TAIL_HOOK
    return legs_sum - bend_reduce("shape_4", _HP_BAR_SIZE)


# T14 A (the closing tail) has no confirmed source: left blank, not in the
# stock length (B-G and 3E+3 are Dane-confirmed). Kept visible as a question.
_T14_A_OPEN = "T14 A (closing tail) unresolved: engineering question; A left blank."


def _t14_notes(e: float) -> str:
    """Notes text for the HP2 (T14) notched hoop row.

    The on-screen table, PDF barlist, CSV and XLSX have no E or F column
    (only aSa carries every letter), so the variable E and the fixed F
    reach the shop through this text there. E is shown with its formula in
    Dane's var(=value) style; C is left to its own column because its rule
    differs between the box (E - 2") and the expanded top (= T).
    """
    return (f"Notched hoops @5\" oc (T14)  "
            f"E(={fmt_inches(e)}) = Y_ext/2 - 18\"(grate) - 5\"(clr)  "
            f"F={fmt_inches(_T14_F_IN)}  A=open (engineering question)")


def _t14_total(e: float) -> float:
    """Stock length for T14 notched hoop (Dane Rios confirmed dims).

    T14 outputs: B=4\" C=E-2\" D=8\" E=notch_dim F=6\" G=5\"  (A not shown)
    Leg path: B(4) + C(E-2) + D(8) + E + F(6) + G(5) = 2E + 21\"
    T14 has 6 bends (closed stepped hoop); per_90 for #5 = 1.25\" → 7.5\" total
    Stock = 2E + 21 - 7.5 = 2E + 13.5\"
    NOTE: flagged for verification vs Dane gold barlist — A dim not yet confirmed.
    """
    from vistadetail.engine.hooks import bend_reduce
    c_dim    = e - 2.0
    # Sum of confirmed legs: B + C + D + E + F + G
    legs_sum = 4.0 + c_dim + 8.0 + e + 6.0 + 5.0   # = 2E + 21
    # 6 bends × per_90(#5) = 6 × 1.25 = 7.5"
    deduct   = 6 * bend_reduce("per_90", _HP_BAR_SIZE)
    return legs_sum - deduct


def rule_g2_hoops(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Hoops at grate level — S6 bend type spanning gut_dim.

    Bend chart S6 (from Vista scan_20260131.pdf):
      A = 5.5\"  (hook tail, top-left)
      B = gut    (left side height, variable)
      C = 6.5\"  (bottom span)
      D = gut    (right side height, variable)
      G = 5.5\"  (hook tail, top-right)
    Stock = A+B+C+D+G − bend_reduce(shape_4,#5) = 2×gut + 11.5\"
    """
    if p.gut_dim <= 0:
        log.step("Hoops: skipped (gut_dim ≤ 0)")
        return []

    qty = math.ceil(p.y_bar / 5.0 * p.n_struct)
    hp_total = _s6_total(p.gut_dim)

    log.step(f"HP1: qty=CEIL({fmt_inches(p.y_bar)}/5×{p.n_struct})={qty}, "
             f"gut={fmt_inches(p.gut_dim)}, S6 stock=2×gut+11.5\"={fmt_inches(hp_total)}")

    return [BarRow(
        mark="HP1", size="#5", qty=qty,
        length_in=hp_total,
        shape="S6",
        leg_a_in=_HP_TAIL_HOOK,    # A = 5.5"
        leg_b_in=p.gut_dim,        # B = gut span (variable)
        leg_c_in=_HP_TAIL_PLAIN,   # C = 6.5"
        leg_d_in=p.gut_dim,        # D = gut span (variable)
        leg_g_in=_HP_TAIL_HOOK,    # G = 5.5"
        notes="Hoops @5oc, S6 bend",
        source_rule="rule_g2_hoops",
    )]


# ═══════════════════════════════════════════════════════════════════════════════
# G2 EXPANDED INLET — Dane Rios 31-sheet gold corpus (2026-07-26)
#
# Rebuilt against Dane's 31 "Ex.g2.inlet.exp" barlists (interior 3'-0" × 4'-6",
# grate Type 24, two 24" OD pipes, T = 11" for H = 8'-1"…20'-0" and T = 12" for
# H = 6'-0"…8'-5").  Every formula below reproduces all 31 sheets exactly, with
# three documented exceptions (see docs/g_inlet_dane_review.md).
#
# The template no longer shares rule_g2_bottom_mat / rule_g2_horizontals /
# rule_g2_right_angle with the standard G2 — those keep the standard-G2 model
# (two-zone horizontals, grate-width right angles) and are used by G2 Inlet,
# G2 Inlet Top and G2 Expanded Inlet Top.  The expanded box has its own
# rule_g2exp_* versions.
#
# NOTATION used throughout (matches Dane's sheets):
#   XE = x_ext            YE = y_exp_ext (expanded / outer Y)
#   xb = XE − 6           yb = YE − 6            (3" end cover each side)
#   L1 = X_int + T − grate − 5   (the gut dimension)
#   E  = YE/2 − 18 − 5           (the notch dimension)
# ═══════════════════════════════════════════════════════════════════════════════

def _ceil(v: float) -> int:
    """math.ceil with a hair of tolerance so 10.000000001 does not become 11.

    Exterior dims arrive as feet floats (58/12 × 12 = 57.99999999999999), so a
    bare ceil() flips counts at exact multiples.
    """
    return math.ceil(v - 1e-9)


def _floor(v: float) -> int:
    """math.floor with tolerance (96.0 must not floor as 95.999…)."""
    return math.floor(v + 1e-9)


def _round_half_up(v: float) -> int:
    """Round half up — Dane's B-bar counts fit ROUND(dim/6) not CEILING."""
    return math.floor(v + 0.5 + 1e-9)


def rule_g2exp_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Derive expanded G2 inlet geometry.

    Y dimensions are user input (default: 5'-0" main, 8'-0" expanded per Caltrans D72B).
    Wall thickness T comes from explicit user input wall_thick_in.

    The expanded (outer) Y is what drives the box bars — mat, hoops, verticals,
    horizontals, right angles and pipe bars all key off y_exp_bar = Y_exp − 6".
    """
    x_ext = round(p.x_dim_ft * 12.0, 6)

    # Wall thickness — explicit user input
    t = float(p.wall_thick_in)
    log.step(f"T = {t:.0f}\"")

    # Y dimensions — user input (defaults to standard values)
    y_ext     = round(getattr(p, "y_dim_ft", 5.0) * 12.0, 6)       # main box exterior Y
    y_exp_ext = round(getattr(p, "y_expanded_ft", 8.0) * 12.0, 6)  # expanded section exterior Y
    log.step(f"Y main = {y_ext / 12.0:.2f}' ({y_ext:.0f}\")  Y expanded = {y_exp_ext / 12.0:.2f}' ({y_exp_ext:.0f}\")")

    x_inside = x_ext - 2 * t
    y_inside = y_ext - 2 * t
    y_exp_inside = y_exp_ext - 2 * t
    n = int(getattr(p, "num_structures", 1)) or 1

    grate_type = str(getattr(p, "grate_type", "Type 24"))
    grate_ded = _GRATE_DEDUCTION.get(grate_type, 24.0)

    h_in  = round(p.wall_height_ft * 12.0, 6)
    h_adj = h_in + 4.0
    y_bar = y_ext - 6.0            # main-box Y bar (kept for A/B reg span)
    x_bar = x_ext - 6.0            # xb
    y_exp_bar = y_exp_ext - 6.0    # yb — expanded/outer Y drives the box bars

    # ── Gut / notch dimensions ────────────────────────────────────────────
    gut_dim   = round(x_inside + t - (grate_ded + 5.0), 4)  # round to eliminate FP noise
    # E = Y_exp_ext/2 − grate_half_width(18") − clearance(5") per Dane Rios
    notch_dim   = y_exp_ext / 2.0 - _NOTCH_GRATE_HALF_WIDTH - _NOTCH_CLEARANCE_IN
    notch_c_dim = notch_dim - _T14_C_OFF_IN   # C = E − 2" (gold; Dane 11-25 note says E − 3", open)

    # B leg = exterior span − 4.5" (2¼" end cover each side), same convention as
    # the standard G2 (y_ext−4.5) and Dane's 7-9-26 Top redraft (x_ext−4.5).
    # Reg bars are counted across the gut (X) so they SPAN Y; notch bars are
    # counted across E (Y) so they SPAN X.  The retired Excel carried
    # interior+1.5 spans on the box template (reg in X, notch in Y_exp) — the
    # 31-sheet VistaProgram G2 sweep (T=11/12) shows exterior−4.5 on both.
    #
    # The reg span is the EXPANDED Y, not the main box Y.  Every sheet in the
    # gold corpus has y_dim_ft == y_expanded_ft, so both readings gave the same
    # number there and the corpus could not tell them apart; the docstring on
    # rule_g2exp_ab_bars carried it as an open question.  Dane settled it on a
    # 2026-08-23 correction, a box with Y=5'-8" against Y_exp=8'-0": he took
    # 5'-3½" (= y_ext − 4.5) up to 7'-7½" (= y_exp_ext − 4.5), describing it as
    # the expanded Y less the clearance.  Gold is unaffected — the two agree
    # wherever the corpus can see them.
    ab_bar_len_reg   = y_exp_ext - 4.5 + 2 * _AB_TAIL_IN
    ab_bar_len_notch = x_ext - 4.5 + 2 * _AB_TAIL_IN

    # ── Store on p ────────────────────────────────────────────────────────
    setattr(p, "x_ext_in", x_ext)
    setattr(p, "y_ext_in", y_ext)           # main box Y exterior
    setattr(p, "y_exp_ext_in", y_exp_ext)   # expanded Y exterior
    setattr(p, "x_inside_in", x_inside)
    setattr(p, "y_inside_in", y_inside)
    setattr(p, "y_exp_inside_in", y_exp_inside)
    setattr(p, "h_in", h_in)
    setattr(p, "h_adj", h_adj)
    setattr(p, "y_bar", y_bar)
    setattr(p, "x_bar", x_bar)
    setattr(p, "y_exp_bar", y_exp_bar)
    setattr(p, "gut_dim", gut_dim)
    setattr(p, "notch_dim", notch_dim)
    setattr(p, "notch_c_dim", notch_c_dim)
    setattr(p, "ab_bar_len", ab_bar_len_reg)   # for reuse by shared rules
    setattr(p, "ab_bar_len_reg", ab_bar_len_reg)
    setattr(p, "ab_bar_len_notch", ab_bar_len_notch)
    setattr(p, "grate_ded", grate_ded)
    setattr(p, "n_struct", 1)   # rules build PER UNIT; calculator applies n
    setattr(p, "t_in", t)

    if gut_dim <= 0:
        log.warn(f"Gut dimension = {fmt_inches(gut_dim)} <= 0")
    if 0 < gut_dim < 8.0:
        log.warn(f"Gut dimension = {fmt_inches(gut_dim)} < 8\" — tight grate opening, verify bar spacing")
    if notch_dim <= 0:
        log.warn(f"Notch dimension = {fmt_inches(notch_dim)} <= 0")
    if 0 < notch_dim < 8.0:
        log.warn(f"Notch dimension = {fmt_inches(notch_dim)} < 8\" — tight opening, verify bar spacing")

    log.result("GEOMETRY",
        f"X={fmt_inches(x_ext)} (int {fmt_inches(x_inside)}), "
        f"Y={fmt_inches(y_ext)} (int {fmt_inches(y_inside)}), "
        f"Y_exp={fmt_inches(y_exp_ext)} (int {fmt_inches(y_exp_inside)}), "
        f"T={t:.0f}\", H={fmt_inches(h_in)}, "
        f"xb={fmt_inches(x_bar)}, yb={fmt_inches(y_exp_bar)}, "
        f"L1={fmt_inches(gut_dim)}, E={fmt_inches(notch_dim)}")
    return []


# ---------------------------------------------------------------------------
# Bottom mat — expanded Y
# ---------------------------------------------------------------------------

def rule_g2exp_bottom_mat(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Bottom mat @5" oc, both directions (Dane 31-sheet gold).

      BM1: qty = CEIL(xb/5), length = yb
      BM2: qty = CEIL(yb/5), length = xb

    Same shape as the standard-G2 mat, but keyed to the EXPANDED Y
    (yb = Y_exp − 6"), which is what Dane's expanded sheets bar off.
    """
    n  = p.n_struct
    xb = p.x_bar
    yb = p.y_exp_bar

    qty_bm1 = _ceil(xb / 5.0) * n
    qty_bm2 = _ceil(yb / 5.0) * n

    log.step(f"BM1: CEIL(xb(={fmt_inches(xb)})/5)×{n} = {qty_bm1} @ {fmt_inches(yb)} (yb)")
    log.step(f"BM2: CEIL(yb(={fmt_inches(yb)})/5)×{n} = {qty_bm2} @ {fmt_inches(xb)} (xb)")

    # NOTE: the notes string leads with the span direction ("Y …" / "X …") —
    # web/rebar3d.py reads that prefix to place the mat in 3D.
    return [
        BarRow(mark="BM1", size="#5", qty=qty_bm1, length_in=yb,
               shape="Str",
               notes="Y B matt @5oc",
               source_rule="rule_g2exp_bottom_mat"),
        BarRow(mark="BM2", size="#5", qty=qty_bm2, length_in=xb,
               shape="Str",
               notes="X B matt @5oc",
               source_rule="rule_g2exp_bottom_mat"),
    ]


# ---------------------------------------------------------------------------
# Horizontals — #6 @4" oc, FULL height (no top-2ft / below split)
# ---------------------------------------------------------------------------

def rule_g2exp_horizontals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Horizontal wall bars — the standard G2 two-zone model.

    Waldo, 2026-08-23: the expanded box bars the same way as the standard G2,
    not one full-height #6 family (the old model made H1/H2 qty 34 on a
    H=5'-0" sheet where Dane prints 12, and dropped the below-2ft bars).

      Top 2 ft:  #6 @4" oc  → qty = CEIL(min(24", H)/4") × 2 walls
      Below 2ft: #5 @5" oc  → qty = CEIL((H − 14")/5")    × 2 walls

    One family spans yb, the other xb; all U-bars with 1'-0" legs each end.
    A wall shorter than 2 ft is all #6 (no below zone), same clamp as
    rule_g2_horizontals.
    """
    n = p.n_struct
    h_in = getattr(p, "h_in", round(p.wall_height_ft * 12.0, 6))
    xb, yb = p.x_bar, p.y_exp_bar
    leg = 12.0

    top_zone = min(24.0, h_in)
    qty_top = _ceil(top_zone / 4.0) * 2 * n
    below_levels = _ceil((h_in - 14.0) / 5.0) if h_in > 24.0 else 0
    qty_below = below_levels * 2 * n

    # #6 at every height and thickness, NOT band-driven.  D72G Table C gives
    # one wall schedule per band with no top-2ft course at all, so this heavier
    # top course is Dane's practice on top of the table rather than a reading
    # of it.  The evidence it does not follow the band: the standard G2 golds
    # sit in the LIGHT band (T=9", H=4'-0") and still print these as #6.
    top_size = "#6"

    log.step(f"Top 2ft: CEIL({fmt_inches(top_zone)}/4\") × 2 walls × {n} "
             f"= {qty_top} per direction, {top_size}")
    log.step(f"Below 2ft: CEIL((H(={fmt_inches(h_in)}) − 14\")/5\") × 2 walls × {n} "
             f"= {qty_below} per direction, #5")

    merged = abs(xb - yb) < 0.01   # square box — one mark, doubled qty
    rows: list[BarRow] = []

    # NOTE: the notes string leads with the span direction ("Y Horz" / "X Horz")
    # — web/rebar3d.py reads that prefix to place the bars in 3D.
    def _row(mark: str, size: str, qty: float, span: float, axis: str,
             zone: str) -> BarRow:
        return BarRow(mark=mark, size=size, qty=qty, length_in=span + 2 * leg,
                      shape="U", leg_a_in=leg, leg_b_in=span, leg_g_in=leg,
                      notes=f"{axis} Horz {zone}, 1'-0\" legs EE",
                      source_rule="rule_g2exp_horizontals")

    if merged:
        log.step(f"xb = yb → H1/H2 merged, qty = {qty_top * 2}")
        rows.append(_row("H1", top_size, qty_top * 2, yb, "XY", "Top 2ft @4oc"))
    else:
        rows.append(_row("H1", top_size, qty_top, yb, "Y", "Top 2ft @4oc"))
        rows.append(_row("H2", top_size, qty_top, xb, "X", "Top 2ft @4oc"))

    if qty_below > 0:
        if merged:
            log.step(f"xb = yb → H3/H4 merged, qty = {qty_below * 2}")
            rows.append(_row("H3", "#5", qty_below * 2, yb, "XY", "Below 2ft @5oc"))
        else:
            rows.append(_row("H3", "#5", qty_below, yb, "Y", "Below 2ft @5oc"))
            rows.append(_row("H4", "#5", qty_below, xb, "X", "Below 2ft @5oc"))
    return rows


# ---------------------------------------------------------------------------
# Outside right-angle verticals — both directions
# ---------------------------------------------------------------------------

def rule_g2exp_right_angle(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Outside verts at the deck/wall junction, BOTH directions (@6" oc).

    Delivered STRAIGHT and field-bent, leaving the gut (L1) or notch (E)
    dimension sticking up — Dane prints one length plus a "bend over (X)" note.

      L1 direction: qty = CEIL(yb/6),      length = CEIL(L1 + vert(L1))
      L2 direction: qty = 2 × CEIL(xb/6),  length = CEIL(E  + vert(E))

    where vert(d) = 1.5 × d, cut to H − 2" when the wall is too short to take
    the full leg — the same short-wall rule as the standard G2 (Waldo,
    2026-08-22; the expanded box is the same detail under another name).
    On all 31 expanded gold sheets H clears the threshold, so this is additive.

    The L2 row is doubled because the grate sits centred in the expanded Y, so
    there are TWO notch strips (the same reason E = YE/2 − 18 − 5 halves YE).
    """
    n  = p.n_struct
    xb, yb = p.x_bar, p.y_exp_bar
    h_in = p.wall_height_ft * 12.0
    rows: list[BarRow] = []

    def _vert(dim: float) -> tuple[float, bool]:
        """Vertical leg for a right-angle bar, and whether the wall capped it."""
        full = 1.5 * dim
        if h_in < full:
            return h_in - _RA_SHORT_WALL_COVER_IN, True
        return full, False

    if p.gut_dim > 0:
        qty = _ceil(yb / 6.0) * n
        vert, capped = _vert(p.gut_dim)
        length = float(_ceil(p.gut_dim + vert))
        how = (f"H(={fmt_inches(h_in)}) − 2\"" if capped else "1.5 × L1")
        log.step(f"RA1 (L1 dir): CEIL(yb(={fmt_inches(yb)})/6)×{n} = {qty}, "
                 f"len = CEIL(L1(={fmt_inches(p.gut_dim)}) + {how}"
                 f"(={fmt_inches(vert)})) = {fmt_inches(length)}"
                 + (" [short wall]" if capped else ""))
        rows.append(BarRow(
            mark="RA1", size="#5", qty=qty, length_in=length,
            shape="Str",
            notes=f"Outside verts @6oc, L1 direction — bend over "
                  f"{fmt_inches(p.gut_dim)} in field",
            source_rule="rule_g2exp_right_angle"))
    else:
        log.step("RA1: skipped (L1 ≤ 0)")

    if p.notch_dim > 0:
        qty = 2 * _ceil(xb / 6.0) * n
        vert, capped = _vert(p.notch_dim)
        length = float(_ceil(p.notch_dim + vert))
        how = (f"H(={fmt_inches(h_in)}) − 2\"" if capped else "1.5 × E")
        log.step(f"RA2 (L2 dir): 2 × CEIL(xb(={fmt_inches(xb)})/6)×{n} = {qty}, "
                 f"len = CEIL(E(={fmt_inches(p.notch_dim)}) + {how}"
                 f"(={fmt_inches(vert)})) = {fmt_inches(length)}"
                 + (" [short wall]" if capped else ""))
        rows.append(BarRow(
            mark="RA2", size="#5", qty=qty, length_in=length,
            shape="Str",
            notes=f"Outside verts @6oc, L2 direction (2 strips) — bend over "
                  f"{fmt_inches(p.notch_dim)} in field",
            source_rule="rule_g2exp_right_angle"))
    else:
        log.step("RA2: skipped (E ≤ 0)")

    return rows


# ---------------------------------------------------------------------------
# Pipe-opening bars — expanded-Y mirror of rule_g2_pipe_bars
# ---------------------------------------------------------------------------

def rule_g2exp_pipe_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Pipe-opening reinforcement for the expanded box (Dane 31-sheet gold).

    Mirrors rule_g2_pipe_bars (same #6 bars, same 1'-2" legs and 2'-4"/1'-10"/
    2'-4" diagonals) but spans the EXPANDED Y bar (yb) rather than the main-box
    y_bar.  All 31 sheets: two 24" OD pipe openings in the Y direction →
    4 straight-with-legs bars + 8 diagonals.
    """
    n_pipes = int(getattr(p, "num_pipes", 0) or 0)
    if n_pipes <= 0:
        log.step("Pipe opening bars: none (num_pipes = 0)")
        return []

    n = p.n_struct
    pipe_wall = str(getattr(p, "pipe_wall", "Y"))
    span = p.y_exp_bar if pipe_wall == "Y" else p.x_bar

    qty_pb1 = 2 * n_pipes * n
    qty_pb2 = 4 * n_pipes * n
    pb1_len = span + 2 * _PIPE_BAR_LEG_IN
    pb2_len = 2 * _PIPE_DIAG_END_IN + _PIPE_DIAG_MID_IN   # 78" = 6'-6"

    log.step(f"PB1: 2 × {n_pipes} pipes × {n} = {qty_pb1}, #6, span "
             f"{fmt_inches(span)} ({pipe_wall} wall) + 1'-2\" legs EE "
             f"= {fmt_inches(pb1_len)}")
    log.step(f"PB2: 4 × {n_pipes} pipes × {n} = {qty_pb2}, #6 diagonal, "
             f"2'-4\" + 1'-10\"(45°) + 2'-4\" = {fmt_inches(pb2_len)}")

    return [
        BarRow(mark="PB1", size="#6", qty=qty_pb1, length_in=pb1_len,
               shape="U", leg_a_in=_PIPE_BAR_LEG_IN, leg_b_in=span,
               leg_g_in=_PIPE_BAR_LEG_IN,
               notes=f"Pipe opening top & bottom, {pipe_wall} wall span, "
                     f"1'-2\" legs EE",
               source_rule="rule_g2exp_pipe_bars"),
        BarRow(mark="PB2", size="#6", qty=qty_pb2, length_in=pb2_len,
               shape="T9", bend_type="T9",
               leg_a_in=_PIPE_DIAG_END_IN, leg_b_in=_PIPE_DIAG_MID_IN,
               leg_g_in=_PIPE_DIAG_END_IN,
               notes="Pipe opening diagonal (45°), "
                     "4 per pipe (24\" OD)",
               source_rule="rule_g2exp_pipe_bars"),
    ]


def rule_g2exp_verticals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Expanded G2 verticals — #6 @4.5" oc (Dane 31-sheet gold).

    The wall perimeter is bar-ed at 4½" oc and then split between the two
    families; the grate-side wall takes yb worth of bars, the rest are deck
    supports:

      total = CEIL(2 × (xb + yb) / 4.5)
      V2 (grate side) = CEIL(yb / 4.5)
      V1 (deck support) = total − V2

    V1 and V2 cut length = legs − one 90° bend deduction (owner 2026-12-08,
    all four G2 templates):
      V1: wall leg = H + 15", plus a 12" tail into the bottom slab.  Delivered
          as drawn; the top 10" is field-bent after the first pour.
      V2: wall leg = H + 5", plus the same 12" tail.  No bend at the top.

    Size is height-gated (Waldo, 2026-08-23): the verticals are #6 only on
    walls 8'-0" or taller; below that they drop to #5.  Four T=12 gold sheets
    (H = 6'-0" … 7'-6") print #6 under that line — the correction overrides
    them.
    """
    n    = p.n_struct
    h_in = getattr(p, "h_in", round(p.wall_height_ft * 12.0, 6))
    xb, yb = p.x_bar, p.y_exp_bar
    slab_in = 12.0          # 1'-0" tail into the bottom slab
    spacing = 4.5

    total  = _ceil(2 * (xb + yb) / spacing)
    qty_v2 = _ceil(yb / spacing)
    qty_v1 = total - qty_v2

    v1_b = h_in + 15.0
    v2_b = h_in + 5.0

    # D72G Table C band (see _wall_band_size): heavy on H >= 8'-0" OR T >= 11".
    t_in = float(getattr(p, "wall_thick_in", 0) or 0)
    size = _wall_band_size(h_in, t_in)
    # Owner 2026-12-08: V1 takes the 90-degree bend deduction (all four G2s).
    v1_len = slab_in + v1_b - _br("shape_1", size)
    log.step(f"Vert size: D72G Table C — H(={fmt_inches(h_in)}), "
             f"T(={fmt_inches(t_in)}) → "
             f"{'heavy' if size == '#6' else 'light'} band → {size}")

    log.step(f"Total verts: CEIL(2 × (xb(={fmt_inches(xb)}) + yb(={fmt_inches(yb)}))"
             f"/{spacing}\") = {total}")
    log.step(f"V2 (grate side): CEIL(yb/{spacing}\") = {qty_v2}, "
             f"wall leg H+5\" = {fmt_inches(v2_b)} + 1'-0\" slab tail")
    log.step(f"V1 (deck support): {total} − {qty_v2} = {qty_v1}, "
             f"wall leg H+15\" = {fmt_inches(v1_b)} + 1'-0\" slab tail")

    return [
        BarRow(mark="V1", size=size, qty=qty_v1 * n, length_in=v1_len,
               shape="L", leg_a_in=slab_in, leg_b_in=v1_b,
               notes="Vert @4.5oc, 1'-0\" slab tail — bend over 10\" "
                     "after 1st concrete pour",
               source_rule="rule_g2exp_verticals"),
        BarRow(mark="V2", size=size, qty=qty_v2 * n, length_in=slab_in + v2_b - _br("shape_1", size),
               shape="L", leg_a_in=slab_in, leg_b_in=v2_b,
               notes="Vert on grateside @4.5oc, 1'-0\" slab tail — no bend at top",
               source_rule="rule_g2exp_verticals"),
    ]


def rule_g2exp_ab_bars(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Expanded G2 A&B bars — U-bars with 8\" tails, regular + notched variants.

    Regular bars are counted across the gut (L1) and span main-box Y
    (y_ext − 4.5"); notched bars are counted across E and span X
    (x_ext − 4.5").  Exterior−4.5 confirmed by the 31-sheet G2 sweep.

    BOX counts (Dane 31-sheet gold, exact on all 31):
      A1 = MAX(3, CEIL(L1/5))        #5
      B1 = MAX(2, ROUND(L1/6))       #4   (printed "@12oc"; ROUND, not CEIL —
                                          CEIL breaks on the T=12 sheets)
      A2 = 2 × MAX(3, CEIL(E/5))     #5   (×2: grate centred → two notch strips)
      B2 = 2 × MAX(2, ROUND(E/6))    #4

    SETTLED 2026-08-23: the A1/B1 span is the EXPANDED Y (y_exp_ext − 4.5"),
    not the main box Y.  Every sheet in the corpus has y_dim_ft ==
    y_expanded_ft, so the two were indistinguishable there; Dane's correction
    on a Y=5'-8" / Y_exp=8'-0" box took the span from 5'-3½" to 7'-7½".
    See docs/g_inlet_dane_review.md.

    EXPANDED TOP (Dane 7-9-26 redraft): one A row + one B row, no reg/notched
    split — span = X_ext − 4½\" (2¼\" end cover each side), 8\" U-tails;
    A qty = CEIL(gut/5)+CEIL(notch/5); B qty pairs A (redraft: 9 and 9).
    """
    bars: list[BarRow] = []

    if getattr(p, "is_exp_top", False):
        if p.gut_dim <= 0:
            log.step("A/B bars: skipped (gut_dim <= 0)")
            return bars
        span = p.x_ext_in - 4.5
        total = span + 2 * _AB_TAIL_IN
        qty_a = math.ceil(p.gut_dim / 5.0) + (math.ceil(p.notch_dim / 5.0) if p.notch_dim > 0 else 0)
        # B: Dane 2026-11-25 (H1) "follow plan": D72C Table 2 runs B #4 @ 12,
        # not paired with A as the 7-9-26 redraft did.  Counted the way the
        # Expanded Inlet box counts its "@12oc" B bars (31-sheet gold):
        # MAX(2, CEIL(L1/6)) over the gut + MAX(2, CEIL(E/6)) over the notch.
        # Owner 2026-12-08: the top rounds up like the standard G2 top (was
        # ROUND, borrowed from the expanded box, whose 31 gold sheets keep it).
        qty_b = max(2, math.ceil(p.gut_dim / 6.0 - 1e-9)) + (
            max(2, math.ceil(p.notch_dim / 6.0 - 1e-9)) if p.notch_dim > 0 else 0)
        log.step(f"A bars: CEIL({fmt_inches(p.gut_dim)}/5)+CEIL({fmt_inches(max(p.notch_dim,0))}/5) "
                 f"= {qty_a}, span X_ext−4.5\"={fmt_inches(span)} + 8\" tails")
        log.step(f"B bars (plan, Dane 2026-11-25): MAX(2,CEIL({fmt_inches(p.gut_dim)}/6))"
                 f" + MAX(2,CEIL({fmt_inches(max(p.notch_dim,0))}/6)) = {qty_b}")
        flag = ("A/B single-row model per the 7-9-26 redraft; B count per the plan @12 "
                "(Dane 2026-11-25, was paired with A) — verify next size")
        # Ds 8 J (Dane 2026-09-25) adds a second pair spanning Y, counted over
        # the gut: A = CEIL(L1/5) (6), B = CEIL(L1/6) (5), Y_ext − 4½" + 8" tails.
        span_y  = p.y_ext_in - 4.5
        total_y = span_y + 2 * _AB_TAIL_IN
        qty_a2  = math.ceil(p.gut_dim / 5.0 - 1e-9)
        qty_b2  = math.ceil(p.gut_dim / 6.0 - 1e-9)
        log.step(f"A2 (Y): CEIL({fmt_inches(p.gut_dim)}/5) = {qty_a2}, "
                 f"span Y_ext−4.5\"={fmt_inches(span_y)} + 8\" tails")
        log.step(f"B2 (Y): CEIL({fmt_inches(p.gut_dim)}/6) = {qty_b2}")
        flag_y = "Y-direction A/B pair added from Ds 8 J — verify counts next size"
        return [
            BarRow(mark="A1", size="#5", qty=qty_a, length_in=total,
                   shape="U", leg_a_in=_AB_TAIL_IN, leg_b_in=span, leg_g_in=_AB_TAIL_IN,
                   notes="A Bars @5oc, X span, 8\" U-tails",
                   source_rule="rule_g2exp_ab_bars", review_flag=flag),
            BarRow(mark="B1", size="#4", qty=qty_b, length_in=total,
                   shape="U", leg_a_in=_AB_TAIL_IN, leg_b_in=span, leg_g_in=_AB_TAIL_IN,
                   notes="B Bars @6oc, X span, 8\" U-tails",
                   source_rule="rule_g2exp_ab_bars", review_flag=flag),
            BarRow(mark="A2", size="#5", qty=qty_a2, length_in=total_y,
                   shape="U", leg_a_in=_AB_TAIL_IN, leg_b_in=span_y, leg_g_in=_AB_TAIL_IN,
                   notes="A Bars @5oc, Y span, 8\" U-tails",
                   source_rule="rule_g2exp_ab_bars", review_flag=flag_y),
            BarRow(mark="B2", size="#4", qty=qty_b2, length_in=total_y,
                   shape="U", leg_a_in=_AB_TAIL_IN, leg_b_in=span_y, leg_g_in=_AB_TAIL_IN,
                   notes="B Bars @6oc, Y span, 8\" U-tails",
                   source_rule="rule_g2exp_ab_bars", review_flag=flag_y),
        ]

    n = p.n_struct

    if p.gut_dim > 0:
        qty_a_reg = max(3, _ceil(p.gut_dim / 5.0)) * n
        qty_b_reg = max(2, _round_half_up(p.gut_dim / 6.0)) * n
        span_reg = max(0.0, p.ab_bar_len_reg - 2 * _AB_TAIL_IN)
        log.step(f"A1 reg: MAX(3, CEIL(L1(={fmt_inches(p.gut_dim)})/5))×{n} = {qty_a_reg}, "
                 f"total {fmt_inches(p.ab_bar_len_reg)} (8\" U-tails, span {fmt_inches(span_reg)})")
        log.step(f"B1 reg: MAX(2, ROUND(L1(={fmt_inches(p.gut_dim)})/6))×{n} = {qty_b_reg}, "
                 f"total {fmt_inches(p.ab_bar_len_reg)} (8\" U-tails, span {fmt_inches(span_reg)})")
        bars += [
            BarRow(mark="A1", size="#5", qty=qty_a_reg, length_in=p.ab_bar_len_reg,
                   shape="U", leg_a_in=_AB_TAIL_IN, leg_b_in=span_reg, leg_g_in=_AB_TAIL_IN,
                   notes="A Bars @5oc over L1, 8\" U-tails",
                   source_rule="rule_g2exp_ab_bars"),
            BarRow(mark="B1", size="#4", qty=qty_b_reg, length_in=p.ab_bar_len_reg,
                   shape="U", leg_a_in=_AB_TAIL_IN, leg_b_in=span_reg, leg_g_in=_AB_TAIL_IN,
                   notes="B Bars @12oc over L1, 8\" U-tails",
                   source_rule="rule_g2exp_ab_bars"),
        ]
    else:
        log.step("A/B bars (reg): skipped (gut_dim <= 0)")

    if p.notch_dim > 0:
        # ×2: the grate is centred in the expanded Y, so there are two notch strips
        qty_a_notch = 2 * max(3, _ceil(p.notch_dim / 5.0)) * n
        qty_b_notch = 2 * max(2, _round_half_up(p.notch_dim / 6.0)) * n
        span_notch = max(0.0, p.ab_bar_len_notch - 2 * _AB_TAIL_IN)
        log.step(f"A2 notch: 2 × MAX(3, CEIL(E(={fmt_inches(p.notch_dim)})/5))×{n} = {qty_a_notch}, "
                 f"total {fmt_inches(p.ab_bar_len_notch)} (8\" U-tails, span {fmt_inches(span_notch)})")
        log.step(f"B2 notch: 2 × MAX(2, ROUND(E(={fmt_inches(p.notch_dim)})/6))×{n} = {qty_b_notch}, "
                 f"total {fmt_inches(p.ab_bar_len_notch)} (8\" U-tails, span {fmt_inches(span_notch)})")
        bars += [
            BarRow(mark="A2", size="#5", qty=qty_a_notch, length_in=p.ab_bar_len_notch,
                   shape="U", leg_a_in=_AB_TAIL_IN, leg_b_in=span_notch, leg_g_in=_AB_TAIL_IN,
                   notes="A Bars @5oc over E, 2 strips, 8\" U-tails",
                   source_rule="rule_g2exp_ab_bars"),
            BarRow(mark="B2", size="#4", qty=qty_b_notch, length_in=p.ab_bar_len_notch,
                   shape="U", leg_a_in=_AB_TAIL_IN, leg_b_in=span_notch, leg_g_in=_AB_TAIL_IN,
                   notes="B Bars @12oc over E, 2 strips, 8\" U-tails",
                   source_rule="rule_g2exp_ab_bars"),
        ]
    else:
        log.step("A/B bars (notch): skipped (notch_dim <= 0)")

    return bars


def rule_g2exp_hoops(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Expanded G2 hoops.

    HP1 (regular) — S6 bend type, unchanged from prior version.
      Excel:    ROUNDUP((Y_exp_ext) / 5 * n, 0)
      Span:     gut_dim
      Bend:     S6   A=5.5"  B=span  C=6.5"  D=span  G=5.5"

    HP2 (notch) — T14 bend type per Vista shop bend chart.
      T14 is a stepped / L-shaped closed hoop wrapping the expansion notch.
      Quantity formula unchanged (Excel match).
      Length formula treats the bar as a perimeter wrap of the notch-zone
      cross-section (notch_dim + tails); T14 leg breakdown left to shop
      drawings — review_flag set so the detailer can confirm A–G dims
      against the Vista T14 bend chart.
    """
    bars: list[BarRow] = []
    n = p.n_struct

    # Expanded top (Dane 7-9-26 redraft): fencepost +1 on both hoop counts
    # (15 reg / 30 notched at 5'-8\" square vs 14 / 28 from the box formulas).
    exp_top = getattr(p, "is_exp_top", False)

    if p.gut_dim > 0:
        if exp_top:
            qty_reg = math.ceil(p.y_exp_ext_in / 5.0 * n) + n
        else:
            # Box: @5" oc across yb (Y_exp − 6"), Dane 31-sheet gold
            qty_reg = _ceil(getattr(p, "y_exp_bar", p.y_exp_ext_in - 6.0) / 5.0) * n
        hp1_total = _s6_total(p.gut_dim)
        log.step(f"HP1 reg (L1 direction): qty = {qty_reg}, "
                 f"L1={fmt_inches(p.gut_dim)}, S6 stock=2×L1+11.5\"={fmt_inches(hp1_total)}")
        bars.append(BarRow(
            mark="HP1", size="#5", qty=qty_reg, length_in=hp1_total,
            shape="S6",
            leg_a_in=_HP_TAIL_HOOK,    # A = 5.5"
            leg_b_in=p.gut_dim,        # B = left side height
            leg_c_in=_HP_TAIL_PLAIN,   # C = 6.5" bottom span
            leg_d_in=p.gut_dim,        # D = right side height
            leg_g_in=_HP_TAIL_HOOK,    # G = 5.5"
            notes="Reg Hoops @5oc, S6 bend",
            source_rule="rule_g2exp_hoops",
        ))

    if p.notch_dim > 0:
        e   = p.notch_dim                              # E = notch depth (variable)
        c   = getattr(p, "notch_c_dim", e - _T14_C_OFF_IN)   # C = E − 2" (box)
        if exp_top:
            qty_notch = (math.ceil(p.x_ext_in / 5.0) + 1) * 2 * n
        else:
            # Box: TWO notch strips (grate centred in Y_exp), each @5" oc across xb
            qty_notch = 2 * _ceil(p.x_bar / 5.0) * n
        hp2_total = _t14_total(e)
        # T14 fixed legs: B=4", D=8", F=6", G=5". Each value sits on its own
        # chart letter (Dane 5-8: "outputs B, C, D, E, F, G"); A stays blank.
        log.step(
            f"HP2 notch (L2 direction): qty = {qty_notch} (2 strips × @5oc across xb)  "
            f"E(={fmt_inches(e)}) = Y_exp/2-18\"-5\"  C={fmt_inches(c)}  "
            f"T14 fixed: B=4\" D=8\" F=6\" G=5\"  stock=2E+13.5\"={fmt_inches(hp2_total)}"
        )
        bars.append(BarRow(
            mark="HP2", size="#5", qty=qty_notch, length_in=hp2_total,
            shape="T14",
            # T14 chart letters, walking the bar: A closing tail (blank, no
            # source yet), B inner vertical, C top of the taller box, D right
            # side, E full bottom, F shorter left side, G top of the left box.
            # aSa (Pinnacle uses the same letters) exports every one of these.
            leg_a_in=None,
            leg_b_in=4.0,   # B = 4" inner vertical (fixed, Dane 5-8)
            leg_c_in=c,     # C = E - 2" (box); = T on the expanded top
            leg_d_in=8.0,   # D = 8" right side (fixed) = F + 2"
            leg_e_in=e,     # E = Y_ext/2 - 18" - 5" (variable)
            leg_f_in=_T14_F_IN,  # F = 6" left side (fixed)
            leg_g_in=5.0,   # G = 5" top of the left box (fixed)
            notes=_t14_notes(e),
            source_rule="rule_g2exp_hoops",
            review_flag=(("T14 C = T and E floored to the inch, calibrated to Ds 8 J "
                          "— verify next size") if exp_top else ""),
        ))

    return bars


# ═══════════════════════════════════════════════════════════════════════════════
# G2 INLET TOP — Vista Excel-matched rules
#
# Reproduces "G2 inlet Top 9in walls.xlsx".
# Shares rule_g2_horizontals, rule_g2_ab_bars, rule_g2_hoops with the
# standard G2 Inlet.  Has different vertical length and right-angle formula.
# No bottom mat (top slab, not a box).
# ═══════════════════════════════════════════════════════════════════════════════

def rule_g2top_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Derive G2 Inlet Top geometry.

    Same base X/Y/T as standard G2 inlet.  Two height parameters:
      wall_height_ft    — full wall height (for horizontal bar qty)
      vert_extension_in — top-slab extension (for vertical bar length & RA leg)
    """
    x_ext = p.x_dim_ft * 12.0
    y_ext = p.y_dim_ft * 12.0

    # ── Wall thickness auto-derive ──────────────────────────────────────
    t = float(getattr(p, "wall_thick_in", 0))
    if t <= 0:
        trial_inside = x_ext - 2 * 9.0
        t = 9.0 if trial_inside <= 54.0 else 11.0
        setattr(p, "wall_thick_in", t)
        log.step(f"Auto T: trial interior X = {fmt_inches(trial_inside)} -> T = {t:.0f}\"")
    else:
        log.step(f"User T = {t:.0f}\"")

    x_inside = x_ext - 2 * t
    y_inside = y_ext - 2 * t
    n = int(getattr(p, "num_structures", 1)) or 1

    grate_type = str(getattr(p, "grate_type", "Type 24"))
    grate_ded = _GRATE_DEDUCTION.get(grate_type, 24.0)

    h_adj = p.wall_height_ft * 12.0 + 4.0   # for horizontals

    vert_ext = float(getattr(p, "vert_extension_in", 20.0))
    vert_height = vert_ext + 10.0              # Excel: =D6*12+E6+10

    y_bar = y_ext - 6.0
    x_bar = x_ext - 6.0

    gut_dim = round(x_inside + t - (grate_ded + 5.0), 4)  # round to eliminate FP noise
    ra_vert_leg = round(gut_dim * 1.5, 4)      # Dane confirmed: 505 B = gut_dim × 1.5
    # A/B bars: total stock = A-tail(8") + body(y_bar+1.5") + G-tail(8")
    # Dane confirmed (2025-05-10): B = Y-horizontal gut dimension + 1.5"
    ab_bar_len = y_bar + 1.5 + 2 * _AB_TAIL_IN

    # ── Store on p ────────────────────────────────────────────────────────
    setattr(p, "x_ext_in", x_ext)
    setattr(p, "y_ext_in", y_ext)
    setattr(p, "x_inside_in", x_inside)
    setattr(p, "y_inside_in", y_inside)
    setattr(p, "h_adj", h_adj)
    setattr(p, "y_bar", y_bar)
    setattr(p, "x_bar", x_bar)
    setattr(p, "gut_dim", gut_dim)
    setattr(p, "ab_bar_len", ab_bar_len)
    setattr(p, "grate_ded", grate_ded)
    setattr(p, "n_struct", 1)   # rules build PER UNIT; calculator applies n
    setattr(p, "vert_height", vert_height)
    setattr(p, "ra_vert_leg", ra_vert_leg)

    if x_ext > 90.0:   # 7'-6" = 90" — code maximum per Dane Rios
        log.warn(
            f"⚠️ X exterior = {fmt_inches(x_ext)} exceeds 7'-6\" (90\") code maximum — "
            "output generated but verify with project engineer before fabrication"
        )
    if gut_dim <= 0:
        log.warn(f"Gut dimension = {fmt_inches(gut_dim)} <= 0")
    if 0 < gut_dim < 8.0:
        log.warn(f"Gut dimension = {fmt_inches(gut_dim)} < 8\" — tight grate opening, verify bar spacing")

    log.result("GEOMETRY",
        f"X={fmt_inches(x_ext)}, Y={fmt_inches(y_ext)}, T={t:.0f}\", "
        f"H_adj={fmt_inches(h_adj)}, Vert_ext={fmt_inches(vert_ext)}, "
        f"Vert_len={fmt_inches(vert_height)}, Gut={fmt_inches(gut_dim)}")
    return []


def rule_g2top_verticals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """G2 Inlet Top verticals — Vista shop correction (2026-08-16).

    Same pattern Dane's 7-9-26 expanded-top redraft established, one foot size up:
      V1 (inside):     L-bar, A = 10\" tail, B = H_in + 12\"
      V2 (grate side): STRAIGHT, H_in + 12\"  (was an L with a 12\" slab tail)

    Both bodies are H + 1'-0\"; the inside verts always carry the 0'-10\" tail.
    Qty formulas unchanged from Excel.
    """

    gd2     = 2 * p.grate_ded
    h_in    = p.wall_height_ft * 12.0
    tail_in = 10.0
    deduct  = _br("shape_1", "#5")   # 1.5" for single 90° bend

    qty_v1 = math.ceil((p.x_bar * 2 - gd2 + p.y_bar + 6) / 5.0)
    qty_v2 = math.ceil((p.y_bar + gd2 + 4) / 5.0)

    v_body = h_in + 12.0
    v1_len = tail_in + v_body - deduct
    v2_len = v_body

    log.step(
        f"V1: CEIL(({fmt_inches(p.x_bar)}*2 - {gd2:.0f} + {fmt_inches(p.y_bar)} + 6)/5) = {qty_v1}, "
        f"A=10\"(tail)  B=H+12={fmt_inches(v_body)}  len={fmt_inches(v1_len)}"
    )
    log.step(
        f"V2: CEIL(({fmt_inches(p.y_bar)} + {gd2:.0f} + 4)/5) = {qty_v2}, "
        f"straight H+12={fmt_inches(v2_len)}"
    )

    return [
        BarRow(mark="V1", size="#5", qty=qty_v1, length_in=v1_len,
               shape="L", leg_a_in=tail_in, leg_b_in=v_body,
               notes="Inside verts @5oc, 0'-10\" tail",
               source_rule="rule_g2top_verticals"),
        BarRow(mark="V2", size="#5", qty=qty_v2, length_in=v2_len,
               shape="Str",
               notes="Verticals Grate Side @5oc, straight",
               source_rule="rule_g2top_verticals"),
    ]


def rule_g2top_right_angle(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """G2 Inlet Top right angle (mk505) — Vista shop correction (2026-08-16).

    Deck leg  = gut_dim  (same as standard G2 Inlet)
    Vert leg  = H − 2\"  — runs the outside face the full extension height with
                2\" clear at the bottom, so it laps the wall cage the hoops tie
                into (was gut_dim × 1.5, which stopped well short of the cage).
    Qty       = ROUNDUP((Y_ext + 7) / 6 × n, 0)  (has +7 offset, same formula)
    """
    if p.gut_dim <= 0:
        log.step("Right angle bars: skipped (gut_dim <= 0)")
        return []

    h_in     = p.wall_height_ft * 12.0
    deck_leg = p.gut_dim
    vert_leg = h_in - 2.0
    qty = math.ceil((p.y_ext_in + 7.0) / 6.0 * p.n_struct)

    log.step(f"RA1: deck=gut={fmt_inches(deck_leg)}, vert=H−2\"={fmt_inches(vert_leg)}, "
             f"qty=CEIL(({fmt_inches(p.y_ext_in)}+7)/6*{p.n_struct})={qty}")

    return [BarRow(
        mark="RA1", size="#5", qty=qty,
        length_in=deck_leg + vert_leg,
        shape="L", leg_a_in=deck_leg, leg_b_in=vert_leg,
        notes="Outside Right Angle @6oc",
        source_rule="rule_g2top_right_angle",
    )]


# ═══════════════════════════════════════════════════════════════════════════════
# G2 EXPANDED INLET TOP — rules for the vertical extension over G2 Expanded Inlet
#
# Shares rule_g2_horizontals, rule_g2exp_ab_bars, rule_g2exp_hoops with G2
# Expanded Inlet.  Shares rule_g2top_right_angle with G2 Inlet Top.
# ═══════════════════════════════════════════════════════════════════════════════

# ── G2 Expanded Inlet Top: box height that picks the D72G Table C row ────────
# ONE resolver for the engine (rule_g2exptop_geometry) and the drawings
# (web/diagram_gen._diag_expanded_inlet_top), so the Total Height dimensioned
# on the sheet is the very value the wall steel was picked from.
G2EXPTOP_TABLE_C_BREAK_IN = 96.0     # 8'-0": lower row is H_box <= 8'-0"
G2EXPTOP_TABLE_C_LIMIT_IN = 240.0    # 20'-0": top of Table C


def g2exptop_box_height(total_height_ft, wall_height_ft) -> tuple[float, bool]:
    """(H_box in ft, entered) for the G2 Expanded Inlet Top.

    H_box = Total Height (bottom of box to top of grade) when entered;
    blank / 0 falls back to H (top of existing box to top of grade).
    """
    try:
        tot = float(total_height_ft) if total_height_ft not in (None, "") else 0.0
    except (TypeError, ValueError):
        tot = 0.0
    if tot > 0:
        return tot, True
    return float(wall_height_ft), False


def g2exptop_table_c_tall(h_box_ft: float) -> bool:
    """True = D72G Table C upper row (8'-0" < H_box), else lower row."""
    return h_box_ft * 12.0 > G2EXPTOP_TABLE_C_BREAK_IN + 1e-6


def rule_g2exptop_geometry(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """Derive G2 Expanded Inlet Top geometry.

    Same base as rule_g2exp_geometry (Y fixed 5'-0" main / 8'-0" expanded).
    Adds vert_height and ra_vert_leg for the vertical extension bars:
    vert_ext = 20\" (fixed), vert_height = 30\", ra_vert_leg = 18\".
    """
    x_ext = p.x_dim_ft * 12.0

    t = float(getattr(p, "wall_thick_in", 9.0))
    log.step(f"T = {t:.0f}\"")

    y_ext     = getattr(p, "y_dim_ft", 5.0) * 12.0         # user input
    # Y Expanded is no longer an input on the top (Waldo 2026-09-25): every
    # job detailed so far (Ds 13 A, Ds 8 J) has Y_exp == Y, and the old 8'-0"
    # default silently inflated the A-bar, RA1 and hoop counts. The shared
    # rules still read y_exp_ext_in, so it is carried as Y.
    y_exp_ext = y_ext

    x_inside      = x_ext - 2 * t
    y_inside      = y_ext - 2 * t
    y_exp_inside  = y_exp_ext - 2 * t
    n = int(getattr(p, "num_structures", 1)) or 1

    grate_type = str(getattr(p, "grate_type", "Type 24"))
    grate_ded  = _GRATE_DEDUCTION.get(grate_type, 24.0)

    h_adj        = p.wall_height_ft * 12.0 + 4.0
    vert_ext     = 20.0
    vert_height  = vert_ext + 10.0    # 30"
    ra_vert_leg  = vert_ext - 2.0     # 18"

    y_bar = y_ext - 6.0
    x_bar = x_ext - 6.0

    gut_dim          = round(x_inside + t - (grate_ded + 5.0), 4)  # round to eliminate FP noise
    # E = Y_exp_ext/2 − grate_half_width(18") − clearance(5") per Dane Rios,
    # floored to the whole inch (Ds 8 J: 6'-1" → 13 1/2" → Dane's 1'-1").
    notch_dim        = float(math.floor(y_exp_ext / 2.0 - _NOTCH_GRATE_HALF_WIDTH
                                        - _NOTCH_CLEARANCE_IN + 1e-6))
    # T14 C: Dane's Ds 8 J sheet (2026-09-25) reads 0'-10" at T = 10" (the box
    # rule E − 2" would give 11"). Calibrated to T on that one job — flagged.
    notch_c_dim      = t
    # Exterior−4.5" spans, same as rule_g2exp_geometry (the Top's own A/B rule
    # uses x_ext−4.5 directly per the redraft; these keep shared rules consistent)
    ab_bar_len_reg   = y_ext - 4.5 + 2 * _AB_TAIL_IN
    ab_bar_len_notch = x_ext - 4.5 + 2 * _AB_TAIL_IN

    setattr(p, "x_ext_in",         x_ext)
    setattr(p, "y_ext_in",         y_ext)
    setattr(p, "y_exp_ext_in",     y_exp_ext)
    setattr(p, "x_inside_in",      x_inside)
    setattr(p, "y_inside_in",      y_inside)
    setattr(p, "y_exp_inside_in",  y_exp_inside)
    setattr(p, "h_adj",            h_adj)
    setattr(p, "y_bar",            y_bar)
    setattr(p, "x_bar",            x_bar)
    setattr(p, "gut_dim",          gut_dim)
    setattr(p, "notch_dim",        notch_dim)
    setattr(p, "notch_c_dim",      notch_c_dim)
    setattr(p, "ab_bar_len",       ab_bar_len_reg)
    setattr(p, "ab_bar_len_reg",   ab_bar_len_reg)
    setattr(p, "ab_bar_len_notch", ab_bar_len_notch)
    setattr(p, "grate_ded",        grate_ded)
    setattr(p, "n_struct",         1)   # PER UNIT; calculator applies n
    setattr(p, "t_in",             t)
    setattr(p, "vert_height",      vert_height)
    setattr(p, "ra_vert_leg",      ra_vert_leg)
    # Marks the EXPANDED TOP context for the shared rules (horizontals, A/B,
    # hoops): Dane's 7-9-26 redraft (job 1679817 "Ds 13 A ex-g2 top") revised
    # these for the top; the box templates keep their Excel-matched formulas.
    setattr(p, "is_exp_top",       True)

    if gut_dim <= 0:
        log.warn(f"Gut dimension = {fmt_inches(gut_dim)} <= 0")
    if 0 < gut_dim < 8.0:
        log.warn(f"Gut dimension = {fmt_inches(gut_dim)} < 8\" — tight grate opening, verify bar spacing")

    # Wall-reinforcement row from Caltrans D72G Table C (G2), picked by the
    # box height H_box = bottom of box to top of grade (Total Height):
    #   H_box <= 8'-0"          T = 9"   horiz #5 @ 5   vert #5 @ 5
    #   8'-0" < H_box <= 20'-0" T = 11"  horiz #6 @ 4   vert #6 @ 4.5
    # Only the vertical row is applied; the horizontals stay #6 @ 4 top 2 ft /
    # #5 @ 5 below (verified 2026-09-25).
    # Dane's two worked tops sit one in each row: Ds 13 A (#5 @ 5 verts) and
    # Ds 8 J (#6 @ 4.5 verts). Total Height blank -> H is the best we have.
    total_ft = getattr(p, "total_height_ft", None)
    h_box_ft, entered = g2exptop_box_height(total_ft, p.wall_height_ft)
    if entered:
        log.step(f"Total height (box) = {fmt_inches(h_box_ft * 12.0)}")
        if total_ft < p.wall_height_ft:
            log.warn(f"Total height {fmt_inches(total_ft * 12.0)} is less than "
                     f"H {fmt_inches(p.wall_height_ft * 12.0)} — check the inputs")
    else:
        log.warn("Total Height not entered — using H to pick the D72G Table C "
                 "row. Enter the box height so the wall steel is right.")
    tall = g2exptop_table_c_tall(h_box_ft)
    if h_box_ft * 12.0 > G2EXPTOP_TABLE_C_LIMIT_IN + 1e-6:
        log.warn(f"Box height {fmt_inches(h_box_ft * 12.0)} is over D72G Table C's "
                 "20'-0\" limit — verify with the engineer")
    tbl_t = 11.0 if tall else 9.0
    log.step(f"D72G Table C (G2), H_box {'> 8' if tall else '<= 8'}'-0\": "
             + ("T=11\", horiz #6 @ 4, vert #6 @ 4.5" if tall
                else "T=9\", horiz #5 @ 5, vert #5 @ 5"))
    if t < tbl_t:
        log.warn(f"T = {t:.0f}\" is thinner than D72G Table C's {tbl_t:.0f}\" "
                 "for this box height")
    setattr(p, "h_box_ft", h_box_ft)
    setattr(p, "wall_tier_tall", tall)

    log.result("GEOMETRY",
        f"X={fmt_inches(x_ext)} (int {fmt_inches(x_inside)}), "
        f"Y={fmt_inches(y_ext)}, T={t:.0f}\", "
        f"H_adj={fmt_inches(h_adj)}, vert_height={fmt_inches(vert_height)}, "
        f"Gut={fmt_inches(gut_dim)}, Notch={fmt_inches(notch_dim)}")
    return []


def rule_g2exptop_right_angle(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """G2 Expanded Inlet Top outside right angles, two directions.

    Quantities per Dane's 7-9-26 redraft (Ds 13 A); legs per his Ds 8 J
    correction (2026-09-25), which took both down-legs to H − 2\" — the same
    rule as the plain G2 Top (runs the outside face with 2\" clear):

    RA1 (L1, grate direction): deck = gut, vert = H − 2\".
      qty = CEIL((Y_exp_ext + 7)/6) + 2
    RA2 (L2, notch direction): deck = T (0'-10\" at T = 10\", Ds 8 J —
      calibrated on one job, flagged), vert = H − 2\".
      qty = (CEIL((X_ext + 7)/6) + 2) × 2 walls
    """
    if p.gut_dim <= 0:
        log.step("Right angle bars: skipped (gut_dim <= 0)")
        return []
    n = p.n_struct
    h_in = p.wall_height_ft * 12.0
    # Dane 2026-11-25 (A5) wrote "when the height exceeds 1.5 L1 you start
    # using that as the vertical".  Not applied: H - 2" is what all three of
    # his top sheets print (redraft H 4'-0", Ds 8 J H 1'-10", verified 5'-11"),
    # and capping at 1.5 L1 either way breaks one of them.  Open with Dane.
    vert = h_in - 2.0

    ra1_deck = p.gut_dim
    qty_ra1  = (math.ceil((p.y_exp_ext_in + 7.0) / 6.0) + 2) * n

    log.step(f"RA1 (L1): deck=gut={fmt_inches(ra1_deck)}, vert=H−2\"={fmt_inches(vert)}, "
             f"qty=CEIL(({fmt_inches(p.y_exp_ext_in)}+7)/6)+2={qty_ra1}")
    bars = [BarRow(
        mark="RA1", size="#5", qty=qty_ra1, length_in=ra1_deck + vert,
        shape="L", leg_a_in=ra1_deck, leg_b_in=vert,
        notes="Outside right angle L1 @6oc",
        source_rule="rule_g2exptop_right_angle",
    )]

    if p.notch_dim > 0:
        ra2_deck = float(p.t_in)
        qty_ra2 = (math.ceil((p.x_ext_in + 7.0) / 6.0) + 2) * 2 * n
        log.step(f"RA2 (L2): deck=T={fmt_inches(ra2_deck)}, vert=H−2\"={fmt_inches(vert)}, "
                 f"qty=(CEIL(({fmt_inches(p.x_ext_in)}+7)/6)+2)x2={qty_ra2}")
        bars.append(BarRow(
            mark="RA2", size="#5", qty=qty_ra2, length_in=ra2_deck + vert,
            shape="L", leg_a_in=ra2_deck, leg_b_in=vert,
            notes="Outside right angle L2 @6oc",
            source_rule="rule_g2exptop_right_angle",
            review_flag="RA2 deck = T calibrated to Ds 8 J (0'-10\") — verify next size",
        ))
    return bars


def rule_g2exptop_verticals(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """G2 Expanded Inlet Top verticals, by the D72G Table C row
    (see rule_g2exptop_geometry; box height = Total Height).

    H_box <= 8'-0" — #5 @ 5\", Dane's 7-9-26 redraft (Ds 13 A):
      V1 inside: L, 10\" foot + (H + 1'-0\"), qty = (CEIL(X/5) + CEIL(Y/5)) x 2
      V2 grate:  straight H + 6\",            qty = CEIL(Y/5) + 1
      The V1 leg is H + 1'-0\" by the owner's decision of 2026-11-20, from
      Dane's email that day ("2ft 6in tail if height is 1ft 6in"). It departs
      from Ds 13 A, which drew 4'-6\" at H = 4'-0\" (H + 6\"): the two sheets
      do not agree on one rule, so the row stays flagged. He named the inside
      verts only; the grate verts keep H + 6\".
    8'-0" < H_box <= 20'-0" — #6 @ 4.5\", Dane's Ds 8 J (2026-09-25):
      one bar per 4.5\" around the exterior,
      total = (CEIL(X/4.5) + CEIL(Y/4.5)) x 2
      V2 grate:  straight H + 1'-0\", qty = CEIL(X/4.5)
      V1 inside: L, 10\" foot + (H + 1'-0\"), qty = total - V2
      (Ds 8 J: 66 = 50 + 16.) The longer body goes with the #6 bar.
    Each row is calibrated on one job — flagged.
    """
    n     = p.n_struct
    h_in  = p.wall_height_ft * 12.0
    foot  = 10.0

    if getattr(p, "wall_tier_tall", False):
        size, sp, body = "#6", 4.5, h_in + 12.0
        per_x = math.ceil(p.x_ext_in / sp - 1e-9)
        per_y = math.ceil(p.y_ext_in / sp - 1e-9)
        total = (per_x + per_y) * 2
        qty_v2 = per_x * n
        qty_v1 = (total - per_x) * n
        log.step(f"Verts #6 @4.5oc around the perimeter: (CEIL({fmt_inches(p.x_ext_in)}/4.5) + "
                 f"CEIL({fmt_inches(p.y_ext_in)}/4.5))×2 = {total}")
        log.step(f"V2 grate: CEIL({fmt_inches(p.x_ext_in)}/4.5)×{n} = {qty_v2}, "
                 f"straight H+12\"={fmt_inches(body)}")
        log.step(f"V1 inside: {total} − {per_x} = {qty_v1}, "
                 f"L {fmt_inches(foot)} foot + H+12\"={fmt_inches(body)}")
        body_txt = "1'-0\""
        body_v1 = body
        flag = "Table C H>8' verts (Ds 8 J split, grate = CEIL(X/4.5)) — verify next size"
    else:
        size, sp, body = "#5", 5.0, h_in + 6.0
        body_v1 = h_in + 12.0
        # Dane 2026-11-25 (A3): all around except the grate side: the whole
        # perimeter less the 3'-0" grate, @5" on center, plus 2 (5'-8" x 6'-8"
        # -> (296 - 36)/5 + 2 = 54; was (CEIL(X/5)+CEIL(Y/5))x2 = 60).
        perim_v1 = 2.0 * (p.x_ext_in + p.y_exp_ext_in) - 2.0 * _NOTCH_GRATE_HALF_WIDTH
        qty_v1 = (math.ceil(perim_v1 / 5.0 - 1e-9) + 2) * n
        qty_v2 = (math.ceil(p.y_ext_in / 5.0) + 1) * n
        log.step(f"V1 inside #5 @5oc: (2×({fmt_inches(p.x_ext_in)} + "
                 f"{fmt_inches(p.y_exp_ext_in)}) − 3'-0\"(grate))/5 + 2 = {qty_v1 // n}"
                 f"{f' ×{n}' if n > 1 else ''}, "
                 f"L {fmt_inches(foot)} + H+1'-0\"={fmt_inches(body_v1)}")
        log.step(f"V2 grate #5 @5oc: (CEIL({fmt_inches(p.y_ext_in)}/5)+1)×{n} = {qty_v2}, "
                 f"straight H+6\"={fmt_inches(body)}")
        body_txt = "6\""
        flag = ("Table C H<=8' verts (7-9-26 redraft fenceposts) — verify next size; "
                "inside leg H+1'-0\" per Dane 2026-11-20 (his 7-9-26 sheet drew H+6\")")

    sp_txt = f"{sp:g}"
    return [
        BarRow(mark="V1", size=size, qty=qty_v1,
               # Owner 2026-12-08: one 90-degree bend deduction (all four G2s).
               length_in=foot + body_v1 - _br("shape_1", size),
               shape="L", leg_a_in=foot, leg_b_in=body_v1,
               notes=f"Inside verts @{sp_txt}oc, {fmt_inches(foot)} foot",
               source_rule="rule_g2exptop_verticals", review_flag=flag),
        BarRow(mark="V2", size=size, qty=qty_v2, length_in=body,
               shape="Str",
               notes=f"Grate verts @{sp_txt}oc, straight",
               source_rule="rule_g2exptop_verticals", review_flag=flag),
    ]
