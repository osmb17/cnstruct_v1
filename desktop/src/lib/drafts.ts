import type { FormState, GenerateResult } from '../types'

// Classic draft recovery (Phase 1E).
//
// Unfinished Classic work is kept in this browser's localStorage, one record
// per (signed-in user, workspace, tab), so a refresh, a closed tab or a crash
// never loses it. Records hold only what the Classic workspace needs to come
// back: structure, inputs, job info, the generated rows (with their engine-run
// identity) and the review draft. Never images, PDFs, tokens or credentials.
//
// Multi-tab safety: every tab writes only its own records (the tab id is part
// of the storage key), and every write is compare-and-set on a revision number,
// so even a duplicated tab (same sessionStorage, same tab id) can never
// silently overwrite another window's draft: the writer detects the conflict
// and forks to a new tab id instead.

export const DRAFT_VERSION = 1
export const DRAFT_LIMIT = 5
export const DRAFT_TTL_MS = 14 * 24 * 3600_000
export const TAB_LIVE_MS = 20_000
const PREFIX = 'cnstruct.draft.v1:'
const TABS_PREFIX = 'cnstruct.draftTabs.v1:'
const TAB_KEY = 'cnstruct.draftTab'
const SIGN_OUT_KEY = 'cnstruct.draftSignOut.v1'

// unit: optional so baselines saved before the Unit field still load ('' then).
export interface DraftBaseline { template: string; values: FormState; project: string; jobNo: string; unit?: string }

export interface ReviewDraftState {
  rows: unknown[]
  nextKey: number
  overallNote: string
  savedFingerprint: string
  fingerprint: string
  changeCount: number
}

export interface ClassicDraft {
  v: number
  user: string
  key: string                  // workspace identity: run-<savedJobId> | new-<uuid>
  tab: string
  rev: number
  createdAt: number
  updatedAt: number
  baseRunId: number | null     // saved job this draft continues, if any
  baseSavedAt: string | null   // that job's saved time when the draft began
  baseline: DraftBaseline | null
  template: string
  values: FormState
  job: { detailer: string; project: string; jobNo: string; unit?: string }
  result: GenerateResult | null
  edited: boolean
  reviewId: number | null
  reviewing: boolean
  review: ReviewDraftState | null
}

export interface StoredDraft {
  storageKey: string
  draft: ClassicDraft | null   // null: unreadable / incompatible (kept for download)
  raw: string
  reason?: string
}

export type WriteResult =
  | { ok: true; rev: number; storageKey: string }
  | { ok: false; reason: 'conflict' | 'limit' | 'storage'; message: string }

const enc = (s: string) => encodeURIComponent(s)
export const userPrefix = (user: string) => `${PREFIX}${enc(user)}:`
export const storageKeyFor = (user: string, key: string, tab: string) => `${userPrefix(user)}${key}:${tab}`

function randomId(): string {
  try { return crypto.randomUUID() } catch {
    return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
  }
}
export const newWorkspaceKey = () => `new-${randomId()}`

/** This tab's id: kept in sessionStorage, so a refresh is the same tab. */
export function currentTabId(): string {
  try {
    const t = sessionStorage.getItem(TAB_KEY)
    if (t) return t
    const id = randomId()
    sessionStorage.setItem(TAB_KEY, id)
    return id
  } catch {
    return randomId()
  }
}

/** A new id for this tab (after a conflict with a duplicated tab). */
export function forkTabId(): string {
  const id = randomId()
  try { sessionStorage.setItem(TAB_KEY, id) } catch { /* in-memory only */ }
  return id
}

function compatible(d: unknown, user: string): d is ClassicDraft {
  const x = d as ClassicDraft
  return !!x && x.v === DRAFT_VERSION && x.user === user && typeof x.key === 'string'
    && typeof x.tab === 'string' && typeof x.template === 'string' && !!x.template
    && typeof x.values === 'object' && x.values !== null && typeof x.rev === 'number'
    && typeof x.updatedAt === 'number' && !!x.job
}

function readKey(storageKey: string, user: string): StoredDraft | null {
  let raw: string | null
  try { raw = localStorage.getItem(storageKey) } catch { return null }
  if (raw == null) return null
  try {
    const d = JSON.parse(raw)
    if (compatible(d, user)) return { storageKey, draft: d, raw }
    return { storageKey, draft: null, raw,
      reason: d && typeof d === 'object' && 'v' in d && d.v !== DRAFT_VERSION
        ? 'This draft was saved by a different version of CNSTRUCT.'
        : 'This draft is incomplete or damaged.' }
  } catch {
    return { storageKey, draft: null, raw, reason: 'This draft is damaged and cannot be opened.' }
  }
}

function userKeys(user: string): string[] {
  const out: string[] = []
  try {
    const p = userPrefix(user)
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i)
      if (k && k.startsWith(p)) out.push(k)
    }
  } catch { /* storage unavailable */ }
  return out
}

/** Every stored draft for this user, newest first. Expired drafts are deleted. */
export function listDrafts(user: string | null, now = Date.now()): StoredDraft[] {
  if (!user) return []
  const out: StoredDraft[] = []
  for (const k of userKeys(user)) {
    const s = readKey(k, user)
    if (!s) continue
    if (s.draft && now - s.draft.updatedAt > DRAFT_TTL_MS) {
      try { localStorage.removeItem(k) } catch { /* ignore */ }
      continue
    }
    out.push(s)
  }
  return out.sort((a, b) => (b.draft?.updatedAt ?? 0) - (a.draft?.updatedAt ?? 0))
}

