"""
Core bar list generator.

generate_barlist(template, params_raw, log) → list[BarRow]

Flow:
  1. Validate raw inputs via template
  2. Run each rule function in order
  3. Assign sequential marks (H1, V1, C1…)
  4. Merge identical rows (same mark/size/length/shape)
  5. Evaluate Claude triggers; call AI for edge-case notes
  6. Optionally log run to CorrectionStore
  7. Return ordered BarRow list
"""

from __future__ import annotations

from vistadetail.engine.bend_types import (
    dane_bend_type_review, north_star_bend_review, to_dane_bend_type, type17_missing_letters, validate_bar_row_dims,
)
from vistadetail.engine.claude_assistant import call_claude_for_notes
from vistadetail.engine.gold_overrides import load_gold_override
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.rules import RULE_REGISTRY
from vistadetail.engine.schema import BarRow
from vistadetail.engine.templates.base import BaseTemplate


def generate_barlist(
    template: BaseTemplate,
    params_raw: dict,
    log: ReasoningLogger,
    *,
    call_ai: bool = True,
    store=None,           # optional CorrectionStore instance for Feature A/C logging
) -> list[BarRow]:
    """
    Run the full deterministic pipeline for one template invocation.

    Args:
        template:   loaded template instance
        params_raw: dict of raw user input values (strings / floats from Excel)
        log:        ReasoningLogger instance (writes to Excel or stdout)
        call_ai:    if False, skip the Claude annotation step

    Returns:
        Ordered list of BarRow objects ready for the BarList tab.

    Raises:
        ValueError: if any required input is missing or out of bounds.
    """
    log.section(f"Template: {template.name}  (v{template.version})")
    log.step(f"Inputs received: {list(params_raw.keys())}")

    # Manual output does not waive the template's input contract.
    params = template.parse_and_validate(params_raw)
    log.step("All inputs validated ✓")
    log.blank()

    # ── 0. Gold override check ────────────────────────────────────────────
    gold_bars = load_gold_override(template.name, log)
    if gold_bars is not None:
        # Preserve the manual schedule (including marks/counts); do not merge,
        # renumber or infer per-structure scaling. Apply the existing review
        # gates without changing engineering values.
        _validate_bend_dims(gold_bars, log)
        _validate_stock_length(gold_bars, log)
        total = sum(b.qty for b in gold_bars)
        log.done(f"{len(gold_bars)} mark types, {total} total bars  [GOLD OVERRIDE]")
        if store is not None:
            try:
                store.log_run(template.name, template.version,
                              params.to_dict(), gold_bars)
            except Exception as exc:
                log.warn(f"CorrectionStore.log_run failed (gold override): {exc}")
        return gold_bars

    # A registry defect is a configuration error, not permission to emit a
    # partial schedule. Preflight before running even the first rule.
    missing = [name for name in template.rules if name not in RULE_REGISTRY]
    if missing:
        raise RuntimeError(f"Template {template.name!r} has missing rules: {', '.join(missing)}")

    # ── 2. Run rules ─────────────────────────────────────────────────────
    all_bars: list[BarRow] = []
    for rule_name in template.rules:
        rule_fn = RULE_REGISTRY[rule_name]
        log.section(rule_name)
        result = rule_fn(params, log)
        all_bars.extend(result)
        log.blank()

    # ── 3. Drop empty rows, then merge identical ones ────────────────────
    # A rule that computes its way to zero bars (a zone that does not exist at
    # this geometry) must not put an empty line on the shop's barlist.
    empties = [b for b in all_bars if b.qty <= 0]
    if empties:
        for b in empties:
            log.step(f"Dropped empty row: {b.mark or b.source_rule} qty={b.qty} "
                     f"({b.notes[:60] if b.notes else 'no notes'})")
        all_bars = [b for b in all_bars if b.qty > 0]

    all_bars = _merge_identical(all_bars)

    # ── 3-. Dane's bend types (2026-10-23) ────────────────────────────────
    # Right-angle bars and long-tail U-bars are called type 17 (B, C, D).
    # Relabel only: the bends, cut length and weight are unchanged.
    _apply_dane_bend_types(all_bars, log)

    # ── 3a. Scale to the structure count ─────────────────────────────────
    # Rules build ONE unit. The multiplier is applied here, once, so every
    # template scales identically and a count can never be multiplied INSIDE
    # a ceil() (which rounds the total down: ceil(50/5 x 4) = 41, not 44).
    # Dane, 8-11-26: his 4-unit list came back with 1-unit quantities.
    _apply_structure_count(all_bars, params, log)

    # ── 3b. Template row order, then numeric marks (400-series, S400…) ───
    # Marks are positional, so the order is fixed first. Reordering only
    # permutes the list; a row's contents never change here.
    ordered = template.order_rows(all_bars)
    if sorted(map(id, ordered)) != sorted(map(id, all_bars)):
        raise RuntimeError(f"{template.name}: order_rows must permute the rows, not change them")
    all_bars = list(ordered)
    _apply_numeric_marks(all_bars)

    # ── 3c. Populate Ref column from source_rule lookup ──────────────────
    _apply_refs(all_bars)

    # ── 3d. Bend-dimension gate (deterministic) ──────────────────────────
    # Verify every populated leg column is valid for the bar's bend type per
    # the gold chart in bend_types.py. A dimension in the wrong column is a
    # silent, high-cost shop error — flag it for review rather than ship it.
    _validate_bend_dims(all_bars, log)

    # ── 3e. Mill-stock gate (deterministic) ──────────────────────────────
    # Rebar ships in 60'-0" lengths. A longer bar cannot be fabricated as one
    # piece — it needs a lap splice the template does not yet detail.
    _validate_stock_length(all_bars, log)

    # ── 4. Apply learned adjustments (Feature A) ─────────────────────────
    if store is not None:
        _apply_learned_adjustments(all_bars, template.name, store, log)

    # ── 5. Claude edge-case notes ────────────────────────────────────────
    if call_ai:
        triggers = template.evaluate_triggers(params)
        if triggers:
            log.section("REVIEWER NOTES  (AI-assisted)")
            notes = call_claude_for_notes(
                template.name, params.to_dict(), triggers
            )
            for note in notes:
                log.ai_note(note)
            log.blank()

    # ── 6. Summary ───────────────────────────────────────────────────────
    mark_count = len({b.mark for b in all_bars})
    total_bars = sum(b.qty for b in all_bars)
    log.done(f"{mark_count} mark types, {total_bars} total bars")

    # ── 7. Log run to CorrectionStore (Feature A/C) ──────────────────────
    if store is not None:
        try:
            store.log_run(template.name, template.version, params.to_dict(), all_bars)
        except Exception as exc:
            # Never let logging errors break generation, but surface them.
            log.warn(f"CorrectionStore.log_run failed: {exc}")

    return all_bars


