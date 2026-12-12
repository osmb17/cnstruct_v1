import { describe, expect, it } from 'vitest'
import type { HistoryEntry } from '../api'
import { barEntryItems, byRecent, dateText, menuItems, parseStamp, standardsItems, takeoffItems } from './jobHistory'

const entry = (id: number, over: Partial<HistoryEntry> = {}): HistoryEntry => ({
  id, created_at: '2026-10-12 09:00', template: 'G2 Inlet', project: `Project ${id}`, job_number: '',
  detailer: '', mark_count: 1, total_bars: 2, total_weight_lb: 1234, ...over,
})

describe('parseStamp', () => {
  it('reads server times with and without a zone as the same instant', () => {
    const t = Date.UTC(2026, 9, 12, 9, 0, 0)
    expect(parseStamp('2026-10-12 09:00')).toBe(t)
    expect(parseStamp('2026-10-12T09:00:00')).toBe(t)
    expect(parseStamp('2026-10-12T09:00:00.000000+00:00')).toBe(t)
    expect(parseStamp('2026-10-12T02:00:00-07:00')).toBe(t)
    expect(parseStamp('2026-10-12T09:00:00Z')).toBe(t)
    expect(parseStamp('2026-10-12')).toBe(Date.UTC(2026, 9, 12))
  })
  it('gives null for anything else', () => {
    for (const bad of ['', null, undefined, 'yesterday', '12/10/2026']) expect(parseStamp(bad)).toBeNull()
  })
})

describe('one list of rows', () => {
  it('a job opened in this browser after it was saved counts as that recent, never older', () => {
    const saved = Date.UTC(2026, 9, 12, 9, 0, 0)
    const [a, b] = standardsItems([entry(1), entry(2)], [{ id: 1, at: saved + 5000 }, { id: 2, at: saved - 5000 }])
    expect(a.at).toBe(saved + 5000)
    expect(b.at).toBe(saved)
  })
  it('sorts newest first and keeps rows without a time last, in their order', () => {
    const items = byRecent([
      ...standardsItems([entry(1, { created_at: '' }), entry(2, { created_at: '2026-10-01' }), entry(3, { created_at: 'unknown' })]),
      ...takeoffItems([{ job_id: 'J1', status: 'completed', updated_at: '2026-10-03T00:00:00Z' }]),
      ...barEntryItems([{ id: 'fs_1', title: 'T', customer: '', job_number: '', status: 'review', version: 1, updated_at: '2026-10-02T00:00:00+00:00', updated_by: '', bars: 1 }]),
    ])
    expect(items.map((i) => i.key)).toEqual(['takeoff:J1', 'barEntry:fs_1', 'standards:2', 'standards:1', 'standards:3'])
    expect(items.map((i) => i.status)).toEqual(['Barlist ready', 'Review', '', '', ''])
    expect(items[1].info).toEqual(['1 bar', 'Review'])
    expect(items[2].info).toEqual(['2 bars', '1,234 lb'])
  })
  it('the menu keeps five, and never drops a running job', () => {
    const old = takeoffItems([{ job_id: 'RUN', status: 'queued', updated_at: '2026-01-01T00:00:00Z' }])
    const recent = standardsItems([1, 2, 3, 4, 5, 6].map((n) => entry(n, { created_at: `2026-10-0${n} 09:00` })))
    const menu = menuItems([...recent, ...old])
    expect(menu.map((i) => i.key)).toEqual(['standards:6', 'standards:5', 'standards:4', 'standards:3', 'takeoff:RUN'])
    expect(menuItems(recent).map((i) => i.key)).toEqual(['standards:6', 'standards:5', 'standards:4', 'standards:3', 'standards:2'])
  })
  it('writes a date the same way for every tool', () => {
    expect(dateText(new Date(2026, 9, 5, 12).getTime())).toBe('Oct 5, 2026')
    expect(dateText(null)).toBe('')
  })
})
