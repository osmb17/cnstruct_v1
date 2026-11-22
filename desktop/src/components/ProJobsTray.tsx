import { useEffect, useRef, useState } from 'react'
import { getProProgress, listProJobs, type ProJob, type ProProgressEvent } from '../proApi'
import { readProJobRoute } from '../lib/proJobRoute'
import {
  PRO_JOBS_CHANGED, finishedSince, isRunning, nextPollMs, trayStatusLabel, type FinishedJob,
} from '../lib/proJobsWatch'

interface Props {
  /** Open a PRO job in the Takeoff screen (and switch to it). */
  onOpenJob: (jobId: string) => void
  /** Takeoff is the visible tab. A job finishing on screen in front of the
   *  user needs no toast: they are watching it. */
  takeoffVisible: boolean
}

/** The job Takeoff has open (it keeps `?job=` current), if Takeoff is shown. */
function watchedJob(takeoffVisible: boolean): string | null {
  return takeoffVisible ? readProJobRoute(new URL(window.location.href))?.job ?? null : null
}

// Top-bar Takeoff jobs tray. Extraction runs on the PRO worker queue whatever
// the browser does; this tray is how the user finds those jobs again from any
// tab, sees progress while they run, and hears when one finishes. It only
// reads (GET /jobs, GET /jobs/{id}/progress): it never starts, extracts or
// cancels anything, so it cannot spend credits.
export default function ProJobsTray({ onOpenJob, takeoffVisible }: Props) {
  const [jobs, setJobs] = useState<ProJob[] | null>(null)
  const [progress, setProgress] = useState<Record<string, ProProgressEvent | null>>({})
  const [open, setOpen] = useState(false)
  const [toasts, setToasts] = useState<FinishedJob[]>([])
  const prevRef = useRef<ProJob[] | null>(null)
  const visibleRef = useRef(takeoffVisible)
  useEffect(() => { visibleRef.current = takeoffVisible }, [takeoffVisible])
  const root = useRef<HTMLDivElement>(null)

  // Asks the poll loop (owned by the effect below) to refresh right now.
  const refreshNow = useRef<() => void>(() => {})

  useEffect(() => {
    let alive = true
    let timer: ReturnType<typeof setTimeout> | null = null
    const refresh = async () => {
      if (timer) { clearTimeout(timer); timer = null }
      let next: ProJob[] | null = prevRef.current
      try {
        next = await listProJobs(15)
        if (!alive) return
        const done = finishedSince(prevRef.current, next)
          .filter((f) => f.job.job_id !== watchedJob(visibleRef.current))
        if (done.length) {
          setToasts((t) => [...done, ...t.filter((x) => !done.some((d) => d.job.job_id === x.job.job_id))].slice(0, 3))
        }
        prevRef.current = next
        setJobs(next)
        const evs = await Promise.all(next.filter(isRunning).map((r) =>
          getProProgress(r.job_id).then((e) => [r.job_id, e] as const).catch(() => [r.job_id, null] as const)))
        if (alive) setProgress(Object.fromEntries(evs))
      } catch {
        // Backend unreachable or signed out: keep the last list, try again later.
      } finally {
        if (alive) timer = setTimeout(() => { void refresh() }, nextPollMs(next))
      }
    }
    refreshNow.current = () => { void refresh() }
    void refresh()
    const onChanged = () => { void refresh() }
    window.addEventListener(PRO_JOBS_CHANGED, onChanged)
    return () => {
      alive = false
      window.removeEventListener(PRO_JOBS_CHANGED, onChanged)
      if (timer) clearTimeout(timer)
    }
  }, [])

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [open])

  const running = (jobs ?? []).filter(isRunning)
  const watchingJobId = open ? watchedJob(takeoffVisible) : null
  const dismiss = (id: string) => setToasts((t) => t.filter((x) => x.job.job_id !== id))
  const openJob = (id: string) => { setOpen(false); dismiss(id); onOpenJob(id) }

  return (
    <div className="pro-jobs-tray recent-jobs" ref={root}>
      <button type="button" className="recent-jobs-btn recent-jobs-icon pro-jobs-btn"
        onClick={() => { const n = !open; setOpen(n); if (n) refreshNow.current() }}
        aria-haspopup="menu" aria-expanded={open}
        aria-label={running.length ? `Takeoff jobs, ${running.length} running` : 'Takeoff jobs'}
        title={running.length ? `Takeoff jobs: ${running.length} running` : 'Takeoff jobs'}>
        <svg width="17" height="17" viewBox="0 0 16 16" fill="none" stroke="currentColor"
          strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <rect x="2.5" y="1.8" width="11" height="12.4" rx="1.4" />
          <path d="M5 5.2h6M5 8h6M5 10.8h3.5" />
        </svg>
        {running.length > 0 && <span className="pro-jobs-count">{running.length}</span>}
      </button>

      {open && (
        <div className="recent-jobs-menu pro-jobs-menu" role="menu" aria-label="Takeoff jobs">
          <div className="pro-jobs-head">Takeoff jobs</div>
          {jobs === null ? (
            <p className="recent-jobs-empty">Loading…</p>
          ) : jobs.length === 0 ? (
            <p className="recent-jobs-empty">No Takeoff jobs yet. Uploaded plan sets appear here.</p>
          ) : jobs.map((job) => {
            const ev = progress[job.job_id]
            const live = isRunning(job)
            const pct = live ? Math.max(2, ev?.pct ?? 0) : null
            return (
              <button key={job.job_id} type="button" role="menuitem"
                className={'recent-job pro-job' + (job.job_id === watchingJobId ? ' is-current' : '')}
                onClick={() => openJob(job.job_id)}>
                <span className="recent-job-name">{job.filename || job.job_id}</span>
                <span className={`pro-job-status is-${String(job.status)}`}>{trayStatusLabel(job)}</span>
                <span className="recent-job-meta">
                  {live ? (ev?.message || job.message || 'Waiting for a worker…') : (job.updated_at ?? job.created_at ?? '').slice(0, 16).replace('T', ' ')}
                </span>
                {pct !== null && (
                  <span className="pro-job-bar" aria-hidden="true"><span style={{ width: `${pct}%` }} /></span>
                )}
              </button>
            )
          })}
        </div>
      )}

      {toasts.length > 0 && (
        <div className="pro-jobs-toasts" role="status" aria-live="polite">
          {toasts.map(({ job, outcome }) => (
            <div key={job.job_id} className={`pro-jobs-toast is-${outcome}`}>
              <div className="pro-jobs-toast-text">
                <strong>{outcome === 'completed' ? 'Barlist ready' : outcome === 'rendered' ? 'Sheets ready' : 'Extraction failed'}</strong>
                <span>{job.filename || job.job_id}</span>
              </div>
              <button type="button" className="btn-primary btn-source" onClick={() => openJob(job.job_id)}>
                {outcome === 'completed' ? 'Open barlist' : 'Open'}
              </button>
              <button type="button" className="pro-jobs-toast-x" aria-label="Dismiss" onClick={() => dismiss(job.job_id)}>×</button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
