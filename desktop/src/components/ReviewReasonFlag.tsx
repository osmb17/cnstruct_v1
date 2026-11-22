// The review flag under the selected PRO bar (VistaProgram src/review_reason_view.py).
//
// NeedsReviewReason on a withheld cage row runs 800-3,800 characters, and the
// flag used to show it as one paragraph. GET /rows also serves it split
// (`_review_reason`): `summary`, one line naming the rule that holds the bar,
// and `details`, every clause of the note verbatim and in order, then the
// row's ConflictSummary and the why of each FieldProvenanceJson field. The flag
// shows the line, the estimate (never behind a click) and the rest under a
// closed "Details".
//
// Nothing may be hidden. The split is used only when its first items are
// exactly the clauses of this row's note. An older API, a malformed split or
// one that disagrees with the note shows the whole note, as before.

import type { ProFabrication, ProReviewReason, ProReviewReasonItem } from '../proApi'

type RowRec = Record<string, unknown>

/** How the API joins the clauses of a note (review_reason_view.CLAUSE_SEP). */
const CLAUSE_SEP = ' | '

const KIND_LABEL: Record<string, string> = {
  withholding: 'On hold',
  estimate: 'Estimate',
  open_input: 'Open input',
  company_standard: 'Company standard',
  question: 'Question',
  engine: 'Engine',
  evidence: 'Evidence',
  approval: 'Approved',
  checks: 'Checks',
  note: 'Note',
  conflict: 'Conflict',
  field: 'Field',
}

function kindLabel(kind: string): string {
  return Object.hasOwn(KIND_LABEL, kind) ? KIND_LABEL[kind] : kind
}

function isItem(d: unknown): d is ProReviewReasonItem {
  return !!d && typeof d === 'object'
    && typeof (d as ProReviewReasonItem).kind === 'string'
    && typeof (d as ProReviewReasonItem).text === 'string'
}

/** The served split, or null unless it carries every clause of the row's note. */
function reviewReasonOf(row: RowRec): ProReviewReason | null {
  const v = row._review_reason
  if (!v || typeof v !== 'object') return null
  const { summary, details } = v as { summary?: unknown; details?: unknown }
  if (typeof summary !== 'string' || !summary.trim()) return null
  if (!Array.isArray(details) || !details.every(isItem)) return null
  const clauses = String(row.NeedsReviewReason ?? '').trim()
    .split(CLAUSE_SEP).map((c) => c.trim()).filter(Boolean)
  if (clauses.length === 0 || clauses.some((c, i) => details[i]?.text !== c)) return null
  return { summary, details }
}

/** The engine length of a bar held from fabrication, or '' (GET /rows `_fabrication`). */
function heldEstimate(row: RowRec): string {
  const f = row._fabrication as Partial<ProFabrication> | null | undefined
  if (!f || typeof f !== 'object' || f.status !== 'restricted') return ''
  return typeof f.estimate === 'string' ? f.estimate.trim() : ''
}

/** `note` is the flag text the panel showed before the split (the whole note). */
export function ReviewReasonFlag({ row, note }: { row: RowRec; note: string }) {
  const split = reviewReasonOf(row)
  const estimate = heldEstimate(row)
  return (
    <div className="pro-evidence-flag" data-testid="review-flag">
      <div className="pro-flag-line" data-testid="review-flag-line">⚠ {split ? split.summary : note}</div>
      {estimate && (
        <div className="pro-flag-estimate" data-testid="review-flag-estimate">
          Estimate {estimate}: NOT FOR FABRICATION
        </div>
      )}
      {split && (
        <details className="pro-flag-details" data-testid="review-flag-details">
          <summary>Details ({split.details.length})</summary>
          <ol className="pro-flag-items">
            {split.details.map((d, i) => (
              <li key={i}>
                <span className="pro-flag-kind">{kindLabel(d.kind)}</span>{' '}
                <span className="pro-flag-text">{d.text}</span>
              </li>
            ))}
          </ol>
        </details>
      )}
    </div>
  )
}
