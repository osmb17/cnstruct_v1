import { describe, expect, it } from 'vitest'
import rowsFixture from '../__fixtures__/proShapeRows.4fac311.json'
import type { ProRow } from '../proApi'
import { proHoldReason, proRowStatus } from './proRowStatus'

const rows = (rowsFixture as unknown as { rows: ProRow[] }).rows
const row = (mark: string, over: Record<string, unknown> = {}): ProRow =>
  ({ ...rows.find((r) => String(r.BarMark) === mark)!, ...over }) as ProRow

const HELD = (estimate: string | null) => ({
  status: 'restricted', label: 'ESTIMATE / NOT FOR FABRICATION', estimate,
})

describe('proRowStatus', () => {
  it('a released bar with a cut length is READY, with no estimate or reason', () => {
    expect(proRowStatus(row('404'))).toEqual({ status: 'ready', estimate: '', reason: '' })
  })

  it('a restricted bar is HELD with its estimate in feet-inches', () => {
    const s = proRowStatus(row('406'))
    expect(s.status).toBe('held')
    expect(s.estimate).toBe(`9'-6"`)
  })

  it('a long spiral estimate formats like a length, not a cut', () => {
    const spiral = row('411', { CutLength: '', CutLengthFinal: '', _fabrication: HELD('270-11') })
    expect(proRowStatus(spiral)).toMatchObject({ status: 'held', estimate: `270'-11"` })
  })

  it('restricted wins even if an API left a cut length in', () => {
    expect(proRowStatus(row('407', { CutLength: '6-0', CutLengthFinal: '6-0' })).status).toBe('held')
  })

  it('a row with no usable cut length is HELD even when not restricted', () => {
    const s = proRowStatus(row('412'))
    expect(s).toMatchObject({ status: 'held', estimate: '' })
    expect(s.reason).toBe('Missing or bad cut length')
  })

  it('a held row with no estimate says so by having none', () => {
    expect(proRowStatus(row('401')).estimate).toBe('')
  })
})

describe('proHoldReason', () => {
  it('drops the rule token and the "cut length withheld" tail', () => {
    expect(proHoldReason(row('415'))).toBe('No lap is stated on the drawing')
    expect(proHoldReason(row('406'))).toBe('The callout prints a hook the engine does not model')
  })

  it('skips the estimate label clause', () => {
    const r = row('406', { NeedsReviewReason: 'ESTIMATE / NOT FOR FABRICATION | ring_lap_unconfirmed: no lap stated — cut length withheld' })
    expect(proHoldReason(r)).toBe('No lap stated')
  })

  it("prefers the API's own one-line summary", () => {
    const r = row('406', { _review_reason: { summary: 'Held: hook not modelled', details: [] } })
    expect(proHoldReason(r)).toBe('Held: hook not modelled')
  })

  it('is empty for a row with no note', () => {
    expect(proHoldReason(row('404'))).toBe('')
  })
})
