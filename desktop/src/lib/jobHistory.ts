// One job history across the tools: Standards saved jobs, Takeoff jobs and
// Bar Entry barlists as one list of rows in one shape, so the clock menu and
// the History page never format a tool differently. Pure functions.
import type { HistoryEntry } from '../api'
import type { ProJob, ProProgressEvent } from '../proApi'
import type { JobSummary } from '../freestyle/freestyleApi'
import { TOOL_NAMES } from './toolNames'
import { isRunning, trayStatusLabel } from './proJobsWatch'
import type { RecentTouch } from './recentJobs'

export type HistoryTool = 'standards' | 'takeoff' | 'barEntry'
export const HISTORY_TOOL_LABEL: Record<HistoryTool, string> = {
  standards: TOOL_NAMES.classic, takeoff: TOOL_NAMES.pro, barEntry: TOOL_NAMES.inputter,
}
export const MENU_LIMIT = 5

export interface HistoryItem {
  /** `${tool}:${id}`: unique across the tools. */
  key: string
  tool: HistoryTool
  name: string
  jobNumber: string
  /** Last activity (ms), or null when the tool gave no usable time. */
  at: number | null
  /** The middle of the menu's meta line ("Tool · detail · when"). */
  detail: string[]
  /** The History page's Details column. */
  info: string[]
  /** One short status word or two, '' when the tool has none. */
  status: string
  /** A Takeoff job still on the worker queue, with its progress (2-100). */
  running: boolean
  pct: number | null
  /** The job on screen right now. */
  current: boolean
  entry?: HistoryEntry
  job?: ProJob
  barlist?: JobSummary
}

/** Server times: ISO with a zone, or "YYYY-MM-DD[ HH:MM[:SS]]" in server time (UTC). */
export function parseStamp(text: string | null | undefined): number | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2})(\.\d+)?)?)?\s*(Z|[+-]\d{2}:?\d{2})?$/.exec((text ?? '').trim())
  if (!m) return null
  if (m[8]) {
    const t = Date.parse((text ?? '').trim().replace(' ', 'T'))
    return Number.isFinite(t) ? t : null
  }
  return Date.UTC(+m[1], +m[2] - 1, +m[3], +(m[4] ?? 0), +(m[5] ?? 0), +(m[6] ?? 0))
}

const plural = (n: number, one: string) => `${n.toLocaleString()} ${one}${n === 1 ? '' : 's'}`
const cap = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s)

/** Standards saved jobs. `touches` (this browser's opens) only ever move a job later. */
export function standardsItems(entries: HistoryEntry[], touches: RecentTouch[] = [], currentId: number | null = null): HistoryItem[] {
  const touched = new Map(touches.map((t) => [t.id, t.at]))
  // Two instances of one structure in one job read the same otherwise;
  // number them the way the job panel does (#<saved id>).
  const sameKey = (e: HistoryEntry) => `${e.project ?? ''}\u0000${e.job_number ?? ''}\u0000${e.template}`
  const repeats = new Map<string, number>()
  for (const e of entries) repeats.set(sameKey(e), (repeats.get(sameKey(e)) ?? 0) + 1)
  return entries.map((e) => {
    const saved = parseStamp(e.created_at)
    const touch = touched.get(e.id) ?? null
    const repeat = (repeats.get(sameKey(e)) ?? 0) > 1
    const extra = [e.structure_label || '', repeat ? `#${e.id}` : ''].filter(Boolean)
    const current = e.id === currentId
    return {
      key: `standards:${e.id}`, tool: 'standards' as const, entry: e,
      name: e.project || e.template, jobNumber: e.job_number || '',
      at: touch != null && (saved == null || touch > saved) ? touch : saved,
      // Without a project the name already is the structure.
      detail: [...(e.project ? [e.template] : []), ...extra, e.job_number ? `Job ${e.job_number}` : ''].filter(Boolean),
      info: [plural(Number(e.total_bars ?? 0), 'bar'), `${Number(e.total_weight_lb ?? 0).toLocaleString()} lb`],
      status: current ? 'Open' : '', running: false, pct: null, current,
    }
  })
}

