// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from 'vitest'
import type { HistoryEntry } from '../api'
import { forgetRecent, loadTouches, rankRecent, relativeTime, savedDate, touchRecent } from './recentJobs'

const entry = (id: number, over: Partial<HistoryEntry> = {}): HistoryEntry => ({
  id, created_at: `2026-10-${String(id).padStart(2, '0')} 09:00`, template: 'G2 Expanded Inlet',
  project: `P${id}`, job_number: String(id), detailer: '', mark_count: 1, total_bars: 1, total_weight_lb: 1, ...over,
})

beforeEach(() => localStorage.clear())

describe('recent jobs ranking', () => {
  it('puts jobs touched in this browser first, newest touch first, then server order', () => {
    const entries = [entry(5), entry(4), entry(3), entry(2), entry(1)]     // server: newest saved first
    const ranked = rankRecent(entries, [{ id: 2, at: 100 }, { id: 4, at: 300 }])
    expect(ranked.map(r => r.entry.id)).toEqual([4, 2, 5, 3, 1])
    expect(ranked[0].touchedAt).toBe(300)
    expect(ranked[2].touchedAt).toBeNull()
  })

  it('never shows a job twice and drops jobs the server no longer has', () => {
    const ranked = rankRecent([entry(1), entry(2), entry(1)], [{ id: 1, at: 5 }, { id: 1, at: 9 }, { id: 99, at: 50 }])
    expect(ranked.map(r => r.entry.id)).toEqual([1, 2])
    expect(ranked[0].touchedAt).toBe(9)
  })

  it('caps the list at 8', () => {
    const entries = Array.from({ length: 12 }, (_, i) => entry(i + 1))
    expect(rankRecent(entries, [])).toHaveLength(8)
  })
})

describe('recent jobs storage', () => {
  it('keeps one touch per job, newest first, per signed-in user', () => {
    touchRecent('user_a', 1, 10)
    touchRecent('user_a', 2, 20)
    touchRecent('user_a', 1, 30)
    expect(loadTouches('user_a')).toEqual([{ id: 1, at: 30 }, { id: 2, at: 20 }])
    expect(loadTouches('user_b')).toEqual([])          // another account sees nothing
    expect(forgetRecent('user_a', 1)).toEqual([{ id: 2, at: 20 }])
  })

  it('stores nothing without a user and tolerates corrupt storage', () => {
    expect(touchRecent(null, 1)).toEqual([])
    expect(localStorage.length).toBe(0)
    localStorage.setItem('cnstruct.recentJobs.v1:user_a', '{not json')
    expect(loadTouches('user_a')).toEqual([])
    localStorage.setItem('cnstruct.recentJobs.v1:user_a', JSON.stringify([{ id: 'x', at: 1 }, { id: 3, at: 2 }]))
    expect(loadTouches('user_a')).toEqual([{ id: 3, at: 2 }])
  })
})

describe('recent jobs labels', () => {
  it('formats last-opened and saved times compactly', () => {
    const now = new Date(2026, 9, 17, 15, 0).getTime()
    expect(relativeTime(now - 20_000, now)).toBe('just now')
    expect(relativeTime(now - 12 * 60_000, now)).toBe('12 min ago')
    expect(relativeTime(now - 3 * 3600_000, now)).toBe('3 h ago')
    expect(relativeTime(new Date(2026, 9, 16, 9, 0).getTime(), now)).toBe('yesterday')
    expect(relativeTime(new Date(2026, 9, 12, 9, 0).getTime(), now)).toBe('Oct 12')
    expect(savedDate('2026-10-12 09:41')).toBe('Oct 12')
  })
})
