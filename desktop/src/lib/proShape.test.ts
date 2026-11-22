// @vitest-environment jsdom
// The picture in a PRO barlist's Type column.
//
// Fixtures are real API output, not hand-built objects:
// - proShapeRows.4fac311.json: GET /api/v1/jobs/J/rows of VistaProgram 4fac311
//   (PRO v40) on hand-written rows in the pipeline's own vocabulary. The server
//   computes `_fabrication` from the withholding tokens and blanks the cut
//   length of a restricted row, exactly as the UI receives it.
// - bendShapes.4417eec.json: GET /api/bend-shapes of this repo at 4417eec (the
//   Classic geometry the Type-column thumbnails are drawn from).
import { describe, expect, it } from 'vitest'
import rowsFixture from '../__fixtures__/proShapeRows.4fac311.json'
import geoFixture from '../__fixtures__/bendShapes.4417eec.json'
import type { BendShapes } from '../api'
import type { ProRow } from '../proApi'
import { proShapeUri } from './proShape'

const geo = geoFixture as unknown as BendShapes

function row(mark: string, patch: Record<string, unknown> = {}): ProRow {
  const r = rowsFixture.rows.find((x) => String(x.BarMark) === mark)
  if (!r) throw new Error(`no row ${mark} in the fixture`)
  return { ...r, ...patch } as unknown as ProRow
}

// The numbers in each drawn path, so the test checks WHAT is drawn rather than
// how the path string happens to be spelled.
function drawing(uri: string) {
  expect(uri.startsWith('data:image/svg+xml')).toBe(true)
  const doc = new DOMParser().parseFromString(
    decodeURIComponent(uri.slice(uri.indexOf(',') + 1)), 'image/svg+xml')
  expect(doc.querySelector('parsererror')).toBeNull()
  return {
    paths: Array.from(doc.querySelectorAll('path'))
      .map((p) => (p.getAttribute('d') ?? '').match(/-?\d+(?:\.\d+)?/g)!.map(Number)),
    texts: Array.from(doc.querySelectorAll('text')).map((t) => t.textContent),
  }
}

// Segments of the Classic thumbnails in bendShapes.4417eec.json, copied by hand.
const STR = [[9, 23.76, 83, 23.76]]
const U = [[15, 13, 77, 13], [15, 13, 15, 45], [77, 13, 77, 45]]
const L = [[9, 18.9, 83, 18.9], [9, 18.9, 9, 45]]
const RECT = [[13, 15, 79, 15], [79, 15, 79, 39], [79, 39, 13, 39], [13, 39, 13, 15]]
// Ring: centre (46, 27), r 18, drawn as two half arcs from the left edge.
const RING = [[28, 27, 18, 18, 0, 1, 0, 36, 0, 18, 18, 0, 1, 0, -36, 0]]

describe('PRO Type column: a released straight bar', () => {
  it('is the Classic straight bar with its cut length written on it', () => {
    const d = drawing(proShapeUri(row('404'), geo))   // straight / chart 0, 12-6
    expect(d.paths).toEqual(STR)
    expect(d.texts).toEqual([`12'-6"`])
  })

  it('reads every straight spelling PRO writes', () => {
    // Hand-written rows use Classic's "Str".
    expect(drawing(proShapeUri(row('402'), geo)).texts).toEqual([`8'-0"`])
    // The cage engine writes BendType "straight" with no bend chart.
    const d = drawing(proShapeUri(row('414'), geo))
    expect(d.paths).toEqual(STR)
    expect(d.texts).toEqual([`43'-11 3/8"`])
  })

  it('writes the length the Length column shows, fractions included', () => {
    const uri = proShapeUri(row('404', { CutLengthFinal: '5-11 3/8', CutLength: '5-11 3/8' }), geo)
    expect(drawing(uri).texts).toEqual([`5'-11 3/8"`])
  })

  it('uses the final cut length over the raw one', () => {
    const uri = proShapeUri(row('404', { CutLengthFinal: '12-4', CutLength: '12-6' }), geo)
    expect(drawing(uri).texts).toEqual([`12'-4"`])
  })
})

