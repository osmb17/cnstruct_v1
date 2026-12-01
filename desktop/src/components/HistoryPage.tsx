import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { ApiError, type HistoryEntry } from '../api'
import type { ProJobsState } from './ProJobsTray'
import { listProJobs, primeProJobToken, proErrorText, proXlsxUrl, type ProJob } from '../proApi'
import { deleteJob, getJob, listJobs as listBarlists, saveJob, type JobSummary } from '../freestyle/freestyleApi'
import { exportSavedJob } from '../freestyle/exportJob'
import { download } from '../freestyle/exporters'
import {
  HISTORY_TOOL_LABEL, barEntryItems, byRecent, dateText, packageChoice, standardsItems, takeoffItems,
  type HistoryItem, type HistoryTool,
} from '../lib/jobHistory'

interface Props {
  /** Standards saved jobs. */
  entries: HistoryEntry[]
  currentId?: number | null
  onOpen: (id: number) => void
  onDelete: (id: number) => void
  /** Whole-job PDF for the ticked Standards structures of one job. */
  onPackage?: (project: string, jobNumber: string, runIds: number[]) => void
  /** Give an unnamed structure its Project / Job #. */
  onAssignJob?: (runIds: number[], project: string, jobNumber: string) => Promise<void>
  /** Takeoff jobs (when Takeoff is available to this user). */
  takeoff?: { state: ProJobsState; onOpen: (jobId: string) => void }
  /** Bar Entry barlists (staff only). */
  barEntry?: { onOpen: (jobId: string) => void }
  /** Work that was started and not saved, listed above everything else. */
  unfinished?: ReactNode
  onClose: () => void
}

type Tab = 'all' | HistoryTool
const errText = (e: unknown) => (e instanceof Error ? e.message : String(e))
const XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

/** A Takeoff job's barlist as Excel, through its signed export link. */
async function downloadTakeoffBarlist(job: ProJob): Promise<void> {
  await primeProJobToken(job.job_id)
  const res = await fetch(proXlsxUrl(job.job_id))
  if (!res.ok) throw new Error(await proErrorText(res))
  const base = (job.filename || job.job_id).replace(/\.pdf$/i, '').replace(/[^A-Za-z0-9 ._-]+/g, '').trim() || job.job_id
  download(`${base} barlist.xlsx`, new Uint8Array(await res.arrayBuffer()), XLSX)
}

/** Click-to-edit text in a table row. Enter or leaving the box saves, Escape
 *  cancels; a failed save stays open with the reason under it. */
function InlineEdit({ value, label, placeholder, onSave }: {
  value: string; label: string; placeholder?: string; onSave: (next: string) => Promise<void>
}) {
  const [draft, setDraft] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const cancelled = useRef(false)
  if (draft === null) {
    return (
      <button type="button" className={'history-edit' + (value ? '' : ' is-empty')} title="Click to rename"
        aria-label={`${label}: ${value || 'not set'}. Click to edit`}
        onClick={() => { cancelled.current = false; setError(''); setDraft(value) }}>
        {value || placeholder || '—'}
      </button>
    )
  }
  async function commit() {
    if (cancelled.current || saving || draft === null) return
    const next = draft.trim()
    if (!next || next === value) { setDraft(null); setError(''); return }
    setSaving(true); setError('')
    try { await onSave(next); setDraft(null) } catch (e) { setError(errText(e)) } finally { setSaving(false) }
  }
  return (
    <span className="history-editing">
      <input autoFocus aria-label={label} value={draft} disabled={saving} maxLength={120} placeholder={placeholder}
        onChange={(e) => { setDraft(e.target.value); setError('') }}
        onBlur={() => { if (!error) void commit() }}
        onKeyDown={(e) => {
          if (e.key === 'Enter') { e.preventDefault(); void commit() }
          if (e.key === 'Escape') { e.preventDefault(); cancelled.current = true; setDraft(null); setError('') }
        }} />
      {error && <span className="history-edit-error" role="alert">{error}</span>}
    </span>
  )
}

/** Project and Job # of one unnamed Standards structure. The server names a
 *  structure once, with both values together, so the two boxes save as one. */