export function takeoffItems(jobs: ProJob[], progress: Record<string, ProProgressEvent | null> = {}, currentJob: string | null = null): HistoryItem[] {
  return jobs.map((j) => {
    const live = isRunning(j)
    const ev = progress[j.job_id]
    const pages = j.page_count ? plural(Number(j.page_count), 'page') : ''
    const current = j.job_id === currentJob
    const message = live ? (ev?.message || j.message || 'Waiting for a worker…') : ''
    return {
      key: `takeoff:${j.job_id}`, tool: 'takeoff' as const, job: j,
      name: j.filename || j.job_id, jobNumber: '',
      at: parseStamp(j.updated_at) ?? parseStamp(j.created_at),
      detail: [message || pages].filter(Boolean),
      info: [trayStatusLabel(j), message, pages].filter(Boolean),
      status: current && !live ? 'Open' : trayStatusLabel(j),
      running: live, pct: live ? Math.max(2, ev?.pct ?? 0) : null, current,
    }
  })
}

export function barEntryItems(barlists: JobSummary[], currentJob: string | null = null): HistoryItem[] {
  return barlists.map((b) => {
    const current = b.id === currentJob
    return {
      key: `barEntry:${b.id}`, tool: 'barEntry' as const, barlist: b,
      name: b.title || b.customer || 'Untitled barlist', jobNumber: b.job_number || '',
      at: parseStamp(b.updated_at),
      detail: [b.customer && b.title ? b.customer : '', b.job_number ? `Job ${b.job_number}` : '', plural(b.bars, 'bar')].filter(Boolean),
      info: [plural(b.bars, 'bar'), cap(b.status)],
      status: current ? 'Open' : cap(b.status), running: false, pct: null, current,
    }
  })
}

/** Most recent first; rows without a time keep their order at the end. */
export function byRecent(items: HistoryItem[]): HistoryItem[] {
  return items.map((item, i) => ({ item, i }))
    .sort((a, b) => (b.item.at ?? -Infinity) - (a.item.at ?? -Infinity) || a.i - b.i)
    .map((x) => x.item)
}

/** The clock menu: the most recent few across the tools. A running Takeoff
 *  job is always in the list, in place of the oldest row that is not running. */
export function menuItems(items: HistoryItem[], limit: number = MENU_LIMIT): HistoryItem[] {
  const sorted = byRecent(items)
  const running = sorted.filter((i) => i.running)
  const rest = sorted.filter((i) => !i.running).slice(0, Math.max(0, limit - running.length))
  const keep = new Set([...running, ...rest])
  return sorted.filter((i) => keep.has(i))
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
/** "Oct 12, 2026" in the reader's own time zone. */
export function dateText(at: number | null): string {
  if (at == null) return ''
  const d = new Date(at)
  return `${MONTHS[d.getMonth()]} ${d.getDate()}, ${d.getFullYear()}`
}

/** What the ticked Standards rows can become. One job is a Project + Job #,
 *  the same rule the server applies; rows from two jobs are never combined. */
export function packageChoice(entries: HistoryEntry[], picked: Set<number>):
  { ok: true; project: string; jobNumber: string; ids: number[] }
  | { ok: false; reason: string; needsNames?: boolean; ids?: number[] } {
  const rows = entries.filter((e) => picked.has(e.id))
  if (rows.length === 0) return { ok: false, reason: '' }
  const [first] = rows
  const unnamed = (e: HistoryEntry) => !e.project && !e.job_number
  if (rows.every(unnamed)) {
    return { ok: false, reason: 'Add a project or job number in the row to export as a job.',
             needsNames: true, ids: rows.map((e) => e.id) }
  }
  if (rows.some(unnamed)) {
    return { ok: false, reason: 'Some of these have no project or job number. Name them in their rows first.' }
  }
  if (rows.some((e) => e.project !== first.project || e.job_number !== first.job_number)) {
    return { ok: false, reason: 'Pick structures from one job. These are from different projects or job numbers.' }
  }
  return { ok: true, project: first.project, jobNumber: first.job_number, ids: rows.map((e) => e.id) }
}