# ---------------------------------------------------------------------------
# Post-processing helpers
# ---------------------------------------------------------------------------

def _apply_structure_count(bars: list[BarRow], params, log: ReasoningLogger) -> int:
    """Multiply every quantity by the template's structure count.

    Rules compute a single unit — the same "per unit qty" column Dane writes
    on his hand barlists — and this scales it to the job. Returns the count
    used so callers/tests can assert on it.
    """
    n = int(getattr(params, "num_structures", 1) or 1)
    if n <= 1:
        return 1
    for bar in bars:
        bar.qty *= n
    log.step(f"Structure count: x{n} units — every quantity scaled from the "
             f"per-unit barlist ({sum(b.qty for b in bars)} bars total)")
    return n


def _apply_learned_adjustments(
    bars: list[BarRow],
    template_name: str,
    store,
    log: ReasoningLogger,
) -> None:
    """
    Feature A: Apply learned qty/length offsets from correction history.

    Adjustments are applied in-place. Each applied change is written to the
    ReasoningLog in pale green so estimators can see exactly what was changed
    and why. Only consistent patterns (same direction, >= 3 corrections) are applied.
    """
    adjustments = store.get_adjustments(template_name)
    if not adjustments:
        return

    bar_map = {b.mark: b for b in bars}
    log.section("LEARNED ADJUSTMENTS")

    for adj in adjustments:
        bar = bar_map.get(adj["mark"])
        if bar is None:
            continue

        if adj["field"] == "qty":
            original = bar.qty
            bar.qty = max(1, bar.qty + int(adj["delta"]))
            log.learned_adj(
                adj["mark"], "qty",
                original, bar.qty,
                adj["count"],
            )

        elif adj["field"] == "length_in":
            from vistadetail.engine.schema import fmt_inches
            original_len = bar.length_in
            bar.length_in = max(1.0, bar.length_in + adj["delta"])
            log.learned_adj(
                adj["mark"], "length",
                fmt_inches(original_len), fmt_inches(bar.length_in),
                adj["count"],
            )

    log.blank()


# ---------------------------------------------------------------------------
# Ref column — maps source_rule → governing ACI 318-19 / Caltrans BDS clause
# ---------------------------------------------------------------------------

