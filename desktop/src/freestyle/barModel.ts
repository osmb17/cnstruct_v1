// Bar Entry: the bar model.
//
// One place for everything a bar's numbers depend on: the bar code, length
// notation, the shapes that are verified, cut length, weight, and the status
// that decides whether a bar may be approved. The editor, the live preview,
// the PDF and the CSV all read the result of evaluateBar(); none of them
// computes a number of its own.
//
// Lengths are whole sixteenths of an inch (integers) from parsing to output,
// so no value on a barlist ever comes from floating-point formatting.

import { STANDARDS_BEND_TYPES } from './standardsBendTypes'

export const SIXTEENTHS_PER_INCH = 16
export const SIXTEENTHS_PER_FOOT = 12 * SIXTEENTHS_PER_INCH
/** Longest bar the shop stocks; CUT plans against the same 60'-0". */
export const STOCK_LENGTH_FT = 60
const STOCK_LENGTH_16 = STOCK_LENGTH_FT * SIXTEENTHS_PER_FOOT

// ── Bar code ────────────────────────────────────────────────────────────────
// PROPOSED convention, not yet confirmed by the shop: "<size>-<grade>", so
// "3-60" is a #3 bar in Grade 60. It is defined only here; change it here.
export const BAR_CODE_CONVENTION = 'size-grade (proposed, pending shop confirmation)'

/** What the shop has confirmed. Both are FALSE until Dane says otherwise; flip
 *  one here (and nowhere else) when he does.
 *
 *  bentCut: Standards cuts bent bars two ways. Of the L and U rows
 *  its templates produce, 62 are "sum of the legs less the shop bend
 *  deduction" and 51 are the plain sum of the legs (see engineRows.test.ts).
 *
 *  Until the shop says which applies to a freehand bar, an L or U bar shows
 *  both lengths, stays flagged and cannot be approved for fabrication. */
export interface ShopRules { bentCut: boolean }
export const SHOP_CONFIRMED: ShopRules = { bentCut: false }

/** Bar codes the shop has confirmed. "3-60" is #3 Grade 60 stock rebar (owner,
 *  2026-11-19). The rest of the code catalog is still pending: any other code
 *  is read the same way (size-grade) and labelled as not yet in the catalog. */
