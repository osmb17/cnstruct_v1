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

// Dane 2026-07-09 (CL-15): X ext, Y ext, T, X int, Y int, H.
const order = (name: string) => TEMPLATE_LAYOUTS[name].flatMap(g => g.items).map(item =>
  typeof item === 'string' ? item : 'kind' in item ? `derived:${item.label}` : item.field)

describe('G2 expanded input order (CL-15)', () => {
  it('full unit: exteriors, T, interiors, H, then pipes and options', () => {
    expect(order('G2 Expanded Inlet')).toEqual([
      'x_dim_ft', 'y_dim_ft', 'y_expanded_ft', 'wall_thick_in',
      'derived:X Interior', 'derived:Y Interior', 'derived:Y Expanded Interior',
      'wall_height_ft', 'num_pipes', 'pipe_wall', 'grate_type', 'num_structures',
    ])
  })
  it('top: exteriors, T, interiors, H, total height, options', () => {
    expect(order('G2 Expanded Inlet Top')).toEqual([
      'x_dim_ft', 'y_dim_ft', 'wall_thick_in',
      'derived:X Interior', 'derived:Y Interior',
      'wall_height_ft', 'total_height_ft', 'grate_type', 'num_structures',
    ])
  })
  it('interiors are exterior − 2T and edit back to the exterior', () => {
    const items = TEMPLATE_LAYOUTS['G2 Expanded Inlet'].flatMap(g => g.items)
      .filter((item): item is DerivedField => typeof item === 'object' && 'kind' in item)
    const f = (label: string) => items.find(i => i.label === label)!
    const values = { wall_thick_in: '9', x_dim_ft: `5'-8"`, y_dim_ft: `5'-8"`, y_expanded_ft: `8'-0"` }
    expect(f('X Interior').compute(values)).toBe(`4'-2"`)
    expect(f('Y Interior').compute(values)).toBe(`4'-2"`)
    expect(f('Y Expanded Interior').compute(values)).toBe(`6'-6"`)
    expect(f('Y Expanded Interior').toField!(`6'-6"`, values)).toBe(`8'-0"`)
  })
})