_REF_MAP: dict[str, str] = {
    # ── Headwall (D89A / D89B) ────────────────────────────────────────────
    "rule_hw_d_bars":           "Caltrans D89A — top invert transverse bars",
    "rule_hw_trans_footing":    "Caltrans D89A — transverse footing bars",
    "rule_hw_long_invert":      "Caltrans D89A — longitudinal invert bars, 2 layers",
    "rule_hw_long_wall":        "Caltrans D89A — longitudinal wall bars, 2 faces",
    "rule_hw_top_wall":         "Caltrans D89A — top of wall bars",
    "rule_hw_vert_wall":        "Caltrans D89A — vertical wall bars",
    "rule_hw_c_bars":           "Caltrans D89A — C-bar (Type 11)",
    "rule_hw_spreaders":        "Caltrans D89A — wall spreaders",
    "rule_hw_standees":         "Caltrans D89A — mat standees",
    "rule_validate_headwall":   "Caltrans D89A — height validation",
    # ── Inlet – 9in Wall ─────────────────────────────────────────────────
    "rule_horizontal_bars_EF":  "Inlet wall — horizontal bars EF",
    "rule_vertical_bars_EF":    "Inlet wall — vertical bars EF",
    "rule_corner_L_bars":       "Inlet wall — corner L-bars",
    # ── Double Box Culvert (D81) ──────────────────────────────────────────
    "rule_dbc_a_bars":          "Caltrans D81 — a-bars (C-bars, invert DA1 / roof DA2)",
    "rule_dbc_b_bars":          "Caltrans D81 — b-bars (L-bars, outer DB1 / center DB2)",
    "rule_dbc_e_bars":          "Caltrans D81 — e-bars (straight vertical)",
    "rule_dbc_f_bars":          "Caltrans D81 — f-bars (transverse, long)",
    "rule_dbc_h_bars":          "Caltrans D81 — h-bars (horizontal longitudinal)",
    "rule_dbc_i_bars":          "Caltrans D81 — i-bars (longitudinal, roof)",
    # ── Box Culvert (D80) ────────────────────────────────────────────────
    "rule_bc_a_bars":           "Caltrans D80 — a-bars (C-bars, invert/roof)",
    "rule_bc_b_bars":           "Caltrans D80 — b-bars (wall L-bars)",
    "rule_bc_e_bars":           "Caltrans D80 — e-bars (vertical wall)",
    "rule_bc_f_bars":           "Caltrans D80 — f-bars (transverse long)",
    "rule_bc_h_bars":           "Caltrans D80 — h-bars (horizontal long)",
    "rule_bc_i_bars":           "Caltrans D80 — i-bars (invert long)",
    "rule_bc_roof_long_bars":   "Caltrans D80 — roof longitudinal bars",
    "rule_bc_well_spreaders":   "Caltrans D80 — wall spreader bars",
    "rule_bc_hoops":            "Caltrans D80 — barrel hoops",
    "rule_bc_haunch_bars":      "Caltrans D80 — haunch corner bars",
    "rule_bc_notch_bars":       "Caltrans D80 — barrel-end notch bars",
    "rule_bc_validate":         "Caltrans D80 — box culvert validation",
    "rule_dbc_geometry":        "Caltrans D81 — double box geometry",
    "rule_dbc_validate":        "Caltrans D81 — double box validation",
    # ── G-type Inlets (G1–G6, D74/D75) ──────────────────────────────────
    "rule_g1_geometry":         "Caltrans D72B — G1 inlet geometry",
    "rule_g1_bottom_mat":       "Caltrans D72B — G1 inlet bottom mat",
    "rule_g1_wall_bars":        "Caltrans D72B — G1 inlet wall bars",
    "rule_g1_validate":         "Caltrans D72B — G1 inlet validation",
    "rule_g2_inlet_geometry":   "Caltrans D74 — G2 inlet geometry",
    "rule_g3_geometry":         "Caltrans D72B — G3 inlet geometry",
    "rule_g3_bottom_mat":       "Caltrans D72B — G3 inlet bottom mat",
    "rule_g3_wall_bars":        "Caltrans D72B — G3 inlet wall bars",
    "rule_g3_validate":         "Caltrans D72B — G3 inlet validation",
    "rule_g4_geometry":         "Caltrans D74 — G4 inlet geometry",
    "rule_g4_bottom_mat":       "Caltrans D74 — G4 inlet bottom mat",
    "rule_g4_wall_bars":        "Caltrans D74 — G4 inlet wall bars",
    "rule_g4_hoops":            "Caltrans D74 — G4 inlet hoops",
    "rule_g4_top_slab":         "Caltrans D74 — G4 inlet top slab",
    "rule_g4_validate":         "Caltrans D74 — G4 inlet validation",
    "rule_g5_geometry":         "Caltrans D72B — G5 inlet geometry",
    "rule_g5_bottom_mat":       "Caltrans D72B — G5 inlet bottom mat",
    "rule_g5_wall_bars":        "Caltrans D72B — G5 inlet wall bars",
    "rule_g5_validate":         "Caltrans D72B — G5 inlet validation",
    "rule_g6_geometry":         "Caltrans D75 — G6 inlet geometry",
    "rule_g6_bottom_mat":       "Caltrans D75 — G6 inlet bottom mat",
    "rule_g6_wall_bars":        "Caltrans D75 — G6 inlet wall bars",
    "rule_g6_hoops":            "Caltrans D75 — G6 inlet hoops",
    "rule_g6_top_slab":         "Caltrans D75 — G6 inlet top slab",
    "rule_g6_validate":         "Caltrans D75 — G6 inlet validation",
    # ── GT1 / GT2 Grate-Top Gutter Inlets ────────────────────────────────
    "rule_gt1_geometry":        "Caltrans D72D — GT1 inlet geometry",
    "rule_gt1_bottom_mat":      "Caltrans D72D — GT1 inlet bottom mat",
    "rule_gt1_wall_bars":       "Caltrans D72D — GT1 inlet wall bars",
    "rule_gt1_curb":            "Caltrans D72D — GT1 inlet curb bars",
    "rule_gt1_validate":        "Caltrans D72D — GT1 inlet validation",
    "rule_gt2_geometry":        "Caltrans D72D — GT2 inlet geometry",
    "rule_gt2_bottom_mat":      "Caltrans D72D — GT2 inlet bottom mat",
    "rule_gt2_wall_bars":       "Caltrans D72D — GT2 inlet wall bars",
    "rule_gt2_curb":            "Caltrans D72D — GT2 inlet curb bars",
    "rule_gt2_validate":        "Caltrans D72D — GT2 inlet validation",
    "rule_gt3_geometry":        "Caltrans D72D — GT3 inlet geometry",
    "rule_gt3_bottom_mat":      "Caltrans D72D — GT3 inlet bottom mat",
    "rule_gt3_wall_bars":       "Caltrans D72D — GT3 inlet wall bars",
    "rule_gt3_curb":            "Caltrans D72D — GT3 inlet curb bars",
    "rule_gt3_validate":        "Caltrans D72D — GT3 inlet validation",
    # ── GO / GDO Grate-Opening Inlets (D72E) ─────────────────────────────
    "rule_go_geometry":         "Caltrans D72E — GO inlet geometry",
    "rule_go_bottom_mat":       "Caltrans D72E — GO inlet bottom mat",
    "rule_go_verticals":        "Caltrans D72E — GO inlet verticals",
    "rule_go_horizontals":      "Caltrans D72E — GO inlet horizontals",
    "rule_go_validate":         "Caltrans D72E — GO inlet validation",
    "rule_gdo_geometry":        "Caltrans D72E — GDO inlet geometry",
    "rule_gdo_bottom_mat":      "Caltrans D72E — GDO inlet bottom mat",
    "rule_gdo_verticals":       "Caltrans D72E — GDO inlet verticals",
    "rule_gdo_horizontals":     "Caltrans D72E — GDO inlet horizontals",
    "rule_gdo_validate":        "Caltrans D72E — GDO inlet validation",
    # ── OS Opening Inlet (D72A) ──────────────────────────────────────────
    "rule_os_geometry":         "Caltrans D72A — OS inlet geometry",
    "rule_os_bottom_mat":       "Caltrans D72A — OS inlet bottom mat",
    "rule_os_verticals":        "Caltrans D72A — OS inlet verticals",
    "rule_os_horizontals":      "Caltrans D72A — OS inlet horizontals",
    "rule_os_validate":         "Caltrans D72A — OS inlet validation",
    # ── OL / GOL Long Inlets (D72A) ──────────────────────────────────────
    "rule_ol_geometry":         "Caltrans D72A — OL inlet geometry",
    "rule_ol_box_bars":         "Caltrans D72A — OL inlet box bars (Table C)",
    "rule_ol_ext_bars":         "Caltrans D72A — OL inlet extension bars, Note 5",
    "rule_ol_validate":         "Caltrans D72A — OL inlet validation",
    "rule_gol_geometry":        "Caltrans D72A — GOL inlet geometry",
    "rule_gol_box_bars":        "Caltrans D72A — GOL inlet box bars (Table C)",
    "rule_gol_ext_bars":        "Caltrans D72A — GOL inlet extension bars, Note 5",
    "rule_gol_validate":        "Caltrans D72A — GOL inlet validation",
    "rule_ol_pipe_bars":        "Caltrans D72A — OL pipe opening bars + hoops",
    "rule_gol_pipe_bars":       "Caltrans D72A — GOL pipe opening bars + hoops",
    # ── G2 Inlet Top ─────────────────────────────────────────────────────
    "rule_g2top_geometry":      "Caltrans D72B — G2 inlet top geometry",
    "rule_g2top_verticals":     "Caltrans D72B — G2 inlet top vertical bars",
    # ── Validation rules (produce no bars — ref not shown in barlist) ────
    "rule_validate_cage":             "Drilled shaft — cage validation",
    "rule_validate_collar":           "Pipe collar — validation",
    "rule_validate_ct_rw":            "CT retaining wall — validation",
    "rule_validate_dual_slab":        "Dual slab — validation",
    "rule_validate_flat_slab":        "Flat slab — validation",
    "rule_validate_fuel_foundation":  "Fuel foundation — validation",
    "rule_validate_max_spacing_ACI":  "ACI max bar spacing validation",
    "rule_validate_min_cover":        "Min cover validation",
    "rule_validate_pipe_encasement":  "Pipe encasement — validation",
    "rule_validate_sog":              "Slab on grade — validation",
    # ── Junction Structure (D91A/D91B) ────────────────────────────────────
    "rule_junc_a_bars":         "Caltrans D91 — junction A-bars (slab transverse)",
    "rule_junc_b_bars":         "Caltrans D91 — junction B-bars (wall vertical)",
    "rule_junc_e_bars":         "Caltrans D91 — junction E-bars (wall horizontal)",
    "rule_junc_hoops":          "Caltrans D91 — junction hoops",
    "rule_junc_slab_longs":     "Caltrans D91 — junction slab longitudinal bars",
    "rule_junc_wall_horiz":     "Caltrans D91 — junction wall horizontal bars",
    "rule_junc_add_bars":       "Caltrans D91 — junction additional bars",
    # ── Headwall pipe bars ────────────────────────────────────────────────
    "rule_hw_pipe_hoops":       "Caltrans D89A — pipe collar hoops",
    "rule_hw_pipe_opening":     "Caltrans D89A — pipe opening reinforcement",
    # ── CT Retaining Wall ─────────────────────────────────────────────────
    "rule_ct_rw_stem_horiz":    "CT retaining wall — stem horizontal bars",
    "rule_ct_rw_stem_vert":     "CT retaining wall — stem vertical bars",
    "rule_ct_rw_toe_heel":      "CT retaining wall — toe/heel footing bars",
    "rule_ct_rw_dowels":        "CT retaining wall — stem-footing dowels",
    "rule_ct_rw_e_bars":        "CT retaining wall — e-bars",
    "rule_ct_rw_shear_key":     "CT retaining wall — shear key bars",
    # ── Flat Slab ────────────────────────────────────────────────────────
    "rule_slab_long_bars":      "Flat slab — longitudinal mat bars",
    "rule_slab_short_bars":     "Flat slab — transverse mat bars",
    # ── Circular Cage ────────────────────────────────────────────────────
    "rule_cage_verticals":      "Circular cage — longitudinal bars",
    "rule_cage_hoops_standard": "Circular cage — rings",
    "rule_cage_rack_braces":    "Circular cage — rack braces",
    "rule_rect_cage_longs":            "Rect cage — longitudinal bars",
    "rule_rect_cage_ties":             "Rect cage — closed ties",
    "rule_rect_cage_braces":           "Rect cage — rack braces",
    # ── Concrete Pipe Collar ─────────────────────────────────────────────
    "rule_rc_outer_u_bars":      "Rect collar detail — outer U-bars T&B",
    "rule_rc_inner_verticals":   "Rect collar detail — inner-face verticals",
    "rule_rc_inner_horizontals": "Rect collar detail — inner-face horizontals",
    "rule_rc_longitudinals":     "Rect collar detail — longitudinals",
    "rule_collar_long_bars":    "Pipe collar — longitudinal bars",
    "rule_collar_short_bars":   "Pipe collar — transverse bars",
    # ── Slab on Grade ────────────────────────────────────────────────────
    "rule_sog_long_bars":       "Slab on grade — longitudinal mat bars",
    "rule_sog_short_bars":      "Slab on grade — transverse mat bars",
    "rule_sog_edge_bars":       "Slab on grade — thickened edge bars",
    "rule_sog_standees":        "Slab on grade — standees (estimator-supplied)",
    # ── Pipe Encasement ───────────────────────────────────────────────────────
    "rule_encasement_hoops":        "Pipe encasement — hoops",
    "rule_encasement_longitudinals": "Pipe encasement — longitudinal bars",
    # ── Fuel Foundation ───────────────────────────────────────────────────────
    "rule_fuel_bottom_long":        "Fuel foundation — bottom mat longitudinal",
    "rule_fuel_bottom_short":       "Fuel foundation — bottom mat transverse",
    "rule_fuel_top_long":           "Fuel foundation — top mat longitudinal",
    "rule_fuel_top_short":          "Fuel foundation — top mat transverse",
    # ── Dual Slab ─────────────────────────────────────────────────────────────
    "rule_dual_slab_A_long":        "Dual slab A — longitudinal bars",
    "rule_dual_slab_A_short":       "Dual slab A — transverse bars",
    "rule_dual_slab_B_long":        "Dual slab B — longitudinal bars",
    "rule_dual_slab_B_short":       "Dual slab B — transverse bars",
    # ── G2 Inlet (standard) ───────────────────────────────────────────────────
    "rule_g2_geometry":             "Caltrans D72B — G2 inlet geometry",
    "rule_g2_bottom_mat":           "Caltrans D72B — G2 inlet bottom mat",
    "rule_g2_horizontals":          "Caltrans D72B — G2 inlet horizontal wall bars",
    "rule_g2_verticals":            "Caltrans D72B — G2 inlet vertical bars",
    "rule_g2_ab_bars":              "Caltrans D72B — G2 inlet A/B bars",
    "rule_g2_right_angle":          "Caltrans D72B — G2 inlet right-angle bars",
    "rule_g2_hoops":                "Caltrans D72B — G2 inlet hoops (S6)",
    # ── G2 Expanded Inlet ────────────────────────────────────────────────────
    "rule_g2exp_geometry":          "Caltrans D72B — G2 expanded inlet geometry",
    "rule_g2exp_bottom_mat":        "Caltrans D72B — G2 expanded inlet bottom mat",
    "rule_g2exp_horizontals":       "Caltrans D72B — G2 expanded inlet horizontal wall bars",
    "rule_g2exp_verticals":         "Caltrans D72B — G2 expanded inlet vertical bars",
    "rule_g2exp_ab_bars":           "Caltrans D72B — G2 expanded inlet A/B bars",
    "rule_g2exp_right_angle":       "Caltrans D72B — G2 expanded inlet outside verts",
    "rule_g2exp_hoops":             "Caltrans D72B — G2 expanded inlet hoops (S6/T14)",
    "rule_g2exp_pipe_bars":         "Caltrans D72B — G2 expanded inlet pipe-opening bars",
    # ── G2 Expanded Inlet Top ─────────────────────────────────────────────────
    "rule_g2exptop_geometry":       "Caltrans D72B — G2 expanded inlet top geometry",
    "rule_g2exptop_verticals":      "Caltrans D72B — G2 expanded inlet top vertical bars",
    "rule_g2top_right_angle":       "Caltrans D72B — G2 expanded inlet top right-angle bars",
    # ── G2 Inlet Top / G2 Expanded Inlet Top ─────────────────────────────────
    "rule_inlet_top_long_bars":     "Caltrans G2 — inlet top slab long bars",
    "rule_inlet_top_short_bars":    "Caltrans G2 — inlet top slab short bars",
    "rule_validate_inlet_top":      "Caltrans G2 — inlet top slab validation",
    # ── L Headwall ───────────────────────────────────────────────────────────
    "rule_lhw_long_invert":         "Caltrans D89B — L headwall longitudinal footing bar",
    # ── Junction Structure ────────────────────────────────────────────────────
    "rule_validate_junction":         "Caltrans D91 — junction structure validation",
    # ── Unified Wingwall (Types A-E) ──────────────────────────────────────────
    "rule_ww_validate":          "Caltrans D84/D85 — wingwall validation",
    "rule_ww_geometry":          "Caltrans D84/D85 — wingwall geometry",
    "rule_ww_abc_footing_transverse": "Caltrans B3-1A/B/C — footing transverse mat (heel top/bot, toe)",
    "rule_ww_abc_verticals":     "Caltrans B3-1A/B/C — stem verticals (front #5 + c-bar Type 13)",
    "rule_ww_abc_footing_long":  "Caltrans B3-1A/B/C — footing longitudinal #5",
    "rule_ww_abc_distribution":  "Caltrans B3-1A/B/C — wall horizontal distribution (Zone 1/2)",
    "rule_ww_abc_standees":      "Caltrans B3-1A/B/C — footing standees (top-mat chairs)",
    "rule_ww_abc_spreaders":     "Caltrans B3-1A/B/C — wall spreaders (U-bars)",
    "rule_ww_abc_stirrups":      "Caltrans B3-1B/C — footing toe/heel shear stirrups",
    "rule_ww_type_d":            "Caltrans D85 — Type D straight wingwall bars",
    "rule_ww_type_e":            "Caltrans D85 — Type E stepped wingwall (k/L table)",
    "rule_ww_de_common":         "Caltrans D85 — Type D/E hoops, footing mat, cutoff",
}

