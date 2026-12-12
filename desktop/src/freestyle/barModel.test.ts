import { describe, expect, it } from 'vitest'
import {
  type Bar, type EvaluatedBar, MIXED_TAILS_REVIEW, RIGHT_ANGLE_TYPES, SHAPES, bendChoice, bendTag, blankBar, canApprove, codeConfirmed,
  evaluateBar, formatFeetInches, formatShop, markConflicts, parseBarCode, parseLength, printedDimsText, searchShapes, shapeLabel,
  bendCode, resolveBendType, standardsShapeId, suggestMarks, totals,
} from './barModel'
import { STANDARDS_BEND_TYPES } from './standardsBendTypes'

const bar = (p: Partial<Bar>): Bar => ({ ...blankBar(), ...p })
const len = (s: string) => { const r = parseLength(s); return r.ok ? r.value : r.error }

describe('bar codes', () => {
  it('reads size-grade', () => {
    expect(parseBarCode('3-60')).toEqual({ ok: true, value: { size: 3, grade: 60 } })
    expect(parseBarCode(' #11 - 80 ')).toEqual({ ok: true, value: { size: 11, grade: 80 } })
  })
  it.each(['', '3', '360', '2-60', '14-60', '4-50', 'abc', '3-60-1'])('explains %j and guesses nothing', (code) => {
    const r = parseBarCode(code)
    expect(r.ok).toBe(false)
    if (!r.ok) expect(r.error.length).toBeGreaterThan(10)
  })
})

describe('confirmed bar codes', () => {
  it('3-60 is confirmed; every other code is read the same way but marked catalog pending', () => {
    expect(codeConfirmed('3-60')).toBe(true)
    expect(codeConfirmed(' 3-60 ')).toBe(true)
    for (const c of ['4-60', '3-40', '5-60', '']) expect(codeConfirmed(c)).toBe(false)
    expect(parseBarCode('4-60')).toEqual({ ok: true, value: { size: 4, grade: 60 } })   // still usable, just not confirmed
  })
})

