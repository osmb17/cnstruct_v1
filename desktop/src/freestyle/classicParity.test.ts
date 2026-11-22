// The builder must cut and weigh a bar exactly as Classic does. This reads
// Classic's own tables (vistadetail/engine/hooks.py) and checks every size the
// builder offers against them, so the two can never drift apart unnoticed.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { BAR_WEIGHT_LB_FT, type Bar, blankBar, evaluateBar } from './barModel'

const hooks = readFileSync(resolve(__dirname, '../../../vistadetail/engine/hooks.py'), 'utf8')
function table(after: string): Record<string, number> {
  const body = hooks.slice(hooks.indexOf(after))
  const block = body.slice(body.indexOf('{') + 1, body.indexOf('}'))
  return Object.fromEntries([...block.matchAll(/"#(\d+)":\s*([\d.]+)/g)].map((m) => [m[1], Number(m[2])]))
}
const weights = table('BAR_WEIGHT_LB_FT')
const oneBend = table('"shape_1"')
const twoBends = table('"shape_2"')
const bar = (p: Partial<Bar>): Bar => ({ ...blankBar(), qty: '1', ...p })
const sizes = Object.keys(BAR_WEIGHT_LB_FT)

describe('parity with Classic (hooks.py)', () => {
  it('reads Classic tables', () => {
    expect(weights['5']).toBe(1.043)
    expect(oneBend['5']).toBe(1.5)
    expect(twoBends['5']).toBe(3)
  })
  it.each(sizes)('#%s: unit weight, one-bend and two-bend deductions match', (size) => {
    expect(BAR_WEIGHT_LB_FT[Number(size)]).toBe(weights[size])
    const l = evaluateBar(bar({ code: `${size}-60`, operation: 'bend', shape: 'L', dims: { A: '3-0', B: '6-0' } }))
    expect((l.deduction16 as number) / 16).toBe(oneBend[size])
    expect((l.cut16 as number) / 16).toBe(108 - oneBend[size])           // Classic: sum of legs - bend_reduce("shape_1")
    const u = evaluateBar(bar({ code: `${size}-60`, operation: 'bend', shape: 'U', dims: { A: '3-0', B: '6-0', G: '3-0' } }))
    expect((u.deduction16 as number) / 16).toBe(twoBends[size])
    expect((u.cut16 as number) / 16).toBe(144 - twoBends[size])          // Classic: sum of legs - bend_reduce("shape_2")
    const s = evaluateBar(bar({ code: `${size}-60`, qty: '7', dims: { L: '10-0' } }))
    expect(s.weight).toBe(Math.round(7 * 10 * weights[size] * 100) / 100)
  })
  it('Classic documents the headwall C bar: body + B + C less the two-bend deduction', () => {
    // CLAUDE.md, Headwall: stock = body + B + C - bend_reduce("shape_2", size). #4 with 6'-8", 1'-0", 1'-2".
    const e = evaluateBar(bar({ code: '4-60', operation: 'bend', shape: 'U', dims: { A: '1-0', B: '6-8', G: '1-2' } }))
    expect((e.cut16 as number) / 16).toBe(80 + 12 + 14 - 2)
  })
})