function useJobNaming(entry: HistoryEntry, onAssignJob?: Props['onAssignJob']) {
  const [draft, setDraft] = useState<{ project: string; job: string; focus: 'project' | 'job' } | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const cancelled = useRef(false)
  const editable = !!onAssignJob && !entry.project && !entry.job_number
  const start = (focus: 'project' | 'job') => { cancelled.current = false; setError(''); setDraft({ project: '', job: '', focus }) }
  const cancel = () => { cancelled.current = true; setDraft(null); setError('') }
  async function commit() {
    if (cancelled.current || saving || !draft || !onAssignJob) return
    const project = draft.project.trim(), job = draft.job.trim()
    if (!project && !job) { setDraft(null); setError(''); return }
    setSaving(true); setError('')
    try { await onAssignJob([entry.id], project, job); setDraft(null) } catch (e) { setError(errText(e)) } finally { setSaving(false) }
  }
  const box = (field: 'project' | 'job', label: string, placeholder: string, maxLength: number) => draft && (
    <input autoFocus={draft.focus === field} aria-label={label} placeholder={placeholder} maxLength={maxLength}
      value={draft[field]} disabled={saving} data-naming={entry.id}
      onChange={(e) => { setDraft({ ...draft, [field]: e.target.value }); setError('') }}
      // Moving between the two boxes is not leaving the row.
      onBlur={(e) => { if (!error && (e.relatedTarget as HTMLElement | null)?.dataset?.naming !== String(entry.id)) void commit() }}
      onKeyDown={(e) => {
        if (e.key === 'Enter') { e.preventDefault(); void commit() }
        if (e.key === 'Escape') { e.preventDefault(); cancel() }
      }} />
  )
  return { editable, editing: !!draft, start, box, error }
}

function StandardsCells({ entry, structure, onAssignJob }: { entry: HistoryEntry; structure: string; onAssignJob?: Props['onAssignJob'] }) {
  const naming = useJobNaming(entry, onAssignJob)
  const locked = 'This structure already belongs to a job. Its Project and Job # cannot be changed from this list.'
  return (<>
    <td className="history-name">
      {naming.editing ? (
        <span className="history-editing">
          {naming.box('project', `Project for ${structure}`, 'Project', 120)}
          {naming.error && <span className="history-edit-error" role="alert">{naming.error}</span>}
        </span>
      ) : naming.editable ? (
        <button type="button" className="history-edit is-empty" title="Click to name this structure"
          aria-label={`Project for ${structure}: not set. Click to edit`} onClick={() => naming.start('project')}>Add project</button>
      ) : (
        <span className="history-name-main" title={onAssignJob ? locked : undefined}>{entry.project || '—'}</span>
      )}
      <span className="history-name-sub">{structure}</span>
    </td>
    <td>{HISTORY_TOOL_LABEL.standards}</td>
    <td>
      {naming.editing ? <span className="history-editing">{naming.box('job', `Job # for ${structure}`, 'Job #', 60)}</span>
        : naming.editable ? (
          <button type="button" className="history-edit is-empty" title="Click to name this structure"
            aria-label={`Job # for ${structure}: not set. Click to edit`} onClick={() => naming.start('job')}>Add job #</button>
        ) : <span title={onAssignJob ? locked : undefined}>{entry.job_number || '—'}</span>}
    </td>
  </>)
}

