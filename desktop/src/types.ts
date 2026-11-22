// Mirrors the JSON shapes returned by the FastAPI backend (api/serializers.py).

export type Dtype = 'float' | 'int' | 'str' | 'bool'

export interface InputField {
  name: string
  dtype: Dtype
  label: string
  min: number | null
  max: number | null
  choices: string[] | null
  choice_labels: Record<string, string> | null
  default: unknown
  hint: string
  group: string
  is_feet_inches: boolean
  advanced?: boolean
}

export interface TemplateSchema {
  name: string
  version: string
  inputs: InputField[]
}

export interface LegValue {
  in: number | null
  fmt: string
}

export interface Bar {
  source_row_id?: string
  trust_state?: 'ENGINE_GENERATED' | 'HUMAN_EDITED' | 'HUMAN_CONFIRMED'
  edit_fields?: Record<string, string>
  mark: string
  size: string
  qty: number
  length_in: number
  length: string
  shape: string
  bend_type: string
  shape_uri: string
  bend_num: string
  // h (Type 16 run, 2026-11-10) is optional: bars saved before it existed lack it
  legs: Record<'a' | 'b' | 'c' | 'd' | 'e' | 'f' | 'g' | 'o' | 'k' | 'j' | 'r', LegValue> & { h?: LegValue }
  notes: string
  ref: string
  review_flag: string
  source_rule: string
  // The rule's own name (V1, HP1, BM1). `mark` is assigned positionally by the
  // engine, so it is not stable; this is what diagram bar tags key on.
  rule_mark?: string
  // PRO only (Classic never sets these): fabrication status at a glance.
  // A held bar's engine length rides in `length_estimate`, never in `length`,
  // so it can never print as a cut length.
  fab_status?: 'ready' | 'held'
  length_estimate?: string
  hold_reason?: string
}

export interface LogLine {
  timestamp: string
  tag: string
  message: string
  detail: string
  source: string
}

export interface GenerateResult {
  source_run_id?: string
  source_input_revision?: string
  source_inputs?: FormState
  engine_version?: string
  template: string
  bars: Bar[]
  total_weight_lb: number
  mark_count: number
  total_bars: number
  warnings: string[]
  log: LogLine[]
}

// ── Cut plan (mirrors api/serializers.py cut_plan_to_dict) ──────────────────
// The shear stacks several 60' bars and cuts them in one stroke, so the unit
// of work is a LOAD (n bars, one shared pattern), not an individual bar.

export interface CutItem {
  length_in: number
  length: string
  cuts: number    // shear strokes at this length (one stroke cuts the whole stack)
  pieces: number  // what those strokes actually yield: cuts x bars in the load
}

export interface CutLoad {
  seq: number
  bars: number
  cuts: string
  cut_items: CutItem[]
  pieces_per_bar: number
  pieces: number
  strokes: number
  drop_in: number
  drop: string
  drop_pct: number
  // Leftover over the remnant threshold is stock, not scrap.
  is_remnant: boolean
}

export interface CutPlanSize {
  size: string
  bars: number
  pieces: number
  lower_bound: number | null
  // True only when the plan reaches a proven floor. A bound that was not
  // reached is not evidence a better plan exists — never show it as a target.
  is_minimal: boolean
  bundle_capacity: number
  known_capacity: boolean
  drop_in: number      // everything left on the bars
  drop: string
  drop_pct: number     // share actually scrapped, remnants excluded
  waste_in: number     // leftover short enough to be scrap
  waste: string
  remnant_in: number   // leftover long enough to return to the rack
  remnant: string
  loads: CutLoad[]
}

export interface CutPlan {
  template?: string
  stock_len_ft: number
  stock_len: string
  kerf_in: number
  total_weight_lb: number
  scrap_weight_lb: number
  remnant_weight_lb: number
  remnant_min_in: number
  total_bars: number
  total_loads: number
  sizes: CutPlanSize[]
  notes: string[]
}

export type FormValue = string | boolean
export type FormState = Record<string, FormValue>
