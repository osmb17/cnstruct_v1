// Turns the engine's review text into something a detailer can read.
//
// The backend writes one long string per flag: segments joined with " | ",
// each opening with a code ("company_standard:", "unverified_dimension:",
// "ESTIMATE / NOT FOR FABRICATION:") and a body of "; "-separated steps with
// provenance in parentheses ("(DRAWING)", "(ENGINE_ASSUMPTION: ...)").
// This module only re-lays that text out: short titled blocks, one step per
// line, provenance as small tags. It never drops a fact: anything it does not
// recognise is shown as written, and the caller keeps the full original text
// one click away.

export type TagKind = 'drawing' | 'worked' | 'assumed'
export interface Tag { tag: TagKind; text: string }
export type Piece = string | Tag
export type Line = Piece[]

/** held: blocks the cut · estimate: a number not for the shop · open: the drawing
 *  does not settle it · assumed: a shop default filled in · engine: developer notes */
export type Tone = 'held' | 'estimate' | 'open' | 'assumed' | 'note' | 'engine'

export interface ReasonBlock {
  title: string
  tone: Tone
  lines: Line[]
  /** What releases it, when the engine says ("Cut length withheld until ..."). */
  need?: string
}

export interface ReadableReason {
  /** Bare flag codes, worded for people ("No cut length yet"). */
  codes: string[]
  blocks: ReasonBlock[]
}

const FIELD: Record<string, string> = {
  top_clear_in: 'top clearance',
  bot_clear_in: 'bottom clearance',
  cover_in: 'cover',
  tie_ear_in: 'tie hook ears',
  tie_bend_type: 'tie bend type',
  brace_count: 'brace count',
  brace_type: 'brace shape',
  brace_leg_in: 'brace leg',
  spiral_end_turns: 'finishing turns',
  footing_bottom_below_grade_in: 'footing bottom below grade',
  cage_depth_ft: 'cage depth',
  hole_diameter_ft: 'hole diameter',
}

const CODE: Record<string, string> = {
  missing_or_bad_cut_length: 'No cut length yet',
  missing_or_bad_structure_dims: 'Structure size incomplete',
  zero_length: 'Length is zero',
  unverified_dimension: 'Dimension not confirmed',
  engine_row_evidence_unavailable: 'No drawing box for this row',
  shop_default_not_on_drawing: 'Shop default used',
}

const KIND: Record<string, { title: string; tone: Tone; byField?: boolean }> = {
  unverified_dimension: { title: 'A dimension is not confirmed', tone: 'held' },
  'estimate / not for fabrication': { title: 'Estimate only, not for fabrication', tone: 'estimate' },
  unresolved: { title: 'Not settled by the drawing', tone: 'open', byField: true },
  company_standard: { title: 'Shop standards filled in', tone: 'assumed', byField: true },
  shop_default_not_on_drawing: { title: 'Shop default, not on the drawing', tone: 'held' },
  engine: { title: 'Engine notes', tone: 'engine' },
}

const TONE_ORDER: Tone[] = ['held', 'estimate', 'open', 'assumed', 'note', 'engine']

const SNAKE = /^[a-z][a-z0-9]*(?:_[a-z0-9]+)+$/
const SNAKE_IN_TEXT = /\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b/g

function sentence(s: string): string {
  const t = s.trim().replace(/[.;,]\s*$/, '')
  return t ? t[0].toUpperCase() + t.slice(1) : t
}

/** "top_clear_in" -> "top clearance"; unknown names lose units and underscores. */
export function humanField(name: string): string {
  return FIELD[name] ?? name.replace(/_(in|ft)$/, '').replace(/_/g, ' ')
}

/** "missing_or_bad_cut_length" -> "No cut length yet". */
export function humanCode(code: string): string {
  return CODE[code] ?? sentence(code.replace(/_/g, ' '))
}

/** "CAGE_LENGTH_WITHHELD" -> "Cage length withheld". */
export function humanStatus(code: string): string {
  const special: Record<string, string> = {
    CAGE_RECTANGULAR: 'Rectangular cage',
    CAGE_CIRCULAR: 'Circular cage',
    CAGE_DRILLED_PIER: 'Drilled pier cage',
  }
  if (special[code]) return special[code]
  return /^[A-Z0-9_]+$/.test(code) ? sentence(code.toLowerCase().replace(/_/g, ' ')) : code
}

/** Split at `sep` only outside parentheses, so a cited source like
 *  "(24" Min. to the footing bottom; ...)" stays on its line. */
function splitTop(text: string, sep: RegExp): string[] {
  const sticky = new RegExp(sep.source.replace(/^\^/, ''), 'y')
  const out: string[] = []
  let depth = 0
  let start = 0
  for (let i = 0; i < text.length; i++) {
    const c = text[i]
    if (c === '(') depth++
    else if (c === ')') depth = Math.max(0, depth - 1)
    else if (depth === 0) {
      sticky.lastIndex = i
      const m = sticky.exec(text)
      if (m) {
        out.push(text.slice(start, i))
        i += m[0].length - 1
        start = i + 1
      }
    }
  }
  out.push(text.slice(start))
  return out.map((s) => s.trim()).filter(Boolean)
}

