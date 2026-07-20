import { useEffect, useMemo, useState } from 'react'
import {
  listFeedback, triageFeedback, rebuildFeedbackCorpus, isProUnreachable,
} from '../proApi'
import type { FeedbackCorrection, JobFeedback, TriageStatus } from '../proApi'
import ProUnavailable from './ProUnavailable'

// Weekly customer-feedback review — the bank the team triages at the end of
// the week. Every customer edit shows up here (not just gold-flagged ones),
// grouped by job, with each job's overall "didn't feel good about this"
// sentiment on top. Per edit, the team picks an outcome:
//   Gold      → teach the retrieval memory (the one outcome that trains)
//   Bug       → flags an engine/product issue to fix
//   Dismiss   → no action (noise / customer was mistaken)
//   Reset     → back to untriaged
// Then Rebuild pushes the gold-triaged edits into the corpus.

const FIELD_LABELS: Record<string, string> = {
  BarMark: 'Mark', BarSize: 'Size', Quantity: 'Qty', BendChartType: 'Type',
  DimA: 'A', DimB: 'B', DimC: 'C', DimG: 'G', CutLengthFinal: 'Length',
  Location: 'Location',
}

type Filter = TriageStatus | 'all'

// Correction identity — mirrors the (job_id, row_idx, field) UNIQUE key server-side.
function keyOf(c: FeedbackCorrection): string {
  return `${c.job_id}:${c.row_idx}:${c.field}`
}

function cellOr(v: string | null, fallback = '(blank)'): string {
  const s = String(v ?? '').trim()
  return s === '' || s.toLowerCase() === 'nan' ? fallback : s
}

interface Props {
  onClose: () => void
}

