// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  DRAFT_LIMIT, DRAFT_TTL_MS, clearUserDrafts, deleteDraft, heartbeat, isTabLive, listDrafts,
  releaseTab, storageKeyFor, writeDraft, type ClassicDraft,
} from './drafts'

const draft = (over: Partial<ClassicDraft> = {}): Omit<ClassicDraft, 'rev'> => ({
  v: 1, user: 'user_a', key: 'run-1', tab: 'tab-a', createdAt: 1, updatedAt: Date.now(),
  baseRunId: 1, baseSavedAt: null, baseline: null, template: 'G2 Expanded Inlet',
  values: { x_ext_ft: '7' }, job: { detailer: '', project: 'Bridge', jobNo: '42' },
  result: null, edited: false, reviewId: null, reviewing: false, review: null, ...over,
})

beforeEach(() => { localStorage.clear(); sessionStorage.clear() })
afterEach(() => vi.restoreAllMocks())

describe('draft storage', () => {
  it('writes compare-and-set: a second writer never overwrites silently', () => {
    const first = writeDraft(draft(), undefined)
    expect(first.ok && first.rev).toBe(1)
    // A duplicated tab that never saw rev 1 must not clobber it.
    const stale = writeDraft(draft({ values: { x_ext_ft: '9' } }), undefined)
    expect(stale).toMatchObject({ ok: false, reason: 'conflict' })
    expect(listDrafts('user_a')[0].draft?.values).toEqual({ x_ext_ft: '7' })
    const next = writeDraft(draft({ values: { x_ext_ft: '8' } }), 1)
    expect(next.ok && next.rev).toBe(2)
    expect(deleteDraft(storageKeyFor('user_a', 'run-1', 'tab-a'), 'user_a', 1)).toBe(false)   // stale rev
    expect(listDrafts('user_a')).toHaveLength(1)
  })

  it('keeps two tabs editing the same job as two separate drafts', () => {
    expect(writeDraft(draft({ tab: 'tab-a', values: { x_ext_ft: 'A' } }), undefined).ok).toBe(true)
    expect(writeDraft(draft({ tab: 'tab-b', values: { x_ext_ft: 'B' } }), undefined).ok).toBe(true)
    expect(listDrafts('user_a').map(d => d.draft?.values.x_ext_ft).sort()).toEqual(['A', 'B'])
  })

  it('scopes drafts to the user and caps them at 5 without evicting any', () => {
    for (let i = 0; i < DRAFT_LIMIT; i++) expect(writeDraft(draft({ key: `run-${i}` }), undefined).ok).toBe(true)
    expect(writeDraft(draft({ key: 'run-99' }), undefined)).toMatchObject({ ok: false, reason: 'limit' })
    expect(listDrafts('user_a')).toHaveLength(DRAFT_LIMIT)
    expect(listDrafts('user_b')).toEqual([])
    expect(listDrafts(null)).toEqual([])
    expect(writeDraft(draft({ user: 'user_b' }), undefined).ok).toBe(true)
    clearUserDrafts('user_a')
    expect(listDrafts('user_a')).toEqual([])
    expect(listDrafts('user_b')).toHaveLength(1)
  })

  it('reports a full or unavailable store instead of failing silently', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('quota', 'QuotaExceededError')
    })
    expect(writeDraft(draft(), undefined)).toMatchObject({ ok: false, reason: 'storage' })
  })

  it('drops drafts older than 14 days and keeps incompatible ones for download', () => {
    writeDraft(draft({ key: 'run-old', updatedAt: Date.now() - DRAFT_TTL_MS - 1000 }), undefined)
    localStorage.setItem(storageKeyFor('user_a', 'run-v9', 'tab-x'), JSON.stringify({ v: 9, user: 'user_a' }))
    localStorage.setItem(storageKeyFor('user_a', 'run-bad', 'tab-x'), '{not json')
    const list = listDrafts('user_a')
    expect(list.map(d => d.draft)).toEqual([null, null])
    expect(list.map(d => d.reason)).toEqual(expect.arrayContaining([
      expect.stringMatching(/different version/), expect.stringMatching(/damaged/)]))
    expect(localStorage.getItem(storageKeyFor('user_a', 'run-old', 'tab-a'))).toBeNull()
  })

  it('knows which tabs are open', () => {
    heartbeat('user_a', 'tab-a', 1000)
    expect(isTabLive('user_a', 'tab-a', 5000)).toBe(true)
    expect(isTabLive('user_a', 'tab-a', 1000 + 60_000)).toBe(false)
    releaseTab('user_a', 'tab-a')
    expect(isTabLive('user_a', 'tab-a', 1001)).toBe(false)
  })

  it('never stores credentials: only the fields it is given', () => {
    writeDraft(draft(), undefined)
    const raw = localStorage.getItem(storageKeyFor('user_a', 'run-1', 'tab-a'))!
    expect(Object.keys(JSON.parse(raw)).sort()).toEqual([
      'baseRunId', 'baseSavedAt', 'baseline', 'createdAt', 'edited', 'job', 'key', 'result', 'rev', 'review',
      'reviewId', 'reviewing', 'tab', 'template', 'updatedAt', 'user', 'v', 'values'])
  })
})
