// Bar Entry offers every bend type Standards has. This reads the Standards
// chart itself (vistadetail/engine/bend_types.py) and checks the generated list
// against it, so a type added or corrected in Standards fails here until
// tools/gen_bar_entry_bend_types.py is re-run.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { TYPE17_MIN_LEG_16 } from './barModel'
import { STANDARDS_BEND_TYPES } from './standardsBendTypes'

const chart = readFileSync(resolve(__dirname, '../../../vistadetail/engine/bend_types.py'), 'utf8')
const start = chart.indexOf('BEND_TYPE_DIMS:')
const block = chart.slice(start, chart.indexOf('\n}', start))
const dims: Record<string, string[]> = Object.fromEntries(
  [...block.matchAll(/^\s*"([^"]+)":\s*\[([^\]]*)\]/gm)].map((m) => [m[1], [...m[2].matchAll(/"([^"]+)"/g)].map((x) => x[1])]),
)

describe('Standards bend types in Bar Entry', () => {
  it('reads the Standards chart', () => {
    expect(Object.keys(dims).length).toBeGreaterThan(50)
    expect(dims['2']).toEqual(['A', 'B', 'G'])
    expect(dims['13']).toEqual(['B', 'C', 'D', 'K', 'O', 'R'])
  })

  it('lists exactly the bend types Standards has, each with the same dimension letters', () => {
    expect(STANDARDS_BEND_TYPES.map((t) => t.code).sort()).toEqual(Object.keys(dims).sort())
    for (const t of STANDARDS_BEND_TYPES) expect([t.code, t.dims]).toEqual([t.code, dims[t.code]])
  })

  it('prints type 17 from the same 1\'-0" leg as Standards (TYPE17_MIN_TAIL_IN)', () => {
    const m = /^TYPE17_MIN_TAIL_IN = ([\d.]+)$/m.exec(chart)
    expect(Number(m?.[1])).toBe(TYPE17_MIN_LEG_16 / 16)
    expect(dims['17']).toEqual(['B', 'C', 'D'])                       // the letters Bar Entry prints a type 17 under
  })

  it('names every type', () => {
    for (const t of STANDARDS_BEND_TYPES) expect(t.name.trim(), t.code).not.toBe('')
  })

  it('reads spiral turns as counts, as the chart defines them', () => {
    expect(chart).toMatch(/D\/E\/J are COUNTS not length dimensions/)
    for (const code of ['SPI', 'SP1']) {
      expect(STANDARDS_BEND_TYPES.find((t) => t.code === code)?.counts).toEqual(['D', 'E', 'J'])
    }
    expect(STANDARDS_BEND_TYPES.filter((t) => t.counts).map((t) => t.code).sort()).toEqual(['SP1', 'SPI'])
  })
})
