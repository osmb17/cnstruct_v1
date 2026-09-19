import { describe, expect, it } from 'vitest'
import { TEMPLATE_LAYOUTS, type DerivedField } from './templateLayouts'

const derived = TEMPLATE_LAYOUTS['G2 Inlet'].flatMap(g => g.items)
  .filter((item): item is DerivedField => typeof item === 'object' && 'kind' in item)
const field = (label: string) => derived.find(f => f.label === label)!

describe('G2 dimensions', () => {
  it.each([6, 9, 10])('uses the engine default Y interior with %s inch walls', t => {
    const values = { wall_thick_in: String(t), y_dim_ft: '' }
    expect(field('Y Interior').compute(values)).toBe(`3'-0"`)
    expect(field('Y Exterior').compute(values)).toBe(t === 6 ? `4'-0"` : t === 9 ? `4'-6"` : `4'-8"`)
  })
  it('round-trips fractional interior edits through the exterior input', () => {
    const values = { wall_thick_in: '9', x_dim_ft: `5'-6 3/8"`, y_dim_ft: `4'-8 1/2"` }
    for (const [label, realField, expected] of [
      ['X Interior', 'x_dim_ft', `4'-0 3/8"`], ['Y Interior', 'y_dim_ft', `3'-2 1/2"`],
    ]) {
      const f = field(label)
      expect(f.compute(values)).toBe(expected)
      expect(f.toField!(expected, values)).toBe(values[realField as 'x_dim_ft' | 'y_dim_ft'])
    }
  })
})
