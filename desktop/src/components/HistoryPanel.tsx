import type { ReactNode } from 'react'
import type { HistoryEntry } from '../api'

interface Props {
  entries: HistoryEntry[]
  onOpen: (id: number) => void
  onDelete: (id: number) => void
  // Whole-job PDF for the row's Project + Job # (optional; desktop only).
  onPackage?: (project: string, jobNumber: string) => void
  onClose: () => void
  /** Work started and not finished (kept in this browser), listed first. */
  unfinished?: ReactNode
}

export default function HistoryPanel({ entries, onOpen, onDelete, onPackage, onClose, unfinished }: Props) {
  return (
    <div className="history-overlay" onClick={onClose}>
      <div className="history-modal" onClick={(e) => e.stopPropagation()}>
        <div className="history-head">
          <h2>Saved Jobs</h2>
          <button className="history-close" onClick={onClose} aria-label="Close">×</button>
        </div>

        {unfinished}

        {entries.length === 0 ? (
          <p className="empty-hint">No saved jobs yet. Every barlist you generate is saved here automatically.</p>
        ) : (
          <table className="history-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Structure</th>
                <th>Project</th>
                <th>Job #</th>
                <th>Bars</th>
                <th>Weight</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {entries.map((e) => (
                <tr key={e.id}>
                  <td className="dim">{e.created_at}</td>
                  <td>{e.template}{e.structure_label ? <span className="dim"> · {e.structure_label}</span> : null}</td>
                  <td>{e.project || '—'}</td>
                  <td>{e.job_number || '—'}</td>
                  <td className="num">{e.total_bars}</td>
                  <td className="mono">{e.total_weight_lb.toLocaleString()} lb</td>
                  <td className="history-actions">
                    <button className="btn-open" onClick={() => onOpen(e.id)}>Open</button>
                    {onPackage && (e.project || e.job_number) ? (
                      <button className="btn-open" onClick={() => onPackage(e.project, e.job_number)}
                        title="Export several structures of this job as one PDF">Job PDF</button>
                    ) : null}
                    <button className="btn-del" onClick={() => {
                      const job = [e.template, e.project, e.job_number && `Job #${e.job_number}`]
                        .filter(Boolean).join(' · ')
                      if (window.confirm(`Delete saved job “${job}”?\nThis cannot be undone.`)) onDelete(e.id)
                    }} title="Delete">Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
