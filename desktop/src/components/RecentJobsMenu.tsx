import { useEffect, useRef, useState } from 'react'
import type { RecentJob } from '../lib/recentJobs'
import { relativeTime } from '../lib/recentJobs'
import type { ProJobsState } from './ProJobsTray'
import { readProJobRoute } from '../lib/proJobRoute'
import { listJobs as listBarlists, type JobSummary } from '../freestyle/freestyleApi'
import {
  HISTORY_TOOL_LABEL, barEntryItems, menuItems, standardsItems, takeoffItems, type HistoryItem,
} from '../lib/jobHistory'

interface Props {
  jobs: RecentJob[]
  currentId: number | null
  onOpenMenu: () => void
  onOpenJob: (id: number) => void
  /** The full History page. */
  onAllJobs: () => void
  /** Work started and not saved; it is listed at the top of the History page. */
  unfinished?: number
  /** Takeoff jobs in the same list (one job history, owner 2026-11-22). */
  takeoff?: { state: ProJobsState; takeoffVisible: boolean; onOpen: (jobId: string) => void }
  /** Bar Entry barlists in the same list (staff only). */
  barEntry?: { onOpen: (jobId: string) => void }
}

// Top-bar clock + dropdown (desktop). One list: the few most recent jobs across
// Standards, Takeoff and Bar Entry, every row in the same shape (lib/jobHistory),
// then "All history" for the full page. This component only renders and
// handles focus.
export default function RecentJobsMenu({ jobs, currentId, onOpenMenu, onOpenJob, onAllJobs, unfinished = 0, takeoff, barEntry }: Props) {
  const [open, setOpen] = useState(false)
  const [barlists, setBarlists] = useState<JobSummary[] | null>(null)
  const running = takeoff?.state.running.length ?? 0
  const root = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [open])

  const focusable = () => Array.from(root.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]:not([disabled])') ?? [])

  function toggle() {
    const next = !open
    setOpen(next)
    if (next) {
      onOpenMenu()
      takeoff?.state.refresh()
      if (barEntry) listBarlists().then(setBarlists).catch(() => setBarlists([]))
      requestAnimationFrame(() => focusable()[0]?.focus())
    }
  }

  function close(focusButton = true) {
    setOpen(false)
    if (focusButton) button.current?.focus()
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'Escape') { e.preventDefault(); close() }
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
    e.preventDefault()
    const list = focusable()
    if (!list.length) return
    const i = list.indexOf(document.activeElement as HTMLButtonElement)
    const next = e.key === 'ArrowDown' ? (i + 1) % list.length : (i - 1 + list.length) % list.length
    list[next].focus()
  }

  // The job Takeoff has open (it keeps `?job=` current), if Takeoff is shown.
  const watching = open && takeoff?.takeoffVisible ? readProJobRoute(new URL(window.location.href))?.job ?? null : null
  const loading = (!!takeoff && takeoff.state.jobs === null) || (!!barEntry && barlists === null)
  const rows = !open ? [] : menuItems([
    ...standardsItems(jobs.map((j) => j.entry), jobs.flatMap((j) => (j.touchedAt != null ? [{ id: j.entry.id, at: j.touchedAt }] : [])), currentId),
    ...(takeoff ? takeoffItems(takeoff.state.jobs ?? [], takeoff.state.progress, watching) : []),
    ...(barEntry ? barEntryItems(barlists ?? []) : []),
  ])

  function openItem(item: HistoryItem) {
    close(false)
    if (item.entry) onOpenJob(item.entry.id)
    else if (item.job) takeoff?.onOpen(item.job.job_id)
    else if (item.barlist) barEntry?.onOpen(item.barlist.id)
  }

  return (
    <div className="recent-jobs" ref={root} onKeyDown={onKeyDown}>
      {/* A bare clock (owner sketch 2026-11-07): no box, no label on screen;
          the accessible name still says what it is. */}
      <button ref={button} type="button" className="recent-jobs-btn recent-jobs-icon" onClick={toggle}
        aria-haspopup="menu" aria-expanded={open} aria-label="Recent jobs"
        title={running ? `Job history: ${running} Takeoff job${running > 1 ? 's' : ''} running` : 'Job history'}>
        <svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor"
          strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="8" cy="8" r="6.2" />
          <path d="M8 4.6V8l2.4 1.5" />
        </svg>
        {running > 0 && <span className="pro-jobs-count">{running}</span>}
        {unfinished > 0 && !running && <span className="recent-jobs-dot" aria-hidden="true" />}
      </button>
      {open && (
        <div className="recent-jobs-menu job-history-menu" role="menu" aria-label="Recent jobs">
          {unfinished > 0 && (
            <button type="button" role="menuitem" className="recent-jobs-all recent-jobs-unfinished"
              onClick={() => { close(false); onAllJobs() }}>
              {unfinished} not finished
            </button>
          )}
          {rows.length === 0 && (
            <p className="recent-jobs-empty">{loading ? 'Loading…' : 'Nothing yet. Jobs you work on show up here.'}</p>
          )}
          {rows.map((item) => (
            <button key={item.key} type="button" role="menuitem"
              className={'recent-job' + (item.current ? ' is-current' : '')}
              aria-current={item.current ? 'true' : undefined}
              disabled={item.current}
              onClick={() => openItem(item)}>
              <span className="recent-job-name">{item.name}</span>
              {item.status && <span className="recent-job-status">{item.status}</span>}
              <span className="recent-job-meta">
                {[HISTORY_TOOL_LABEL[item.tool], ...item.detail, item.at != null ? relativeTime(item.at) : ''].filter(Boolean).join(' · ')}
              </span>
              {item.pct !== null && (
                <span className="pro-job-bar" aria-hidden="true"><span style={{ width: `${item.pct}%` }} /></span>
              )}
            </button>
          ))}
          <button type="button" role="menuitem" className="recent-jobs-all recent-jobs-more"
            onClick={() => { close(false); onAllJobs() }}>
            <span aria-hidden="true">⋯</span> All history
          </button>
        </div>
      )}
    </div>
  )
}
