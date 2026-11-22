import { useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import type { HistoryEntry } from '../api'

interface Props {
  entries: HistoryEntry[]
  onOpen: (id: number) => void
  onDelete: (id: number) => void
  // Whole-job PDF for the ticked structures of one job (optional; desktop only).
  onPackage?: (project: string, jobNumber: string, runIds: number[]) => void
  /** Give unnamed structures a Project / Job # so they can be packaged. */
  onAssignJob?: (runIds: number[], project: string, jobNumber: string) => Promise<void>
  /** Work that was started and not saved, listed above the saved jobs. */
  unfinished?: ReactNode
  onClose: () => void
}

/** What the ticked rows can become. One job is a Project + Job #, the same
 *  rule the server applies; rows from two jobs are never combined. */
export function packageChoice(entries: HistoryEntry[], picked: Set<number>):
  { ok: true; project: string; jobNumber: string; ids: number[] }
  | { ok: false; reason: string; needsNames?: boolean; ids?: number[] } {
  const rows = entries.filter((e) => picked.has(e.id))
  if (rows.length === 0) return { ok: false, reason: '' }
  const [first] = rows
  const unnamed = (e: HistoryEntry) => !e.project && !e.job_number
  if (rows.every(unnamed)) {
    return { ok: false, reason: 'Add a project or job number to export these as a job.',
             needsNames: true, ids: rows.map((e) => e.id) }
  }
  if (rows.some(unnamed)) {
    return { ok: false, reason: 'Some of these have no project or job number. Pick only unnamed ones to name them together, or open each one to set it.' }
  }
  if (rows.some((e) => e.project !== first.project || e.job_number !== first.job_number)) {
    return { ok: false, reason: 'Pick structures from one job. These are from different projects or job numbers.' }
  }
  return { ok: true, project: first.project, jobNumber: first.job_number, ids: rows.map((e) => e.id) }
}

export default function HistoryPanel({ entries, onOpen, onDelete, onPackage, onAssignJob, unfinished, onClose }: Props) {
  const [picked, setPicked] = useState<Set<number>>(new Set())
  // Names typed for unnamed structures, right where the export is blocked.
  const [newProject, setNewProject] = useState('')
  const [newJob, setNewJob] = useState('')
  const [naming, setNaming] = useState(false)
  const [nameError, setNameError] = useState('')
  // A deleted row cannot stay ticked.
  const live = useMemo(() => new Set(entries.filter((e) => picked.has(e.id)).map((e) => e.id)), [entries, picked])
  const choice = packageChoice(entries, live)
  const toggle = (id: number) => setPicked((prev) => {
    const next = new Set(prev)
    if (next.has(id)) next.delete(id); else next.add(id)
    return next
  })
  const rowName = (e: HistoryEntry) => [e.project, e.template, e.job_number && `Job #${e.job_number}`].filter(Boolean).join(', ')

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
                {onPackage && <th aria-label="Select"></th>}
                <th>Project</th>
                <th>Structure</th>
                <th>Job #</th>
                <th>Date</th>
                <th>Bars</th>
                <th>Weight</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {entries.map((e) => (
                <tr key={e.id} className={live.has(e.id) ? 'is-picked' : ''}>
                  {onPackage && (
                    <td className="history-pick">
                      <input type="checkbox" aria-label={`Select ${rowName(e)}`}
                        checked={live.has(e.id)} onChange={() => toggle(e.id)} />
                    </td>
                  )}
                  <td className="history-project">{e.project || '—'}</td>
                  <td>{e.template}{e.structure_label ? <span className="dim"> · {e.structure_label}</span> : null}</td>
                  <td>{e.job_number || '—'}</td>
                  <td className="dim">{e.created_at}</td>
                  <td className="num">{e.total_bars}</td>
                  <td className="mono">{e.total_weight_lb.toLocaleString()} lb</td>
                  <td className="history-actions">
                    <button className="btn-open" onClick={() => onOpen(e.id)}>Open</button>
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

        {onPackage && live.size > 0 && (
          <div className="history-pickbar" role="status">
            <span>{live.size} selected</span>
            {!choice.ok && choice.needsNames && onAssignJob ? (
              <span className="history-pick-names">
                <input aria-label="Project for the selected structures" placeholder="Project" value={newProject}
                  maxLength={120} onChange={(ev) => { setNewProject(ev.target.value); setNameError('') }} />
                <input aria-label="Job # for the selected structures" placeholder="Job #" value={newJob}
                  maxLength={60} onChange={(ev) => { setNewJob(ev.target.value); setNameError('') }} />
                {nameError && <span className="history-pick-why">{nameError}</span>}
              </span>
            ) : (!choice.ok && choice.reason && <span className="history-pick-why">{choice.reason}</span>)}
            <button type="button" className="btn-open" onClick={() => setPicked(new Set())}>Clear</button>
            {!choice.ok && choice.needsNames && onAssignJob ? (
              <button type="button" className="btn-open history-export"
                disabled={naming || (!newProject.trim() && !newJob.trim())}
                title="Save this Project / Job # on the selected structures, then export them as one job PDF"
                onClick={async () => {
                  const project = newProject.trim(), jobNumber = newJob.trim()
                  const ids = choice.ids ?? []
                  setNaming(true); setNameError('')
                  try {
                    await onAssignJob(ids, project, jobNumber)
                    onPackage(project, jobNumber, ids)
                  } catch (err) {
                    setNameError(err instanceof Error ? err.message : 'Could not save the names.')
                  } finally { setNaming(false) }
                }}>
                {naming ? 'Saving…' : 'Name and export job PDF'}
              </button>
            ) : (
              <button type="button" className="btn-open history-export" disabled={!choice.ok}
                onClick={() => { if (choice.ok) onPackage(choice.project, choice.jobNumber, choice.ids) }}
                title="Export the selected structures as one job PDF, with customer and ship-to">
                Export job PDF
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
