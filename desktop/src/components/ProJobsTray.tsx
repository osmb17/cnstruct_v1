import { useEffect, useRef, useState } from 'react'
import { getProProgress, listProJobs, type ProJob, type ProProgressEvent } from '../proApi'
import { readProJobRoute } from '../lib/proJobRoute'
import {
  PRO_JOBS_CHANGED, finishedSince, isRunning, nextPollMs, trayStatusLabel, type FinishedJob,
} from '../lib/proJobsWatch'

/** The job Takeoff has open (it keeps `?job=` current), if Takeoff is shown. */
function watchedJob(takeoffVisible: boolean): string | null {
  return takeoffVisible ? readProJobRoute(new URL(window.location.href))?.job ?? null : null
}

export interface ProJobsState {
  jobs: ProJob[] | null
  progress: Record<string, ProProgressEvent | null>
  running: ProJob[]
  toasts: FinishedJob[]
  refresh: () => void
  dismiss: (jobId: string) => void
}

// Takeoff jobs, watched from any tab. Extraction runs on the PRO worker queue
// whatever the browser does; this is how the user sees progress and hears when
// one finishes. It only reads (GET /jobs, GET /jobs/{id}/progress): it never
// starts, extracts or cancels anything, so it cannot spend credits. Since
// 2026-11-22 the list lives in the one job history (the clock), not its own icon.
export function useProJobs(enabled: boolean, takeoffVisible: boolean): ProJobsState {
  const [jobs, setJobs] = useState<ProJob[] | null>(null)
  const [progress, setProgress] = useState<Record<string, ProProgressEvent | null>>({})
  const [toasts, setToasts] = useState<FinishedJob[]>([])
  const prevRef = useRef<ProJob[] | null>(null)
  const visibleRef = useRef(takeoffVisible)
  useEffect(() => { visibleRef.current = takeoffVisible }, [takeoffVisible])
  // Asks the poll loop (owned by the effect below) to refresh right now.
  const refreshNow = useRef<() => void>(() => {})

  useEffect(() => {
    if (!enabled) return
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
  }, [enabled])

  return {
    jobs: enabled ? jobs : null, progress, toasts,
    running: enabled ? (jobs ?? []).filter(isRunning) : [],
    refresh: () => refreshNow.current(),
    dismiss: (id) => setToasts((t) => t.filter((x) => x.job.job_id !== id)),
  }
}

/** The Takeoff rows inside the job history menu. */
export function ProJobRows({ state, takeoffVisible, onOpen }: {
  state: ProJobsState; takeoffVisible: boolean; onOpen: (jobId: string) => void
}) {
  const { jobs, progress } = state
  const watching = watchedJob(takeoffVisible)
  if (jobs === null) return <p className="recent-jobs-empty">Loading…</p>
  if (jobs.length === 0) return <p className="recent-jobs-empty">No Takeoff jobs yet. Uploaded plan sets appear here.</p>
  return <>{jobs.slice(0, 5).map((job) => {
    const ev = progress[job.job_id]
    const live = isRunning(job)
    const pct = live ? Math.max(2, ev?.pct ?? 0) : null
    return (
      <button key={job.job_id} type="button" role="menuitem"
        className={'recent-job pro-job' + (job.job_id === watching ? ' is-current' : '')}
        onClick={() => onOpen(job.job_id)}>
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
  })}</>
}

/** "Barlist ready" and friends: shown whatever tab is up. */
export function ProJobToasts({ state, onOpen }: { state: ProJobsState; onOpen: (jobId: string) => void }) {
  if (state.toasts.length === 0) return null
  return (
    <div className="pro-jobs-toasts" role="status" aria-live="polite">
      {state.toasts.map(({ job, outcome }) => (
        <div key={job.job_id} className={`pro-jobs-toast is-${outcome}`}>
          <div className="pro-jobs-toast-text">
            <strong>{outcome === 'completed' ? 'Barlist ready' : outcome === 'rendered' ? 'Sheets ready' : 'Extraction failed'}</strong>
            <span>{job.filename || job.job_id}</span>
          </div>
          <button type="button" className="btn-primary btn-source" onClick={() => { state.dismiss(job.job_id); onOpen(job.job_id) }}>
            {outcome === 'completed' ? 'Open barlist' : 'Open'}
          </button>
          <button type="button" className="pro-jobs-toast-x" aria-label="Dismiss" onClick={() => state.dismiss(job.job_id)}>×</button>
        </div>
      ))}
    </div>
  )
}
