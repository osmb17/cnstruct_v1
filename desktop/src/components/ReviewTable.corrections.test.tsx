// @vitest-environment jsdom
//
// Review & Correct: every change is a delta against Vista's generated row,
// shown plainly, and every completion action (Save changes, Export reviewed
// CSV, Done) persists the ONE correction session through onSave — once.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import ReviewTable from './ReviewTable'
import type { Bar } from '../types'
import type { ReviewRowIn } from '../api'

afterEach(cleanup)

const legs = () => Object.fromEntries([...'abcdefgokjr'].map(k => [k, { in: null, fmt: '' }])) as Bar['legs']
const bar = (mark: string, over: Partial<Bar> = {}): Bar => ({
  source_row_id: `row-${mark}`, trust_state: 'ENGINE_GENERATED', mark, size: '#5', qty: 15,
  length_in: 77, length: `6'-5"`, shape: 'Str', bend_type: '', bend_num: '', shape_uri: '',
  legs: legs(), notes: '', ref: '', review_flag: '', source_rule: 'rule_verts', rule_mark: mark, ...over,
})
const BARS = () => [bar('501', { qty: 56, length: `7'-3"`, shape: 'L' }), bar('S500')]

function mount(opts: { save?: () => Promise<boolean>; bars?: Bar[] } = {}) {
  const bars = opts.bars ?? BARS()
  const onSave = vi.fn<(rows: ReviewRowIn[], note: string) => Promise<boolean>>(opts.save ?? (async () => true))
  const onExportReviewed = vi.fn<(bars: Bar[]) => Promise<void>>(async () => undefined)
  const onDone = vi.fn()
  render(<ReviewTable bars={bars} saving={false} exporting={false}
    onSave={onSave} onExportReviewed={onExportReviewed} onDone={onDone} />)
  return { bars, onSave, onExportReviewed, onDone }
}
const status = () => screen.getByRole('status').textContent
const edit = (field: string, mark: string, value: string) =>
  fireEvent.change(screen.getByLabelText(`${field} for ${mark}`), { target: { value } })
const click = (name: string) => fireEvent.click(screen.getByRole('button', { name }))

it('uses detailer language, not benchmark terms', () => {
  mount()
  expect(screen.getByRole('heading', { name: 'Review & Correct' })).toBeTruthy()
  expect(screen.getByText('Review the generated barlist. Make any changes needed before export.')).toBeTruthy()
  for (const name of ['+ Add bar', 'Review changes', 'Save changes', 'Export reviewed CSV', 'Done']) {
    expect(screen.getByRole('button', { name })).toBeTruthy()
  }
  const text = document.body.textContent!.toLowerCase()
  for (const term of ['candidate', 'gold', 'curation', 'recorded engine output', 'correction bank', 'check corrections']) {
    expect(text).not.toContain(term)
  }
})

it('no edits: "No changes", and nothing is saved on Export or Done', async () => {
  const ctx = mount()
  expect(status()).toBe('No changes')
  click('Export reviewed CSV')
  await waitFor(() => expect(ctx.onExportReviewed).toHaveBeenCalled())
  click('Done')
  await waitFor(() => expect(ctx.onDone).toHaveBeenCalledWith(null))
  expect(ctx.onSave).not.toHaveBeenCalled()
})

it('a field edit is a visible delta: Vista value kept beside the new one', () => {
  const ctx = mount()
  edit('qty', '501', '57')
  expect(status()).toBe('1 unsaved change')
  const input = screen.getByLabelText('qty for 501') as HTMLInputElement
  expect(input.className).toContain('is-changed')
  expect(input.title).toBe('Vista: 56 → Changed: 57')
  expect(screen.getByText('Vista 56')).toBeTruthy()
  // Untouched cells carry no marker.
  expect((screen.getByLabelText('size for 501') as HTMLInputElement).className).not.toContain('is-changed')
  expect(screen.getAllByText(/^Vista /)).toHaveLength(1)
  // The engine prediction itself is never overwritten.
  expect(ctx.bars[0].qty).toBe(56)
})

it('Review changes lists exactly what changed, grouped by mark', () => {
  mount()
  edit('qty', '501', '57')
  edit('length', '501', `7'-5"`)
  edit('size', 'S500', '#6')
  expect(status()).toBe('3 unsaved changes')
  click('Review changes')
  const list = screen.getByLabelText('Changes')
  expect(within(list).getByText('Mark 501')).toBeTruthy()
  expect(within(list).getByText('Mark S500')).toBeTruthy()
  const lines = [...list.querySelectorAll('.rc-line')].map(l => l.textContent)
  expect(lines).toEqual(['Quantity56 → 57', `Length7'-3" → 7'-5"`, 'Size#5 → #6'])
})

it('changing a value back removes the change', () => {
  mount()
  edit('qty', '501', '57')
  edit('qty', '501', '56')
  expect(status()).toBe('No changes')
  expect((screen.getByLabelText('qty for 501') as HTMLInputElement).className).not.toContain('is-changed')
})

