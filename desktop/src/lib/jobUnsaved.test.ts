import { describe, expect, it } from 'vitest'
import type { ClassicDraft, StoredDraft } from './drafts'
import { sameJob, unsavedForJob, type OpenWorkspace } from './jobUnsaved'

const NOW = Date.parse('2026-11-07T20:00:00Z')
const JOB = { project: 'Bridge 4', jobNo: '1679' }

const ws = (over: Partial<OpenWorkspace>): OpenWorkspace => ({
  name: 'Straight Headwall', job: JOB, draftKey: 'new-a', runId: null, hasResult: false, ...over,
})
const stored = (over: Partial<ClassicDraft>, storageKey = 'k1'): StoredDraft => ({
  storageKey, raw: '{}',
  draft: {
    v: 1, user: 'u', key: 'new-b', tab: 't2', rev: 1, createdAt: NOW - 600_000, updatedAt: NOW - 120_000,
    baseRunId: null, baseSavedAt: null, baseline: null, template: 'G2 Inlet', values: {},
    job: { detailer: '', project: 'Bridge 4', jobNo: '1679' }, result: null, edited: false,
    reviewId: null, reviewing: false, review: null, ...over,
  },
})

describe('sameJob', () => {
  it('matches Project and Job # exactly, as the server groups a job', () => {
    expect(sameJob(JOB, { project: 'Bridge 4', jobNo: '1679' })).toBe(true)
    expect(sameJob(JOB, { project: 'bridge 4', jobNo: '1679' })).toBe(false)
    expect(sameJob(JOB, { project: 'Bridge 4 ', jobNo: '1679' })).toBe(false)
    expect(sameJob(JOB, { project: 'Bridge 4', jobNo: '1680' })).toBe(false)
  })

  it('never pulls blank-job scratch work into a job', () => {
    expect(sameJob({ project: '', jobNo: '' }, { project: '', jobNo: '' })).toBe(false)
    expect(sameJob({ project: ' ', jobNo: undefined }, { project: ' ', jobNo: '' })).toBe(false)
  })

  it('a job with only a number still matches', () => {
    expect(sameJob({ project: '', jobNo: '42' }, { project: '', jobNo: '42' })).toBe(true)
  })
})

describe('unsavedForJob', () => {
  it('lists unsaved background workspaces of this job, then its stored drafts', () => {
    const list = unsavedForJob(JOB, [
      ws({}),
      ws({ name: 'G2 Inlet', draftKey: null }),                        // nothing unsaved
      ws({ name: 'Junction Structure', job: { project: 'Other', jobNo: '1679' } }),
    ], [stored({})], NOW)
    expect(list.map(u => [u.kind, u.label, u.detail])).toEqual([
      ['open', 'Straight Headwall', 'not generated yet'],
      ['stored', 'G2 Inlet', 'draft, edited 2 min ago'],
    ])
    expect(list[0].workspace).toBe('Straight Headwall')
    expect(list[1].stored?.storageKey).toBe('k1')
  })

  it('says what kind of unsaved work a background workspace holds', () => {
    const details = unsavedForJob(JOB, [
      ws({ name: 'A' }), ws({ name: 'B', hasResult: true }), ws({ name: 'C', runId: 12, hasResult: true }),
    ], [], NOW).map(u => u.detail)
    expect(details).toEqual(['not generated yet', 'generated, not saved yet', 'unsaved changes, open in this tab'])
  })

  it('orders stored drafts newest first and leaves unreadable ones to the banner', () => {
    const list = unsavedForJob(JOB, [], [
      stored({ template: 'Old', updatedAt: NOW - 3_600_000 }, 'old'),
      { storageKey: 'bad', raw: 'x', draft: null, reason: 'unreadable' },
      stored({ template: 'New', updatedAt: NOW - 30_000 }, 'new'),
      stored({ template: 'Elsewhere', job: { detailer: '', project: 'Bridge 5', jobNo: '1679' } }, 'other'),
    ], NOW)
    expect(list.map(u => u.label)).toEqual(['New', 'Old'])
  })

  it('shows nothing for a blank job', () => {
    expect(unsavedForJob({ project: '', jobNo: '' }, [ws({ job: { project: '', jobNo: '' } })], [], NOW)).toEqual([])
  })
})
