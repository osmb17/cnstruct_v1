import { useCallback, useEffect, useRef, useState } from 'react'
import { listJobInstances, duplicateStructure, deleteHistory } from '../api'
import type { JobInstance } from '../api'
import './JobWorkspace.css'

// "This job": the saved structures that share the Project + Job # on screen,
// in one collapsible list under those fields. It only reads and calls the
// existing endpoints (job instances, duplicate, delete); opening a structure
// goes through the app's normal open path, which keeps unsaved work as a draft.

type JobStatus = 'approved' | 'stale' | 'draft'

/** Draft / Approved / approval out of date, from the server's eligibility. */
function jobStatus(i: JobInstance): JobStatus {
  if (i.eligible) return 'approved'
  return i.approved_at || i.reason.startsWith('approval') ? 'stale' : 'draft'
}

/** Approved, or approved once and now waiting for re-approval: never removable
 *  here. The server enforces the same rule for every delete path. */
function isProtected(i: JobInstance): boolean {
  return i.delete_protected ?? jobStatus(i) !== 'draft'
}

export const PROTECTED_REMOVE_HINT =
  "Approved structures can't be removed: their approved barlist is kept as the job record. " +
  'Only drafts can be removed.'

const STATUS_LABEL: Record<JobStatus, string> = {
  approved: 'Approved', stale: 'Re-approve', draft: 'Draft',
}

/** Work on this job that is not saved on the server: a structure open in
 *  another workspace of this tab, or a draft kept in this browser. The app
 *  decides which entries belong to the job; this list only shows them. */
export interface UnsavedWork {
  key: string
  label: string               // the structure
  detail: string              // where it lives / when it was last edited
  kind: 'open' | 'stored'     // open in this tab (Switch) or a stored draft (Restore)
  onResume: () => void
  onDiscard?: () => void      // stored drafts only; asks first
}

interface Props {
  project: string
  jobNumber: string
  template: string            // structure in the workspace now
  currentRunId: number | null // its saved row, if it has been saved
  dirty: boolean              // unsaved changes on screen
  refreshKey: unknown         // changes when saved jobs change (autosave, delete)
  unsaved?: UnsavedWork[]     // this job's unsaved work outside the open workspace
  onOpen: (runId: number) => void
  onAddStructure: () => void
  onExport: () => void
  onUnits?: () => void        // open the job's unit list (one barlist and PDF per unit)
  onRemoved: (runId: number) => void
}