# Catch stale _REF_MAP keys at import time so they can't silently reappear.
_stale = [k for k in _REF_MAP if k not in RULE_REGISTRY and not k.startswith("rule_validate")]
if _stale:
    raise RuntimeError(
        f"_REF_MAP contains keys missing from RULE_REGISTRY — remove them: {_stale}"
    )


def _apply_numeric_marks(bars: list[BarRow]) -> None:
    """
    Assign sequential numeric marks to all non-straight bars, in list order.

    Bar size drives the hundreds digit: #4 → 400-series, #5 → 500-series, etc.
    Within each size, bars are numbered 0, 1, 2… in the order they appear in
    the barlist (top to bottom as the estimator sees them).

    Straight bars (shape == "Str") take the same series with an "S" prefix and
    their OWN counter per size, the way Waldo's shop sheets call them out
    (2026-09-14: "MK S600 @4oc" / "MK S601 @4oc" beside the bent 600s).

    Examples:
      First #4 bent bar      → mark="400"
      Second #4 bent bar     → mark="401"
      First #5 bent bar      → mark="500"
      First #6 straight bar  → mark="S600"
      Second #6 straight bar → mark="S601"
    """
    counters: dict[tuple[int, bool], int] = {}
    for bar in bars:
        # Keep the rule's own name before it is overwritten. The numeric mark
        # is positional, so it is not a stable key; rule_mark is what the
        # diagram tag layer keys zones on.
        if not bar.rule_mark:
            bar.rule_mark = bar.mark
        try:
            size_num = int(bar.size.lstrip("#"))
        except (ValueError, AttributeError):
            continue   # unrecognised size — leave mark unchanged
        straight = bar.shape == "Str"
        n = counters.get((size_num, straight), 0)
        bar.mark = ("S" if straight else "") + str(size_num * 100 + n)
        counters[(size_num, straight)] = n + 1


