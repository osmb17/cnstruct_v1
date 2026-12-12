// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { JobInstance } from '../api'

const api = vi.hoisted(() => ({
  listJobInstances: vi.fn(),
  duplicateStructure: vi.fn(),
  deleteHistory: vi.fn(),
}))
vi.mock('../api', () => api)

import JobWorkspace from './JobWorkspace'

const inst = (over: Partial<JobInstance>): JobInstance => ({
  run_id: 1, structure_instance_id: 'si_a', template: 'G2 Expanded Inlet', inputs: {},
  structure_label: '', bid_item: '', sub_code: '', duplicated_from: null, created_at: '2026-10-01',
  eligible: false, reason: 'not approved: open it, Review & Correct, then Done',
  approved_at: null, approved_by: null, row_count: null, ...over,
})
const JOB = [
  inst({ run_id: 7, structure_label: 'North', eligible: true, reason: 'approved', approved_at: '2026-10-02', row_count: 4 }),
  inst({ run_id: 8, structure_label: 'South', duplicated_from: 'si_a' }),
  inst({ run_id: 9, template: 'Straight Headwall', approved_at: '2026-10-01',
    reason: 'approval is out of date: the saved inputs changed after approval' }),
]

const props = (over: Partial<Parameters<typeof JobWorkspace>[0]> = {}) => ({
  project: 'Demo', jobNumber: '1', template: 'G2 Expanded Inlet', currentRunId: 7, dirty: false,
  refreshKey: 0, onOpen: vi.fn(), onAddStructure: vi.fn(), onExport: vi.fn(), onRemoved: vi.fn(), ...over,
})

beforeEach(() => {
  api.listJobInstances.mockResolvedValue(JOB)
  api.duplicateStructure.mockResolvedValue(10)
  api.deleteHistory.mockResolvedValue(undefined)
})
afterEach(() => { cleanup(); vi.clearAllMocks(); vi.restoreAllMocks() })

const row = async (id: number) => screen.findByTestId(`jw-${id}`)

