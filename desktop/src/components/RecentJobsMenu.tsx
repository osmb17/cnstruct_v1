import { useEffect, useRef, useState } from 'react'
import type { RecentJob } from '../lib/recentJobs'
import { relativeTime, savedDate } from '../lib/recentJobs'
import { ProJobRows, type ProJobsState } from './ProJobsTray'
import { listJobs as listBarlists, type JobSummary } from '../freestyle/freestyleApi'

interface Props {
  jobs: RecentJob[]
  currentId: number | null
  onOpenMenu: () => void
  onOpenJob: (id: number) => void
  onAllJobs: () => void
  /** Work started and not saved; it is listed in Saved Jobs. */
  unfinished?: number
  /** Takeoff jobs in the same menu (one job history, owner 2026-11-22). */
  takeoff?: { state: ProJobsState; takeoffVisible: boolean; onOpen: (jobId: string) => void }
  /** Bar Entry barlists in the same menu (staff only). */
  barEntry?: { onOpen: (jobId: string) => void; onAll: () => void }
}

// Top-bar "Recent" button + dropdown (desktop, Classic). The list itself is
// ranked by lib/recentJobs; this component only renders and handles focus.
export default function RecentJobsMenu({ jobs, currentId, onOpenMenu, onOpenJob, onAllJobs, unfinished = 0, takeoff, barEntry }: Props) {
  const [open, setOpen] = useState(false)
  const [barlists, setBarlists] = useState<JobSummary[] | null>(null)
  const running = takeoff?.state.running.length ?? 0
  const sectioned = !!(takeoff || barEntry)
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

  const items = () => Array.from(root.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]:not([disabled])') ?? [])

  function toggle() {
    const next = !open
    setOpen(next)
    if (next) {
      onOpenMenu()
      takeoff?.state.refresh()
      if (barEntry) listBarlists().then(setBarlists).catch(() => setBarlists([]))
      requestAnimationFrame(() => items()[0]?.focus())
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
    const list = items()
    if (!list.length) return
    const i = list.indexOf(document.activeElement as HTMLButtonElement)
    const next = e.key === 'ArrowDown' ? (i + 1) % list.length : (i - 1 + list.length) % list.length
    list[next].focus()
  }

  const sameKey = (e: RecentJob['entry']) => `${e.project ?? ''}\u0000${e.job_number ?? ''}\u0000${e.template}`
  const repeats = new Map<string, number>()
  for (const { entry } of jobs) repeats.set(sameKey(entry), (repeats.get(sameKey(entry)) ?? 0) + 1)

  return (
    <div className="recent-jobs" ref={root} onKeyDown={onKeyDown}>
      {/* A bare clock (owner sketch 2026-11-07): no box, no label on screen;
          the accessible name still says what it is. */}
      <button ref={button} type="button" className="recent-jobs-btn recent-jobs-icon" onClick={toggle}
        aria-haspopup="menu" aria-expanded={open} aria-label="Recent jobs"
        title={running ? `Job history: ${running} Takeoff job${running > 1 ? 's' : ''} running` : sectioned ? 'Job history' : 'Recent jobs'}>
        <svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor"
          strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="8" cy="8" r="6.2" />
          <path d="M8 4.6V8l2.4 1.5" />
        </svg>
        {running > 0 && <span className="pro-jobs-count">{running}</span>}
        {unfinished > 0 && !running && <span className="recent-jobs-dot" aria-hidden="true" />}
      </button>
      {open && (
        <div className={'recent-jobs-menu' + (sectioned ? ' job-history-menu' : '')} role="menu" aria-label="Recent jobs">
          {takeoff && (<>
            <div className="job-history-head">Takeoff</div>
            <ProJobRows state={takeoff.state} takeoffVisible={takeoff.takeoffVisible}
              onOpen={(id) => { close(false); takeoff.onOpen(id) }} />
          </>)}
          {sectioned && <div className="job-history-head">Standards</div>}
          {unfinished > 0 && (
            <button type="button" role="menuitem" className="recent-jobs-all recent-jobs-unfinished"
              onClick={() => { close(false); onAllJobs() }}>
              {unfinished} not finished. Open in Saved Jobs…
            </button>
          )}
          {jobs.length === 0 ? (
            <p className="recent-jobs-empty">No saved jobs yet. Generated barlists appear here.</p>
          ) : jobs.map(({ entry, touchedAt }) => {
            const isCurrent = entry.id === currentId
            const name = entry.project || entry.template
            const when = touchedAt != null ? relativeTime(touchedAt) : `saved ${savedDate(entry.created_at)}`
            // Two instances of one structure in one job read the same otherwise;
            // number them the way the job panel does (#<saved id>).
            const kind = repeats.get(sameKey(entry))! > 1 ? `${entry.template} · #${entry.id}` : entry.template
            const meta = [entry.project ? kind : (kind !== entry.template ? `#${entry.id}` : null),
              entry.job_number ? `Job ${entry.job_number}` : null, when].filter(Boolean).join(' · ')
            return (
              <button key={entry.id} type="button" role="menuitem"
                className={'recent-job' + (isCurrent ? ' is-current' : '')}
                aria-current={isCurrent ? 'true' : undefined}
                disabled={isCurrent}
                onClick={() => { close(false); onOpenJob(entry.id) }}>
                <span className="recent-job-name">{name}</span>
                {isCurrent && <span className="recent-job-open">Open</span>}
                <span className="recent-job-meta">{meta}</span>
              </button>
            )
          })}
          <button type="button" role="menuitem" className="recent-jobs-all"
            onClick={() => { close(false); onAllJobs() }}>
            All saved jobs…
          </button>
          {barEntry && (<>
            <div className="job-history-head">Bar Entry</div>
            {barlists === null ? <p className="recent-jobs-empty">Loading…</p>
              : barlists.length === 0 ? <p className="recent-jobs-empty">No barlists yet.</p>
              : barlists.slice(0, 4).map((b) => (
                <button key={b.id} type="button" role="menuitem" className="recent-job"
                  onClick={() => { close(false); barEntry.onOpen(b.id) }}>
                  <span className="recent-job-name">{b.title || b.customer || 'Untitled barlist'}</span>
                  <span className="recent-job-meta">
                    {[b.customer && b.title ? b.customer : null, b.job_number ? `Job ${b.job_number}` : null,
                      `${b.bars} bar${b.bars === 1 ? '' : 's'}`, b.status, `saved ${savedDate(b.updated_at)}`].filter(Boolean).join(' · ')}
                  </span>
                </button>
              ))}
            <button type="button" role="menuitem" className="recent-jobs-all"
              onClick={() => { close(false); barEntry.onAll() }}>
              All barlists…
            </button>
          </>)}
        </div>
      )}
    </div>
  )
}