// The full job history (desktop): every tool's saved work in one table, the
// same columns in every tab. Names are changed in the rows; exporting is a
// toolbar that shows above the table while rows are ticked.
export default function HistoryPage({ entries, currentId = null, onOpen, onDelete, onPackage, onAssignJob, takeoff, barEntry, unfinished, onClose }: Props) {
  const [tab, setTab] = useState<Tab>('all')
  const [query, setQuery] = useState('')
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [barlists, setBarlists] = useState<JobSummary[] | null>(null)
  const [allTakeoff, setAllTakeoff] = useState<ProJob[] | null>(null)
  const [pageError, setPageError] = useState('')
  const [exporting, setExporting] = useState(false)
  const [exportNotes, setExportNotes] = useState<string[]>([])

  const hasBarEntry = !!barEntry, hasTakeoff = !!takeoff
  const loadBarlists = useCallback(() => listBarlists().then(setBarlists), [])
  useEffect(() => {
    if (!hasBarEntry) return
    loadBarlists().catch((e) => { setBarlists([]); setPageError(`Could not load Bar Entry barlists: ${errText(e)}`) })
  }, [hasBarEntry, loadBarlists])
  // The clock keeps only the latest few Takeoff jobs; the page asks for more.
  useEffect(() => {
    if (!hasTakeoff) return
    let live = true
    listProJobs(100).then((jobs) => { if (live) setAllTakeoff(jobs) }).catch(() => { /* the clock's list is shown instead */ })
    return () => { live = false }
  }, [hasTakeoff])

  const takeoffJobs = useMemo(() => {
    if (!takeoff) return null
    const fresh = takeoff.state.jobs
    if (!allTakeoff) return fresh
    // The clock's copy is polled, so its status wins for the jobs it has.
    const byId = new Map((fresh ?? []).map((j) => [j.job_id, j]))
    const merged = allTakeoff.map((j) => byId.get(j.job_id) ?? j)
    const known = new Set(allTakeoff.map((j) => j.job_id))
    return [...(fresh ?? []).filter((j) => !known.has(j.job_id)), ...merged]
  }, [takeoff, allTakeoff])

  const items = useMemo(() => byRecent([
    ...standardsItems(entries, [], currentId),
    ...(takeoffJobs ? takeoffItems(takeoffJobs, takeoff?.state.progress) : []),
    ...(barlists ? barEntryItems(barlists) : []),
  ]), [entries, currentId, takeoffJobs, takeoff?.state.progress, barlists])

  const tabs: Tab[] = ['all', 'standards', ...(hasTakeoff ? ['takeoff' as const] : []), ...(hasBarEntry ? ['barEntry' as const] : [])]
  const q = query.trim().toLowerCase()
  const visible = items.filter((i) => (tab === 'all' || i.tool === tab)
    && (!q || [i.name, i.jobNumber, i.entry?.template, i.entry?.structure_label, i.barlist?.customer]
      .some((t) => (t ?? '').toLowerCase().includes(q))))
  const loading = (tab === 'all' || tab === 'takeoff') && hasTakeoff && takeoffJobs === null
    || (tab === 'all' || tab === 'barEntry') && hasBarEntry && barlists === null

  // A deleted row cannot stay ticked.
  const selected = items.filter((i) => picked.has(i.key))
  // A changed selection starts clean: the last export's notes go away.
  const toggle = (key: string) => {
    setExportNotes([])
    setPicked((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key); else next.add(key)
      return next
    })
  }
  const allVisiblePicked = visible.length > 0 && visible.every((i) => picked.has(i.key))
  const toggleVisible = () => {
    setExportNotes([])
    setPicked((prev) => {
      const next = new Set(prev)
      for (const i of visible) { if (allVisiblePicked) next.delete(i.key); else next.add(i.key) }
      return next
    })
  }
  const clear = () => { setPicked(new Set()); setExportNotes([]) }

  // What Export will do, one rule per tool.
  const stdRows = selected.filter((i) => i.entry)
  const barRows = selected.filter((i) => i.barlist)
  const tkRows = selected.filter((i) => i.job)
  const tkReady = tkRows.filter((i) => String(i.job!.status) === 'completed')
  const choice = packageChoice(entries, new Set(stdRows.map((i) => i.entry!.id)))
  const stdOk = choice.ok && !!onPackage
  const canExport = stdOk || barRows.length > 0 || tkReady.length > 0
  const why: string[] = []
  if (stdRows.length && !onPackage) why.push('Standards: the job PDF is not available here.')
  else if (stdRows.length && !choice.ok && choice.reason) why.push(`Standards: ${choice.reason}`)
  const notReady = tkRows.length - tkReady.length
  if (notReady > 0) {
    why.push(`Takeoff: ${notReady === 1 ? '1 job has' : `${notReady} jobs have`} no barlist yet, so there is nothing to export for ${notReady === 1 ? 'it' : 'them'}.`)
  }
  const exportTitle = [
    stdOk ? 'Standards: one job PDF' : '', barRows.length ? 'Bar Entry: a PDF each' : '', tkReady.length ? 'Takeoff: the barlist as Excel, each' : '',
  ].filter(Boolean).join('. ')

  async function runExport(format: 'all' | 'csv') {
    setExporting(true)
    const notes: string[] = []
    let files = 0
    for (const row of barRows) {
      try {
        const r = await exportSavedJob(row.barlist!.id, format === 'csv' ? 'csv' : 'pdf')
        if (r.ok) files += 1
        if (r.note) notes.push(`“${row.name}” ${r.note}.`)
      } catch (e) { notes.push(`“${row.name}” was not exported: ${errText(e)}`) }
    }
    if (format === 'all') {
      for (const row of tkReady) {
        try { await downloadTakeoffBarlist(row.job!); files += 1 } catch (e) { notes.push(`“${row.name}” was not exported: ${errText(e)}`) }
      }
    }
    if (files) notes.unshift(`${files} file${files === 1 ? '' : 's'} downloaded.`)
    setExporting(false)
    setExportNotes(notes)
    if (format === 'all' && hasBarEntry && barRows.length) loadBarlists().catch(() => {})
    // Last: the job PDF opens its own panel (customer, ship-to) over this page.
    if (format === 'all' && choice.ok && onPackage) onPackage(choice.project, choice.jobNumber, choice.ids)
  }

  async function renameBarlist(b: JobSummary, title: string) {
    try {
      const job = await getJob(b.id)
      if (job.status === 'approved') throw new Error('This barlist is approved and cannot be renamed.')
      await saveJob(b.id, { ...job.doc, job: { ...job.doc.job, job_name: title } }, job.version)
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        throw new Error('This barlist was changed somewhere else. Close History, open it again, then rename it.', { cause: e })
      }
      throw e
    }
    await loadBarlists().catch(() => {})
  }

  function removeBarlist(b: JobSummary) {
    if (!window.confirm(`Delete "${b.title || 'Untitled barlist'}" and its revisions? This cannot be undone.`)) return
    deleteJob(b.id).then(loadBarlists).catch((e) => setPageError(`Could not delete: ${errText(e)}`))
  }
  function removeEntry(e: HistoryEntry) {
    const job = [e.template, e.project, e.job_number && `Job #${e.job_number}`].filter(Boolean).join(' · ')
    if (window.confirm(`Delete saved job “${job}”?\nThis cannot be undone.`)) onDelete(e.id)
  }

  const rowLabel = (i: HistoryItem) => (i.entry
    ? [i.entry.project, i.entry.template, i.entry.job_number && `Job #${i.entry.job_number}`].filter(Boolean).join(', ')
    : i.name)
  const structureOf = (e: HistoryEntry) => [e.template, e.structure_label].filter(Boolean).join(' · ')
  const tabLabel = (t: Tab) => (t === 'all' ? 'All' : HISTORY_TOOL_LABEL[t])
  const emptyText = q ? `Nothing matches “${query.trim()}”.`
    : tab === 'standards' ? 'No Standards jobs yet. Every barlist you generate is saved here.'
    : tab === 'takeoff' ? 'No Takeoff jobs yet. Uploaded plan sets appear here.'
    : tab === 'barEntry' ? 'No barlists yet. Barlists typed in Bar Entry are saved here.'
    : 'Nothing here yet. Your saved work from every tool shows up on this page.'

  // The screen underneath stays mounted. Take the keyboard on opening, so typing
  // never lands in a field that is hidden behind this page.
  const pageRef = useRef<HTMLElement | null>(null)
  useEffect(() => {
    const el = pageRef.current
    if (el && !el.contains(document.activeElement)) el.focus({ preventScroll: true })
  }, [])

  return (
    <section className="history-page" role="region" aria-label="History" tabIndex={-1} ref={pageRef}>
      <div className="history-page-inner">
        <header className="history-page-head">
          <h1>History</h1>
          <button type="button" className="history-btn" onClick={onClose}>Close</button>
        </header>

        {unfinished}

        <div className="history-page-bar">
          {tabs.length > 2 && (
            <div className="history-tabs" role="tablist" aria-label="Tool">
              {tabs.map((t) => (
                <button key={t} type="button" role="tab" aria-selected={tab === t}
                  className={'history-tab' + (tab === t ? ' is-on' : '')} onClick={() => setTab(t)}>
                  {tabLabel(t)}
                </button>
              ))}
            </div>
          )}
          <input type="search" className="history-search" aria-label="Search history" placeholder="Search name or job #"
            value={query} onChange={(e) => setQuery(e.target.value)} />
        </div>

        {pageError && <p className="history-page-error" role="alert">{pageError}</p>}

        {selected.length > 0 && (
          <div className="history-toolbar" role="toolbar" aria-label="Selected rows">
            <span className="history-toolbar-count">{selected.length} selected</span>
            <button type="button" className="history-btn is-primary" disabled={!canExport || exporting}
              title={exportTitle || undefined} onClick={() => void runExport('all')}>
              {exporting ? 'Exporting…' : 'Export'}
            </button>
            {barRows.length > 0 && (
              <button type="button" className="history-btn" disabled={exporting}
                title="Bar Entry barlists as CSV" onClick={() => void runExport('csv')}>Bar Entry CSV</button>
            )}
            <button type="button" className="history-btn" onClick={clear}>Clear</button>
            <span className="history-toolbar-notes" role="status">
              {why.map((w) => <span key={w} className="history-toolbar-why">{w}</span>)}
              {exportNotes.map((n) => <span key={n}>{n}</span>)}
            </span>
          </div>
        )}

        {visible.length === 0 ? (
          <p className="history-empty">{loading ? 'Loading…' : emptyText}</p>
        ) : (
          <table className="history-table history-page-table">
            <thead>
              <tr>
                <th className="history-pick">
                  <input type="checkbox" aria-label="Select all shown" checked={allVisiblePicked} onChange={toggleVisible} />
                </th>
                <th>Name</th>
                <th>Tool</th>
                <th>Job #</th>
                <th>Updated</th>
                <th>Details</th>
                <th aria-label="Actions"></th>
              </tr>
            </thead>
            <tbody>
              {visible.map((i) => (
                <tr key={i.key} className={(picked.has(i.key) ? 'is-picked' : '') + (i.current ? ' is-current' : '')}>
                  <td className="history-pick">
                    <input type="checkbox" aria-label={`Select ${rowLabel(i)}`} checked={picked.has(i.key)} onChange={() => toggle(i.key)} />
                  </td>
                  {i.entry ? (
                    <StandardsCells entry={i.entry} structure={structureOf(i.entry)} onAssignJob={onAssignJob} />
                  ) : (<>
                    <td className="history-name">
                      {i.barlist && i.barlist.status !== 'approved' ? (
                        <InlineEdit value={i.barlist.title} label={`Name of ${i.name}`} placeholder="Add a name"
                          onSave={(next) => renameBarlist(i.barlist!, next)} />
                      ) : (
                        <span className="history-name-main"
                          title={i.barlist ? 'Approved barlists cannot be renamed.' : undefined}>{i.name}</span>
                      )}
                      {i.barlist?.customer && i.barlist.title ? <span className="history-name-sub">{i.barlist.customer}</span> : null}
                    </td>
                    <td>{HISTORY_TOOL_LABEL[i.tool]}</td>
                    <td>{i.jobNumber || '—'}</td>
                  </>)}
                  <td className="history-when">{dateText(i.at) || '—'}</td>
                  <td className="history-info">
                    {[i.current ? 'Open' : '', ...i.info].filter(Boolean).join(' · ')}
                    {i.pct !== null && <span className="pro-job-bar" aria-hidden="true"><span style={{ width: `${i.pct}%` }} /></span>}
                  </td>
                  <td className="history-actions">
                    <button type="button" className="history-btn" aria-label={`Open ${rowLabel(i)}`}
                      onClick={() => {
                        if (i.entry) onOpen(i.entry.id)
                        else if (i.job) takeoff?.onOpen(i.job.job_id)
                        else if (i.barlist) barEntry?.onOpen(i.barlist.id)
                      }}>Open</button>
                    {(i.entry || i.barlist) && (
                      <button type="button" className="history-btn is-quiet" aria-label={`Delete ${rowLabel(i)}`}
                        onClick={() => { if (i.entry) removeEntry(i.entry); else if (i.barlist) removeBarlist(i.barlist) }}>Delete</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </section>
  )
}
