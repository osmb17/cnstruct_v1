import type { HistoryEntry } from '../api'

// Recently opened / generated Classic jobs.
//
// The saved jobs themselves live on the server (`/api/history`, one entry per
// template + project + job #). This module only remembers, in this browser and
// per signed-in user, WHEN each saved job was last opened or generated here, so
// the top-bar Recent menu can order by what the detailer actually touched.
// Nothing is stored about the job beyond its saved-job id and a timestamp.

export const RECENT_LIMIT = 8
const KEEP = 50                       // touches remembered per user (pruned)
const KEY_PREFIX = 'cnstruct.recentJobs.v1:'

export interface RecentTouch { id: number; at: number }
export interface RecentJob {
  entry: HistoryEntry
  /** Last opened/generated in this browser (ms), or null if only known from the server. */
  touchedAt: number | null
}

const storageKey = (user: string) => KEY_PREFIX + user

export function loadTouches(user: string | null): RecentTouch[] {
  if (!user) return []
  try {
    const raw = window.localStorage.getItem(storageKey(user))
    const data = raw ? JSON.parse(raw) : []
    if (!Array.isArray(data)) return []
    return data.filter((t): t is RecentTouch =>
      t && Number.isInteger(t.id) && typeof t.at === 'number' && Number.isFinite(t.at))
  } catch {
    return []
  }
}

function save(user: string, touches: RecentTouch[]) {
  try {
    window.localStorage.setItem(storageKey(user), JSON.stringify(touches.slice(0, KEEP)))
  } catch { /* storage unavailable or full: the menu falls back to server order */ }
}

/** Record that a saved job was opened or generated now. One entry per id. */
export function touchRecent(user: string | null, id: number, at: number = Date.now()): RecentTouch[] {
  if (!user) return []
  const next = [{ id, at }, ...loadTouches(user).filter(t => t.id !== id)]
  save(user, next)
  return next
}

/** Forget a saved job (deleted or no longer available). */
export function forgetRecent(user: string | null, id: number): RecentTouch[] {
  if (!user) return []
  const next = loadTouches(user).filter(t => t.id !== id)
  save(user, next)
  return next
}

/**
 * The Recent list: saved jobs touched in this browser first (most recent
 * touch first), then the remaining saved jobs in the server's order (newest
 * saved first). Only jobs that still exist on the server appear, each once.
 * Client and server clocks are never compared with each other.
 */
export function rankRecent(entries: HistoryEntry[], touches: RecentTouch[],
                           limit: number = RECENT_LIMIT): RecentJob[] {
  const byId = new Map(entries.map(e => [e.id, e]))
  const out: RecentJob[] = []
  const seen = new Set<number>()
  for (const t of [...touches].sort((a, b) => b.at - a.at)) {
    const entry = byId.get(t.id)
    if (!entry || seen.has(t.id)) continue
    seen.add(t.id)
    out.push({ entry, touchedAt: t.at })
  }
  for (const entry of entries) {
    if (seen.has(entry.id)) continue
    seen.add(entry.id)
    out.push({ entry, touchedAt: null })
  }
  return out.slice(0, limit)
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "just now", "12 min ago", "3 h ago", "yesterday", "Oct 12". */
export function relativeTime(at: number, now: number = Date.now()): string {
  const min = Math.floor(Math.max(0, now - at) / 60000)
  if (min < 1) return 'just now'
  if (min < 60) return `${min} min ago`
  const then = new Date(at)
  const today = new Date(now)
  const sameDay = then.toDateString() === today.toDateString()
  if (sameDay) return `${Math.floor(min / 60)} h ago`
  const yesterday = new Date(now - 86400000)
  if (then.toDateString() === yesterday.toDateString()) return 'yesterday'
  return `${MONTHS[then.getMonth()]} ${then.getDate()}`
}

/** Server timestamps are "YYYY-MM-DD[ HH:MM]" in server time: show the date only. */
export function savedDate(createdAt: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(createdAt || '')
  if (!m) return createdAt || ''
  return `${MONTHS[Number(m[2]) - 1] ?? m[2]} ${Number(m[3])}`
}
