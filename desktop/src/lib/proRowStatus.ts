import type { ProRow } from '../proApi'
import { fmtInches, parseFtInFeet } from './fmt'
import { proCutLength } from './proShape'

// What a PRO barlist row says at a glance: READY (cleared for cutting, with a
// cut length) or HELD, the engine's estimate for a held bar, and one line on
// why it is held. The whole note stays in the row detail (ReviewReasonFlag).
//
// A held estimate is never a cut length: it travels in its own field and the
// table prints it labelled, never in the Length value.

export type ProFabStatus = 'ready' | 'held'

export interface ProRowStatus {
  status: ProFabStatus
  /** The engine length of a held bar, feet-inches ("270'-11\""), or ''. */
  estimate: string
  /** One line on why the bar is held; '' for a ready bar. */
  reason: string
}

function cell(v: unknown): string {
  const s = String(v ?? '').trim()
  return s.toLowerCase() === 'nan' ? '' : s
}

function restricted(row: ProRow): boolean {
  const fab = (row as Record<string, unknown>)._fabrication
  return !!fab && typeof fab === 'object' && (fab as { status?: unknown }).status === 'restricted'
}

/** GET /rows `_fabrication.estimate` of a restricted row, as feet-inches. */
export function proHeldEstimate(row: ProRow): string {
  if (!restricted(row)) return ''
  const raw = cell(((row as Record<string, unknown>)._fabrication as { estimate?: unknown }).estimate)
  if (!raw) return ''
  const ft = parseFtInFeet(raw)
  return ft != null && ft > 0 ? fmtInches(ft * 12) : raw
}

const ESTIMATE_CLAUSE = /^ESTIMATE\s*\/\s*NOT FOR FABRICATION$/i
const TOKEN_PREFIX = /^[a-z][a-z0-9_]*:\s*/          // "ring_lap_unconfirmed: …"
const BARE_TOKEN = /^[a-z][a-z0-9_]*$/                // "missing_or_bad_cut_length"
// The tail every withholding sentence ends with; the status chip already says it.
const WITHHELD_TAIL = /\s*[—–-]+\s*cut length withheld\b.*$/i

function plainClause(clause: string): string {
  let s = clause.trim()
  if (BARE_TOKEN.test(s)) {
    s = s.replace(/_/g, ' ')
    return s.charAt(0).toUpperCase() + s.slice(1)
  }
  s = s.replace(TOKEN_PREFIX, '').replace(WITHHELD_TAIL, '').trim()
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : ''
}

/**
 * One line on why a row is held. The API's own one-line summary
 * (`_review_reason.summary`) when it serves one; otherwise the first clause of
 * NeedsReviewReason that says something, without its rule token.
 */
export function proHoldReason(row: ProRow): string {
  const rr = (row as Record<string, unknown>)._review_reason
  if (rr && typeof rr === 'object') {
    const summary = (rr as { summary?: unknown }).summary
    if (typeof summary === 'string' && summary.trim()) return summary.trim()
  }
  for (const clause of cell(row.NeedsReviewReason).split(' | ')) {
    if (!clause.trim() || ESTIMATE_CLAUSE.test(clause.trim())) continue
    const line = plainClause(clause)
    if (line) return line
  }
  return ''
}

/**
 * READY = not held from fabrication and a cut length that reads as one.
 * Anything else is HELD: a restricted row, or a row with no usable length.
 */
export function proRowStatus(row: ProRow): ProRowStatus {
  const ready = !restricted(row) && proCutLength(row).inches > 0
  if (ready) return { status: 'ready', estimate: '', reason: '' }
  return {
    status: 'held',
    estimate: proHeldEstimate(row),
    reason: proHoldReason(row) || 'No cut length yet',
  }
}
