// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import ReviewTable from './ReviewTable'
import type { Bar } from '../types'

afterEach(cleanup)

function bar(): Bar {
  return {
    source_row_id: 'run-A-row-1', trust_state: 'ENGINE_GENERATED',
    mark: 'S500', size: '#5', qty: 12, length: '5\'-3"', length_in: 63,
    shape: 'Str', bend_type: '', bend_num: '', shape_uri: '',
    legs: Object.fromEntries([... 'abcdefgokjr'].map(k => [k, { in: null, fmt: '' }])) as Bar['legs'],
    notes: '', ref: '', review_flag: '', source_rule: 'rule_slabs', rule_mark: 'X',
  }
}

it('retains source identity and exact dimension edits without rounding quantity', async () => {
  const original = bar()
  const onDone = vi.fn()
  const onExportReviewed = vi.fn()
  const { container } = render(<ReviewTable bars={[original]} saving={false} exporting={false}
    onSave={vi.fn(async () => true)} onDone={onDone} onExportReviewed={onExportReviewed} />)
  // Columns are the actual Classic review grid, not a parallel test formatter.
  const inputs = container.querySelectorAll('tbody input')
  const length = [...inputs].find(i => (i as HTMLInputElement).value === original.length)!
  const qty = [...inputs].find(i => (i as HTMLInputElement).value === '12')!
  fireEvent.change(length, { target: { value: '6-3' } })
  fireEvent.change(qty, { target: { value: '12.5' } })
  fireEvent.click(screen.getByRole('button', { name: 'Export reviewed CSV' }))
  await waitFor(() => expect(onExportReviewed).toHaveBeenCalled())
  const row = onExportReviewed.mock.calls[0][0][0]
  expect(row.source_row_id).toBe(original.source_row_id)
  expect(row.rule_mark).toBe('X')
  expect(row.qty).toBe(12.5) // server rejects; never silently rounds to 13
  expect(row.edit_fields.length).toBe('6-3')
  expect(row.trust_state).toBe('HUMAN_EDITED')
  expect(original.length_in).toBe(63)
  expect(original.qty).toBe(12)
  expect(screen.queryByText('Export gold CSV')).toBeNull()
})

it('unchanged export preserves engine provenance without implied confirmation', async () => {
  const onExportReviewed = vi.fn()
  const onSave = vi.fn(async () => true)
  render(<ReviewTable bars={[bar()]} saving={false} exporting={false}
    onSave={onSave} onDone={vi.fn()} onExportReviewed={onExportReviewed} />)
  fireEvent.click(screen.getByRole('button', { name: 'Export reviewed CSV' }))
  await waitFor(() => expect(onExportReviewed).toHaveBeenCalled())
  expect(onSave).not.toHaveBeenCalled()          // no edits -> no correction session
  expect(onExportReviewed.mock.calls[0][0][0].trust_state).toBe('ENGINE_GENERATED')
  expect(onExportReviewed.mock.calls[0][0][0].edit_fields).toEqual({})
})
