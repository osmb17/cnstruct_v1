import { describe, expect, it } from 'vitest'
import fixture from './fixtures/g2_inlet_60ft.json'
import type { Bar, CutPlan } from '../../types'
import {
  buildStation, checkParity, fmtFtIn, markLabel, marksFor, buildMarkIndex, tagLengthIn, tagsFromBars,
} from './model'

// The fixture is a REAL response pair captured from the running API: the G2
// Inlet schedule at its default inputs, turned into tags, optimised by
// /api/cut-plan/tags at 60' stock. Nothing in it was edited by hand.
const plan = fixture.plan as unknown as CutPlan
const bars = fixture.bars as unknown as Bar[]
const tags = tagsFromBars(bars)

describe('cut station model: parity with the production plan', () => {
  const st = buildStation(plan, tags)

  it('draws exactly the plan: every block, drop, run and total', () => {
    const report = checkParity(st)
    expect(report.lines.join('\n')).toBe(report.ok ? report.lines[0] : '')
    expect(report.ok).toBe(true)
  })

  it('keeps the plan totals rather than recomputing them', () => {
    expect(st.totals.bars).toBe(plan.total_bars)
    expect(st.totals.runs).toBe(plan.total_loads)
    expect(st.totals.pieces).toBe(plan.sizes.reduce((n, s) => n + s.pieces, 0))
    expect(st.runs.length).toBe(plan.sizes.reduce((n, s) => n + s.loads.length, 0))
  })

  it('every run spans the stock length: used + drop', () => {
    for (const run of st.runs) {
      expect(run.usedIn + run.dropIn).toBeCloseTo(st.stockIn, 2)
      const drops = run.segments.filter((s) => s.kind !== 'cut')
      expect(drops.length).toBe(run.load.drop_in > 0 ? 1 : 0)
      if (drops.length) expect(drops[0].kind).toBe(run.load.is_remnant ? 'remnant' : 'waste')
    }
  })

  it('utilization is used over stock, and used never exceeds stock', () => {
    expect(st.totals.usedIn).toBeLessThanOrEqual(st.totals.stockIn)
    expect(st.totals.utilization).toBeCloseTo(st.totals.usedIn / st.totals.stockIn, 6)
  })

  it('keeps run order as the engine sequenced it', () => {
    for (const sz of st.sizes) {
      expect(sz.runs.map((r) => r.seq)).toEqual(sz.size.loads.map((l) => l.seq))
    }
  })
})

describe('cut station model: marks join back to the schedule', () => {
  const st = buildStation(plan, tags)

  it('labels a block with the schedule mark that requested that size and length', () => {
    const mk504 = bars.find((b) => b.mark === '504')!
    const hits = st.runs.flatMap((r) => r.segments.filter(
      (s) => s.kind === 'cut' && r.size === mk504.size && Math.abs(s.lengthIn - mk504.length_in) < 0.01,
    ))
    expect(hits.length).toBeGreaterThan(0)
    for (const h of hits) expect(h.label).toBe('504')
    // ...and those blocks account for every 504 on the schedule.
    const pieces = st.runs.reduce((n, r) => n + r.segments
      .filter((s) => s.label === '504' && r.size === mk504.size)
      .reduce((m, s) => m + s.count * r.bars, 0), 0)
    expect(pieces).toBe(mk504.qty)
  })

  it('never invents a mark: an unmatched length gets an empty label', () => {
    const idx = buildMarkIndex(tags)
    expect(marksFor(idx, '#5', 1234.5)).toEqual([])
    expect(markLabel([])).toBe('')
  })

  it('shows every candidate when two tags share a size and a length', () => {
    const idx = buildMarkIndex([
      { mark: '504', size: '#5', length: "5'-5 1/2\"", qty: 6 },
      { mark: '400', size: '#5', length: '5-5 1/2', qty: 5 },
      { mark: '999', size: '#4', length: '5-5 1/2', qty: 1 },
    ])
    expect(markLabel(marksFor(idx, '#5', 65.5))).toBe('504 / 400')
    expect(markLabel(marksFor(idx, '#4', 65.5))).toBe('999')
  })
})

describe('cut station model: helpers', () => {
  it('reads tag lengths the way the API does, to the 1/100 inch', () => {
    expect(tagLengthIn({ mark: '', size: '#5', length: "5'-5 1/2\"", qty: 1 })).toBe(65.5)
    expect(tagLengthIn({ mark: '', size: '#5', length: '5-5 1/2', qty: 1 })).toBe(65.5)
    expect(tagLengthIn({ mark: '', size: '#5', length: '6-3', qty: 1 })).toBe(75)
    expect(tagLengthIn({ mark: '', size: '#5', length: '5.5', qty: 1 })).toBe(66)
    expect(tagLengthIn({ mark: '', size: '#5', length: '', qty: 1 })).toBeNull()
  })

  it('formats feet-inches like the engine', () => {
    expect(fmtFtIn(65.5)).toBe("5'-5 1/2\"")
    expect(fmtFtIn(720)).toBe("60'-0\"")
    expect(fmtFtIn(0.5)).toBe("0'-1/2\"")
    expect(fmtFtIn(392.5)).toBe("32'-8 1/2\"")
  })

  it('turns schedule rows into tags without dropping any bar', () => {
    expect(tags.length).toBe(bars.filter((b) => b.qty > 0 && b.length_in > 0).length)
    expect(tags.every((t) => t.bar)).toBe(true)
  })
})
