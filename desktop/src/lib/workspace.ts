// Classic workspace: the small pieces of logic behind the setup → detailing
// layout. Kept out of App.tsx so they can be tested without a DOM.
//
// Nothing here touches the engine. The barlist, the bend geometry and the
// drawing all arrive from the backend exactly as before; this only decides how
// much of the screen each one gets and what the collapsed input form is
// replaced by.

import type { FormState, FormValue, GenerateResult, InputField } from '../types'
import { fmtInches, parseFtInFeet } from './fmt'

// ── Setup vs detailing ─────────────────────────────────────────────────────
// One rule, and it reuses the readiness the app already has: a generated
// barlist. No second validation pass, so the state can never disagree with
// what is on screen.

export function isDetailing(result: GenerateResult | null | undefined): boolean {
  return !!result && result.bars.length > 0
}

// ── Split divider ──────────────────────────────────────────────────────────
// The drawing keeps the larger share by default, but only just: the barlist is
// sixteen fabrication columns wide and 45% is what stops A-G and the notes from
// needing a sideways scroll on a laptop. The bounds stop either pane from
// collapsing into a strip. A position the user has dragged still wins — this is
// only the starting point, and what double-clicking the divider returns to.

export const SPLIT_DEFAULT = 0.55
export const SPLIT_MIN = 0.35
export const SPLIT_MAX = 0.75
export const SPLIT_STEP = 0.02
export const SPLIT_KEY = 'cnstruct.classicSplit'

export function clampSplit(v: number): number {
  if (!Number.isFinite(v)) return SPLIT_DEFAULT
  return Math.min(SPLIT_MAX, Math.max(SPLIT_MIN, v))
}

/** Restore the session's divider position; falls back to the default. */
export function readSplit(store?: Pick<Storage, 'getItem'>): number {
  try {
    const raw = store?.getItem(SPLIT_KEY)
    if (raw == null) return SPLIT_DEFAULT
    const v = Number(raw)
    return Number.isFinite(v) ? clampSplit(v) : SPLIT_DEFAULT
  } catch {
    return SPLIT_DEFAULT
  }
}

export function writeSplit(v: number, store?: Pick<Storage, 'setItem'>): void {
  try {
    store?.setItem(SPLIT_KEY, String(clampSplit(v)))
  } catch {
    // Private-mode storage refuses writes; the divider still works this session.
  }
}

// ── Collapsed-form summary ─────────────────────────────────────────────────
// What replaces the input panel once a barlist exists. The old version printed
// the schema back at you ("WALL THICKNESS 9"); this reads like the header line
// on a detail sheet ("9" WALL"). Everything below is driven by the template's
// own schema and label conventions, so it works for all 32 templates — there
// are no field names in this file. Where a label gives us nothing to work with
// the fallback is the plain "TERM VALUE", which is never wrong, only verbose.

export interface SummaryChip {
  name: string
  text: string
}

/**
 * The short term a label is really naming.
 *
 * Our labels follow two conventions worth reading:
 *   "X -- Exterior Width (ft)"  the part before the dash is the DRAWING SYMBOL
 *   "Slab Length (ft)  - long side"   a trailing note after the dimension
 * so drop the unit, drop any trailing note, and prefer the symbol when there
 * is one. "D1 - Inlet Diameter (in)" becomes "D1", which is what the drawing
 * itself calls it.
 */
export function compactTerm(label: string): string {
  // The dash comes first: it separates a symbol from its name ("X -- Exterior
  // Width") OR a name from a trailing aside ("Slab Length (ft) - long side"),
  // and either way what we want is on the left.
  let text = label.trim()
  const dash = text.match(/^(.*?)\s*(?:—|--|–)\s*(.+)$/)
  if (dash) {
    const prefix = dash[1].trim()
    // A symbol is short and shouty (X, Y, D1, HB); anything longer is prose.
    if (prefix && prefix.length <= 3 && prefix === prefix.toUpperCase()) return prefix
    text = prefix || dash[2]
  }
  // Then the unit or parenthetical the label ends on: "(ft)", "(in)", "(count)".
  return text.replace(/\s*[([][^)\]]*[)\]]\s*$/, '').replace(/[:\s]+$/, '').trim()
}

/** Kept for the tests and any caller that just wants a tidy label. */
export const shortLabel = compactTerm

const TRUE_VALUES = new Set(['true', '1', 'yes', 'on'])
const FALSE_VALUES = new Set(['false', '0', 'no', 'none', 'off', ''])

function isTruthyFlag(v: unknown): boolean {
  return v === true || (typeof v === 'string' && TRUE_VALUES.has(v.trim().toLowerCase()))
}

/** A yes/no choice is a switch wearing a dropdown; treat it as one. */
function isFlagField(f: InputField): boolean {
  if (f.dtype === 'bool') return true
  if (f.dtype === 'float' && f.min === 0 && f.max === 1) return true
  const ch = f.choices?.map((c) => c.trim().toLowerCase())
  return !!ch && ch.length === 2 && ch.every((c) => TRUE_VALUES.has(c) || FALSE_VALUES.has(c))
}

const UNIT_RE = /[([]\s*(in|ft)\s*[)\]]\s*$/i

const unitOf = (label: string): 'in' | 'ft' | null => {
  // The unit sits at the end of the label ("D1 - Inlet Diameter (in)") unless
  // the label carries a trailing aside ("Slab Length (ft) - long side"), in
  // which case it is at the end of the part before it.
  const m = label.match(UNIT_RE)
    ?? label.replace(/\s*(?:—|--|–)\s*[^—–]*$/, '').trim().match(UNIT_RE)
  return m ? (m[1].toLowerCase() as 'in' | 'ft') : null
}

