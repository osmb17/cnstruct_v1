// Evidence-linked review surfaces for PRO (VistaProgram src/row_evidence.py).
//
// Two independent facts are shown side by side and never merged:
//   * machine EVIDENCE status — how well the pipeline located the row on the
//     drawing (confirmed box / approximate page / missing);
//   * human REVIEW status — whether a person confirmed or corrected the row.
// An exact evidence box is not a confirmed row, and a confirmed row with
// missing evidence still says its evidence is missing.

import type { EvidenceLink, EvidenceStatus } from '../lib/evidence'
import type { ProEvidenceAt, ProReviewEvidenceRecord } from '../proApi'

const STATUS_LABEL: Record<EvidenceStatus, string> = {
  confirmed: 'Located on drawing',
  approximate: 'Approximate — page only',
  missing: 'No drawing evidence',
}

type RowRec = Record<string, unknown>

function originals(row: RowRec): { field: string; ai: string; now: string; by: string }[] {
  const o = row._original
  if (!o || typeof o !== 'object') return []
  return Object.entries(o as Record<string, { ai_value?: unknown; by?: unknown }>)
    // System-recalculated values (the derived cut length after a size fix)
    // are listed too, but labelled as the engine's, not the reviewer's.
    .map(([field, v]) => ({
      field, ai: String(v?.ai_value ?? ''), now: String(row[field] ?? ''), by: String(v?.by ?? ''),
    }))
    .filter((x) => x.ai !== x.now)
}

function reviewEvidence(row: RowRec): ProReviewEvidenceRecord | null {
  const r = row._review_evidence
  if (!r || typeof r !== 'object') return null
  const p = (r as { pipeline?: { status?: unknown } }).pipeline
  return p && typeof p.status === 'string' ? (r as ProReviewEvidenceRecord) : null
}

export function EvidenceStatusPanel({ link, row, onGoPage }: {
  link: EvidenceLink | null
  row: RowRec
  onGoPage: (page: number) => void
}) {
  const status: EvidenceStatus = link?.evidence_status ?? 'missing'
  const reason = link?.evidence_reason
    || (link ? '' : 'This row names no drawing page')
  const orig = originals(row)
  const rv = reviewEvidence(row)
  const reviewedBy = String(row._reviewed_by ?? '').trim()
  const reviewedAt = String(row._reviewed_at ?? '').trim()
  const reviewNote = String(row._review_note ?? '').trim()
  return (
    <div className="ev-panel" data-testid="evidence-panel">
      <div className="ev-detail">
        <span className="rv-label">Drawing evidence</span>
        <span className={`ev-chip is-${status}`} data-testid="evidence-status"
          title={link?.evidence_status_source === 'client'
            ? 'Classified in the browser (server did not send evidence status); ambiguity flags are not visible'
            : 'Classified by the extraction pipeline — not a human review'}>
          {STATUS_LABEL[status]}
        </span>
        {reason && <span className="ev-reason">{reason}</span>}
        {status === 'approximate' && link && link.regions.length === 0 && (
          <span className="ev-reason">No box is drawn: page {link.page} is the closest recorded location.</span>
        )}
        {link && link.candidates.length > 0 && (
          <span className="ev-reason">{link.candidates.length} possible location(s) shown dotted — not confirmed.</span>
        )}
      </div>
      {link && link.other_pages.length > 0 && (
        <div className="ev-detail">
          <span className="rv-label">Also recorded on</span>
          {link.other_pages.map((p) => (
            <button key={p} className="btn-source" onClick={() => onGoPage(p)}>Page {p}</button>
          ))}
        </div>
      )}
      {orig.length > 0 && (
        <div className="ev-detail" data-testid="ai-originals">
          <span className="rv-label">AI prediction</span>
          {orig.map((o) => (
            <span key={o.field} className="ev-original mono">
              {o.field}: {o.ai || '—'} → {o.now || '—'}
              {o.by === 'revision' ? ' (customer revision)' : ''}
            </span>
          ))}
        </div>
      )}
      {(reviewedBy || reviewedAt || rv) && (
        <div className="ev-detail" data-testid="review-provenance">
          <span className="rv-label">Review record</span>
          {reviewedBy && <span>by <span className="mono">{reviewedBy}</span></span>}
          {reviewedAt && <span>at {reviewedAt}</span>}
          {rv && <span>evidence then: {STATUS_LABEL[rv.pipeline.status] ?? rv.pipeline.status}</span>}
          {reviewNote && <span>“{reviewNote}”</span>}
        </div>
      )}
    </div>
  )
}

export type LookupState =
  | { state: 'idle' }
  | { state: 'loading'; page: number }
  | { state: 'unsupported' }
  | { state: 'error'; message: string }
  | { state: 'done'; result: ProEvidenceAt }

export function EvidenceLookupResult({ lookup, rowLabel, onSelectRow, onClose }: {
  lookup: LookupState
  rowLabel: (idx: number) => string
  onSelectRow: (idx: number) => void
  onClose: () => void
}) {
  if (lookup.state === 'idle') return null
  const body = (() => {
    switch (lookup.state) {
      case 'loading': return <span>Looking up rows at this point on page {lookup.page}…</span>
      case 'unsupported': return <span>This server does not support drawing → row lookup yet. Click a highlighted box instead.</span>
      case 'error': return <span className="is-error">Lookup failed: {lookup.message}</span>
      case 'done': {
        const { hits, candidates, page_only: pageOnly } = lookup.result
        if (!hits.length && !candidates.length && !pageOnly.length) {
          return <span>No barlist row has recorded evidence here.</span>
        }
        const btn = (i: number) => (
          <button key={i} className="btn-source" onClick={() => onSelectRow(i)}>{rowLabel(i)}</button>
        )
        return (
          <>
            {hits.length > 0 && <span><span className="rv-label">Located here</span> {hits.map((h) => btn(h.row_idx))}</span>}
            {candidates.length > 0 && <span><span className="rv-label">Possibly here (ambiguous)</span> {candidates.map((c) => btn(c.row_idx))}</span>}
            {pageOnly.length > 0 && <span><span className="rv-label">On this page, no box recorded</span> {pageOnly.map(btn)}</span>}
          </>
        )
      }
    }
  })()
  return (
    <div className="ev-detail ev-lookup" role="status" data-testid="evidence-lookup">
      {body}
      <button className="plan-recal" onClick={onClose}>close</button>
    </div>
  )
}
