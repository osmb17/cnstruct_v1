// @vitest-environment jsdom
//
// Weekly Review shows a Classic correction as "what Vista generated vs what
// the detailer changed it to", per bar, grouped under its job / structure.
import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

vi.mock('../api', () => ({
  listClassicFeedback: vi.fn(async () => ({
    corrections: [{
      job_id: 'classic-41', filename: 'G2 Expanded Inlet Top · Demo 1234 · #7788', row_idx: 0,
      field: 'qty, length', old_value: 'qty=56', new_value: 'qty=57', note: 'field count',
      feed_to_gold: 0, curation_status: 'pending', created_at: '2026-09-27 10:15',
      mark: '501', status: 'edited',
      changes: [
        { field: 'qty', label: 'Quantity', vista: '56', detailer: '57' },
        { field: 'length', label: 'Length', vista: `7'-3"`, detailer: `7'-5"` },
      ],
    }],
    jobFeedback: [],
  })),
  triageClassicFeedback: vi.fn(),
}))
vi.mock('../proApi', () => ({
  listFeedback: vi.fn(async () => { throw new Error('offline') }),
  triageFeedback: vi.fn(),
  rebuildFeedbackCorpus: vi.fn(),
}))

afterEach(cleanup)

it('shows job, mark, each field as Vista → detailer, note and time', async () => {
  const { default: FeedbackReview } = await import('./FeedbackReview')
  render(<FeedbackReview onClose={() => {}} />)
  const job = (await screen.findByText('G2 Expanded Inlet Top · Demo 1234 · #7788')).closest('.gc-job') as HTMLElement
  expect(job.querySelector('.gc-field')!.textContent).toBe('Mark 501')
  const lines = [...job.querySelectorAll('.gc-change')].map(l => l.textContent)
  expect(lines).toEqual(['Quantity Vista 56 → Detailer 57', `Length Vista 7'-3" → Detailer 7'-5"`])
  expect(within(job).getByText('“field count”')).toBeTruthy()
  expect(within(job).getByText('2026-09-27 10:15')).toBeTruthy()
  expect(within(job).getByText('pending')).toBeTruthy()
})
