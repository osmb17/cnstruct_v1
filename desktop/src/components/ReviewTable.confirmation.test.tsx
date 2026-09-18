// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import ReviewTable from './ReviewTable'
import type { Bar } from '../types'
import type { ClassicCheck, ClassicCorrection } from '../api'
afterEach(cleanup)
const bar = (id = 'row-1', mark = '600'): Bar => ({
  source_row_id: id, trust_state: 'ENGINE_GENERATED', mark, size: '#6', qty: 12,
  length_in: 72, length: `6'-0"`, shape: 'U', bend_type: '2', bend_num: '2', shape_uri: '',
  legs: Object.fromEntries([...'abcdefgokjr'].map(k => [k, { in: null, fmt: '' }])) as Bar['legs'],
  notes: '', ref: '', review_flag: '', source_rule: 'rule_wall', rule_mark: mark,
})
const correction = (id = 'row-1', mark = '600', fields = ['qty']): ClassicCorrection => ({
  id: `correction-${id}`, source_run_id: 'run-A', source_input_revision: 'revision-A', source_row_id: id,
  original_row: { mark, size: '#6', qty: 12, length_in: 72, shape: 'U', bend_type: '2', leg_b_in: 48 },
  corrected_row: { mark, size: '#6', qty: 14, length_in: 76, shape: 'U', bend_type: '2', leg_b_in: 52 },
  changed_fields: fields, gold: false, reviewed: false, review_state: 'UNREVIEWED', candidate_state: 'AWAITING_REVIEW',
})
const checked = (corrections: ClassicCorrection[]): ClassicCheck => ({
  source_run_id: 'run-A', source_input_revision: 'revision-A', corrections,
  rows: corrections.map(c => ({ source_row_id: c.source_row_id, correction_id: c.id, trust_state: c.reviewed ? 'HUMAN_CONFIRMED' : 'HUMAN_EDITED' })),
})
function mount(bars = [bar()], changes = [correction()]) {
  const onCheck = vi.fn<(bars: Bar[], signal: AbortSignal) => Promise<ClassicCheck>>().mockResolvedValue(checked(changes))
  const onConfirm = vi.fn(async (c: ClassicCorrection) => ({ ...c, reviewed: true, review_state: 'HUMAN_CONFIRMED', candidate_state: 'REGRESSION_CANDIDATE' }))
  const props = { bars, onCheck, onConfirm, onDone: vi.fn(), onSelectSource: vi.fn(), onExportReviewed: vi.fn(),
    onSave: vi.fn(), savedId: null, saving: false, exporting: false }
  return { ...props, ...render(<ReviewTable {...props} />) }
}
async function check() {
  fireEvent.click(screen.getByRole('button', { name: 'Check corrections' }))
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Checking…' })).toBeNull())
}
it('opening and checking unchanged output never confirms or invents corrections', async () => {
  const ctx = mount([bar()], [])
  expect(ctx.onCheck).not.toHaveBeenCalled()
  await check()
  expect(screen.getByText('No corrections to confirm. Values match the engine output.')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Confirm correction' })).toBeNull()
  expect(ctx.onConfirm).not.toHaveBeenCalled()
})
it('shows authoritative one-field values and requires explicit verified confirmation', async () => {
  const ctx = mount()
  fireEvent.change(screen.getByLabelText('qty for 600'), { target: { value: '14' } })
  await check()
  const panel = screen.getByRole('article', { name: 'Correction for mark 600' })
  for (const text of ['Quantity', '12', '14']) expect(within(panel).getByText(text)).toBeTruthy()
  expect(within(panel).queryByText('Length (in)')).toBeNull()
  expect(ctx.onConfirm).not.toHaveBeenCalled()
  fireEvent.click(within(panel).getByRole('button', { name: 'Confirm correction' }))
  await screen.findByRole('button', { name: 'Correction confirmed' })
  expect(ctx.onCheck).toHaveBeenCalledTimes(2)
  expect(ctx.onConfirm.mock.calls[0][0].id).toBe('correction-row-1')
  expect(screen.getByText(/not verified gold/)).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Download reviewed candidates' })).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Done' }))
  expect(ctx.onDone.mock.calls[0][0][0].trust_state).toBe('HUMAN_CONFIRMED')
})
it('renders exactly server changed fields for multiple field corrections', async () => {
  mount([bar()], [correction('row-1', '600', ['length_in', 'leg_b_in'])])
  await check()
  const panel = screen.getByRole('article')
  expect(within(panel).getByText('Length (in)')).toBeTruthy()
  expect(within(panel).getByText('B (in)')).toBeTruthy()
  expect(within(panel).queryByText('Quantity')).toBeNull()
  expect(within(panel).getAllByRole('row')).toHaveLength(3)
})
it('keeps reordered corrections separate by source identity and preserves selection', async () => {
  const ctx = mount([bar('row-2', '601'), bar()], [correction(), correction('row-2', '601')])
  await check()
  const panel = screen.getByRole('article', { name: 'Correction for mark 601' })
  fireEvent.click(within(panel).getByRole('button', { name: /Mark 601/ }))
  expect(ctx.onSelectSource).toHaveBeenCalledWith('row-2')
  fireEvent.click(within(panel).getByRole('button', { name: 'Confirm correction' }))
  await within(panel).findByRole('button', { name: 'Correction confirmed' })
  expect(ctx.onConfirm.mock.calls[0][0].source_row_id).toBe('row-2')
  expect(within(screen.getByRole('article', { name: 'Correction for mark 600' })).getByText('Requires review')).toBeTruthy()
})
it('a further edit clears confirmed display and remains unconfirmed', async () => {
  const ctx = mount()
  await check()
  fireEvent.click(screen.getByRole('button', { name: 'Confirm correction' }))
  await screen.findByRole('button', { name: 'Correction confirmed' })
  fireEvent.change(screen.getByLabelText('qty for 600'), { target: { value: '15' } })
  expect(screen.queryByRole('button', { name: 'Correction confirmed' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Confirm correction' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Done' }))
  expect(ctx.onDone.mock.calls[0][0][0].trust_state).toBe('HUMAN_EDITED')
})
it('surfaces stale validation failures without confirmation', async () => {
  const ctx = mount()
  ctx.onCheck.mockRejectedValue(new Error('Source engine version changed; regenerate and review'))
  await check()
  expect(screen.getByRole('alert').textContent).toMatch(/version changed/)
  expect(ctx.onConfirm).not.toHaveBeenCalled()
})
it('does not confirm a different revision returned by the recheck', async () => {
  const ctx = mount()
  await check()
  ctx.onCheck.mockResolvedValue(checked([{ ...correction(), id: 'new-version' }]))
  fireEvent.click(screen.getByRole('button', { name: 'Confirm correction' }))
  await screen.findByRole('alert')
  expect(ctx.onConfirm).not.toHaveBeenCalled()
})
it('blocks added and deleted rows without inventing source identities', async () => {
  const ctx = mount()
  fireEvent.click(screen.getByRole('button', { name: '+ Add bar' }))
  expect(screen.getByRole('alert').textContent).toMatch(/require reconciliation/)
  for (const name of ['Check corrections', 'Export reviewed CSV']) expect((screen.getByRole('button', { name }) as HTMLButtonElement).disabled).toBe(true)
  expect(ctx.onCheck).not.toHaveBeenCalled()
})
it('aborts in-flight checks when source session unmounts', () => {
  const ctx = mount()
  ctx.onCheck.mockImplementation((_bars, signal) => new Promise((_resolve, reject) => signal.addEventListener('abort', () => reject(new Error('aborted')))))
  fireEvent.click(screen.getByRole('button', { name: 'Check corrections' }))
  const signal = ctx.onCheck.mock.calls[0][1]
  ctx.unmount()
  expect(signal.aborted).toBe(true)
  expect(ctx.onConfirm).not.toHaveBeenCalled()
})
it('a deleted source row is blocked until restored', () => {
  mount()
  fireEvent.click(screen.getByTitle('Strike this bar from the list'))
  expect(screen.getByRole('alert').textContent).toMatch(/require reconciliation/)
  expect((screen.getByRole('button', { name: 'Check corrections' }) as HTMLButtonElement).disabled).toBe(true)
  fireEvent.click(screen.getByTitle('Restore this bar'))
  expect(screen.queryByRole('alert')).toBeNull()
})
it('failed confirmation never creates a confirmed display', async () => {
  const ctx = mount()
  await check()
  ctx.onConfirm.mockRejectedValue(new Error('Confirmation was not saved'))
  fireEvent.click(screen.getByRole('button', { name: 'Confirm correction' }))
  await screen.findByRole('alert')
  expect(screen.queryByRole('button', { name: 'Correction confirmed' })).toBeNull()
})
