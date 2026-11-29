// Every Standards bend type Bar Entry offers has a drawing, and every value the
// chart letters has a place on it.
import { describe, expect, it } from 'vitest'
import { RIGHT_ANGLE_TYPES } from './barModel'
import { BEND_SYMBOLS } from './bendSymbols'
import { STANDARDS_BEND_TYPES } from './standardsBendTypes'

// Types 2 and 17 are Bar Entry's L and U, drawn to scale; every other type has a symbol.
const drawn = STANDARDS_BEND_TYPES.filter((t) => !RIGHT_ANGLE_TYPES.includes(t.code))

describe('a drawing for every Standards bend type', () => {
  it('has a symbol for every type, and none for a type the chart does not have', () => {
    expect(Object.keys(BEND_SYMBOLS).sort()).toEqual(drawn.map((t) => t.code).sort())
  })

  it('places every letter the chart defines, and no other', () => {
    for (const t of drawn) expect([t.code, Object.keys(BEND_SYMBOLS[t.code].at).sort()]).toEqual([t.code, [...t.dims].sort()])
  })

  it('keeps every stroke and every value inside its own drawing', () => {
    const outside: string[] = []
    for (const [code, s] of Object.entries(BEND_SYMBOLS)) {
      const points = [...s.bar.flat(), ...(s.dims ?? []).flat(), ...Object.values(s.at).map(([x, y]) => [x, y])]
      for (const [x, y] of points) if (!(x >= 0 && x <= s.w && y >= 0 && y <= s.h)) outside.push(`${code} (${x.toFixed(1)}, ${y.toFixed(1)})`)
      if (!s.bar.every((line) => line.length >= 2)) outside.push(`${code}: a stroke with one point`)
    }
    expect(outside).toEqual([])
  })
})