/**
 * The value with the unit a detailer would write. Feet-inches inputs are
 * normalised through the same parser the derived fields use, so "5.5", "5-6"
 * and `5'-6"` all print as `5'-6"` — the raw form string is whatever was typed.
 */
export function displayValue(f: InputField, raw: FormValue): string {
  const rawText = String(raw).trim()
  if (rawText === '') return ''
  // A template's own wording for a choice wins over anything we would do to it.
  if (f.choice_labels?.[rawText]) return f.choice_labels[rawText]
  // Otherwise a bare choice is often a code the form never had to show
  // ("case_1", "single"). Title-case it — presentation only, same value.
  const text = f.choices ? humanizeCode(rawText) : rawText

  if (f.is_feet_inches) {
    const feet = parseFtInFeet(text)
    return feet == null ? text : fmtInches(feet * 12)
  }
  // Plain numbers get the unit their label names — including the numeric
  // dropdowns (pipe diameters, earth cover, culvert spans), where the bare
  // number is exactly the thing that reads wrong without its mark.
  const num = Number(text)
  if (!Number.isNaN(num)) {
    const unit = unitOf(f.label)
    if (unit === 'in') return `${num}"`
    if (unit === 'ft') return Number.isInteger(num) ? `${num}'` : fmtInches(num * 12)
  }
  return text
}

const singular = (word: string) => word.replace(/ies$/i, 'y').replace(/s$/i, '')

/** "case_1" -> "Case 1", "single" -> "Single". Leaves "#5" and "Type 24" alone. */
function humanizeCode(value: string): string {
  if (!/^[a-z][a-z0-9_]*$/.test(value)) return value
  return value.split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ')
}

// A dropdown parked on "none" is the absence of a feature; it earns no slot in
// a five-item header, and dropping it lets the next real field have one.
const EMPTY_CHOICES = new Set(['none', 'n/a', 'na', '-', '--'])

/** One chip's finished text, or null when the field says nothing worth a slot. */
export function formatChip(f: InputField, raw: FormValue): string | null {
  if (raw === undefined || raw === null) return null

  // A switch that is off is not news; one that is on is, and its own name says
  // everything ("MANHOLE", "SHEAR KEY").
  if (isFlagField(f)) return isTruthyFlag(raw) ? compactTerm(f.label) : null

  const value = displayValue(f, raw)
  if (value === '' || EMPTY_CHOICES.has(value.toLowerCase())) return null
  const term = compactTerm(f.label)
  if (!term) return value

  // "Number of Structures" = 1  ->  "1 STRUCTURE"
  const counted = term.match(/^(?:number|no\.?|count)\s+of\s+(.+)$/i)
  if (counted) {
    const n = Number(value)
    const noun = counted[1].trim()
    return `${value} ${Number.isFinite(n) && Math.abs(n) === 1 ? singular(noun) : noun}`
  }

  // "Wall Thickness" = 9"  ->  `9" WALL`. A thickness is always read off the
  // part it belongs to, and the inch mark already says which measurement it is.
  const thickness = term.match(/^(.+?)\s+thickness$/i)
  if (thickness && unitOf(f.label) === 'in') return `${value} ${thickness[1].trim()}`

  // "Grate Type" = "Type 24"  ->  "TYPE 24". The choice already repeats the
  // term, so printing both stutters.
  const head = term.split(/\s+/).pop()!.toLowerCase()
  if (head.length > 2 && value.toLowerCase().includes(head)) return value

  return `${term} ${value}`
}

/**
 * The compact structure header shown in place of the collapsed form, e.g.
 * `5'-6" x 4'-6"` · `9" WALL` · `TYPE 24` · `1 STRUCTURE`.
 *
 * Primary (non-advanced) fields come first in declaration order, then advanced
 * ones if there is room, so the header leads with what the template itself
 * considers important. Blank values and off switches are skipped: a row of
 * empty slots tells a detailer nothing.
 */
export function summarizeInputs(
  fields: InputField[],
  values: FormState,
  max = 5,
): SummaryChip[] {
  const ordered = [...fields.filter((f) => !f.advanced), ...fields.filter((f) => f.advanced)]
  const out: SummaryChip[] = []
  const used = new Set<string>()

  // A plan is two dimensions, and the labels say so themselves when they carry
  // single-letter drawing symbols ("X -- Exterior Width", "Y -- Exterior
  // Depth"). Collapse that pair into one `5'-6" x 4'-6"` chip — but only when
  // both are actually filled, so a template that derives the second axis just
  // shows the one it was given.
  const axes = ordered.filter((f) =>
    f.is_feet_inches
    && /^[A-Z]$/.test(compactTerm(f.label))
    && displayValue(f, values[f.name] ?? '') !== '')
  if (axes.length === 2) {
    const [a, b] = axes
    out.push({
      name: a.name,
      text: `${displayValue(a, values[a.name])} \u00d7 ${displayValue(b, values[b.name])}`,
    })
    used.add(a.name)
    used.add(b.name)
  }

  for (const f of ordered) {
    if (out.length >= max) break
    if (used.has(f.name)) continue
    const text = formatChip(f, values[f.name])
    if (text) out.push({ name: f.name, text })
  }
  return out
}
