// Editing a ring zone by clicking it on the cage elevation.
import { describe, it, expect } from 'vitest'
import { rewriteScheduleZone } from './DiagramHotspots'

describe('rewriteScheduleZone', () => {
  it('changes only the zone that was clicked', () => {
    expect(rewriteScheduleZone('4@3, 6@6, bal@12', 1, '8@6', '6@6'))
      .toBe('4@3, 8@6, bal@12')
  })

  it('keeps the balance zone stretchy when only the spacing changes', () => {
    // The label reads "7@12" because that is what bal resolved to; retyping
    // the same count must not freeze the zone at 7 rings.
    expect(rewriteScheduleZone('3@3, bal@12', 1, '7@10', '7@12'))
      .toBe('3@3, bal@10')
  })

  it('accepts a bare spacing on the balance zone', () => {
    expect(rewriteScheduleZone('3@3, bal@12', 1, '10', '7@12'))
      .toBe('3@3, bal@10')
  })

  it('freezes the balance zone when the count really changed', () => {
    expect(rewriteScheduleZone('3@3, bal@12', 1, '5@12', '7@12'))
      .toBe('3@3, 5@12')
  })

  it('tolerates an inch mark', () => {
    expect(rewriteScheduleZone('4@3, bal@12', 0, '6@4"', '4@3'))
      .toBe('6@4, bal@12')
  })

  it('rejects junk rather than corrupting the schedule', () => {
    for (const bad of ['', '   ', 'abc', '3@', '@', '4@0', '-2']) {
      expect(rewriteScheduleZone('4@3, bal@12', 0, bad, '4@3')).toBeNull()
    }
  })

  it('rejects an out-of-range zone', () => {
    expect(rewriteScheduleZone('4@3, bal@12', 5, '6@4', '4@3')).toBeNull()
  })
})
