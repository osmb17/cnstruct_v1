// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import HistoryPanel from './HistoryPanel'
import type { HistoryEntry } from '../api'

const job: HistoryEntry = {
  id: 42, created_at: '2026-09-19', template: 'G2 Inlet', project: 'Hwy 99',
  job_number: '7788', detailer: '', mark_count: 3, total_bars: 20, total_weight_lb: 150,
}

afterEach(() => { cleanup(); vi.restoreAllMocks() })

describe('Saved Jobs deletion', () => {
  it.each([false, true])('deletes only when confirmation is %s', (approved) => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(approved)
    const onDelete = vi.fn()
    const onClose = vi.fn()
    render(<HistoryPanel entries={[job]} onOpen={vi.fn()} onDelete={onDelete} onClose={onClose} />)
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    expect(confirm).toHaveBeenCalledWith('Delete saved job “G2 Inlet · Hwy 99 · Job #7788”?\nThis cannot be undone.')
    expect(onDelete.mock.calls).toEqual(approved ? [[42]] : [])
    expect(onClose).not.toHaveBeenCalled()
  })

  it('identifies an unnamed job by structure and leaves Open unchanged', () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    const onOpen = vi.fn()
    render(<HistoryPanel entries={[{ ...job, project: '', job_number: '' }]}
      onOpen={onOpen} onDelete={vi.fn()} onClose={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Open' }))
    expect(onOpen).toHaveBeenCalledWith(42)
    expect(confirm).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    expect(confirm).toHaveBeenCalledWith('Delete saved job “G2 Inlet”?\nThis cannot be undone.')
  })
})