it('added and deleted bars are changes too', async () => {
  const ctx = mount()
  click('Delete S500')
  click('+ Add bar')
  edit('mark', 'new bar', 'X1')
  expect(status()).toBe('2 unsaved changes')
  click('Review changes')
  const text = screen.getByLabelText('Changes').textContent
  expect(text).toContain('Removed bar S500')
  expect(text).toContain('Added bar X1')
  click('Save changes')
  await waitFor(() => expect(ctx.onSave).toHaveBeenCalledTimes(1))
  const rows = ctx.onSave.mock.calls[0][0]
  expect(rows.map(r => [r.mark, r.status])).toEqual([['S500', 'deleted'], ['X1', 'added']])
  expect(rows[0].original?.qty).toBe('15')
  expect(rows[0].source_row_id).toBe('row-S500')
})

it('Save persists the Vista → detailer pair with row identity, then reads "Changes saved"', async () => {
  const ctx = mount()
  edit('qty', '501', '57')
  click('Save changes')
  await waitFor(() => expect(status()).toBe('✓ Changes saved'))
  const [rows] = ctx.onSave.mock.calls[0]
  expect(rows).toHaveLength(1)                     // untouched S500 is not sent
  expect(rows[0]).toMatchObject({ mark: '501', status: 'edited', source_row_id: 'row-501' })
  expect(rows[0].original?.qty).toBe('56')
  expect(rows[0].corrected?.qty).toBe('57')
  expect((screen.getByRole('button', { name: 'Save changes' }) as HTMLButtonElement).disabled).toBe(true)
})

it('repeated Save does not save the same changes twice', async () => {
  const ctx = mount()
  edit('qty', '501', '57')
  click('Save changes')
  await waitFor(() => expect(status()).toBe('✓ Changes saved'))
  click('Save changes')
  click('Save changes')
  expect(ctx.onSave).toHaveBeenCalledTimes(1)
})

it('Export without pressing Save still persists the correction first', async () => {
  const ctx = mount()
  edit('qty', '501', '57')
  click('Export reviewed CSV')
  await waitFor(() => expect(ctx.onExportReviewed).toHaveBeenCalled())
  expect(ctx.onSave).toHaveBeenCalledTimes(1)
  expect(ctx.onSave.mock.invocationCallOrder[0]).toBeLessThan(ctx.onExportReviewed.mock.invocationCallOrder[0])
  // The CSV gets the reviewed values.
  expect(ctx.onExportReviewed.mock.calls[0][0].find((b: Bar) => b.mark === '501')!.qty).toBe(57)
})

it('Save → Export → Done is one saved session', async () => {
  const ctx = mount()
  edit('qty', '501', '57')
  click('Save changes')
  await waitFor(() => expect(status()).toBe('✓ Changes saved'))
  click('Export reviewed CSV')
  await waitFor(() => expect(ctx.onExportReviewed).toHaveBeenCalled())
  click('Done')
  await waitFor(() => expect(ctx.onDone).toHaveBeenCalled())
  expect(ctx.onSave).toHaveBeenCalledTimes(1)
  expect(ctx.onDone.mock.calls[0][0].find((b: Bar) => b.mark === '501').qty).toBe(57)
})

it('a new edit after saving is saved again (the same session is updated)', async () => {
  const ctx = mount()
  edit('qty', '501', '57')
  click('Save changes')
  await waitFor(() => expect(status()).toBe('✓ Changes saved'))
  edit('size', 'S500', '#6')
  expect(status()).toBe('2 unsaved changes')
  click('Done')
  await waitFor(() => expect(ctx.onDone).toHaveBeenCalled())
  expect(ctx.onSave).toHaveBeenCalledTimes(2)
  expect(ctx.onSave.mock.calls[1][0]).toHaveLength(2)
})

it('Done with unsaved changes saves them; if saving fails it keeps them here', async () => {
  let ok = false
  const ctx = mount({ save: async () => ok })
  edit('qty', '501', '57')
  click('Done')
  await waitFor(() => expect(status()).toBe('Changes couldn’t be saved. Try again.'))
  expect(ctx.onDone).not.toHaveBeenCalled()
  expect((screen.getByLabelText('qty for 501') as HTMLInputElement).value).toBe('57')
  ok = true
  click('Done')
  await waitFor(() => expect(ctx.onDone).toHaveBeenCalled())
  expect(ctx.onSave).toHaveBeenCalledTimes(2)
})

it('a note alone is kept with the session', async () => {
  const ctx = mount()
  click('Note for 501')
  fireEvent.change(screen.getByPlaceholderText(/Why did 501 need changing/), { target: { value: 'field count' } })
  expect(status()).toBe('1 unsaved change')
  click('Save changes')
  await waitFor(() => expect(ctx.onSave).toHaveBeenCalled())
  expect(ctx.onSave.mock.calls[0][0][0]).toMatchObject({ mark: '501', status: 'edited', note: 'field count' })
})

it('Export does not happen when the changes could not be saved', async () => {
  const ctx = mount({ save: async () => false })
  edit('qty', '501', '57')
  click('Export reviewed CSV')
  await waitFor(() => expect(status()).toBe('Changes couldn’t be saved. Try again.'))
  expect(ctx.onExportReviewed).not.toHaveBeenCalled()
})
