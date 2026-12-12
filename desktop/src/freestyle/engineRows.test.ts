// Real barlist rows from every Standards template (default inputs,
// exported by tools/export_engine_bar_rows.py), entered into the Inputter.
//
// What this pins down, and what it exposes:
//   * a straight bar always cuts and weighs the same in both tools;
//   * an L or U bar entered with the engine's legs gives the engine's length
//     whenever the engine applies the shop bend deduction;
//   * the engine does NOT apply the deduction everywhere. Several templates
//     (the G2 family among them) use the plain sum of the legs. For those rows
//     the Inputter is shorter by exactly the deduction. Which convention a
//     freehand bar should follow is an open question for the shop, recorded
//     here so it cannot be forgotten or drift silently.
import { describe, expect, it } from 'vitest'
import rows from './__fixtures__/engineBarRows.json'
import { type Bar, blankBar, evaluateBar } from './barModel'

interface Row { template: string; mark: string; size: string; qty: number; kind: 'straight' | 'L' | 'U'; legs_in: number[]; length_in: number; matches: boolean }
const all = rows as Row[]
const inches = (v: number) => `${v}"`                        // inches need the mark (a bare number is feet)
const enter = (r: Row): Bar => ({
  ...blankBar(), code: `${r.size.slice(1)}-60`, qty: String(r.qty), operation: r.kind === 'straight' ? 'shear' : 'bend',
  shape: r.kind,
  dims: r.kind === 'straight' ? { L: inches(r.legs_in[0]) }
    : r.kind === 'L' ? { A: inches(r.legs_in[0]), B: inches(r.legs_in[1]) }
      : { A: inches(r.legs_in[0]), B: inches(r.legs_in[1]), G: inches(r.legs_in[2]) },
})
const cutIn = (r: Row) => (evaluateBar(enter(r)).cut16 as number) / 16

describe('Inputter against real Standards rows', () => {
  it('covers a real spread of templates and shapes', () => {
    expect(new Set(all.map((r) => r.template)).size).toBeGreaterThanOrEqual(20)
    for (const k of ['straight', 'L', 'U']) expect(all.filter((r) => r.kind === k).length).toBeGreaterThan(20)
  })

  it('every straight row cuts to the engine length', () => {
    for (const r of all.filter((x) => x.kind === 'straight')) expect([r.template, r.mark, cutIn(r)]).toEqual([r.template, r.mark, r.length_in])
  })

  it('every bent row the engine deducts for cuts to the engine length', () => {
    const deducted = all.filter((r) => r.kind !== 'straight' && r.matches)
    expect(deducted.length).toBeGreaterThan(40)
    for (const r of deducted) expect([r.template, r.mark, cutIn(r)]).toEqual([r.template, r.mark, r.length_in])
  })

  it('OPEN QUESTION: where the engine uses the plain sum of legs, the Inputter is shorter by the bend deduction', () => {
    const plain = all.filter((r) => r.kind !== 'straight' && !r.matches)
    expect(plain.length).toBeGreaterThan(0)                  // if this ever becomes 0, the question is settled: delete this test
    for (const r of plain) {
      const e = evaluateBar(enter(r))
      expect((e.cut16 as number) / 16).toBe(r.length_in - (e.deduction16 as number) / 16)
    }
    // the templates involved, so a reviewer knows exactly which sheets to compare
    expect([...new Set(plain.map((r) => r.template))].sort()).toMatchSnapshot()
  })
})