def _apply_dane_bend_types(bars: list[BarRow], log: ReasoningLogger) -> int:
    """Relabel right-angle and long-tail U-bars to type 17. Returns the count.

    See ``bend_types.to_dane_bend_type``. Runs before the bend-dimension gate,
    which then checks the new letters against the type 17 chart.
    """
    changed = [b for b in bars if to_dane_bend_type(b)]
    if changed:
        log.step(f"Bend type 17 (Dane 10-23): {len(changed)} row(s) relabelled "
                 f"— {', '.join(b.mark or b.source_rule for b in changed)}")
    # U-bars the relabel leaves alone on purpose get a review reason instead of
    # a guessed type (mixed tails, a second tail written in C). Flag only.
    flagged = []
    relabelled = {id(b) for b in changed}
    for b in bars:
        if id(b) in relabelled:
            continue
        reason = dane_bend_type_review(b)
        if reason and reason not in (b.review_flag or ""):
            b.review_flag = f"{b.review_flag} | {reason}" if b.review_flag else reason
            flagged.append(b)
    if flagged:
        log.warn(f"Bend type 17 (Dane 10-23): {len(flagged)} U-bar row(s) left as typed "
                 f"and flagged for review — {', '.join(b.mark or b.source_rule for b in flagged)}")
    # Bends Dane's 12-06 note leaves open (retaining wall verticals and the
    # like): the row keeps its bend and gets a review reason. Flag only.
    open_q = []
    for b in bars:
        reason = north_star_bend_review(b)
        if reason and reason not in (b.review_flag or ""):
            b.review_flag = f"{b.review_flag} | {reason}" if b.review_flag else reason
            open_q.append(b)
    if open_q:
        log.warn(f"Bend type (Dane 12-06): {len(open_q)} row(s) flagged, bend still "
                 f"open — {', '.join(b.mark or b.source_rule for b in open_q)}")
    return len(changed)


