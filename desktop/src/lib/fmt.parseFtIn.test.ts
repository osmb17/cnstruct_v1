import { describe, expect, it } from 'vitest'
import { parseFtInFeet } from './fmt'

// Mirrors vistadetail/engine/units.parse_ft_in. 2026-11-25: 18" used to read
// as 18 FEET here (trailing mark stripped first) while the engine read inches.
describe('parseFtInFeet', () => {
  it.each([
    ['5.5', 5.5], ["5'-6\"", 5.5], ['5-6', 5.5], ["5'", 5], ['5', 5],
    ['18"', 1.5], ['18in', 1.5], ['6 inches', 0.5], ['11 3/8"', (11 + 3 / 8) / 12], ['66"', 5.5],
  ])('%s -> %f ft', (text, ft) => { expect(parseFtInFeet(text)).toBeCloseTo(ft, 6) })
})