export default function JobWorkspace({ project, jobNumber, template, currentRunId, dirty, refreshKey,
  unsaved = [], onOpen, onAddStructure, onExport, onUnits, onRemoved }: Props) {
  const [open, setOpen] = useState(true)
  // Results are keyed by the job they were fetched for, so a list (or error)
  // from the previous Project / Job # never shows under a new one.
  const [loaded, setLoaded] = useState<{ key: string; list: JobInstance[] } | null>(null)
  const [failed, setFailed] = useState<{ key: string; message: string } | null>(null)
  const [busy, setBusy] = useState<number | null>(null)
  const seq = useRef(0)
  const hasJob = !!(project.trim() || jobNumber.trim())
  const key = `${project}\u0000${jobNumber}`
  const items = loaded?.key === key ? loaded.list : null
  const error = failed?.key === key ? failed.message : null
  const setError = (message: string) => setFailed({ key, message })

  const load = useCallback(async () => {
    const mine = ++seq.current
    try {
      const list = await listJobInstances(project, jobNumber)
      if (mine !== seq.current) return
      setLoaded({ key: `${project}\u0000${jobNumber}`, list }); setFailed(null)
    } catch (e) {
      if (mine === seq.current) setFailed({ key: `${project}\u0000${jobNumber}`, message: `Could not load this job: ${(e as Error).message}` })
    }
  }, [project, jobNumber])

  // Typing in Project / Job # settles before the list is fetched.
  useEffect(() => {
    if (!hasJob) { seq.current++; return }
    const t = setTimeout(() => { void load() }, 350)
    return () => clearTimeout(t)
  }, [hasJob, load, refreshKey])

  async function duplicate(i: JobInstance) {
    setBusy(i.run_id)
    try { await duplicateStructure(i.run_id); await load() }
    catch (e) { setError(`Could not duplicate: ${(e as Error).message}`) }
    finally { setBusy(null) }
  }

  async function remove(i: JobInstance) {
    if (isProtected(i)) return
    const what = i.structure_label || i.template
    if (!window.confirm(`Remove draft "${what}" from this job?\n\nThis deletes the saved structure and cannot be undone.`)) return
    setBusy(i.run_id)
    try { await deleteHistory(i.run_id); onRemoved(i.run_id); await load() }
    catch (e) { setError(`Could not remove: ${(e as Error).message}`) }
    finally { setBusy(null) }
  }

  // No job typed yet: render nothing (owner 2026-11-08 removed the
  // "Enter a Project and Job #" prompt; the Project / Job # fields speak for themselves).
  if (!hasJob) return null

  const list = items ?? []
  const count = (tpl: string) => list.filter(i => i.template === tpl).length
  const approved = list.filter(i => i.eligible).length
  // A fresh workspace of a structure the job already holds would update that
  // saved one on Generate (the single-instance autosave rule): say so.
  const sameTemplate = currentRunId == null ? list.filter(i => i.template === template) : []

  return (
    <section className="job-workspace" aria-label="This job">
      <button type="button" className="jw-head" aria-expanded={open} onClick={() => setOpen(o => !o)}>
        <span className="jw-chev" aria-hidden="true">{open ? '▾' : '▸'}</span>
        This job
        <span className="dim jw-count">
          {items === null ? '…' : `${list.length} structure${list.length === 1 ? '' : 's'} · ${approved} approved`}
          {unsaved.length > 0 && <span className="jw-unsaved-count"> · {unsaved.length} unsaved</span>}
        </span>
      </button>
      {open && (
        <div className="jw-body">
          {error && <p className="jw-error" role="alert">{error}</p>}
          {items !== null && list.length === 0 && unsaved.length === 0 && (
            <p className="jw-hint dim">Nothing saved in this job yet. Generate a structure to add it.</p>
          )}
          {list.length > 0 && (
            <ul className="jw-list">
              {list.map(i => {
                const st = jobStatus(i)
                const current = i.run_id === currentRunId
                const name = i.structure_label || i.template
                return (
                  <li key={i.run_id} className={current ? 'jw-item jw-current' : 'jw-item'} data-testid={`jw-${i.run_id}`}>
                    <div className="jw-name">
                      {i.unit && <span className="jw-unit">{i.unit}</span>}
                      {name}
                      {count(i.template) > 1 && <span className="dim"> · #{i.run_id}</span>}
                      {current && <span className="jw-here">{dirty ? 'open · unsaved' : 'open'}</span>}
                    </div>
                    <span className={`jw-status jw-${st}`} title={st === 'approved' ? 'Approved' : i.reason}>
                      {STATUS_LABEL[st]}
                    </span>
                    <div className="jw-actions">
                      {!current && <button type="button" onClick={() => onOpen(i.run_id)} aria-label={`Open ${name}`}>Open</button>}
                      <button type="button" disabled={busy !== null} onClick={() => void duplicate(i)}
                        aria-label={`Duplicate ${name}`} title="Add another of this structure (copies its inputs; needs its own approval)">
                        Duplicate
                      </button>
                      {isProtected(i)
                        ? <button type="button" className="jw-remove" disabled aria-label={`Remove ${name}`}
                            aria-describedby={`jw-lock-${i.run_id}`} title={PROTECTED_REMOVE_HINT}>Remove</button>
                        : <button type="button" className="jw-remove" disabled={busy !== null}
                            onClick={() => void remove(i)} aria-label={`Remove ${name}`}>Remove</button>}
                    </div>
                    {isProtected(i) && (
                      <p id={`jw-lock-${i.run_id}`} className="jw-lock dim">{PROTECTED_REMOVE_HINT}</p>
                    )}
                  </li>
                )
              })}
            </ul>
          )}
          {unsaved.length > 0 && (
            <ul className="jw-list jw-unsaved-list" aria-label="Unsaved work in this job">
              {unsaved.map(u => (
                <li key={u.key} className="jw-item jw-unsaved" data-testid={`jw-unsaved-${u.key}`}>
                  <div className="jw-name">
                    {u.label}
                    <span className="dim jw-unsaved-detail"> · {u.detail}</span>
                  </div>
                  <span className="jw-status jw-unsaved-status">Unsaved</span>
                  <div className="jw-actions">
                    <button type="button" onClick={u.onResume}
                      aria-label={`${u.kind === 'open' ? 'Switch to' : 'Restore'} unsaved ${u.label}`}>
                      {u.kind === 'open' ? 'Switch' : 'Restore'}
                    </button>
                    {u.onDiscard && (
                      <button type="button" className="jw-remove" aria-label={`Discard unsaved ${u.label}`}
                        onClick={() => {
                          if (window.confirm(`Discard the unsaved ${u.label} draft? This cannot be undone.`)) u.onDiscard!()
                        }}>
                        Discard
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
          {sameTemplate.length > 0 && (
            <p className="jw-note" role="note">
              This job already has a saved {template}. Generating here updates it; to add another one, use Duplicate.
            </p>
          )}
          <div className="jw-foot">
            <button type="button" onClick={onAddStructure}>+ Add structure</button>
            {onUnits && (
              <button type="button" onClick={onUnits}
                title="This job by unit: one barlist, approval and PDF per unit">
                Units…
              </button>
            )}
            <button type="button" disabled={approved === 0} onClick={onExport}
              title={approved === 0 ? 'Approve at least one structure first' : 'Choose approved structures for one PDF'}>
              Job PDF…
            </button>
          </div>
        </div>
      )}
    </section>
  )
}
