import type { ReactNode } from 'react'
import { useEffect, useMemo, useState } from 'react'
import type { HistoryEntry } from '../../api'

// Phone history surface. Same saved-job data and the same open/delete handlers
// the desktop HistoryPanel uses; only the presentation changes: a full-height
// sheet with a search box over project, job number and structure, and one
// tappable row per job (structure, project / job #, date, bar count).

interface Props {
  entries: HistoryEntry[]
  onOpen: (id: number) => void
  onDelete: (id: number) => void
  onClose: () => void
  /** Work started and not finished (kept in this browser), listed first. */
  unfinished?: ReactNode
}

function norm(s: string) { return s.toLowerCase().replace(/\s+/g, ' ').trim() }

export default function MobileJobsSheet({ entries, onOpen, onDelete, onClose, unfinished }: Props) {
  const [q, setQ] = useState('')
  const [confirmId, setConfirmId] = useState<number | null>(null)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const shown = useMemo(() => {
    const needle = norm(q)
    if (!needle) return entries
    return entries.filter((e) =>
      norm(`${e.template} ${e.project} ${e.job_number} ${e.created_at}`).includes(needle))
  }, [entries, q])

  return (
    <div className="m-jobs-overlay" onClick={onClose}>
      <div className="m-jobs" role="dialog" aria-modal="true" aria-label="Jobs"
           onClick={(e) => e.stopPropagation()}>
        <div className="m-jobs-head">
          <h2>Jobs</h2>
          <button type="button" className="m-jobs-close" onClick={onClose} aria-label="Close">×</button>
        </div>
        <input
          className="m-jobs-search"
          type="search"
          placeholder="Search project, job #, structure"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          aria-label="Search saved jobs"
        />
        {unfinished}
        {entries.length === 0 ? (
          <p className="empty-hint">No saved jobs yet. Every barlist you generate is saved here automatically.</p>
        ) : shown.length === 0 ? (
          <p className="empty-hint">Nothing matches “{q}”.</p>
        ) : (
          <div className="m-jobs-list" role="list">
            {shown.map((e) => (
              <div key={e.id} role="listitem" className="m-job">
                <button type="button" className="m-job-open" onClick={() => onOpen(e.id)}>
                  <span className="m-job-structure">{e.template}</span>
                  <span className="m-job-ident">
                    {e.job_number ? <span className="m-job-no">#{e.job_number}</span> : null}
                    <span className="m-job-project">{e.project || 'No project'}</span>
                  </span>
                  <span className="m-job-meta">
                    {e.created_at.slice(0, 10)} · {e.total_bars} bars · {Math.round(e.total_weight_lb).toLocaleString()} lb
                  </span>
                </button>
                {confirmId === e.id ? (
                  <span className="m-job-confirm">
                    <button type="button" className="m-job-del is-confirm"
                      onClick={() => { setConfirmId(null); onDelete(e.id) }}>Delete</button>
                    <button type="button" className="m-job-del" onClick={() => setConfirmId(null)}>Keep</button>
                  </span>
                ) : (
                  <button type="button" className="m-job-del" aria-label={`Delete ${e.template} job`}
                    onClick={() => setConfirmId(e.id)}>×</button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
