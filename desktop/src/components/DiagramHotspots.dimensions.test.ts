import { expect, it } from 'vitest'
import { hotspotToFieldValue } from './DiagramHotspots'
import type { DiagramHotspot } from '../api'
const thickness: DiagramHotspot = { field: 'wall_thick_in', mode: 'direct', label: 'T', value: '9"', x: 0, y: 0, w: 1, h: 1 }
it.each([
  ['9', '9'], ['9"', '9'], ['9″', '9'], ['9.5', '9.5'], ['9 1/2"', '9.5'],
  ['9 1/8', '9.125'], ['1/2"', '0.5'], [`0'-9 1/2"`, '9.5'],
])('round-trips thickness %s in inches', (typed, expected) => {
  expect(hotspotToFieldValue(thickness, typed, {})).toBe(expected)
})
it.each(['9 1/0"', 'abc', '9..5'])('rejects invalid thickness %s', typed => {
  expect(hotspotToFieldValue(thickness, typed, {})).toBeNull()
})
it('keeps height in feet and converts interior edits back to exterior', () => {
  expect(hotspotToFieldValue({ ...thickness, field: 'y_dim_ft' }, `5'-2 3/8"`, {})).toBe(`5'-2 3/8"`)
  expect(hotspotToFieldValue({ ...thickness, field: 'x_dim_ft', mode: 'interior' }, `4'-2 3/8"`, { wall_thick_in: '9.5' })).toBe(`5'-9 3/8"`)
})
