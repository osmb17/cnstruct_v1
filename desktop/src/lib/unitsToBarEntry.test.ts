import { describe, expect, it } from 'vitest'
import { evaluateBar } from '../freestyle/barModel'
import { PROPOSED_BY, sectionToBarEntry } from './unitsToBarEntry'
import type { RosterSection } from '../api'

// Synthetic job: no customer, job name or job number from a real request.
const JOB = { project: 'Sample Rd Storm Drain', jobNumber: 'T-1001', customer: 'Sample Contractor', shipTo: '', detailer: 'QA' }
const bar = (over: Partial<RosterSection['bars'][number]>): RosterSection['bars'][number] => ({
  qty: 13, size: '#4', length_in: 264, shape: 'Str', grade: null, mark: '', as_written: 'extra #4, 22 ft, 13 EA', ...over,
})
const section = (bars: RosterSection['bars'], unit = ''): RosterSection =>
  ({ label: 'Additional #4 straight bars', route: 'barlist_inputter', unit, bars, open_items: [], bar_entry_job: '' })

describe('unit list section to Bar Entry', () => {
  it('sends a stated straight bar with its own length, quantity and unit, proposed and not approved', () => {
    const { doc, refused } = sectionToBarEntry(section([bar({ grade: '60' })], 'DI 2'), JOB, '2026-11-22')
    expect(refused).toEqual([])
    const [b] = doc.bars
    expect(b).toMatchObject({ code: '4-60', qty: '13', operation: 'shear', shape: 'straight', dims: { L: '22-0' },
      unit: 'DI 2', approved: false, proposedBy: PROPOSED_BY })
    expect(doc.structures).toEqual([{ id: b.structureId, name: 'Additional #4 straight bars' }])
    expect(doc.job).toMatchObject({ job_name: 'Sample Rd Storm Drain', job_number: 'T-1001', customer: 'Sample Contractor',
      ship_to: '', detailer: 'QA' })
    // Bar Entry's own model agrees on the cut length and weight: 13 x 22 ft x 0.668 lb/ft.
    const e = evaluateBar(b)
    expect(e.cut16).toBe(264 * 16)
    expect(e.weight).toBeCloseTo(191.05, 2)
    expect(e.status).toBe('validated')
  })

  it('never fills in a grade: the bar stays incomplete in Bar Entry until one is typed', () => {
    const { doc } = sectionToBarEntry(section([bar({ grade: null })]), JOB, '2026-11-22')
    const [b] = doc.bars
    expect(b.code).toBe('4')
    expect(b.description).toMatch(/Grade not stated/)
    const e = evaluateBar(b)
    expect(e.status).toBe('incomplete')
    expect(e.size).toBeNull()
  })

  it('says so when the shape was not stated', () => {
    const { doc } = sectionToBarEntry(section([bar({ shape: null, grade: '60' })]), JOB, '2026-11-22')
    expect(doc.bars[0].description).toMatch(/Shape not stated/)
  })

  it('refuses what Bar Entry cannot hold exactly, and sends the rest', () => {
    const { doc, refused } = sectionToBarEntry(section([
      bar({ grade: '60' }),
      bar({ shape: 'L' }),
      bar({ size: '#14' }),
      bar({ length_in: 100.03 }),
    ]), JOB, '2026-11-22')
    expect(doc.bars).toHaveLength(1)
    expect(refused).toEqual([
      'Bar 2: shape "L" is not sent; enter it in Bar Entry by hand',
      'Bar 3: #14 is not set up in Bar Entry',
      'Bar 4: the length is not on a 1/16 inch',
    ])
  })

  it('reads a stated grade written in words', () => {
    const { doc } = sectionToBarEntry(section([bar({ grade: 'Gr 60' }), bar({ grade: 'Grade 75' })]), JOB, '2026-11-22')
    expect(doc.bars.map(b => b.code)).toEqual(['4-60', '4-75'])
  })
})
