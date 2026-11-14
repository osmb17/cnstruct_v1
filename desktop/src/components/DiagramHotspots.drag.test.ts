import { expect, it } from 'vitest'
import { dragToFieldValue } from './DiagramHotspots'
import type { DiagramHotspot } from '../api'

const H: DiagramHotspot = {
  field: 'y_dim_ft', mode: 'direct', label: 'H', value: `6'-6"`, x: 0, y: 0, w: 1, h: 1,
  drag: { axis: 'y', inches: 78, x0: 0.9, y0: 0.2, x1: 0.9, y1: 0.8 },
}
const T: DiagramHotspot = {
  field: 'wall_thick_in', mode: 'direct', label: 'T', value: '6"', x: 0, y: 0, w: 1, h: 1,
  drag: { axis: 'x', inches: 6, x0: 0.1, y0: 0.9, x1: 0.2, y1: 0.9 },
}
const L: DiagramHotspot = {
  field: 'ext_length_ft', mode: 'direct', label: 'L', value: '7', x: 0, y: 0, w: 1, h: 1,
  drag: { axis: 'x', inches: 84, x0: 0.3, y0: 0.1, x1: 0.8, y1: 0.1 },
}
const lim = { y_dim_ft: { min: 2, max: 20, choices: null }, wall_thick_in: { min: 6, max: 12, choices: null },
              ext_length_ft: { min: null, max: null, choices: ['7', '10', '14', '21'] } }

it('maps a drag along the line to inches at the line\'s own scale, 1/8" steps', () => {
  // the 78" line is 600 px long -> 0.13"/px; 100 px = 13" -> 6'-6" + 1'-1" = 7'-7"
  expect(dragToFieldValue(H, 100, 600, { y_dim_ft: `6'-6"` }, lim)).toBe(`7'-7"`)
  expect(dragToFieldValue(H, -100, 600, { y_dim_ft: `6'-6"` }, lim)).toBe(`5'-5"`)
})
it('clamps to the schema range', () => {
  expect(dragToFieldValue(H, 100000, 600, { y_dim_ft: `6'-6"` }, lim)).toBe(`20'-0"`)
  expect(dragToFieldValue(T, -100000, 60, { wall_thick_in: '6' }, lim)).toBe('6')
  expect(dragToFieldValue(T, 30, 60, { wall_thick_in: '6' }, lim)).toBe('9')
})
it('snaps a choice field to the nearest choice', () => {
  // 84" line over 500 px; +150 px = +25.2" -> 9.1 ft -> 10
  expect(dragToFieldValue(L, 150, 500, { ext_length_ft: '7' }, lim)).toBe('10')
  expect(dragToFieldValue(L, 900, 500, { ext_length_ft: '7' }, lim)).toBe('21')
})
it('is null without a drag spec', () => {
  expect(dragToFieldValue({ ...H, drag: undefined }, 10, 100, { y_dim_ft: `6'-6"` }, lim)).toBeNull()
})