def _apply_refs(bars: list[BarRow]) -> None:
    """
    Populate the ref field on each bar from the centralized _REF_MAP.
    Only sets ref if the bar doesn't already have one (rules may set their own).
    """
    for bar in bars:
        if not bar.ref and bar.source_rule:
            bar.ref = _REF_MAP.get(bar.source_rule, f"See {bar.source_rule}")


def _validate_bend_dims(bars: list[BarRow], log: ReasoningLogger) -> None:
    """
    Deterministic bend-dimension gate.

    For each bar that declares a bend type, verify that every populated leg
    column (A,B,C,D,E,F,G,J,K,O,R) is valid for that bend type per the gold
    chart in ``bend_types.py``.  A value in a column the shape does not have
    means a dimension was written to the wrong slot — exactly the
    "dimension in the wrong column" failure the bend chart exists to prevent.

    Behavior (conservative, per project guardrails):
    - On mismatch: append a review reason to ``bar.review_flag``.  We DO NOT
      clear the offending value — a flagged value an estimator can see beats a
      silently dropped one (a flagged row is better than a confident error).
    - Unknown / blank bend types are not flagged here (the gate only validates
      shapes it has a chart for).  Straight bars carry no bend type and are
      skipped.  Existing review flags are preserved (reasons are appended).
    """
    flagged = 0
    for bar in bars:
        if not str(bar.bend_type or "").strip():
            continue
        populated = {
            "leg_a_in": bar.leg_a_in,
            "leg_b_in": bar.leg_b_in,
            "leg_c_in": bar.leg_c_in,
            "leg_d_in": bar.leg_d_in,
            "leg_e_in": bar.leg_e_in,
            "leg_f_in": bar.leg_f_in,
            "leg_g_in": bar.leg_g_in,
            "leg_o_in": bar.leg_o_in,
            "leg_k_in": bar.leg_k_in,
            "leg_h_in": bar.leg_h_in,
            "leg_j_in": bar.leg_j_in,
            "leg_r_in": bar.leg_r_in,
        }
        warnings = validate_bar_row_dims(bar.bend_type, populated)
        if str(bar.bend_type).strip() == "17":
            warnings += type17_missing_letters(bar.shape, populated)
        if not warnings:
            continue
        reason = "bend-dim mismatch: " + "; ".join(warnings)
        bar.review_flag = (
            f"{bar.review_flag} | {reason}" if bar.review_flag else reason
        )
        flagged += 1

    if flagged:
        log.warn(
            f"Bend-dim gate flagged {flagged} bar(s) with column(s) "
            f"invalid for their bend type"
        )


