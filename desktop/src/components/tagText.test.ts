// The app-side callout subtitle mirrors web/pdf_shopdrawings.short_note:
// family name plus the row's "@...oc" spacing, never an invented one.
import { describe, expect, it } from 'vitest'
import { shortNote, spacingOf } from './tagText'

describe('shortNote spacing', () => {
  it('integer spacing from the bar row', () => {
    expect(shortNote('top slab A bars @5" oc', 'Top slab A bars @5oc')).toBe('top slab A-bars @5oc')
    expect(shortNote('wall horiz short @12" oc, 1\' hook EE', 'Wall horiz short @12oc, 1ft hook EE'))
      .toBe('wall horiz short @12oc')
  })
  it('fractional spacing kept exact', () => {
    expect(shortNote('invert a-bars @5.5" oc', 'Invert a-bars @5.5" oc')).toBe('invert a-bars @5.5oc')
    expect(shortNote('vertical e-bars @7.5" oc, inside face', 'Vertical e-bars @13.5" oc')).toBe('vertical e-bars @13.5oc')
    expect(spacingOf('@5.0" oc')).toBe('@5oc')
  })
  it('missing or unresolved spacing is omitted', () => {
    expect(shortNote('invert i-bars, both barrels', 'Invert i-bars (count table)  x2 barrels')).toBe('invert i-bars')
    expect(shortNote('wall spreader U-bars, 6" tails', 'Wall spreader U-bars @≈7" oc  (6" tails)')).toBe('wall spreader U-bars')
    const out = shortNote('verts, short walls', 'Wall vert short walls')
    for (const bad of ['@?', '@@', '@None', '@0oc', ' oc oc']) expect(out).not.toContain(bad)
  })
  it('does not duplicate an @ already in the note; the row value wins', () => {
    const out = shortNote('b-bars @4.5" oc, outside face', 'Wall b-bars @5" oc')
    expect(out).toBe('b-bars @5oc')
    expect(out.split('@').length - 1).toBe(1)
  })
})
