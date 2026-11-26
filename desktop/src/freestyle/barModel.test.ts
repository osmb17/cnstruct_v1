import { describe, expect, it } from 'vitest'
import {
  type Bar, blankBar, canApprove, codeConfirmed, evaluateBar, formatFeetInches, formatShop, markConflicts, parseBarCode, parseLength,
  suggestMarks, totals,
} from './barModel'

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
  // A bare number is FEET, like CUT and the Standards forms (owner 2026-11-25);
  // inches need " or in.
  it.each([['5-0', 960], ['7-6', 1440], ['0-8.5', 136], ["4'-6\"", 864], ["4' 6\"", 864], ['4\'6"', 864], ['6"', 96],
    ['8.5"', 136], ['8 1/2 in', 136], ['5-6 1/2', 1064], ["5'", 960], ['1/2"', 8], ['66"', 1056], ['0-0.0625', 1],
    ['5.5', 1056], ['5', 960], ['0.5', 96]])(
    '%s is %i sixteenths', (text, v) => { expect(len(text)).toBe(v) })
  it.each(['', '5-12', '5-', 'five', '-5', '0', '0-0', '5--6', '1/0', '5.3'])('rejects %j', (text) => {
    expect(parseLength(text).ok).toBe(false)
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