describe('length notation', () => {
  // A bare number with a dot is FEET.INCHES (Dane 2026-12-01: "1.0 that means 1ft,
  // 1.4 that means 1ft 4in"); a bare whole number is feet; inches alone need " or in.
  it.each([['5-0', 960], ['7-6', 1440], ['0-8.5', 136], ["4'-6\"", 864], ["4' 6\"", 864], ['4\'6"', 864], ['6"', 96],
    ['8.5"', 136], ['8 1/2 in', 136], ['5-6 1/2', 1064], ["5'", 960], ['1/2"', 8], ['66"', 1056], ['0-0.0625', 1],
    ['5', 960], ['1.0', 192], ['1.4', 256], ['5.6', 1056], ['12.11', 2480], ['1.10', 352], ['1.04', 256], ['5.5', 1040],
    ['0.5', 80], ['5.3', 1008], ['5.0', 960], ['1.4 1/2', 264], ['0.11 15/16', 191], ['1.11 1/2', 376]])(
    '%s is %i sixteenths', (text, v) => { expect(len(text)).toBe(v) })
  it.each(['', '5-12', '5-', 'five', '-5', '0', '0-0', '5--6', '1/0', '0.0', '.5', '5.', '1.4 3/2', '1.4 1/0'])('rejects %j', (text) => {
    expect(parseLength(text).ok).toBe(false)
  })
  it.each(['1.12', '5.13', '1.99', '1.100', '1.004'])('%s: inches after the dot must be 0 to 11, said in plain words', (text) => {
    const r = parseLength(text)
    expect(r.ok).toBe(false)
    if (!r.ok) expect(r.error).toMatch(/inches must be 0 to 11 after the dot/)
  })
  it('the help text shows feet.inches', () => {
    const r = parseLength('abc')
    expect(!r.ok && r.error).toMatch(/5\.6 = 5'-6"/)
  })
  it('refuses a length that is not on a sixteenth, never rounds it', () => {
    const r = parseLength('0-8.3')
    expect(r.ok).toBe(false)
    if (!r.ok) expect(r.error).toMatch(/1\/16/)
  })
  it('prints shop and feet-inch forms from the same integer', () => {
    expect(formatShop(1064)).toBe('5-6 1/2')
    expect(formatFeetInches(1064)).toBe('5\'-6 1/2"')
    expect(formatShop(136)).toBe('0-8 1/2')
    expect(formatShop(960)).toBe('5-0')
    expect(formatShop(1)).toBe('0-1/16')
  })
})

describe('cut length and weight', () => {
  it('straight: cut is the length, weight = qty x feet x lb/ft', () => {
    const e = evaluateBar(bar({ code: '3-60', qty: '10', dims: { L: '5-0' } }))
    expect(e.cut16).toBe(960)
    expect(e.cutSource).toBe('calculated')
    expect(e.weightEach).toBe(1.88)                       // 5 ft x 0.376
    expect(e.weight).toBe(18.8)
    expect(e.status).toBe('validated')
  })
  it('U bar: legs less the shop two-bend deduction (matches the cage rack brace: #4 1-0 / 2-5 / 1-0)', () => {
    const e = evaluateBar(bar({ code: '4-60', qty: '2', operation: 'bend', shape: 'U', dims: { A: '1-0', B: '2-5', G: '1-0' } }))
    expect(e.deduction16).toBe(32)                        // 2 in for #4
    expect(e.cut16).toBe((12 + 29 + 12 - 2) * 16)         // 4'-3"
    expect(formatFeetInches(e.cut16 as number)).toBe('4\'-3"')
    expect(e.weight).toBe(5.68)                           // 2 x 4.25 ft x 0.668
    expect(evaluateBar(e.bar, { bentCut: true }).status).toBe('validated')   // once the shop confirms the rule
  })
  it('until the shop confirms the bent-bar rule, an L or U bar shows both lengths and cannot be approved', () => {
    for (const shape of ['L', 'U'] as const) {
      const dims: Record<string, string> = shape === 'L' ? { A: '1-0', B: '4-0' } : { A: '1-0', B: '2-5', G: '1-0' }
      const e = evaluateBar(bar({ code: '4-60', qty: '2', operation: 'bend', shape, dims, approved: true }))
      expect(e.cutPending).toBe(true)
      expect(e.cutPlain16).toBe((e.cut16 as number) + (e.deduction16 as number))     // the two candidate lengths
      expect(e.status).toBe('needs_review')                // the approved flag is ignored
      expect(canApprove(e)).toBe(false)
      expect(e.weightFinal).toBe(false)                    // so it never enters the verified total
      const msg = e.issues.find((i) => i.field === 'cut')?.message ?? ''
      expect(msg).toContain(formatFeetInches(e.cut16 as number))
      expect(msg).toContain(formatFeetInches(e.cutPlain16 as number))
      expect(msg).toMatch(/cannot be approved for fabrication/)
    }
    const straight = evaluateBar(bar({ code: '4-60', qty: '2', dims: { L: '5-0' }, approved: true }))
    expect([straight.cutPending, straight.cutPlain16, straight.status]).toEqual([false, null, 'approved'])   // straight bars are unaffected
  })
  it('L bar uses the one-bend deduction for its size', () => {
    const e = evaluateBar(bar({ code: '5-60', qty: '1', operation: 'bend', shape: 'L', dims: { A: '1-0', B: '4-0' } }))
    expect(e.cut16).toBe((60 - 1.5) * 16)
  })
  it('never treats the sum of the legs as the cut length when a bend is involved', () => {
    const e = evaluateBar(bar({ code: '6-60', qty: '1', operation: 'bend', shape: 'U', dims: { A: '2-0', B: '4-0', G: '2-0' } }))
    expect(e.cut16).toBeLessThan(96 * 16)
  })
  it('a missing dimension gives no cut length and no weight', () => {
    const e = evaluateBar(bar({ code: '4-60', qty: '2', operation: 'bend', shape: 'U', dims: { A: '1-0', B: '2-5' } }))
    expect([e.cut16, e.weight, e.status]).toEqual([null, null, 'incomplete'])
    expect(e.issues.some((i) => i.field === 'dim.G')).toBe(true)
  })
  it.each(['0', '-2', '1.5', 'x'])('quantity %j is refused', (qty) => {
    expect(evaluateBar(bar({ code: '3-60', qty, dims: { L: '5-0' } })).status).toBe('incomplete')
  })
  it('legs shorter than the deduction are an error, not a negative bar', () => {
    const e = evaluateBar(bar({ code: '11-60', qty: '1', operation: 'bend', shape: 'U', dims: { A: '2"', B: '3"', G: '2"' } }))
    expect(e.cut16).toBeNull()
    expect(e.status).toBe('incomplete')
  })
})

describe('approval', () => {
  const ok = { code: '3-60', qty: '4', dims: { L: '5-0' } }
  it('an unverified shape is preview only: hand-entered cut, estimate weight, never approvable', () => {
    const e = evaluateBar(bar({ code: '5-60', qty: '8', operation: 'bend', shape: 'ring', dims: { OD: '2-6', LAP: '3-0' },
      manualCut: '10-10', approved: true }))
    expect(e.cutSource).toBe('manual')
    expect(e.weightFinal).toBe(false)
    expect(e.status).toBe('needs_review')                 // the approved flag is ignored
    expect(canApprove(e)).toBe(false)
  })
  it('an incomplete bar cannot be approved even if flagged approved', () => {
    const e = evaluateBar(bar({ ...ok, qty: '', approved: true }))
    expect(e.status).toBe('incomplete')
    expect(canApprove(e)).toBe(false)
  })
  it('approval is explicit', () => {
    expect(evaluateBar(bar(ok)).status).toBe('validated')
    expect(evaluateBar(bar({ ...ok, approved: true })).status).toBe('approved')
  })
  it('an untouched new bar is a draft and stays off the list', () => {
    expect(evaluateBar(blankBar()).status).toBe('draft')
  })
})

describe('marks and totals', () => {
  const a = bar({ code: '4-60', qty: '2', dims: { L: '5-0' } })
  const same = bar({ code: '4-60', qty: '9', dims: { L: "5'-0\"" } })
  const other = bar({ code: '4-60', qty: '2', dims: { L: '6-0' } })
  const five = bar({ code: '5-60', qty: '1', dims: { L: '5-0' } })
  it('identical bars share a mark; a different length or size never does', () => {
    const evals = [a, same, other, five].map((b) => evaluateBar(b))
    const m = suggestMarks(evals)
    expect(m[a.id]).toBe('401')
    expect(m[same.id]).toBe('401')
    expect(m[other.id]).toBe('402')
    expect(m[five.id]).toBe('501')
  })
  it('keeps a typed mark and warns when it is reused for a different bar', () => {
    const evals = [{ ...a, mark: 'A' }, { ...other, mark: 'A' }, { ...same, mark: 'A' }].map((b) => evaluateBar(b))
    expect(Object.keys(markConflicts(evals))).toHaveLength(3)
    expect(markConflicts([{ ...a, mark: 'A' }, { ...same, mark: 'A' }].map((b) => evaluateBar(b)))).toEqual({})
    expect(suggestMarks([{ ...a, mark: '401' }, other].map((b) => evaluateBar(b)))[other.id]).toBe('402')   // skips a taken number
  })
  it('totals add verified weight only and name the rest', () => {
    const ring = bar({ code: '5-60', qty: '8', operation: 'bend', shape: 'ring', dims: { OD: '2-6', LAP: '3-0' }, manualCut: '10-0' })
    const missing = bar({ code: '4-60', qty: '2', dims: {} })
    const t = totals([a, five, ring, missing, blankBar()].map((b) => evaluateBar(b)), [])
    expect(t.final).toBe(11.9)                            // 6.68 (#4, 2 x 5 ft) + 5.22 (#5, 1 x 5 ft)
    expect(t.estimated).toBe(83.44)
    expect(t.pending).toBe(1)
    expect(t.bySize).toEqual({ '#4': 6.68, '#5': 5.22 })
    expect(t.straight).toBe(t.final)
  })
})

describe('Standards bend types', () => {
  // Every bend type in the Standards chart can be picked. Bar Entry has no
  // verified cut rule for them, so they take a hand-entered cut length and stay
  // Needs review, like the hoop: nothing is calculated that the shop has not confirmed.
  const std = (code: string, p: Partial<Bar> = {}) =>
    bar({ code: '4-60', qty: '6', operation: 'bend', shape: standardsShapeId(code), ...p })
  const errors = (e: ReturnType<typeof evaluateBar>) => e.issues.filter((i) => i.severity === 'error')

  it('offers every Standards bend type; types 2 and 17 are the verified L and U', () => {
    const offered = searchShapes('')
    for (const t of STANDARDS_BEND_TYPES) {
      if (!RIGHT_ANGLE_TYPES.includes(t.code)) expect(offered.map((s) => s.bendType)).toContain(t.code)
    }
    expect(offered.filter((s) => s.bendType === '2' || s.bendType === '17')).toEqual([])     // no second, hand-cut 2 or 17
    expect(offered.slice(0, 2).map((s) => [s.id, bendChoice(s)])).toEqual([['L', '2 or 17'], ['U', '2 or 17']])
    expect(searchShapes('17').slice(0, 2).map((s) => s.id)).toEqual(['L', 'U'])
  })

  it('a Standards type has its own dimension letters, each optional', () => {
    const e = evaluateBar(std('13', { dims: { B: '4-1 1/2', C: '1-3' }, manualCut: '6-2' }))
    expect(e.spec.dims.map((d) => d.key)).toEqual(['B', 'C', 'D', 'K', 'O', 'R'])
    expect(e.spec.bendType).toBe('13')
    expect(errors(e)).toEqual([])
    expect(e.dims16.B).toBe(len('4-1 1/2'))
    expect(e.dims16.D).toBeNull()
  })

  it('takes a hand-entered cut length, stays Needs review and cannot be approved', () => {
    const e = evaluateBar(std('S6', { dims: { A: '0-6', B: '1-0', C: '2-0', D: '1-0', G: '0-6' }, manualCut: '5-0', approved: true }))
    expect(e.cutSource).toBe('manual')
    expect(e.cut16).toBe(len('5-0'))
    expect(e.status).toBe('needs_review')                 // the approved flag is ignored
    expect(canApprove(e)).toBe(false)
    expect(e.weightFinal).toBe(false)
    const noCut = evaluateBar(std('S6', { dims: { A: '0-6' } }))
    expect(noCut.status).toBe('incomplete')
    expect(errors(noCut).some((i) => i.field === 'cut')).toBe(true)
  })

  it('needs at least one dimension from the detail, and a typed one must read', () => {
    const none = evaluateBar(std('13', { manualCut: '6-2' }))
    expect(none.status).toBe('incomplete')
    expect(errors(none).some((i) => i.field === 'dim.B')).toBe(true)
    const bad = evaluateBar(std('13', { dims: { B: 'abc' }, manualCut: '6-2' }))
    expect(errors(bad).some((i) => i.field === 'dim.B')).toBe(true)
  })

  it('reads spiral turns as whole numbers, never as feet', () => {
    const e = evaluateBar(std('SPI', { dims: { A: '9-1', B: '1-6', C: '0-3', D: '2', E: '2', J: '38' }, manualCut: '55-0' }))
    expect(errors(e)).toEqual([])
    expect(e.counts).toEqual({ D: 2, E: 2, J: 38 })
    expect(e.dims16.D).toBeNull()
    const half = evaluateBar(std('SPI', { dims: { A: '9-1', J: '2.5' }, manualCut: '55-0' }))
    expect(errors(half).some((i) => i.field === 'dim.J')).toBe(true)
  })

  it('a spiral longer than stock is flagged for review, not refused (spirals come off a coil)', () => {
    const e = evaluateBar(std('SPI', { dims: { A: '9-1', B: '1-6', C: '0-3', J: '38' }, manualCut: '180-0' }))
    expect(errors(e)).toEqual([])
    expect(e.issues.some((i) => i.field === 'cut' && i.severity === 'review' && /coil/.test(i.message))).toBe(true)
    const stick = evaluateBar(std('13', { dims: { B: '4-0' }, manualCut: '70-0' }))
    expect(errors(stick).some((i) => i.field === 'cut')).toBe(true)       // any other bar still needs a splice
  })

  it('an unknown bend type is an error, not a crash', () => {
    const e = evaluateBar(bar({ code: '4-60', qty: '1', operation: 'bend', shape: 'bt-NOPE', manualCut: '5-0' }))
    expect(e.status).toBe('incomplete')
    expect(errors(e).some((i) => i.field === 'shape')).toBe(true)
  })

  it('identical Standards bars share a mark; a spiral with other turns does not', () => {
    const a = std('SPI', { id: 'a', dims: { A: '9-1', B: '1-6', C: '0-3', J: '38' }, manualCut: '55-0' })
    const marks = suggestMarks([a, { ...a, id: 'b' }, { ...a, id: 'c', dims: { ...a.dims, J: '40' } }].map((b) => evaluateBar(b)))
    expect(marks.a).toBe(marks.b)
    expect(marks.c).not.toBe(marks.a)
  })

  it('prints a numbered bend as "type N" and a chart designation as it is', () => {
    expect(bendTag('2')).toBe('type 2')
    expect(bendTag('0B')).toBe('type 0B')
    for (const code of ['T14', 'S6', 'SPI', 'SP1']) expect(bendTag(code)).toBe(code)
    expect(bendTag(null)).toBe('')
  })

  it('prints a Standards type under its own letters, leaving blank ones out', () => {
    const e = evaluateBar(std('SPI', { dims: { A: '9-1', B: '1-6', D: '2', J: '38' }, manualCut: '55-0' }))
    expect(e.bendType).toBe('SPI')
    expect(printedDimsText(e)).toBe('A 9-1  B 1-6  D 2 turns  J 38 turns')
  })
})

// Owner 2026-11-28: "L bar is usually a type 2 if it has the leg shorter than 1
// foot, one foot and above is 17", and the U is the "same thing" (right angles).
describe('L and U bars print type 2 or 17 by their legs', () => {
  const l = (A: string, B: string) => evaluateBar(bar({ code: '4-60', qty: '1', operation: 'bend', shape: 'L', dims: { A, B } }))
  const u = (A: string, B: string, G: string) => evaluateBar(bar({ code: '4-60', qty: '1', operation: 'bend', shape: 'U', dims: { A, B, G } }))
  const flagged = (e: EvaluatedBar) => e.issues.some((i) => i.message === MIXED_TAILS_REVIEW)

  it('an L with a leg under 1\'-0" is type 2, under the letters it was entered with', () => {
    const e = l('0-8', '4-0')
    expect([e.bendType, printedDimsText(e)]).toEqual(['2', 'A 0-8  B 4-0'])
    expect(l('0-11 15/16', '4-0').bendType).toBe('2')
    expect(shapeLabel(e.spec, e.bendType)).toBe('L bar type 2')
  })

  it('an L with both legs 1\'-0" or more is type 17: B short leg, C long leg, D blank', () => {
    const e = l('1-0', '4-0')
    expect([e.bendType, printedDimsText(e)]).toEqual(['17', 'B 1-0  C 4-0'])
    expect(printedDimsText(l('4-0', '1-6'))).toBe('B 1-6  C 4-0')            // whichever leg was entered first
    expect(shapeLabel(e.spec, e.bendType)).toBe('L bar type 17')
  })

  it('a U with both legs 1\'-0" or more is type 17: B and D legs, C body (as Standards prints G Inlet 400)', () => {
    const e = u('1-0', '2-6', '1-0')
    expect([e.bendType, printedDimsText(e), flagged(e)]).toEqual(['17', 'B 1-0  C 2-6  D 1-0', false])
  })

  it('a U with both legs under 1\'-0" stays type 2 under A, B, G', () => {
    const e = u('0-6', '2-5', '0-6')
    expect([e.bendType, printedDimsText(e), flagged(e)]).toEqual(['2', 'A 0-6  B 2-5  G 0-6', false])
  })

  it('a U with one leg each side of 1\'-0" prints type 2 and is flagged, as Standards does', () => {
    const e = u('0-8', '2-5', '1-2')
    expect([e.bendType, flagged(e), e.status]).toEqual(['2', true, 'needs_review'])
    expect(flagged(l('0-8', '4-0'))).toBe(false)                              // an L with one short leg is plainly type 2
  })

  it('only the labels move: the cut and the weight are the same bar\'s', () => {
    const e = u('1-0', '2-5', '1-0')
    expect([e.cut16, e.deduction16, e.cutSource]).toEqual([(12 + 29 + 12 - 2) * 16, 32, 'calculated'])
    expect(l('1-0', '4-0').cut16).toBe((12 + 48 - 1) * 16)
  })

  it('has no bend type until both legs are in', () => {
    const e = evaluateBar(bar({ code: '4-60', qty: '1', operation: 'bend', shape: 'L', dims: { A: '1-0' } }))
    expect(e.bendType).toBeNull()
    expect(shapeLabel(e.spec, e.bendType)).toBe('L bar')
    expect([SHAPES.L.bendType, SHAPES.U.bendType]).toEqual([null, null])
  })
})

describe('typed bend types', () => {
  it('every Standards chart code resolves when typed, in any case', () => {
    for (const t of STANDARDS_BEND_TYPES) {
      if (RIGHT_ANGLE_TYPES.includes(t.code)) continue
      expect(resolveBendType(t.code)).toBe(standardsShapeId(t.code))
      expect(resolveBendType(` ${t.code.toLowerCase()} `)).toBe(standardsShapeId(t.code))
      expect(bendCode(standardsShapeId(t.code))).toBe(t.code)
    }
    expect(resolveBendType('type 11')).toBe(standardsShapeId('11'))
  })
  it('2 and 17 pick the U bar (it prints 2 or 17 by its legs); L, U and R as letters', () => {
    expect(resolveBendType('2')).toBe('U'); expect(resolveBendType('17')).toBe('U')
    expect(resolveBendType('l')).toBe('L'); expect(resolveBendType('U')).toBe('U'); expect(resolveBendType('r')).toBe('ring')
  })
  it.each(['', '15', '28', 'X', 'T99', '1 7'])('%j is not a bend type', (t) => { expect(resolveBendType(t)).toBeNull() })
})

describe('withJobFields', () => {
  it('fills job fields a saved barlist is missing', async () => {
    const { withJobFields } = await import('./barModel')
    const doc = withJobFields({ schema: 1, structures: [], bars: [], job: { customer: 'X' } } as never)
    expect(doc.job.customer).toBe('X')
    expect(doc.job.job_name).toBe('')
    expect(doc.job.ship_to).toBe('')
  })
})
