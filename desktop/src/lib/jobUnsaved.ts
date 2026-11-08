import type { StoredDraft } from './drafts'
import { relativeTime } from './recentJobs'

type JobKey = { project?: string | null; jobNo?: string | null }

// Same job exactly as the server groups one (api/job_package.py _same_job):
// Project and Job # equal as typed. Looser matching here would list work that
// lands in a different job once it is saved. A blank job (neither typed)
// never matches, so loose scratch work is not pulled into a job.
export function sameJob(a: JobKey, b: JobKey): boolean {
  const ap = a.project ?? '', aj = a.jobNo ?? ''
  if (!ap.trim() && !aj.trim()) return false
  return ap === (b.project ?? '') && aj === (b.jobNo ?? '')
}

/** A structure workspace this tab keeps in the background (not the visible one). */
export interface OpenWorkspace {
  name: string                 // picker name, the workspace's identity in this tab
  job: JobKey
  draftKey: string | null      // set while it has unsaved changes (its draft is kept)
  runId: number | null         // the saved structure it continues, if any
  hasResult: boolean
}

export interface UnsavedEntry {
  key: string
  label: string
  detail: string
  kind: 'open' | 'stored'
  workspace?: string           // kind 'open': the workspace to switch to
  stored?: StoredDraft         // kind 'stored': the draft to restore / discard
}

/**
 * This job's unsaved work outside the visible workspace: background workspaces
 * of this tab with unsaved changes, then drafts kept in this browser from other
 * tabs or earlier sessions (`stored` already excludes this tab's own drafts).
 * Newest stored draft first. Unreadable drafts are left to the draft banner.
 */
export function unsavedForJob(job: JobKey, open: OpenWorkspace[], stored: StoredDraft[],
  now: number = Date.now()): UnsavedEntry[] {
  const fromTab: UnsavedEntry[] = open
    .filter(w => w.draftKey && sameJob(job, w.job))
    .map(w => ({
      key: `open:${w.name}`, label: w.name, kind: 'open' as const, workspace: w.name,
      detail: w.runId != null ? 'unsaved changes, open in this tab'
        : w.hasResult ? 'generated, not saved yet' : 'not generated yet',
    }))
  const fromBrowser: UnsavedEntry[] = stored
    .filter(s => s.draft && sameJob(job, s.draft.job))
    .sort((a, b) => b.draft!.updatedAt - a.draft!.updatedAt)
    .map(s => ({
      key: `stored:${s.storageKey}`, label: s.draft!.template, kind: 'stored' as const, stored: s,
      detail: `draft, edited ${relativeTime(s.draft!.updatedAt, now)}`,
    }))
  return [...fromTab, ...fromBrowser]
}
