// Background Takeoff jobs: which of the user's PRO jobs are still running and
// which just finished. The server runs every job on its worker queue whether
// or not a browser is watching, so this is bookkeeping over GET /jobs, never a
// source of truth of its own. Pure functions so the tray can be tested without
// timers or network.

import type { ProJob } from '../proApi'

export const RUNNING_STATUSES = new Set(['queued', 'processing'])

export function isRunning(job: Pick<ProJob, 'status'>): boolean {
  return RUNNING_STATUSES.has(String(job.status))
}

/** Event the Takeoff screen fires after it starts work on the server, so the
 *  tray refreshes now instead of on its next idle poll. */
export const PRO_JOBS_CHANGED = 'cnstruct:pro-jobs-changed'

export function announceProJobsChanged() {
  try { window.dispatchEvent(new Event(PRO_JOBS_CHANGED)) } catch { /* no window in tests */ }
}

export interface FinishedJob {
  job: ProJob
  /** 'completed' = a barlist is ready; 'failed' = it stopped with an error;
   *  'rendered' = the sheets of a new upload are ready to look at. */
  outcome: 'completed' | 'failed' | 'rendered'
}

/**
 * Jobs that were running in `prev` and are terminal in `next`. Only a job this
 * browser actually SAW running can "finish": a completed job that is merely
 * new to the list (first load, or older than the last poll's window) is
 * history, not news, and must not raise a "barlist ready" signal.
 */
export function finishedSince(prev: ProJob[] | null, next: ProJob[]): FinishedJob[] {
  if (!prev) return []
  const wasRunning = new Set(prev.filter(isRunning).map((j) => j.job_id))
  const out: FinishedJob[] = []
  for (const j of next) {
    if (!wasRunning.has(j.job_id)) continue
    const st = String(j.status)
    if (st === 'completed' || st === 'failed' || st === 'rendered') out.push({ job: j, outcome: st })
  }
  return out
}

/** Poll faster while anything runs; slow idle poll catches jobs started in
 *  another tab or from an order attachment. */
export function nextPollMs(jobs: ProJob[] | null): number {
  return jobs?.some(isRunning) ? 5_000 : 30_000
}

/** Short status words for the tray row. */
export function trayStatusLabel(job: ProJob): string {
  switch (String(job.status)) {
    case 'queued': return 'Queued'
    case 'processing': return 'Running'
    case 'rendered': return 'Sheets ready'
    case 'completed': return 'Barlist ready'
    case 'failed': return 'Failed'
    default: return String(job.status || 'Unknown')
  }
}