export function readDraft(storageKey: string, user: string): StoredDraft | null {
  return readKey(storageKey, user)
}

/**
 * Compare-and-set write. `expectRev` is the revision this tab last wrote to
 * this exact key (undefined if it never wrote it). Never overwrites a record
 * someone else changed; never creates a sixth draft for the user.
 */
export function writeDraft(draft: Omit<ClassicDraft, 'rev'>, expectRev: number | undefined): WriteResult {
  const storageKey = storageKeyFor(draft.user, draft.key, draft.tab)
  const existing = readKey(storageKey, draft.user)
  const currentRev = existing?.draft?.rev
  if (existing && currentRev !== expectRev) {
    return { ok: false, reason: 'conflict', message: 'This draft was changed in another window.' }
  }
  if (!existing && userKeys(draft.user).length >= DRAFT_LIMIT) {
    return { ok: false, reason: 'limit',
      message: `${DRAFT_LIMIT} unsaved drafts are already stored. Restore or discard one so this work can be kept.` }
  }
  const rev = (expectRev ?? 0) + 1
  try {
    localStorage.setItem(storageKey, JSON.stringify({ ...draft, rev }))
  } catch (e) {
    return { ok: false, reason: 'storage',
      message: `Browser storage is unavailable or full (${(e as Error).name || 'error'}).` }
  }
  return { ok: true, rev, storageKey }
}

/** Delete a draft; with `expectRev`, only if nobody changed it since. */
export function deleteDraft(storageKey: string, user: string, expectRev?: number): boolean {
  if (expectRev !== undefined) {
    const s = readKey(storageKey, user)
    if (s?.draft && s.draft.rev !== expectRev) return false
  }
  try { localStorage.removeItem(storageKey); return true } catch { return false }
}

/** Remove every draft (and the tab registry) of a user. Used on sign-out. */
export function clearUserDrafts(user: string) {
  for (const k of userKeys(user)) {
    try { localStorage.removeItem(k) } catch { /* ignore */ }
  }
  try { localStorage.removeItem(TABS_PREFIX + enc(user)) } catch { /* ignore */ }
}

// ── Tab liveness: which other tabs are open right now ───────────────────────

function readTabs(user: string): Record<string, number> {
  try {
    const t = JSON.parse(localStorage.getItem(TABS_PREFIX + enc(user)) ?? '{}')
    return t && typeof t === 'object' ? t : {}
  } catch { return {} }
}

export function heartbeat(user: string | null, tab: string, now = Date.now()) {
  if (!user) return
  const tabs = readTabs(user)
  for (const [t, at] of Object.entries(tabs)) if (now - at > TAB_LIVE_MS * 3) delete tabs[t]
  tabs[tab] = now
  try { localStorage.setItem(TABS_PREFIX + enc(user), JSON.stringify(tabs)) } catch { /* not business data */ }
}

export function releaseTab(user: string | null, tab: string) {
  if (!user) return
  const tabs = readTabs(user)
  delete tabs[tab]
  try { localStorage.setItem(TABS_PREFIX + enc(user), JSON.stringify(tabs)) } catch { /* ignore */ }
}

export function isTabLive(user: string, tab: string, now = Date.now()): boolean {
  const at = readTabs(user)[tab]
  return typeof at === 'number' && now - at < TAB_LIVE_MS
}

// ── Display helpers ─────────────────────────────────────────────────────────

export const draftName = (d: ClassicDraft) => d.job.project || d.template

export function draftDownload(s: StoredDraft): { filename: string; body: string } {
  const name = (s.draft ? draftName(s.draft) : 'draft').replace(/[^\w.-]+/g, '_').slice(0, 40)
  const day = new Date(s.draft?.updatedAt ?? Date.now()).toISOString().slice(0, 10)
  return { filename: `cnstruct-draft-${name}-${day}.json`, body: s.raw }
}

// ── Explicit sign-out ───────────────────────────────────────────────────────
// Drafts are deleted only when the user deliberately signs out (or after 14
// days). A session that merely expires keeps them for when the same user signs
// back in; they are keyed by user id, so no other account ever sees them.

export interface SignOutMark { user: string; session: string | null; at: number }

export function markSignOut(user: string, session: string | null, now = Date.now()) {
  try { localStorage.setItem(SIGN_OUT_KEY, JSON.stringify({ user, session, at: now })) } catch { /* ignore */ }
}

export function readSignOutMark(): SignOutMark | null {
  try {
    const m = JSON.parse(localStorage.getItem(SIGN_OUT_KEY) ?? 'null')
    return m && typeof m.user === 'string' && typeof m.at === 'number' ? m : null
  } catch { return null }
}

export function clearSignOutMark() {
  try { localStorage.removeItem(SIGN_OUT_KEY) } catch { /* ignore */ }
}

/** Delete every user's drafts older than 14 days (data minimisation). */
export function purgeExpiredDrafts(now = Date.now()) {
  try {
    const keys: string[] = []
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i)
      if (k && k.startsWith(PREFIX)) keys.push(k)
    }
    for (const k of keys) {
      try {
        const d = JSON.parse(localStorage.getItem(k) ?? 'null')
        if (d && typeof d.updatedAt === 'number' && now - d.updatedAt > DRAFT_TTL_MS) localStorage.removeItem(k)
      } catch { /* unreadable drafts stay until their user discards them */ }
    }
  } catch { /* storage unavailable */ }
}
