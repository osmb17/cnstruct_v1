import { useEffect, useRef, useState } from 'react'
import { loadReview } from '../api'
import type { ReviewDetail, ReviewRowIn, ReviewSummary } from '../api'

// The correction log: every review Dane saved (classic engine runs and PRO
// extractions), with the per-bar (was → now) diffs and his explanations. This
// is the reading room for the flywheel — classic entries queue engine-rule
// fixes, PRO entries grade extraction quality.

// Classic review fields and PRO extraction columns, mapped to one label set so
// the diff lines read the same regardless of source.
const FIELD_LABELS: Record<string, string> = {
  mark: 'Mark', size: 'Size', qty: 'Qty', length: 'Length', shape: 'Shape',
  bend: 'Bend #', a: 'A', b: 'B', c: 'C', d: 'D', g: 'G', h: 'H', j: 'J', k: 'K',
  o: 'O', notes: 'Notes',
  BarMark: 'Mark', BarSize: 'Size', Quantity: 'Qty', BendChartType: 'Type',
  DimA: 'A', DimB: 'B', DimC: 'C', DimG: 'G', CutLengthFinal: 'Length',
  Location: 'Location',
}

function label(key: string): string {
  return FIELD_LABELS[key] ?? key
}

function diffLines(r: ReviewRowIn): string[] {
  if (r.status === 'added' && r.corrected) {
    const parts = Object.entries(r.corrected)
      .filter(([, v]) => String(v).trim() !== '')
      .slice(0, 8)
      .map(([k, v]) => `${label(k)} ${v}`)
    return [`new bar: ${parts.join(' · ') || '(blank)'}`]
  }
  if (r.status === 'deleted' && r.original) {
    const parts = ['size', 'qty', 'length']
      .map((k) => r.original![k])
      .filter((v) => v != null && String(v).trim() !== '')
    return [`removed${parts.length ? ` (was ${parts.join(' × ')})` : ''}`]
  }
  if (r.original && r.corrected) {
    const lines = Object.keys(r.corrected)
      .filter((k) => (r.original![k] ?? '') !== (r.corrected![k] ?? ''))
      .map((k) => `${label(k)}: ${r.original![k] || '(blank)'} → ${r.corrected![k] || '(blank)'}`)
    return lines.length ? lines : ['no field change (note only)']
  }
  return []
}

interface Props {
  entries: ReviewSummary[]
  onDelete: (id: number) => void
  onClose: () => void
}

export default function ReviewsPanel({ entries, onDelete, onClose }: Props) {
  const [openId, setOpenId] = useState<number | null>(null)
  const [detail, setDetail] = useState<ReviewDetail | null>(null)
  const [error, setError] = useState<string | null>(null)

  const request = useRef(0)
  const [loading, setLoading] = useState(false)
  useEffect(() => () => { request.current += 1 }, [])

  async function toggle(id: number) {
    // A fresh identity also invalidates requests when collapsing/reopening A.
    const identity = ++request.current
    setError(null)
    setLoading(false)
    if (openId === id) {
      setOpenId(null)
      setDetail(null)
      return
    }
    setOpenId(id)
    setDetail(null)
    setLoading(true)
    try {
      const loaded = await loadReview(id)
      if (identity === request.current) setDetail(loaded)
    } catch (e) {
      if (identity === request.current) setError((e as Error).message)
    } finally {
      if (identity === request.current) setLoading(false)
    }
  }

  return (
    <div className="history-overlay" onClick={onClose}>
      <div className="history-modal" onClick={(e) => e.stopPropagation()}>
        <div className="history-head">
          <h2>Correction Log</h2>
          <button className="history-close" onClick={onClose} aria-label="Close">×</button>
        </div>

        {error && <div className="alert error" role="alert">{error}</div>}

        {entries.length === 0 ? (
          <p className="empty-hint">
            No reviews yet. Generate a barlist and use Review &amp; correct (or edit
            rows in PRO); every correction and its explanation lands here.
          </p>
        ) : (
          <div className="rv-list">
            {entries.map((e) => (
              <div key={e.id} className="rv-entry">
                <button className="rv-row" onClick={() => toggle(e.id)}>
                  <span className={`rv-source rv-source-${e.source}`}>
                    {e.source === 'pro' ? 'PRO' : 'Caltrans Structures'}
                  </span>
                  <span className="rv-template">{e.template || '—'}</span>
                  <span className="rv-meta dim">
                    {[e.project, e.job_number].filter(Boolean).join(' · ') || 'no job info'}
                  </span>
                  <span className="rv-counts">
                    {e.correction_count === 0
                      ? 'verified correct'
                      : `${e.correction_count} correction${e.correction_count === 1 ? '' : 's'}`}
                    {e.row_count ? ` / ${e.row_count} bars` : ''}
                  </span>
                  <span className="rv-date dim">{e.created_at}</span>
                </button>

                {openId === e.id && (
                  <div className="rv-detail">
                    {loading ? (
                      <p className="dim">Loading…</p>
                    ) : detail ? (
                      <>
                        {detail.overall_note && (
                          <p className="rv-overall-note">“{detail.overall_note}”</p>
                        )}
                        {detail.rows.length === 0 && (
                          <p className="dim">No row corrections; the barlist was reviewed and approved as-is.</p>
                        )}
                        {detail.rows.map((r, i) => (
                          <div key={i} className="rv-correction">
                            <span className={`rv-chip rv-chip-${r.status}`}>{r.status}</span>
                            <span className="rv-mark mono">{r.mark || '—'}</span>
                            <span className="rv-diffs">
                              {diffLines(r).map((d, j) => (
                                <span key={j} className="rv-diff mono">{d}</span>
                              ))}
                              {r.note && <span className="rv-note">“{r.note}”</span>}
                            </span>
                          </div>
                        ))}
                        <div className="rv-detail-actions">
                          <button className="btn-del" onClick={() => onDelete(e.id)}>
                            Delete review
                          </button>
                        </div>
                      </>
                    ) : null}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
