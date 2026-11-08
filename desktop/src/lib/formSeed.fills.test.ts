import { describe, expect, it } from 'vitest'
import { formatFills } from './formSeed'
import type { InputField } from '../types'

const F = [
  { name: 'hole_diameter_ft', is_feet_inches: true, choices: null },
  { name: 'cage_depth_ft', is_feet_inches: true, choices: null },
  { name: 'vert_count', is_feet_inches: false, choices: null },
  { name: 'ring_schedule', is_feet_inches: false, choices: null },
] as unknown as InputField[]

describe('formatFills', () => {
  it('shows filled feet values the way the form seeds them; the rest pass through', () => {
    expect(formatFills(F, { hole_diameter_ft: '2', cage_depth_ft: '5.5', vert_count: '4', ring_schedule: '3@2, bal@6' }))
      .toEqual({ hole_diameter_ft: `2'-0"`, cage_depth_ft: `5'-6"`, vert_count: '4', ring_schedule: '3@2, bal@6' })
  })
  it('leaves an already-formatted or non-numeric value alone', () => {
    expect(formatFills(F, { hole_diameter_ft: `2'-6"` })).toEqual({ hole_diameter_ft: `2'-6"` })
  })
})
