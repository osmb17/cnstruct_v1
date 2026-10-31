// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { checkClassicCorrections, confirmClassicCorrection } from './api'
import type { ClassicCorrection } from './api'
import type { Bar, GenerateResult } from './types'
afterEach(() => vi.unstubAllGlobals())
const c: ClassicCorrection = {
  id: 'delta-1', source_run_id: 'run-A', source_input_revision: 'revision-A', source_row_id: 'row-1',
  original_row: { mark: '600', size: '#6', qty: 12, length_in: 72, shape: 'Str', bend_type: '' },
  corrected_row: { mark: '600', size: '#6', qty: 14, length_in: 72, shape: 'Str', bend_type: '' },
  changed_fields: ['qty'], reviewed: false, review_state: 'UNREVIEWED', candidate_state: 'AWAITING_REVIEW', gold: false,
}
const result = { source_run_id: 'run-A', source_input_revision: 'revision-A' } as GenerateResult
const bars = [{ source_row_id: 'row-1', qty: 14 }] as Bar[]
function setup(overrides = {}) {
  const receipt = { kind: 'export', source_run_id: 'run-A', source_input_revision: 'revision-A',
    rows: [{ source_row_id: 'row-1', correction_id: 'delta-1', trust_state: 'HUMAN_EDITED' }], ...overrides }
  const fetcher = vi.fn().mockResolvedValueOnce(new Response('csv', { headers: { 'X-CNSTRUCT-Evidence-ID': 'export-1' } }))
    .mockResolvedValueOnce(Response.json(receipt)).mockResolvedValueOnce(Response.json({ candidates: [c] }))
  vi.stubGlobal('fetch', fetcher)
  return fetcher
}
it('uses bound export plus evidence/candidates, never a new review endpoint or implicit confirmation', async () => {
  const fetcher = setup()
  const check = await checkClassicCorrections('G2', {}, result, bars, { Detailer: 'Dane' }, new AbortController().signal)
  expect(check.corrections).toEqual([c])
  const body = JSON.parse(fetcher.mock.calls[0][1].body)
  expect(body).toMatchObject({ source_run_id: 'run-A', source_input_revision: 'revision-A', bars, edited_by: 'Dane' })
  expect(fetcher.mock.calls.map(call => call[0])).toEqual(['/api/export/csv', '/api/classic/evidence/export-1', '/api/classic/candidates'])
})
it.each([{ source_run_id: 'run-B' }, { source_input_revision: 'revision-B' },
  { rows: [] }, { kind: 'source' }])('rejects mismatched evidence %j', async overrides => {
  setup(overrides)
  await expect(checkClassicCorrections('G2', {}, result, bars, {}, new AbortController().signal)).rejects.toThrow(/identity mismatch/)
})
// Since 4da05c2 ("never block Classic export on bend type or row identity")
// the receipt only has to match the run, revision and row count, so a row
// carrying another schedule's id reaches the correction check -- and is still
// refused there: its correction does not belong to this schedule's row.
it('rejects a correction attached to a foreign row', async () => {
  setup({ rows: [{ source_row_id: 'foreign', correction_id: 'delta-1' }] })
  await expect(checkClassicCorrections('G2', {}, result, bars, {}, new AbortController().signal))
    .rejects.toThrow('Correction evidence does not match this schedule.')
})
it('confirmation uses exact server IDs and returns a verified reviewed candidate', async () => {
  const confirmed = { ...c, reviewed: true, review_state: 'HUMAN_CONFIRMED', candidate_state: 'REGRESSION_CANDIDATE' }
  const fetcher = vi.fn().mockResolvedValueOnce(Response.json({ ...c, correction_id: c.id, trust_state: 'HUMAN_CONFIRMED' }))
    .mockResolvedValueOnce(Response.json({ candidates: [confirmed] }))
  vi.stubGlobal('fetch', fetcher)
  expect(await confirmClassicCorrection(c, new AbortController().signal)).toEqual(confirmed)
  expect(JSON.parse(fetcher.mock.calls[0][1].body)).toEqual({ source_run_id: 'run-A', source_row_id: 'row-1', correction_id: 'delta-1' })
})
it('a foreign confirmation response cannot create a frontend confirmed state', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ ...c, source_row_id: 'foreign', correction_id: c.id, trust_state: 'HUMAN_CONFIRMED' })))
  await expect(confirmClassicCorrection(c, new AbortController().signal)).rejects.toThrow(/identity mismatch/)
})