describe('JobWorkspace', () => {
  it('shows nothing and lists nothing until a job is typed', () => {
    const { container } = render(<JobWorkspace {...props({ project: '', jobNumber: ' ' })} />)
    expect(container.firstChild).toBeNull()
    expect(screen.queryByText(/Enter a Project and Job #/)).toBeNull()
    expect(api.listJobInstances).not.toHaveBeenCalled()
  })

  it('opens the typed job once typing settles, and follows a job change', async () => {
    const view = render(<JobWorkspace {...props({ project: 'Dem' })} />)
    view.rerender(<JobWorkspace {...props()} />)
    await row(7)
    expect(api.listJobInstances).toHaveBeenCalledTimes(1)
    expect(api.listJobInstances).toHaveBeenCalledWith('Demo', '1')
    api.listJobInstances.mockResolvedValue([])
    view.rerender(<JobWorkspace {...props({ jobNumber: '2', currentRunId: null })} />)
    expect(await screen.findByText(/Nothing saved in this job yet/)).toBeTruthy()
    expect(api.listJobInstances).toHaveBeenLastCalledWith('Demo', '2')
  })

  it('lists every structure with Draft / Approved / Re-approve and marks the open one', async () => {
    render(<JobWorkspace {...props({ dirty: true })} />)
    expect(within(await row(7)).getByText('Approved')).toBeTruthy()
    expect(within(await row(8)).getByText('Draft')).toBeTruthy()
    expect(within(await row(9)).getByText('Re-approve')).toBeTruthy()
    expect(screen.getByText('3 structures · 1 approved')).toBeTruthy()
    expect(within(await row(7)).getByText('open · unsaved')).toBeTruthy()
    // Duplicate instances are told apart; the open one has no Open button.
    expect(within(await row(8)).getByText('· #8')).toBeTruthy()
    expect(within(await row(7)).queryByRole('button', { name: 'Open North' })).toBeNull()
  })

  it('switches structures through the app open path', async () => {
    const p = props()
    render(<JobWorkspace {...p} />)
    fireEvent.click(within(await row(8)).getByRole('button', { name: 'Open South' }))
    expect(p.onOpen).toHaveBeenCalledWith(8)
  })

  it('adds a structure, and duplicates an instance with the existing endpoint', async () => {
    const p = props()
    render(<JobWorkspace {...p} />)
    fireEvent.click(screen.getByRole('button', { name: '+ Add structure' }))
    expect(p.onAddStructure).toHaveBeenCalled()
    api.listJobInstances.mockResolvedValue([...JOB, inst({ run_id: 10, duplicated_from: 'si_a' })])
    fireEvent.click(within(await row(7)).getByRole('button', { name: 'Duplicate North' }))
    expect(api.duplicateStructure).toHaveBeenCalledWith(7)
    await row(10)
  })

  it('removes a draft only after confirmation', async () => {
    const p = props()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    render(<JobWorkspace {...p} />)
    fireEvent.click(within(await row(8)).getByRole('button', { name: 'Remove South' }))
    expect(confirm.mock.calls[0][0]).toMatch(/Remove draft "South"/)
    expect(api.deleteHistory).not.toHaveBeenCalled()
    confirm.mockReturnValue(true)
    fireEvent.click(within(await row(8)).getByRole('button', { name: 'Remove South' }))
    await waitFor(() => expect(api.deleteHistory).toHaveBeenCalledWith(8))
    await waitFor(() => expect(p.onRemoved).toHaveBeenCalledWith(8))
  })

  it.each([[7, 'North', 'approved'], [9, 'Straight Headwall', 'waiting for re-approval']])(
    'never offers to remove structure %i (%s, %s) and says why', async (id, name) => {
      const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
      render(<JobWorkspace {...props()} />)
      const r = await row(id)
      const btn = within(r).getByRole('button', { name: `Remove ${name}` }) as HTMLButtonElement
      expect(btn.disabled).toBe(true)
      expect(within(r).getByText(/Approved structures can't be removed/)).toBeTruthy()
      expect(btn.getAttribute('aria-describedby')).toBe(`jw-lock-${id}`)
      fireEvent.click(btn)
      expect(confirm).not.toHaveBeenCalled()
      expect(api.deleteHistory).not.toHaveBeenCalled()
      expect(within(await row(8)).queryByText(/Approved structures can't be removed/)).toBeNull()
    })

  it('follows the server lock when it is given, e.g. an approval whose record is missing', async () => {
    api.listJobInstances.mockResolvedValue([inst({ run_id: 11, structure_label: 'East', delete_protected: true })])
    render(<JobWorkspace {...props()} />)
    expect((within(await row(11)).getByRole('button', { name: 'Remove East' }) as HTMLButtonElement).disabled).toBe(true)
  })

  it('shows the server refusal if a delete is rejected anyway', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    api.deleteHistory.mockRejectedValue(new Error("This structure has an approved barlist ... can't be deleted."))
    const p = props()
    render(<JobWorkspace {...p} />)
    fireEvent.click(within(await row(8)).getByRole('button', { name: 'Remove South' }))
    expect(await screen.findByRole('alert')).toHaveProperty('textContent', expect.stringMatching(/Could not remove: .*can't be deleted/))
    expect(p.onRemoved).not.toHaveBeenCalled()
  })

  it('exports only once something is approved', async () => {
    const p = props()
    api.listJobInstances.mockResolvedValue([JOB[1]])
    const view = render(<JobWorkspace {...p} />)
    await row(8)
    expect((screen.getByRole('button', { name: 'Job PDF…' }) as HTMLButtonElement).disabled).toBe(true)
    api.listJobInstances.mockResolvedValue(JOB)
    view.rerender(<JobWorkspace {...p} refreshKey={1} />)
    await row(7)
    fireEvent.click(screen.getByRole('button', { name: 'Job PDF…' }))
    expect(p.onExport).toHaveBeenCalled()
  })

  it('warns that a fresh workspace of a structure already in the job would update it', async () => {
    render(<JobWorkspace {...props({ currentRunId: null })} />)
    expect((await screen.findByRole('note')).textContent).toMatch(/already has a saved G2 Expanded Inlet.*Duplicate/)
  })

  it('shows each structure under its unit label and opens the unit list', async () => {
    api.listJobInstances.mockResolvedValue([inst({ run_id: 7, unit: 'DI 4' }), inst({ run_id: 8, duplicated_from: 'si_a' })])
    const p = props({ onUnits: vi.fn() })
    render(<JobWorkspace {...p} />)
    expect(within(await row(7)).getByText('DI 4')).toBeTruthy()
    expect((await row(8)).querySelector('.jw-unit')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Units…' }))
    expect(p.onUnits).toHaveBeenCalledTimes(1)
  })

  it('collapses and expands', async () => {
    render(<JobWorkspace {...props()} />)
    await row(7)
    const head = screen.getByRole('button', { name: /This job/ })
    fireEvent.click(head)
    expect(head.getAttribute('aria-expanded')).toBe('false')
    expect(screen.queryByTestId('jw-7')).toBeNull()
    act(() => { fireEvent.click(head) })
    expect(await row(7)).toBeTruthy()
  })

  describe('unsaved work in this job', () => {
    const unsaved = () => [
      { key: 'open:Straight Headwall', label: 'Straight Headwall', detail: 'not generated yet', kind: 'open' as const,
        onResume: vi.fn() },
      { key: 'stored:k1', label: 'G2 Inlet', detail: 'draft, edited 2 min ago', kind: 'stored' as const,
        onResume: vi.fn(), onDiscard: vi.fn() },
    ]

    it('lists it beside the saved structures and counts it in the header', async () => {
      render(<JobWorkspace {...props({ unsaved: unsaved() })} />)
      await row(7)
      expect(screen.getByRole('button', { name: /This job/ }).textContent).toMatch(/3 structures · 1 approved · 2 unsaved/)
      const list = within(screen.getByRole('list', { name: 'Unsaved work in this job' }))
      expect(list.getAllByRole('listitem').map(li => li.querySelector('.jw-name')!.textContent)).toEqual([
        'Straight Headwall · not generated yet', 'G2 Inlet · draft, edited 2 min ago'])
      expect(list.getAllByText('Unsaved')).toHaveLength(2)
    })

    it('switches to an open workspace and restores a stored draft', async () => {
      const u = unsaved()
      render(<JobWorkspace {...props({ unsaved: u })} />)
      fireEvent.click(await screen.findByRole('button', { name: 'Switch to unsaved Straight Headwall' }))
      expect(u[0].onResume).toHaveBeenCalledTimes(1)
      fireEvent.click(screen.getByRole('button', { name: 'Restore unsaved G2 Inlet' }))
      expect(u[1].onResume).toHaveBeenCalledTimes(1)
      expect(screen.queryByRole('button', { name: 'Discard unsaved Straight Headwall' })).toBeNull()  // open work is never discarded here
    })

    it('discards a stored draft only after confirmation', async () => {
      const u = unsaved()
      const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
      render(<JobWorkspace {...props({ unsaved: u })} />)
      const discard = await screen.findByRole('button', { name: 'Discard unsaved G2 Inlet' })
      fireEvent.click(discard)
      expect(u[1].onDiscard).not.toHaveBeenCalled()
      fireEvent.click(discard)
      expect(u[1].onDiscard).toHaveBeenCalledTimes(1)
      expect(confirm.mock.calls[0][0]).toMatch(/cannot be undone/)
    })

    it('does not call an empty job empty while it holds unsaved work', async () => {
      api.listJobInstances.mockResolvedValue([])
      render(<JobWorkspace {...props({ currentRunId: null, unsaved: unsaved() })} />)
      await screen.findByRole('list', { name: 'Unsaved work in this job' })
      await waitFor(() => expect(screen.getByRole('button', { name: /This job/ }).textContent).toMatch(/0 structures/))
      expect(screen.queryByText(/Nothing saved in this job yet/)).toBeNull()
    })
  })
})