# Mill stock: rebar is produced in 60'-0" lengths. Anything longer has to be
# spliced. Pipe Encasement already breaks its longitudinals into stock pieces
# with Class B laps (rule_encasement_longitudinals); every other template can
# still emit a single over-length bar, so flag it rather than ship it.
_MAX_STOCK_IN = 60.0 * 12.0


def _validate_stock_length(bars: list[BarRow], log: ReasoningLogger) -> int:
    """Flag any bar longer than one 60'-0" stock length. Returns the count."""
    from vistadetail.engine.schema import fmt_inches

    flagged = 0
    for bar in bars:
        if bar.length_in is None or bar.length_in <= _MAX_STOCK_IN:
            continue
        reason = (f"{fmt_inches(bar.length_in)} exceeds the 60'-0\" mill stock "
                  f"length — needs a lap splice")
        bar.review_flag = (
            f"{bar.review_flag} | {reason}" if bar.review_flag else reason
        )
        flagged += 1

    if flagged:
        log.warn(f"Stock-length gate flagged {flagged} bar(s) over 60'-0\" — "
                 f"these cannot be fabricated as a single piece")
    return flagged


def _merge_identical(bars: list[BarRow]) -> list[BarRow]:
    """
    Merge rows that are truly identical into one row, summing quantities.
    Preserves first-seen row order.

    Two rows are merged only when their mark, size, length, shape, bend type AND
    every stored leg dimension and provenance/review field match. Including the
    bend geometry in the key prevents two differently-bent bars that happen to
    share mark/size/length/shape from being silently folded together (which would
    drop one bar's legs).
    """
    def _leg(v: float | None) -> float | None:
        return round(v, 3) if v is not None else None

    seen: dict[tuple, BarRow] = {}
    for bar in bars:
        key = (
            bar.mark, bar.size, round(bar.length_in, 3), bar.shape, bar.bend_type,
            _leg(bar.leg_a_in), _leg(bar.leg_b_in), _leg(bar.leg_c_in),
            _leg(bar.leg_d_in), _leg(bar.leg_g_in),
            _leg(bar.leg_j_in), _leg(bar.leg_k_in), _leg(bar.leg_o_in),
            _leg(bar.leg_e_in), _leg(bar.leg_f_in), _leg(bar.leg_r_in), _leg(bar.leg_h_in),
            bar.source_rule, bar.rule_mark, bar.ref, bar.notes, bar.review_flag,
        )
        if key in seen:
            seen[key].qty += bar.qty
        else:
            seen[key] = bar
    return list(seen.values())


def barlist_to_rows(bars: list[BarRow]) -> list[list]:
    """
    Convert BarRow list to flat list-of-lists for writing to Excel.
    Header row is index 0.
    """
    header = ["Mark", "Size", "Qty", "Length", "Shape", "Bend #",
              "A", "B", "C", "D", "G", "J", "K", "O", "Notes", "Ref", "Review Flag"]
    rows = [header] + [b.to_row() for b in bars]
    return rows


def barlist_total_weight_lb(bars: list[BarRow]) -> float:
    """Compute total rebar weight in lbs for the generated bar list."""
    from vistadetail.engine.hooks import BAR_WEIGHT_LB_FT
    total = 0.0
    for b in bars:
        weight_per_ft = BAR_WEIGHT_LB_FT.get(b.size, 0.0)
        total += weight_per_ft * (b.length_in / 12.0) * b.qty
    return round(total, 1)
