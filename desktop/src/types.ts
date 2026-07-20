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
  mark: string
  size: string
  qty: number
  length_in: number
  length: string
  shape: string
  bend_type: string
  shape_uri: string
  bend_num: string
  legs: Record<'a' | 'b' | 'c' | 'd' | 'e' | 'f' | 'g' | 'o' | 'k' | 'j' | 'r', LegValue>
  notes: string
  ref: string
  review_flag: string
  source_rule: string
}

export interface LogLine {
  timestamp: string
  tag: string
  message: string
  detail: string
  source: string
}

export interface GenerateResult {
  template: string
  bars: Bar[]
  total_weight_lb: number
  mark_count: number
  total_bars: number
  warnings: string[]
  log: LogLine[]
}

export type FormValue = string | boolean
export type FormState = Record<string, FormValue>