/** Remove " is derived from printed parts (...)" — it repeats the steps already listed. */
function dropPrintedParts(text: string): string {
  const at = text.indexOf(' is derived from printed parts (')
  if (at < 0) return text
  let depth = 0
  for (let i = at + ' is derived from printed parts '.length; i < text.length; i++) {
    if (text[i] === '(') depth++
    else if (text[i] === ')' && --depth === 0) return text.slice(0, at) + text.slice(i + 1)
  }
  return text
}

const PROVENANCE = /\((DRAWING|DERIVED|ENGINE_ASSUMPTION(?::\s*([^)]*))?)\)/g

/** One line of text with its provenance markers lifted out as tags, in place. */
export function pieces(text: string): Line {
  const t = text.replace(SNAKE_IN_TEXT, (m) => humanField(m))
  const out: Line = []
  let last = 0
  for (const m of t.matchAll(PROVENANCE)) {
    const before = t.slice(last, m.index).replace(/\s+$/, '')
    if (before) out.push(before)
    const tag: Tag = m[1] === 'DRAWING' ? { tag: 'drawing', text: 'drawing' }
      : m[1] === 'DERIVED' ? { tag: 'worked', text: 'worked out' }
      : { tag: 'assumed', text: m[2] ? `assumed: ${m[2].trim()}` : 'assumed' }
    out.push(tag)
    last = (m.index ?? 0) + m[0].length
  }
  const rest = t.slice(last).replace(/[.;]\s*$/, '')
  if (rest.trim()) out.push(out.length ? rest : rest.trim())
  if (typeof out[0] === 'string') out[0] = sentence(out[0])
  return out
}

/** Trailing "— cut length withheld until ..." becomes the block's "what releases it". */
function takeNeed(body: string): { body: string; need?: string } {
  const m = /\s+—\s+([^—]*\bwithheld until\b[^—]*)$/.exec(body)
  if (!m) return { body }
  // Only the first sentence is the condition; anything after it stays a line.
  const [first, ...more] = splitTop(m[1], /^\.\s+(?=[A-Z])/)
  return { body: [body.slice(0, m.index), ...more].join('; '), need: sentence(first) }
}

function linesOf(body: string): Line[] {
  const seen = new Set<string>()
  const out: Line[] = []
  for (const step of splitTop(dropPrintedParts(body), /^;\s+/)) {
    for (const s of splitTop(step, /^\.\s+(?=[A-Z])/)) {
      const key = s.toLowerCase().replace(/[.\s]+$/, '')
      if (!key || seen.has(key)) continue
      seen.add(key)
      out.push(pieces(s))
    }
  }
  return out
}

/** Read one flag or reason string into blocks. Never throws; plain text comes back as one note. */
export function readableReason(text: string): ReadableReason {
  const codes: string[] = []
  const blocks: ReasonBlock[] = []
  const add = (b: ReasonBlock) => {
    const same = blocks.find((x) => x.title === b.title)
    if (!same) { blocks.push(b); return }
    same.lines.push(...b.lines)
    same.need ??= b.need
  }

  for (let seg of splitTop(text.replace(/^\s*⚠\s*/, ''), /^\s+\|\s+/)) {
    // A code glued to the end of a segment ("... a shop default engine_row_evidence_unavailable").
    const tail = /\s+([a-z][a-z0-9]*(?:_[a-z0-9]+){2,})\s*$/.exec(seg)
    if (tail) { codes.push(tail[1]); seg = seg.slice(0, tail.index) }

    const lab = /^([A-Za-z][A-Za-z0-9_ /]{0,200}?):\s+/.exec(seg)
    const words = lab ? lab[1].trim().split(/\s+/) : []
    if (!lab || words.length > 8) {
      // Bare codes with nothing after them ("zero_length missing_or_bad_cut_length").
      const toks = seg.trim().split(/\s+/)
      if (toks.every((w) => SNAKE.test(w))) { codes.push(...toks); continue }
      add({ title: 'Note', tone: 'note', lines: linesOf(seg) })
      continue
    }

    let kindKey = lab[1].trim()
    if (words.length > 1 && words.every((w) => SNAKE.test(w))) {
      // "missing_or_bad_cut_length zero_length unverified_dimension:" — the last code names the body.
      codes.push(...words.slice(0, -1))
      kindKey = words[words.length - 1]
    }
    const kind = KIND[kindKey.toLowerCase()] ?? {
      title: SNAKE.test(kindKey) ? humanCode(kindKey)
        : kindKey === kindKey.toUpperCase() ? sentence(kindKey.toLowerCase()) : sentence(kindKey),
      tone: 'held' as Tone,
    }
    const { body, need } = takeNeed(seg.slice(lab[0].length))

    if (kind.byField) {
      // "top_clear_in — top clear to longs not stated; engine default 3"" -> "Top clearance: not stated, ..."
      const f = /^([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\s+—\s+/.exec(body)
      if (f) {
        const rest = splitTop(body.slice(f[0].length), /^;\s+/).join(' · ')
        const said = pieces(rest)
        if (typeof said[0] === 'string') said[0] = said[0][0].toLowerCase() + said[0].slice(1)
        add({ title: kind.title, tone: kind.tone, need, lines: [[`${sentence(humanField(f[1]))} — `, ...said]] })
        continue
      }
    }
    add({ title: kind.title, tone: kind.tone, need, lines: linesOf(body) })
  }

  blocks.sort((a, b) => TONE_ORDER.indexOf(a.tone) - TONE_ORDER.indexOf(b.tone))
  return { codes: Array.from(new Set(codes)).map(humanCode), blocks }
}