export default function FeedbackReview({ onClose }: Props) {
  const [corrections, setCorrections] = useState<FeedbackCorrection[] | null>(null)
  const [jobFeedback, setJobFeedback] = useState<JobFeedback[]>([])
  const [filter, setFilter] = useState<Filter>('pending')
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // The Pro backend was fetched but never answered (down, or blocked by the
  // https→http-localhost rule). Kept separate from `error` so the panel can
  // explain it rather than show a bare "Load failed" over empty (0) counts.
  const [unreachable, setUnreachable] = useState(false)
  const [rebuildMsg, setRebuildMsg] = useState<string | null>(null)

  async function refresh() {
    setError(null)
    try {
      const { corrections: c, jobFeedback: jf } = await listFeedback()
      setCorrections(c)
      setJobFeedback(jf)
      setUnreachable(false)
    } catch (e) {
      setUnreachable(isProUnreachable(e))
      setError((e as Error).message)
      setCorrections([])
    }
  }

  useEffect(() => {
    let cancelled = false
    listFeedback()
      .then(({ corrections: c, jobFeedback: jf }) => {
        if (!cancelled) { setCorrections(c); setJobFeedback(jf); setUnreachable(false) }
      })
      .catch((e) => {
        if (!cancelled) { setUnreachable(isProUnreachable(e)); setError((e as Error).message); setCorrections([]) }
      })
    return () => { cancelled = true }
  }, [])

  const counts = useMemo(() => {
    const n: Record<TriageStatus, number> = { pending: 0, gold: 0, bug: 0, dismissed: 0 }
    for (const c of corrections ?? []) n[c.curation_status] = (n[c.curation_status] ?? 0) + 1
    return n
  }, [corrections])

  const visible = useMemo(
    () => (corrections ?? []).filter((c) => filter === 'all' || c.curation_status === filter),
    [corrections, filter],
  )

  // Job-level sentiment keyed by job for a banner above each group's edits.
  const sentimentByJob = useMemo(() => {
    const m = new Map<string, JobFeedback>()
    for (const f of jobFeedback) m.set(f.job_id, f)
    return m
  }, [jobFeedback])

  // Group visible edits by job; newest-job-first order from the API is kept.
  const byJob = useMemo(() => {
    const groups = new Map<string, FeedbackCorrection[]>()
    for (const c of visible) {
      const list = groups.get(c.job_id)
      if (list) list.push(c)
      else groups.set(c.job_id, [c])
    }
    return Array.from(groups.entries())
  }, [visible])

  const visibleKeys = useMemo(() => visible.map(keyOf), [visible])
  const allVisibleSelected = visibleKeys.length > 0 && visibleKeys.every((k) => selected.has(k))
  const selectedVisible = useMemo(
    () => visible.filter((c) => selected.has(keyOf(c))),
    [visible, selected],
  )

  function toggle(key: string) {
    setSelected((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  function toggleAllVisible() {
    setSelected((prev) => {
      const next = new Set(prev)
      if (allVisibleSelected) visibleKeys.forEach((k) => next.delete(k))
      else visibleKeys.forEach((k) => next.add(k))
      return next
    })
  }

  async function triage(status: TriageStatus) {
    if (selectedVisible.length === 0) return
    setBusy(true)
    setError(null)
    try {
      await triageFeedback(
        selectedVisible.map((c) => ({ job_id: c.job_id, row_idx: c.row_idx, field: c.field })),
        status,
      )
      setSelected(new Set())
      await refresh()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function rebuild() {
    setBusy(true)
    setError(null)
    setRebuildMsg(null)
    try {
      const res = await rebuildFeedbackCorpus()
      setRebuildMsg(`Corpus rebuilt from gold — ${res.entries} entr${res.entries === 1 ? 'y' : 'ies'}. Next extractions use it.`)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const FILTERS: { key: Filter; label: string; count?: number }[] = [
    { key: 'pending', label: 'Pending', count: counts.pending },
    { key: 'gold', label: 'Gold', count: counts.gold },
    { key: 'bug', label: 'Bug', count: counts.bug },
    { key: 'dismissed', label: 'Dismissed', count: counts.dismissed },
    { key: 'all', label: 'All' },
  ]

  return (
    <div className="history-overlay" onClick={onClose}>
      <div className="history-modal gc-modal" onClick={(e) => e.stopPropagation()}>
        <div className="history-head">
          <h2>Weekly Feedback Review</h2>
          <button className="history-close" onClick={onClose} aria-label="Close">×</button>
        </div>
        <p className="gc-intro dim">
          Every customer edit this week, grouped by job. Triage each one — <b>Gold</b> teaches
          the extractor, <b>Bug</b> flags an engine issue to fix, <b>Dismiss</b> is no action —
          then rebuild the memory. Only gold-triaged edits teach.
        </p>

        {rebuildMsg && <div className="alert gc-ok">{rebuildMsg}</div>}

        {unreachable ? (
          <ProUnavailable title="Weekly Feedback Review" />
        ) : (
        <>
        {error && <div className="alert error">{error}</div>}

        <div className="gc-toolbar">
          <div className="gc-filters">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                className={`gc-filter${filter === f.key ? ' is-active' : ''}`}
                onClick={() => setFilter(f.key)}
              >
                {f.label}{f.count != null ? ` (${f.count})` : ''}
              </button>
            ))}
          </div>
          <div className="gc-actions">
            <label className="gc-select-all">
              <input
                type="checkbox"
                checked={allVisibleSelected}
                onChange={toggleAllVisible}
                disabled={visibleKeys.length === 0}
              />
              Select all
            </label>
            <button className="gc-btn gc-btn-gold" onClick={() => triage('gold')}
              disabled={busy || selectedVisible.length === 0}>
              Gold{selectedVisible.length ? ` (${selectedVisible.length})` : ''}
            </button>
            <button className="gc-btn gc-btn-bug" onClick={() => triage('bug')}
              disabled={busy || selectedVisible.length === 0}>
              Bug
            </button>
            <button className="gc-btn gc-btn-dismiss" onClick={() => triage('dismissed')}
              disabled={busy || selectedVisible.length === 0}>
              Dismiss
            </button>
            <button className="gc-btn" onClick={() => triage('pending')}
              disabled={busy || selectedVisible.length === 0} title="Back to untriaged">
              Reset
            </button>
          </div>
        </div>

        {corrections === null ? (
          <p className="dim">Loading…</p>
        ) : visible.length === 0 ? (
          <p className="empty-hint">
            {filter === 'pending'
              ? 'Nothing waiting. Customer edits show up here as they come in.'
              : 'No edits in this view.'}
          </p>
        ) : (
          <div className="gc-list">
            {byJob.map(([jobId, items]) => {
              const sentiment = sentimentByJob.get(jobId)
              return (
                <div key={jobId} className="gc-job">
                  <div className="gc-job-head">
                    <span className="gc-job-name">{items[0].filename || jobId}</span>
                    <span className="gc-job-meta mono dim">{jobId}</span>
                    {sentiment?.low_confidence && (
                      <span className="gc-distrust" title={sentiment.comment || 'Customer flagged this barlist'}>
                        ⚠ customer didn’t trust this barlist
                      </span>
                    )}
                  </div>
                  {sentiment?.comment && (
                    <div className="gc-job-comment">“{sentiment.comment}”</div>
                  )}
                  {items.map((c) => {
                    const k = keyOf(c)
                    return (
                      <label key={k} className={`gc-row${selected.has(k) ? ' is-selected' : ''}`}>
                        <input type="checkbox" checked={selected.has(k)} onChange={() => toggle(k)} />
                        <span className="gc-field mono">
                          row {c.row_idx} · {FIELD_LABELS[c.field] ?? c.field}
                        </span>
                        <span className="gc-diff mono">
                          {cellOr(c.old_value)} → {cellOr(c.new_value)}
                        </span>
                        <span className="gc-note-cell">
                          {c.note ? <span className="rv-note">“{c.note}”</span> : <span className="dim">no note</span>}
                        </span>
                        {c.feed_to_gold ? <span className="gc-hint" title="Customer suggested this as a good example">★</span> : <span className="gc-hint-spacer" />}
                        <span className={`gc-chip gc-chip-${c.curation_status}`}>{c.curation_status}</span>
                        <span className="gc-date dim">{(c.created_at || '').slice(0, 16)}</span>
                      </label>
                    )
                  })}
                </div>
              )
            })}
          </div>
        )}

        <div className="gc-footer">
          <span className="dim">
            Only gold-triaged edits teach the extractor; bug and dismissed never do.
          </span>
          <button className="gc-btn gc-btn-rebuild" onClick={rebuild} disabled={busy}>
            {busy ? 'Working…' : 'Rebuild retrieval corpus'}
          </button>
        </div>
        </>
        )}
      </div>
    </div>
  )
}
