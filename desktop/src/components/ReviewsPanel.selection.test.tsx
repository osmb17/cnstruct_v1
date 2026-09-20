// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import ReviewsPanel from './ReviewsPanel'
import { loadReview, type ReviewDetail } from '../api'
vi.mock('../api', () => ({ loadReview: vi.fn() }))
afterEach(() => { cleanup(); vi.resetAllMocks() })

const detail = (id: number, empty = false): ReviewDetail => ({
  id, template: `Review ${id === 1 ? 'A' : 'B'}`, created_at: '2026-09-19', source: 'classic',
  project: '', job_number: '', detailer: '', row_count: 1, correction_count: empty ? 0 : 1,
  overall_note: '', job_info: {}, pro_job_id: '', inputs: {},
  rows: empty ? [] : [{ mark: `MARK-${id}`, status: 'edited', note: '',
    original: { qty: '1' }, corrected: { qty: String(id + 1) } }],
})
function pending() {
  let resolve!: (value: ReviewDetail) => void
  let reject!: (error: Error) => void
  const promise = new Promise<ReviewDetail>((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}
function mount() {
  const a = pending(), b = pending()
  vi.mocked(loadReview).mockReturnValueOnce(a.promise).mockReturnValueOnce(b.promise)
  const view = render(<ReviewsPanel entries={[detail(1), detail(2)]} onDelete={vi.fn()} onClose={vi.fn()} />)
  const select = (name: string) => fireEvent.click(screen.getByRole('button', { name: new RegExp(`Review ${name}`) }))
  return { a, b, select, ...view }
}
it.each(['success', 'empty', 'error'])('ignores late A %s after B resolves', async (kind) => {
  const { a, b, select } = mount()
  select('A'); select('B')
  expect(screen.getAllByText('Loading…')).toHaveLength(1)
  await act(async () => b.resolve(detail(2)))
  await act(async () => kind === 'error' ? a.reject(new Error('A failed')) : a.resolve(detail(1, kind === 'empty')))
  expect(screen.getByText('MARK-2')).toBeTruthy()
  expect(screen.queryByText('MARK-1')).toBeNull()
  expect(screen.queryByText('Loading…')).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
  expect(screen.queryByText(/No row corrections/)).toBeNull()
})
it('late A cannot stop B loading; B failure stops loading and clears on selection', async () => {
  const { a, b, select } = mount()
  select('A'); select('B')
  await act(async () => a.resolve(detail(1)))
  expect(screen.getByText('Loading…')).toBeTruthy()
  expect(screen.queryByText('MARK-1')).toBeNull()
  await act(async () => b.reject(new Error('B failed')))
  expect(screen.getByRole('alert').textContent).toBe('B failed')
  expect(screen.queryByText('Loading…')).toBeNull()
  const retry = pending()
  vi.mocked(loadReview).mockReturnValueOnce(retry.promise)
  select('A')
  expect(screen.queryByRole('alert')).toBeNull()
  expect(screen.getByText('Loading…')).toBeTruthy()
  await act(async () => retry.resolve(detail(1)))
  expect(screen.getByText('MARK-1')).toBeTruthy()
})
it('clears a loaded empty state when selecting another review', async () => {
  const { a, b, select } = mount()
  select('A')
  await act(async () => a.resolve(detail(1, true)))
  expect(screen.getByText(/No row corrections/)).toBeTruthy()
  select('B')
  expect(screen.queryByText(/No row corrections/)).toBeNull()
  expect(screen.getByText('Loading…')).toBeTruthy()
  await act(async () => b.resolve(detail(2)))
  expect(screen.getByText('MARK-2')).toBeTruthy()
})
it('collapse and reopen of the same review invalidates its earlier request', async () => {
  const { a, b, select } = mount()
  select('A'); select('A')
  expect(screen.queryByText('Loading…')).toBeNull()
  select('A')
  await act(async () => b.resolve({ ...detail(1), overall_note: 'Latest review' }))
  await act(async () => a.reject(new Error('Obsolete failure')))
  expect(screen.getByText('“Latest review”')).toBeTruthy()
  expect(screen.queryByRole('alert')).toBeNull()
})
it('ignores completion after unmount', async () => {
  const { a, select, unmount } = mount()
  select('A'); unmount()
  await act(async () => a.resolve(detail(1)))
  expect(screen.queryByText('MARK-1')).toBeNull()
})