export const CONFIRMED_BAR_CODES: readonly string[] = ['3-60']
export const codeConfirmed = (code: string): boolean => CONFIRMED_BAR_CODES.includes(code.trim().replace(/\s+/g, '').replace(/^#/, ''))
export const GRADES = [40, 60, 75, 80, 100] as const

/** Every bar code as a pick-list entry (owner 2026-11-25: "a list of all the
 *  options, not only expect the customer to know our codes"). Grade 60 first,
 *  the shop's stock grade, then the others; #3 to #11 in each. */
export interface CodeOption { value: string; label: string; confirmed: boolean }
export function barCodeOptions(): CodeOption[] {
  const out: CodeOption[] = []
  for (const grade of [60, ...GRADES.filter((g) => g !== 60)]) {
    for (let size = 3; size <= 11; size++) {
      const value = `${size}-${grade}`
      const confirmed = CONFIRMED_BAR_CODES.includes(value)
      out.push({ value, label: `#${size} bar, Grade ${grade} (${value})${confirmed ? '' : ' · catalog pending'}`, confirmed })
    }
  }
  return out
}

/** Weight in lb/ft. Source: vistadetail/engine/hooks.py BAR_WEIGHT_LB_FT (the
 *  table Classic prints barlists from; ASTM A615 nominal weights). */
export const BAR_WEIGHT_LB_FT: Record<number, number> = {
  3: 0.376, 4: 0.668, 5: 1.043, 6: 1.502, 7: 2.044, 8: 2.67, 9: 3.4, 10: 4.303, 11: 5.313,
}
export const WEIGHT_SOURCE = 'CNSTRUCT shop table (ASTM A615 nominal lb/ft)'

/** Inches deducted from the sum of the legs, in sixteenths. Source:
 *  vistadetail/engine/hooks.py BEND_REDUCTION shape_1 (one 90 degree bend) and
 *  shape_2 (two), the Vista Steel shop table Classic already uses. */
const BEND_DEDUCT_16: Record<1 | 2, Record<number, number>> = {
  1: { 3: 12, 4: 16, 5: 24, 6: 32, 7: 36, 8: 48, 9: 52, 10: 64, 11: 72 },
  2: { 3: 24, 4: 32, 5: 48, 6: 64, 7: 72, 8: 96, 9: 104, 10: 128, 11: 144 },
}

export interface BarCode { size: number; grade: number }
export type Parsed<T> = { ok: true; value: T } | { ok: false; error: string }

export function parseBarCode(text: string): Parsed<BarCode> {
  const t = text.trim()
  if (!t) return { ok: false, error: 'Enter a bar code such as 3-60 (#3, Grade 60).' }
  const m = /^#?(\d{1,2})\s*-\s*(\d{2,3})$/.exec(t)
  if (!m) return { ok: false, error: `"${t}" is not a bar code. Use size-grade, for example 4-60.` }
  const size = Number(m[1]), grade = Number(m[2])
  if (!(size in BAR_WEIGHT_LB_FT)) {
    return { ok: false, error: `#${size} is not set up (sizes available: #3 to #11).` }
  }
  if (!(GRADES as readonly number[]).includes(grade)) {
    return { ok: false, error: `Grade ${grade} is not set up (grades available: ${GRADES.join(', ')}).` }
  }
  return { ok: true, value: { size, grade } }
}

export const barCodeSuggestions = (): string[] =>
  Object.keys(BAR_WEIGHT_LB_FT).map((s) => `${s}-60`)

// ── Lengths ─────────────────────────────────────────────────────────────────
// Accepted: 5-0, 7-6, 0-8.5, 5-6 1/2, 4'-6", 4' 6", 5', 5, 5.6, 1.4 1/2, 6", 8.5", 8 1/2 in.
// A bare number with a dot is FEET.INCHES, the way the detailer types it (Dane
// 2026-12-01: "1.0 that means 1ft ... 1.4 that means 1ft 4in"): 5.6 = 5'-6",
// 12.11 = 12'-11", 1.10 = 1'-10", 1.04 = 1'-4". The digits after the dot are whole
// inches 0 to 11; a fraction may follow after a space (1.4 1/2 = 1'-4 1/2").
// A bare whole number is feet (5 = 5'-0"). Inches alone need " or in.
// Bar Entry only: CUT and Standards keep their own parsers. Everything must
// land on a sixteenth of an inch.
const INCH = String.raw`(\d+(?:\.\d+)?)(?:\s+(\d+)\/(\d+))?|(\d+)\/(\d+)`
export const LENGTH_HELP = '5.6 = 5\'-6", 5-6, 5\'-6", 5 (feet) or 6" (inches)'

function inchesTo16(whole: string | undefined, num: string | undefined, den: string | undefined,
  onlyNum?: string, onlyDen?: string): number | null {
  const frac = (a: string, b: string) => (Number(a) * SIXTEENTHS_PER_INCH) / Number(b)
  if (Number(onlyDen ?? den ?? 1) === 0) return null
  const v = onlyNum !== undefined && onlyDen !== undefined
    ? frac(onlyNum, onlyDen)
    : Number(whole) * SIXTEENTHS_PER_INCH + (num !== undefined && den !== undefined ? frac(num, den) : 0)
  // Number("8.5") * 16 is exact for any value that sits on a sixteenth.
  return Number.isInteger(v) ? v : null
}

export function parseLength(text: string): Parsed<number> {
  const t = text.trim().replace(/[′’]/g, "'").replace(/[″”]/g, '"')
  if (!t) return { ok: false, error: 'Missing.' }
  const off = { ok: false as const, error: `"${t}" is not on a 1/16 inch. Enter it to the nearest sixteenth.` }
  const bad = { ok: false as const, error: `"${t}" is not a length. Use ${LENGTH_HELP}.` }
  let m = new RegExp(String.raw`^(\d+)\s*(?:'\s*-?|-)\s*(?:${INCH})\s*"?$`).exec(t)        // 5-6, 5'-6", 5' 6"
  if (m) {
    const inch = inchesTo16(m[2], m[3], m[4], m[5], m[6])
    if (inch === null) return off
    if (inch >= SIXTEENTHS_PER_FOOT) return { ok: false, error: `"${t}": inches must be under 12 after the feet.` }
    return positive(Number(m[1]) * SIXTEENTHS_PER_FOOT + inch)
  }
  m = /^(\d+)\s*'$/.exec(t)                                                                // 5'
  if (m) return positive(Number(m[1]) * SIXTEENTHS_PER_FOOT)
  m = new RegExp(String.raw`^(?:${INCH})\s*(?:"|in\.?)$`).exec(t)                          // 6", 8.5", 8 1/2 in
  if (m) {
    const inch = inchesTo16(m[1], m[2], m[3], m[4], m[5])
    return inch === null ? off : positive(inch)
  }
  m = /^(\d+)\.(\d+)(?:\s+(\d+)\/(\d+))?$/.exec(t)                                        // 5.6 = 5'-6", 1.4 1/2
  if (m) {
    const inches = Number(m[2])
    if (m[2].length > 2 || inches > 11) {
      return { ok: false, error: `"${t}": inches must be 0 to 11 after the dot (5.6 = 5'-6", 5.11 = 5'-11").` }
    }
    let frac = 0
    if (m[3] !== undefined && m[4] !== undefined) {
      const v = inchesTo16(undefined, undefined, undefined, m[3], m[4])
      if (v === null) return off
      if (v >= SIXTEENTHS_PER_INCH) return { ok: false, error: `"${t}": the fraction after the inches must be under 1 inch (1.4 1/2 = 1'-4 1/2").` }
      frac = v
    }
    return positive(Number(m[1]) * SIXTEENTHS_PER_FOOT + inches * SIXTEENTHS_PER_INCH + frac)
  }
  m = /^(\d+)$/.exec(t)                                                                  // 5 = 5'-0"
  if (m) return positive(Number(m[1]) * SIXTEENTHS_PER_FOOT)
  return bad
}

function positive(v: number): Parsed<number> {
  return v > 0 ? { ok: true, value: v } : { ok: false, error: 'A length must be more than zero.' }
}

function inchText(rem16: number): string {
  const whole = Math.floor(rem16 / SIXTEENTHS_PER_INCH)
  let num = rem16 % SIXTEENTHS_PER_INCH, den = SIXTEENTHS_PER_INCH
  if (num === 0) return String(whole)
  while (num % 2 === 0) { num /= 2; den /= 2 }
  return whole ? `${whole} ${num}/${den}` : `${num}/${den}`
}

/** Shop notation as written on Vista barlists: 5-6, 0-8 1/2. */
export function formatShop(v16: number): string {
  return `${Math.floor(v16 / SIXTEENTHS_PER_FOOT)}-${inchText(v16 % SIXTEENTHS_PER_FOOT)}`
}

/** 5'-6", 0'-8 1/2". */
export function formatFeetInches(v16: number): string {
  return `${Math.floor(v16 / SIXTEENTHS_PER_FOOT)}'-${inchText(v16 % SIXTEENTHS_PER_FOOT)}"`
}

// ── Shapes ──────────────────────────────────────────────────────────────────
/** 'straight', 'L', 'U', 'ring', or a Standards bend type: standardsShapeId(code). */
export type ShapeId = string
export interface DimSpec {
  key: string; label: string; hint: string
  /** May be left blank (Standards types: enter what the detail shows). */
  optional?: boolean
  /** A whole number of turns, not a length (spirals, per the Standards chart). */
  count?: boolean
}
export interface ShapeSpec {
  id: ShapeId
  name: string
  bendType: string | null          // shop bend number printed on the list
  search: string                   // what the bend-type search matches
  dims: DimSpec[]
  bends: 0 | 1 | 2 | null          // 90 degree bends with a verified deduction; null = no verified rule
  verified: boolean
  note: string
  /** A Standards chart type without a Bar Entry rule: cut by hand, never approvable. */
  standards?: boolean
}

// ── Right-angle bend types ──────────────────────────────────────────────────
// An L or U bar prints type 2 or type 17 by its leg lengths. Owner 2026-11-28:
// "L bar is usually a type 2 if it has the leg shorter than 1 foot, one foot and
// above is 17", and the U is the "same thing" (both are right angles). For the U
// this is Standards' rule (bend_types.py TYPE17_MIN_TAIL_IN, Dane 10-23), and a
// U with one tail each side of 1'-0" stays type 2 with a review flag, as there.
// Type 17 has no A and no G column: an L prints B = short leg, C = long leg (D
// blank), a U prints B and D = tails, C = body. Only the labels move: the cut
// length and the weight are the same bar's.
export const TYPE17_MIN_LEG_16 = SIXTEENTHS_PER_FOOT
export const RIGHT_ANGLE_TYPES: readonly string[] = ['2', '17']
export const MIXED_TAILS_REVIEW = 'One tail is under 1\'-0" and the other is 1\'-0" or more: printed as type 2. '
  + 'Type 17 needs both tails 1\'-0" or longer. Confirm the bend type.'

const BASE_SHAPES: Record<'straight' | 'L' | 'U' | 'ring', ShapeSpec> = {
  straight: {
    id: 'straight', name: 'Straight', bendType: null, search: 'straight shear str', bends: 0, verified: true,
    dims: [{ key: 'L', label: 'Length', hint: '5-0' }],
    note: 'Cut length is the entered length.',
  },
  // bendType null: the L and U print 2 or 17, decided by each bar's legs (printedBend).
  L: {
    id: 'L', name: 'L bar (one 90° bend)', bendType: null, search: '2 17 l bar right angle 90', bends: 1, verified: true,
    dims: [{ key: 'A', label: 'A leg', hint: '1-0' }, { key: 'B', label: 'B leg', hint: '4-0' }],
    note: 'Cut length = A + B less the shop deduction for one 90° bend. Legs are out-to-out. '
      + 'Prints type 2 when a leg is under 1\'-0", type 17 when both are 1\'-0" or more (B short leg, C long leg).',
  },
  U: {
    id: 'U', name: 'U bar (two 90° bends)', bendType: null, search: '2 17 u bar hairpin rack brace square', bends: 2, verified: true,
    dims: [{ key: 'A', label: 'A leg', hint: '1-0' }, { key: 'B', label: 'B body', hint: '2-5' },
      { key: 'G', label: 'G leg', hint: '1-0' }],
    note: 'Cut length = A + B + G less the shop deduction for two 90° bends. Legs are out-to-out. '
      + 'Prints type 2 when the legs are under 1\'-0", type 17 when both are 1\'-0" or more (B and D legs, C body).',
  },
  ring: {
    id: 'ring', name: 'Circular hoop (preview only)', bendType: null, search: 'ring hoop circle circular tie', bends: null,
    verified: false,
    dims: [{ key: 'OD', label: 'Outside diameter', hint: '2-6' }, { key: 'LAP', label: 'Lap', hint: '3-0' }],
    note: 'Not a verified shape yet: the drawing is a preview and the cut length must be entered by hand and reviewed.',
  },
}

// Every bend type on the Standards chart (owner 2026-11-28: "all the possible
// bend types we have in Standards"). Types 2 and 17 are the verified L and U
// above, which print one or the other by leg length. The rest have no rule Bar
// Entry has verified, so they work like the hoop: dimensions as the detail shows
// them, the cut length entered by hand, Needs review, never approvable. Nothing
// is calculated the shop has not confirmed.
export const STANDARDS_ID_PREFIX = 'bt-'
export const standardsShapeId = (code: string): ShapeId => `${STANDARDS_ID_PREFIX}${code}`
const STANDARDS_SHAPES: ShapeSpec[] = STANDARDS_BEND_TYPES
  .filter((t) => !RIGHT_ANGLE_TYPES.includes(t.code))
  .map((t) => ({
    id: standardsShapeId(t.code), name: t.name, bendType: t.code, standards: true,
    search: `${t.code} standards chart ${t.dims.join(' ')}`,
    dims: t.dims.map((key) => (t.counts?.includes(key)
      ? { key, label: `${key} (turns)`, hint: '2', optional: true, count: true }
      : { key, label: key, hint: '', optional: true })),
    bends: null, verified: false,
    note: `Standards bend type ${t.code}. Enter the dimensions the detail shows and the cut length by hand: `
      + 'Bar Entry has no verified rule for this type, so it stays Needs review.',
  }))

export const SHAPES: Record<ShapeId, ShapeSpec> = {
  ...BASE_SHAPES,
  ...Object.fromEntries(STANDARDS_SHAPES.map((s) => [s.id, s])),
}
export const SHAPE_ORDER: ShapeId[] = ['straight', 'L', 'U', 'ring', ...STANDARDS_SHAPES.map((s) => s.id)]

/** A shape saved under an id this build does not know (never guessed as another shape). */
const unknownShape = (id: ShapeId): ShapeSpec => ({
  id, name: 'Unknown bend type', bendType: null, search: '', dims: [], bends: null, verified: false,
  note: 'This bend type is not in Bar Entry. Pick one from the list.',
})

/** The shape a bar is evaluated as: shear is straight; a bent bar left on straight starts as a U. */
export function specFor(bar: Pick<Bar, 'operation' | 'shape'> | null): ShapeSpec {
  const id = !bar || bar.operation === 'shear' ? 'straight' : bar.shape === 'straight' ? 'U' : bar.shape
  return SHAPES[id] ?? unknownShape(id)
}

/** How a bend type prints: a chart number as "type 2", a chart designation (T14, S6, SPI) as it is.
 *  Not "T2" for type 2: T2 is its own shape on the Standards chart. */
export function bendTag(code: string | null): string {
  if (!code) return ''
  return /^\d+[A-Z]*$/.test(code) ? `type ${code}` : code
}

const isRightAngle = (spec: ShapeSpec): boolean => spec.id === 'L' || spec.id === 'U'

/** The short label the sheet and the bar table print: "Straight", "U bar type 17", "Type 13", "T14".
 *  Pass the bar's printed type (EvaluatedBar.bendType): an L or U has none of its own. */
export function shapeLabel(spec: ShapeSpec, bendType: string | null = spec.bendType): string {
  const word = spec.id === 'straight' ? 'Straight' : spec.id === 'ring' ? 'Hoop'
    : isRightAngle(spec) ? `${spec.id} bar` : ''
  const s = [word, bendTag(bendType)].filter(Boolean).join(' ') || spec.name
  return s.charAt(0).toUpperCase() + s.slice(1)
}

/** The bend number a pick-list shows for a shape: "2 or 17" for the L and U. */
export const bendChoice = (spec: ShapeSpec): string => (isRightAngle(spec) ? RIGHT_ANGLE_TYPES.join(' or ') : spec.bendType ?? '')

/** Each entered dimension under the chart letter it prints as, in chart order. */
export interface PrintedDim { letter: string; key: string }
export interface PrintedBend { bendType: string | null; dims: PrintedDim[]; mixedTails: boolean }

/** The bend type a bar prints, and its letters. An L or U is type 17 when every
 *  leg is 1'-0" or more and type 2 otherwise; until its legs are entered it has
 *  no type yet. Any other shape prints its own type under its own letters. */
export function printedBend(spec: ShapeSpec, dims16: Record<string, number | null>): PrintedBend {
  const asEntered = spec.dims.map((d) => ({ letter: d.key, key: d.key }))
  if (!isRightAngle(spec)) return { bendType: spec.bendType, dims: asEntered, mixedTails: false }
  const [first, last] = spec.id === 'L' ? ['A', 'B'] : ['A', 'G']
  const a = dims16[first], b = dims16[last]
  if (a == null || b == null) return { bendType: null, dims: asEntered, mixedTails: false }
  if (Math.min(a, b) < TYPE17_MIN_LEG_16) {
    return { bendType: '2', dims: asEntered, mixedTails: spec.id === 'U' && Math.max(a, b) >= TYPE17_MIN_LEG_16 }
  }
  const dims = spec.id === 'L'
    ? (a <= b ? [{ letter: 'B', key: 'A' }, { letter: 'C', key: 'B' }] : [{ letter: 'B', key: 'B' }, { letter: 'C', key: 'A' }])
    : [{ letter: 'B', key: 'A' }, { letter: 'C', key: 'B' }, { letter: 'D', key: 'G' }]
  return { bendType: '17', dims, mixedTails: false }
}

/** A typed bend type -> the shape it picks (Dane 2026-12-01: "enter the bend type number").
 *  Any Standards chart code, any case ("13", "t1", "S6", "spi", "type 11"); L or U for the
 *  right-angle bars; 2 or 17 pick the U bar (both are U shapes on the chart), which then
 *  prints 2 or 17 by its legs; R the circular hoop preview. Blank or anything else: null. */
export function resolveBendType(text: string): ShapeId | null {
  const t = text.trim().toUpperCase().replace(/^TYPE\s*/, '')
  if (!t) return null
  if (t === 'L' || t === 'U') return t
  if (t === 'R') return 'ring'
  if (RIGHT_ANGLE_TYPES.includes(t)) return 'U'
  const hit = STANDARDS_BEND_TYPES.find((b) => b.code.toUpperCase() === t)
  return hit && SHAPES[standardsShapeId(hit.code)] ? standardsShapeId(hit.code) : null
}

/** What the bend type field shows for a shape: the chart code, or L / U / R. */
export function bendCode(id: ShapeId): string {
  if (id === 'L' || id === 'U') return id
  if (id === 'ring') return 'R'
  return SHAPES[id]?.bendType ?? ''
}

export function searchShapes(q: string): ShapeSpec[] {
  const t = q.trim().toLowerCase()
  const all = SHAPE_ORDER.filter((s) => s !== 'straight').map((s) => SHAPES[s])
  return t ? all.filter((s) => `${s.bendType ?? ''} ${s.name} ${s.search}`.toLowerCase().includes(t)) : all
}

// ── Document ────────────────────────────────────────────────────────────────
export interface Bar {
  id: string
  code: string                       // as typed, e.g. "3-60"
  operation: 'shear' | 'bend'
  qty: string                        // as typed
  shape: ShapeId
  dims: Record<string, string>       // as typed, by dimension key
  manualCut: string                  // as typed; used only where no verified rule exists
  structureId: string | null
  unit?: string                      // the fabrication unit this bar belongs to, as the contractor labels it
  description: string
  mark: string
  approved: boolean
  approvedBy?: string
  approvedAt?: string
  proposedBy?: string                // set when another tool proposed this bar; never auto-approved
}
export interface Structure { id: string; name: string }
export interface JobInfo {
  customer: string; job_name: string; job_number: string; ship_to: string
  reference: string; date: string; detailer: string; notes: string
}
/** What the detailer recorded about one fabrication unit. `type` and `dims`
 *  are entered from the contractor's documents (never generated); the approval
 *  stamp belongs to this unit alone. */
export interface UnitInfo { type?: string; dims?: string; approvedBy?: string; approvedAt?: string }
export interface BarlistDoc { schema: 1; job: JobInfo; structures: Structure[]; bars: Bar[]; unitInfo?: Record<string, UnitInfo> }

export type UnitState = 'draft' | 'needs_review' | 'ready' | 'approved'
export const UNIT_STATE_LABEL: Record<UnitState, string> = {
  draft: 'Draft', needs_review: 'Needs review', ready: 'Ready to approve', approved: 'Approved',
}
/** A unit's state comes only from its own bars: approved when every one of
 *  them is approved, ready when every one could be, otherwise held back. */
export function unitState(bars: EvaluatedBar[]): UnitState {
  const listed = bars.filter((e) => e.status !== 'draft')
  if (!listed.length) return 'draft'
  if (listed.every((e) => e.status === 'approved')) return 'approved'
  if (listed.every((e) => canApprove(e))) return 'ready'
  return listed.some((e) => e.status === 'needs_review' || e.status === 'incomplete') ? 'needs_review' : 'draft'
}

export const JOB_REQUIRED: (keyof JobInfo)[] = ['customer', 'job_name', 'job_number', 'ship_to']
export const jobReady = (j: JobInfo): boolean => JOB_REQUIRED.every((k) => j[k].trim() !== '')

let seq = 0
export const newId = (p: string): string => `${p}_${Date.now().toString(36)}${(seq++).toString(36)}`

export function emptyDoc(today: string): BarlistDoc {
  return {
    schema: 1, structures: [], bars: [],
    job: { customer: '', job_name: '', job_number: '', ship_to: '', reference: '', date: today, detailer: '', notes: '' },
  }
}

/** A saved barlist with every job field present. An older or hand-made save can
 *  lack a field (the header code reads them all); a missing one becomes "". */
export function withJobFields(doc: BarlistDoc): BarlistDoc {
  const blank = emptyDoc('').job
  const job = { ...blank, ...(doc.job ?? {}) } as JobInfo
  for (const k of Object.keys(blank) as (keyof JobInfo)[]) if (typeof job[k] !== 'string') job[k] = ''
  return { ...doc, job, structures: doc.structures ?? [], bars: doc.bars ?? [] }
}

export function blankBar(prev?: Bar): Bar {
  return {
    id: newId('bar'), code: prev?.code ?? '', operation: 'shear', qty: '', shape: 'straight', dims: {}, manualCut: '',
    structureId: prev?.structureId ?? null, unit: prev?.unit ?? '', description: '', mark: '', approved: false,
  }
}

// ── Evaluation ──────────────────────────────────────────────────────────────
export type BarStatus = 'draft' | 'incomplete' | 'needs_review' | 'validated' | 'approved'
export const STATUS_LABEL: Record<BarStatus, string> = {
  draft: 'Draft', incomplete: 'Incomplete', needs_review: 'Needs review', validated: 'Validated', approved: 'Approved',
}
export interface Issue { field: string; severity: 'error' | 'review'; message: string }
export interface EvaluatedBar {
  bar: Bar
  spec: ShapeSpec
  size: number | null
  grade: number | null
  qty: number | null
  dims16: Record<string, number | null>     // parsed dimensions; null = missing or invalid
  counts: Record<string, number | null>     // dimensions that are a number of turns (spirals); never lengths
  bendType: string | null                    // the bend type printed; an L or U's comes from its legs
  printed: PrintedDim[]                      // the dimensions as printed: chart letter -> entered key
  cut16: number | null
  cutSource: 'calculated' | 'manual' | null
  deduction16: number | null
  cutPlain16: number | null                  // bent bars: the plain sum of the legs, for comparison
  cutPending: boolean                        // the cut rule for this bar is not confirmed by the shop
  unitWeight: number | null                  // lb/ft
  weightEach: number | null                  // lb, one bar
  weight: number | null                      // lb, the whole entry
  weightFinal: boolean                       // false = estimate from a hand-entered cut length
  issues: Issue[]
  status: BarStatus
}

/** Pounds, rounded half-up to 0.01. Totals add the rounded entry weights, so a
 *  printed total always equals the sum of the printed rows. */
export function roundWeight(lb: number): number {
  return Math.round((lb + Number.EPSILON) * 100) / 100
}

export function isUntouched(b: Bar): boolean {
  return !b.code.trim() && !b.qty.trim() && !b.manualCut.trim() && !b.description.trim()
    && Object.values(b.dims).every((v) => !v.trim())
}

export function evaluateBar(bar: Bar, rules: ShopRules = SHOP_CONFIRMED): EvaluatedBar {
  const spec = specFor(bar)
  const issues: Issue[] = []
  const err = (field: string, message: string) => issues.push({ field, severity: 'error', message })
  const review = (field: string, message: string) => issues.push({ field, severity: 'review', message })
  if (bar.operation === 'bend' && !SHAPES[spec.id]) err('shape', `Bend type "${bar.shape}" is not in Bar Entry. Pick one from the list.`)

  const code = parseBarCode(bar.code)
  if (!code.ok) err('code', code.error)
  const size = code.ok ? code.value.size : null
  const grade = code.ok ? code.value.grade : null

  let qty: number | null = null
  if (!bar.qty.trim()) err('qty', 'Quantity is missing.')
  else if (!/^\d+$/.test(bar.qty.trim()) || Number(bar.qty) <= 0) err('qty', 'Quantity must be a whole number above zero.')
  else qty = Number(bar.qty)

  const dims16: Record<string, number | null> = {}
  const counts: Record<string, number | null> = {}
  for (const d of spec.dims) {
    const raw = (bar.dims[d.key] ?? '').trim()
    if (d.count) {
      // Turns of a spiral: a whole number, never read as feet.
      dims16[d.key] = null
      counts[d.key] = /^\d+$/.test(raw) && Number(raw) > 0 ? Number(raw) : null
      if (raw && counts[d.key] === null) err(`dim.${d.key}`, `${d.label}: "${raw}" is not a whole number of turns.`)
      else if (!raw && !d.optional) err(`dim.${d.key}`, `${d.label}: missing.`)
      continue
    }
    if (!raw && d.optional) { dims16[d.key] = null; continue }
    const p = parseLength(raw)
    dims16[d.key] = p.ok ? p.value : null
    if (!p.ok) err(`dim.${d.key}`, `${d.label}: ${raw ? p.error : 'missing.'}`)
  }
  // A Standards type's letters are all optional, but a bar with none cannot be bent.
  if (spec.standards && spec.dims.length && spec.dims.every((d) => !(bar.dims[d.key] ?? '').trim())) {
    err(`dim.${spec.dims[0].key}`, 'Enter the dimensions the detail shows (at least one).')
  }
  const dimsDone = spec.dims.every((d) => dims16[d.key] !== null)
  const printed = printedBend(spec, dims16)
  if (printed.mixedTails) review('bendType', MIXED_TAILS_REVIEW)

  let cut16: number | null = null
  let cutSource: EvaluatedBar['cutSource'] = null
  let deduction16: number | null = null
  let cutPlain16: number | null = null
  let cutPending = false
  if (spec.bends !== null) {
    if (dimsDone && size !== null) {
      deduction16 = spec.bends === 0 ? 0 : BEND_DEDUCT_16[spec.bends][size]
      const sum = spec.dims.reduce((a, d) => a + (dims16[d.key] as number), 0)
      if (sum - deduction16 <= 0) err('cut', 'These legs are shorter than the bend deduction: check the dimensions.')
      else { cut16 = sum - deduction16; cutSource = 'calculated' }
      // A leg shorter than the bend it starts cannot be made.
      if (spec.bends > 0) {
        cutPlain16 = sum
        if (!rules.bentCut && cut16 !== null) {
          cutPending = true
          review('cut', `Cut length not confirmed: ${formatFeetInches(cut16)} with the bend deduction, ${formatFeetInches(sum)} as the plain sum of the legs. `
            + 'The rule depends on the bend type and the shop\'s bend rules are still pending, so this bar cannot be approved for fabrication yet.')
        }
        const per = BEND_DEDUCT_16[1][size]
        for (const d of spec.dims) {
          if ((dims16[d.key] as number) < per * 2) review(`dim.${d.key}`, `${d.label} is very short for a #${size} bend: confirm it can be bent.`)
        }
      }
    }
  } else {
    // No verified rule: a hand-entered cut length, always subject to review.
    const p = parseLength(bar.manualCut)
    if (p.ok) { cut16 = p.value; cutSource = 'manual' } else {
      err('cut', bar.manualCut.trim() ? `Cut length: ${p.error}` : 'Cut length: enter it by hand (no verified rule for this shape).')
    }
    review('shape', `${spec.name}: geometry and cut length are not verified. It cannot be approved for fabrication.`)
  }

  // A bar longer than shop stock cannot be cut from one piece (CUT says the
  // same: "needs a splice, not a cut"). Owner 2026-11-25: a 500-ft bar was taken.
  if (cut16 !== null && cut16 > STOCK_LENGTH_16) {
    if (spec.dims.some((d) => d.count)) {
      // A spiral is wound from coil, so stock length does not refuse it; the shop confirms.
      review('cut', `${formatFeetInches(cut16)} is longer than ${STOCK_LENGTH_FT}'-0" stock. A spiral is usually wound from coil: confirm with the shop.`)
    } else {
      err('cut', `${formatFeetInches(cut16)} is longer than ${STOCK_LENGTH_FT}'-0" stock. Split it into lapped bars (it needs a splice, not a cut).`)
    }
  }

  const unitWeight = size !== null ? BAR_WEIGHT_LB_FT[size] : null
  let weightEach: number | null = null, weight: number | null = null
  if (cut16 !== null && unitWeight !== null) {
    weightEach = roundWeight((cut16 / SIXTEENTHS_PER_FOOT) * unitWeight)
    if (qty !== null) weight = roundWeight(qty * (cut16 / SIXTEENTHS_PER_FOOT) * unitWeight)
  }

  const hasError = issues.some((i) => i.severity === 'error')
  const hasReview = issues.some((i) => i.severity === 'review')
  const verified = spec.verified && cutSource === 'calculated' && !cutPending
  let status: BarStatus
  if (isUntouched(bar)) status = 'draft'
  else if (hasError) status = 'incomplete'
  else if (!verified || hasReview) status = 'needs_review'
  else status = bar.approved ? 'approved' : 'validated'

  return {
    bar, spec, size, grade, qty, dims16, counts, bendType: printed.bendType, printed: printed.dims,
    cut16, cutSource, deduction16, cutPlain16, cutPending, unitWeight, weightEach, weight,
    weightFinal: verified && !hasError, issues, status,
  }
}

/** "B 1-6  C 4-0": the dimensions as the barlist prints them. A missing one is "?";
 *  an optional letter left blank is left out; spiral turns read "D 2 turns". */
export function printedDimsText(e: EvaluatedBar, sep = '  '): string {
  return e.printed.flatMap(({ letter, key }) => {
    const d = e.spec.dims.find((x) => x.key === key)
    const v = d?.count ? e.counts[key] : e.dims16[key]
    if (v == null) return d?.optional ? [] : [`${letter} ?`]
    return [`${letter} ${d?.count ? `${v} turns` : formatShop(v)}`]
  }).join(sep)
}

/** True only when the bar's numbers are complete, verified and unflagged. */
export const canApprove = (e: EvaluatedBar): boolean => e.status === 'validated' || e.status === 'approved'

// ── Marks ───────────────────────────────────────────────────────────────────
/** What makes two entries the same bar to the bender. */
export function signature(e: EvaluatedBar): string | null {
  if (e.size === null || e.grade === null || e.cut16 === null) return null
  const dims = e.spec.dims.map((d) => `${d.key}=${(d.count ? e.counts[d.key] : e.dims16[d.key]) ?? '?'}`).join(',')
  return `${e.size}|${e.grade}|${e.spec.id}|${dims}|${e.cut16}`
}

/** Shop-style marks: bar size then a running number (401, 402 ... for #4).
 *  Identical bars share a mark; a typed mark is always kept. */
export function suggestMarks(evals: EvaluatedBar[]): Record<string, string> {
  const out: Record<string, string> = {}
  const bySig = new Map<string, string>()
  const used = new Set(evals.map((e) => e.bar.mark.trim()).filter(Boolean))
  const next: Record<number, number> = {}
  for (const e of evals) {
    const sig = signature(e)
    if (!sig || e.size === null) continue
    const typed = e.bar.mark.trim()
    if (typed) { if (!bySig.has(sig)) bySig.set(sig, typed); continue }
    let mark = bySig.get(sig)
    if (!mark) {
      do { next[e.size] = (next[e.size] ?? 0) + 1; mark = `${e.size}${String(next[e.size]).padStart(2, '0')}` } while (used.has(mark))
      used.add(mark); bySig.set(sig, mark)
    }
    out[e.bar.id] = mark
  }
  return out
}

/** A mark used for two different bars: bar ids -> message. */
export function markConflicts(evals: EvaluatedBar[]): Record<string, string> {
  const seen = new Map<string, string | null>()
  const clash = new Set<string>()
  for (const e of evals) {
    const m = e.bar.mark.trim()
    if (!m) continue
    const sig = signature(e)
    if (seen.has(m) && seen.get(m) !== sig) clash.add(m)
    else seen.set(m, sig)
  }
  const out: Record<string, string> = {}
  for (const e of evals) {
    const m = e.bar.mark.trim()
    if (m && clash.has(m)) out[e.bar.id] = `Mark ${m} is used for a different bar elsewhere in this job.`
  }
  return out
}

// ── Totals ──────────────────────────────────────────────────────────────────
export interface Totals {
  final: number                     // validated + approved entries only
  estimated: number                 // hand-entered cut lengths, not in `final`
  pending: number                   // entries with no weight yet
  bySize: Record<string, number>
  byStructure: Record<string, number>
  byGrade: Record<string, number>
  straight: number
  bent: number
}

export function totals(evals: EvaluatedBar[], structures: Structure[]): Totals {
  const t: Totals = { final: 0, estimated: 0, pending: 0, bySize: {}, byStructure: {}, byGrade: {}, straight: 0, bent: 0 }
  const name = (id: string | null) => structures.find((s) => s.id === id)?.name ?? 'Ungrouped'
  const add = (o: Record<string, number>, k: string, v: number) => { o[k] = roundWeight((o[k] ?? 0) + v) }
  for (const e of evals) {
    if (e.status === 'draft') continue
    if (e.weight === null) { t.pending += 1; continue }
    if (!e.weightFinal) { t.estimated = roundWeight(t.estimated + e.weight); continue }
    t.final = roundWeight(t.final + e.weight)
    add(t.bySize, `#${e.size}`, e.weight)
    add(t.byStructure, name(e.bar.structureId), e.weight)
    add(t.byGrade, `Grade ${e.grade}`, e.weight)
    if (e.spec.id === 'straight') t.straight = roundWeight(t.straight + e.weight)
    else t.bent = roundWeight(t.bent + e.weight)
  }
  return t
}

export const formatWeight = (lb: number): string =>
  lb.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