describe('PRO Type column: a withheld bar never carries a length', () => {
  // A withheld bent bar is drawn as bare line art, never with a number, so it
  // cannot read as a cut length. A withheld STRAIGHT row keeps its name: it
  // can be a J-hook vertical the engine did not model.
  it('the J-hook vertical written as a straight row, estimate 9-6', () => {
    expect(row('406')._fabrication).toMatchObject({ status: 'restricted', estimate: '9-6' })
    expect(proShapeUri(row('406'), geo)).toBe('')
  })

  it('a restricted tie whose estimate is 7-1', () => {
    expect(proShapeUri(row('400'), geo)).toBe('')
  })

  it('a restricted U-bar is its picture, with no number on it', () => {
    expect(drawing(proShapeUri(row('407'), geo))).toEqual({ paths: U, texts: [] })
  })

  it('a restricted row that still carries a cut length (an API that does not blank it)', () => {
    const r = row('407', { CutLength: '6-0', CutLengthFinal: '6-0' })
    expect(drawing(proShapeUri(r, geo))).toEqual({ paths: U, texts: [] })
    const s = row('406', { CutLength: '9-6', CutLengthFinal: '9-6' })
    expect(proShapeUri(s, geo)).toBe('')
  })

  it('a row with no cut length, restricted or not', () => {
    expect(proShapeUri(row('404', { CutLength: '', CutLengthFinal: '' }), geo)).toBe('')
    // Pandas writes an empty cell as "nan".
    expect(proShapeUri(row('404', { CutLength: 'nan', CutLengthFinal: 'nan' }), geo)).toBe('')
    // An older API with no _fabrication at all.
    const old = row('404', { CutLength: '', CutLengthFinal: '' })
    delete (old as Record<string, unknown>)._fabrication
    expect(proShapeUri(old, geo)).toBe('')
  })

  it('a length that does not read as feet-inches', () => {
    expect(proShapeUri(row('404', { CutLengthFinal: 'see detail', CutLength: '' }), geo)).toBe('')
  })
})

describe('PRO Type column: other released shapes', () => {
  it('a U-bar is the Classic U, with no length on it', () => {
    expect(drawing(proShapeUri(row('405'), geo))).toEqual({ paths: U, texts: [] })
  })

  it('a right-angle (hooked one end) bar is the Classic L', () => {
    expect(drawing(proShapeUri(row('410'), geo))).toEqual({ paths: L, texts: [] })
  })

  it('a closed tie is the Classic closed rectangle', () => {
    expect(drawing(proShapeUri(row('408'), geo))).toEqual({ paths: RECT, texts: [] })
  })

  it('a ring is the Classic ring', () => {
    expect(drawing(proShapeUri(row('409'), geo))).toEqual({ paths: RING, texts: [] })
  })
})

describe('PRO Type column: spiral and Z-bar', () => {
  it('a spiral is a coil, with no number on it, released or held', () => {
    const coil = drawing(proShapeUri(row('411'), geo))
    expect(coil.texts).toEqual([])
    expect(coil.paths.length).toBe(10)                  // five turns, two strokes each
    const held = row('411', { CutLength: '', CutLengthFinal: '',
      _fabrication: { status: 'restricted', label: 'ESTIMATE / NOT FOR FABRICATION', estimate: '270-11' } })
    expect(drawing(proShapeUri(held, geo))).toEqual(coil)
  })

  it('a Z-bar is the Classic "Z", with no number on it', () => {
    const z = drawing(proShapeUri(row('405', { BarShape: 'z_bar', BendChartType: '30' }), geo))
    expect(z.texts).toEqual([])
    expect(z.paths.length).toBe(geo.shapes.Z.segments.length)
  })
})

describe('PRO Type column: keeps the text', () => {
  it('for shapes it has no faithful picture of', () => {
    // "Tie" alone does not say rectangular or circular.
    expect(proShapeUri(row('402', { BarShape: 'Tie' }), geo)).toBe('')
    for (const shape of ['hooked', 'c_bar', 'standee', 'hoop', 'unknown']) {
      expect(proShapeUri(row('404', { BarShape: shape }), geo)).toBe('')
    }
  })

  it('for a "straight" row whose bend chart says it is bent', () => {
    // PRO itself (derived_recalc._is_straight) does not treat this as straight.
    expect(proShapeUri(row('413'), geo)).toBe('')
  })

  it('until the bar-shape geometry has loaded, or when it cannot', () => {
    expect(proShapeUri(row('404'), null)).toBe('')
    expect(proShapeUri(row('405'), {} as BendShapes)).toBe('')
    const noStraight = { ...geo, shapes: { U: geo.shapes.U } } as BendShapes
    expect(proShapeUri(row('404'), noStraight)).toBe('')
    expect(drawing(proShapeUri(row('405'), noStraight)).paths).toEqual(U)
  })
})
