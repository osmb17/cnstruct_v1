// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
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

describe('Saved Jobs selection', () => {
  const rows: HistoryEntry[] = [
    job,
    { ...job, id: 43, template: 'Box Culvert' },
    { ...job, id: 44, template: 'Junction Structure', project: 'Other Rd', job_number: '9000' },
    { ...job, id: 45, template: 'Flat Slab', project: '', job_number: '' },
  ]
  const mount = (onPackage = vi.fn()) => {
    render(<HistoryPanel entries={rows} onOpen={vi.fn()} onDelete={vi.fn()} onPackage={onPackage} onClose={vi.fn()} />)
    return onPackage
  }
  const tick = (name: RegExp) => fireEvent.click(screen.getByRole('checkbox', { name }))
  const exportBtn = () => screen.getByRole('button', { name: 'Export job PDF' }) as HTMLButtonElement

  it('shows the project first and offers nothing until a row is ticked', () => {
    mount()
    expect(screen.getAllByRole('columnheader').map((h) => h.textContent)[1]).toBe('Project')
    expect(screen.queryByRole('button', { name: 'Export job PDF' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Job PDF' })).toBeNull()
  })

  it('exports the ticked structures of one job, in list order', () => {
    const onPackage = mount()
    tick(/Box Culvert/); tick(/G2 Inlet/)
    expect(screen.getByText('2 selected')).toBeTruthy()
    fireEvent.click(exportBtn())
    expect(onPackage).toHaveBeenCalledWith('Hwy 99', '7788', [42, 43])
  })

  it('never combines two jobs, and says why', () => {
    const onPackage = mount()
    tick(/G2 Inlet/); tick(/Junction Structure/)
    expect(exportBtn().disabled).toBe(true)
    expect(screen.getByText(/Pick structures from one job/)).toBeTruthy()
    fireEvent.click(exportBtn())
    expect(onPackage).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Clear' }))
    expect(screen.queryByText('2 selected')).toBeNull()
  })

  it('asks for a project or job number before a job export', () => {
    mount()
    tick(/Flat Slab/)
    expect(exportBtn().disabled).toBe(true)
    expect(screen.getByText(/Add a project or job number/)).toBeTruthy()
  })

  it('lists unfinished work above the saved jobs', () => {
    render(<HistoryPanel entries={rows} onOpen={vi.fn()} onDelete={vi.fn()} onClose={vi.fn()}
      unfinished={<p>Not finished: G2 Inlet</p>} />)
    expect(screen.getByText('Not finished: G2 Inlet')).toBeTruthy()
    expect(screen.queryByRole('checkbox')).toBeNull()          // no export without the job PDF handler
  })

  describe('naming unnamed structures right in the list', () => {
    const unnamed: HistoryEntry[] = [
      ...rows,
      { ...job, id: 46, template: 'G2 Inlet Top', project: '', job_number: '' },
    ]
    const mountNaming = (onAssignJob = vi.fn().mockResolvedValue(undefined), onPackage = vi.fn()) => {
      render(<HistoryPanel entries={unnamed} onOpen={vi.fn()} onDelete={vi.fn()} onPackage={onPackage}
        onAssignJob={onAssignJob} onClose={vi.fn()} />)
      return { onAssignJob, onPackage }
    }
    const nameBtn = () => screen.getByRole('button', { name: 'Name and export job PDF' }) as HTMLButtonElement

    it('offers Project and Job # fields, then names and exports in one click', async () => {
      const { onAssignJob, onPackage } = mountNaming()
      tick(/Flat Slab/); tick(/G2 Inlet Top/)
      expect(nameBtn().disabled).toBe(true)                    // nothing typed yet
      fireEvent.change(screen.getByLabelText('Project for the selected structures'), { target: { value: ' Main St ' } })
      fireEvent.change(screen.getByLabelText('Job # for the selected structures'), { target: { value: '512' } })
      expect(nameBtn().disabled).toBe(false)
      fireEvent.click(nameBtn())
      await waitFor(() => expect(onPackage).toHaveBeenCalledWith('Main St', '512', [45, 46]))
      expect(onAssignJob).toHaveBeenCalledWith([45, 46], 'Main St', '512')
    })

    it('a Job # alone is enough', async () => {
      const { onPackage } = mountNaming()
      tick(/Flat Slab/)
      fireEvent.change(screen.getByLabelText('Job # for the selected structures'), { target: { value: '77' } })
      fireEvent.click(nameBtn())
      await waitFor(() => expect(onPackage).toHaveBeenCalledWith('', '77', [45]))
    })

    it('shows the server refusal and does not export', async () => {
      const { onPackage } = mountNaming(vi.fn().mockRejectedValue(new Error('already belongs to a job')))
      tick(/Flat Slab/)
      fireEvent.change(screen.getByLabelText('Project for the selected structures'), { target: { value: 'P' } })
      fireEvent.click(nameBtn())
      expect(await screen.findByText('already belongs to a job')).toBeTruthy()
      expect(onPackage).not.toHaveBeenCalled()
    })

    it('never names a mix of named and unnamed structures', () => {
      mountNaming()
      tick(/Flat Slab/); tick(/Box Culvert/)
      expect(screen.queryByLabelText('Project for the selected structures')).toBeNull()
      expect(screen.getByText(/Some of these have no project or job number/)).toBeTruthy()
      expect(exportBtn().disabled).toBe(true)
    })
  })
})
