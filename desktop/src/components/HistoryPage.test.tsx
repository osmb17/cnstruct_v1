// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import HistoryPage from './HistoryPage'
import { packageChoice } from '../lib/jobHistory'
import { ApiError, type HistoryEntry } from '../api'
import type { ProJob } from '../proApi'
import type { Job, JobSummary } from '../freestyle/freestyleApi'
import type { ProJobsState } from './ProJobsTray'
import { emptyDoc } from '../freestyle/barModel'

const fs = vi.hoisted(() => ({ listJobs: vi.fn(), getJob: vi.fn(), saveJob: vi.fn(), deleteJob: vi.fn() }))
vi.mock('../freestyle/freestyleApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../freestyle/freestyleApi')>()), ...fs,
}))
const exp = vi.hoisted(() => ({ exportSavedJob: vi.fn() }))
vi.mock('../freestyle/exportJob', () => exp)
const files = vi.hoisted(() => ({ download: vi.fn() }))
vi.mock('../freestyle/exporters', () => files)
const pro = vi.hoisted(() => ({ listProJobs: vi.fn(), primeProJobToken: vi.fn() }))
vi.mock('../proApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../proApi')>()), ...pro,
  proXlsxUrl: (id: string) => `https://pro.test/jobs/${id}/export/xlsx?sig=1`,
}))

const job: HistoryEntry = {
  id: 42, created_at: '2026-09-19 10:00', template: 'G2 Inlet', project: 'Route 9',
  job_number: '7788', detailer: '', mark_count: 3, total_bars: 20, total_weight_lb: 150,
}
const rows: HistoryEntry[] = [
  job,
  { ...job, id: 43, template: 'Box Culvert' },
  { ...job, id: 44, template: 'Junction Structure', project: 'Other Rd', job_number: '9000' },
  { ...job, id: 45, template: 'Flat Slab', project: '', job_number: '' },
]
const barlist = (id: string, over: Partial<JobSummary> = {}): JobSummary => ({
  id, title: `Barlist ${id}`, customer: 'Sample Contractor', job_number: 'B-10', status: 'draft',
  version: 4, updated_at: '2026-10-02T12:00:00+00:00', updated_by: '', bars: 6, ...over,
})
const fullJob = (b: JobSummary): Job => {
  const doc = emptyDoc('2026-10-02')
  return { ...b, created_at: b.updated_at, revisions: [], doc: { ...doc, job: { ...doc.job, job_name: b.title, customer: b.customer } } }
}
const proJob = (id: string, status: string, over: Partial<ProJob> = {}): ProJob => ({
  job_id: id, status, filename: `${id}.pdf`, updated_at: '2026-10-05T12:00:00+00:00', page_count: 3, ...over,
})
const proState = (jobs: ProJob[]): ProJobsState => ({ jobs, progress: {}, running: [], toasts: [], refresh: vi.fn(), dismiss: vi.fn() })

beforeEach(() => {
  fs.listJobs.mockResolvedValue([])
  pro.listProJobs.mockRejectedValue(new Error('offline'))      // the clock's list is used
  pro.primeProJobToken.mockResolvedValue(undefined)
  exp.exportSavedJob.mockResolvedValue({ ok: true })
})
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.clearAllMocks(); vi.unstubAllGlobals() })

type Over = Partial<Parameters<typeof HistoryPage>[0]>
function mount(over: Over = {}) {
  const props = { entries: rows, onOpen: vi.fn(), onDelete: vi.fn(), onClose: vi.fn(), onPackage: vi.fn(),
    onAssignJob: vi.fn().mockResolvedValue(undefined), ...over }
  const view = render(<HistoryPage {...props} />)
  return { ...props, view }
}
const tick = (name: RegExp) => fireEvent.click(screen.getByRole('checkbox', { name }))
const toolbar = () => screen.queryByRole('toolbar', { name: 'Selected rows' })
const exportBtn = () => within(toolbar()!).getByRole('button', { name: 'Export' }) as HTMLButtonElement
const bodyRows = () => screen.getAllByRole('row').slice(1)
const names = () => bodyRows().map((r) => r.querySelector('.history-name')!.firstElementChild!.textContent)

describe('History page: layout', () => {
  it('is a page, not a modal, with one table and the same columns for every tool', async () => {
    fs.listJobs.mockResolvedValue([barlist('fs_1')])
    mount({ takeoff: { state: proState([proJob('Plans-A', 'completed')]), onOpen: vi.fn() }, barEntry: { onOpen: vi.fn() } })
    expect(screen.getByRole('region', { name: 'History' })).toBeTruthy()
    expect(document.querySelector('.history-overlay, .history-modal, .history-pickbar')).toBeNull()
    await screen.findByText('Barlist fs_1')
    expect(screen.getAllByRole('table')).toHaveLength(1)
    expect(screen.getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['', 'Name', 'Tool', 'Job #', 'Updated', 'Details', ''])
    // Most recent first, across the tools.
    expect(names()).toEqual(['Plans-A.pdf', 'Barlist fs_1', 'Route 9', 'Route 9', 'Other Rd', 'Add project'])
    for (const r of bodyRows()) expect(r.querySelectorAll('td')).toHaveLength(7)
    const cells = (i: number) => Array.from(bodyRows()[i].querySelectorAll('td')).slice(2, 6).map((c) => c.textContent)
    expect(cells(0)).toEqual(['Takeoff', '—', 'Oct 5, 2026', 'Barlist ready · 3 pages'])
    expect(cells(1)).toEqual(['Bar Entry', 'B-10', 'Oct 2, 2026', '6 bars · Draft'])
    expect(cells(2)).toEqual(['Standards', '7788', 'Sep 19, 2026', '20 bars · 150 lb'])
  })

  it('has a tab per tool the user has, and each tab filters the one table', async () => {
    fs.listJobs.mockResolvedValue([barlist('fs_1')])
    mount({ takeoff: { state: proState([proJob('Plans-A', 'completed')]), onOpen: vi.fn() }, barEntry: { onOpen: vi.fn() } })
    await screen.findByText('Barlist fs_1')
    expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['All', 'Standards', 'Takeoff', 'Bar Entry'])
    fireEvent.click(screen.getByRole('tab', { name: 'Takeoff' }))
    expect(names()).toEqual(['Plans-A.pdf'])
    expect(screen.getByRole('tab', { name: 'Takeoff' }).getAttribute('aria-selected')).toBe('true')
    fireEvent.click(screen.getByRole('tab', { name: 'Bar Entry' }))
    expect(names()).toEqual(['Barlist fs_1'])
    fireEvent.click(screen.getByRole('tab', { name: 'Standards' }))
    expect(bodyRows()).toHaveLength(4)
  })

  it('shows only the tabs the user has', () => {
    mount()
    expect(screen.queryByRole('tab')).toBeNull()                   // Standards only: nothing to switch between
    cleanup()
    mount({ takeoff: { state: proState([]), onOpen: vi.fn() } })
    expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['All', 'Standards', 'Takeoff'])
    expect(fs.listJobs).not.toHaveBeenCalled()
  })

  it('search filters by name or job #, and says so when nothing matches', () => {
    mount()
    const box = screen.getByRole('searchbox', { name: 'Search history' })
    fireEvent.change(box, { target: { value: '9000' } })
    expect(names()).toEqual(['Other Rd'])
    fireEvent.change(box, { target: { value: 'culvert' } })
    expect(bodyRows()).toHaveLength(1)
    fireEvent.change(box, { target: { value: 'zzz' } })
    expect(screen.getByText('Nothing matches “zzz”.')).toBeTruthy()
  })

  it('says in plain words when there is nothing yet', () => {
    mount({ entries: [] })
    expect(screen.getByText(/Nothing here yet/)).toBeTruthy()
    expect(screen.queryByRole('table')).toBeNull()
  })

  it('lists unfinished work above everything else', () => {
    mount({ unfinished: <p>Not finished: G2 Inlet</p> })
    const page = screen.getByRole('region', { name: 'History' })
    const note = screen.getByText('Not finished: G2 Inlet')
    expect(note.compareDocumentPosition(page.querySelector('table')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('opens each row with its own tool, and Close leaves the page', async () => {
    fs.listJobs.mockResolvedValue([barlist('fs_1')])
    const takeoffOpen = vi.fn(), barOpen = vi.fn()
    const p = mount({ takeoff: { state: proState([proJob('Plans-A', 'completed')]), onOpen: takeoffOpen }, barEntry: { onOpen: barOpen } })
    await screen.findByText('Barlist fs_1')
    fireEvent.click(screen.getByRole('button', { name: 'Open Plans-A.pdf' }))
    fireEvent.click(screen.getByRole('button', { name: 'Open Barlist fs_1' }))
    fireEvent.click(screen.getByRole('button', { name: 'Open Other Rd, Junction Structure, Job #9000' }))
    expect(takeoffOpen).toHaveBeenCalledWith('Plans-A')
    expect(barOpen).toHaveBeenCalledWith('fs_1')
    expect(p.onOpen).toHaveBeenCalledWith(44)
    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(p.onClose).toHaveBeenCalledTimes(1)
  })
})

describe('History page: delete', () => {
  it.each([false, true])('deletes a Standards job only when confirmation is %s', (approved) => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(approved)
    const onDelete = vi.fn()
    const p = mount({ entries: [job], onDelete })
    fireEvent.click(screen.getByRole('button', { name: /^Delete / }))
    expect(confirm).toHaveBeenCalledWith('Delete saved job “G2 Inlet · Route 9 · Job #7788”?\nThis cannot be undone.')
    expect(onDelete.mock.calls).toEqual(approved ? [[42]] : [])
    expect(p.onClose).not.toHaveBeenCalled()
  })

  it('deletes a Bar Entry barlist after asking; Takeoff rows have no Delete', async () => {
    fs.listJobs.mockResolvedValue([barlist('fs_1')])
    fs.deleteJob.mockResolvedValue({ deleted: true })
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    mount({ entries: [], takeoff: { state: proState([proJob('Plans-A', 'completed')]), onOpen: vi.fn() }, barEntry: { onOpen: vi.fn() } })
    await screen.findByText('Barlist fs_1')
    expect(screen.queryByRole('button', { name: 'Delete Plans-A.pdf' })).toBeNull()
    fs.listJobs.mockResolvedValue([])
    fireEvent.click(screen.getByRole('button', { name: 'Delete Barlist fs_1' }))
    expect(confirm).toHaveBeenCalledWith('Delete "Barlist fs_1" and its revisions? This cannot be undone.')
    expect(fs.deleteJob).toHaveBeenCalledWith('fs_1')
    await waitFor(() => expect(screen.queryByText('Barlist fs_1')).toBeNull())
  })
})

describe('History page: rename in the row', () => {
  const project = () => screen.getByRole('textbox', { name: 'Project for Flat Slab' }) as HTMLInputElement
  const jobNo = () => screen.getByRole('textbox', { name: 'Job # for Flat Slab' }) as HTMLInputElement

  it('Standards: click, type Project and Job #, Enter saves both through assignJob', async () => {
    const p = mount()
    fireEvent.click(screen.getByRole('button', { name: /^Project for Flat Slab/ }))
    fireEvent.change(project(), { target: { value: ' Main St ' } })
    fireEvent.change(jobNo(), { target: { value: '512' } })
    fireEvent.keyDown(jobNo(), { key: 'Enter' })
    await waitFor(() => expect(p.onAssignJob).toHaveBeenCalledWith([45], 'Main St', '512'))
    await waitFor(() => expect(screen.queryByRole('textbox', { name: 'Project for Flat Slab' })).toBeNull())
  })

  it('Standards: leaving the row saves; moving between its two boxes does not', async () => {
    const p = mount()
    fireEvent.click(screen.getByRole('button', { name: /^Job # for Flat Slab/ }))
    fireEvent.change(jobNo(), { target: { value: '77' } })
    fireEvent.blur(jobNo(), { relatedTarget: project() })
    expect(p.onAssignJob).not.toHaveBeenCalled()
    fireEvent.blur(project(), { relatedTarget: null })
    await waitFor(() => expect(p.onAssignJob).toHaveBeenCalledWith([45], '', '77'))
  })

  it('Standards: Escape cancels and nothing is saved', () => {
    const p = mount()
    fireEvent.click(screen.getByRole('button', { name: /^Project for Flat Slab/ }))
    fireEvent.change(project(), { target: { value: 'Typed' } })
    fireEvent.keyDown(project(), { key: 'Escape' })
    expect(screen.queryByRole('textbox', { name: 'Project for Flat Slab' })).toBeNull()
    expect(screen.getByRole('button', { name: /^Project for Flat Slab/ }).textContent).toBe('Add project')
    expect(p.onAssignJob).not.toHaveBeenCalled()
  })

  it('Standards: a failed save shows the reason in the row and keeps what was typed', async () => {
    mount({ onAssignJob: vi.fn().mockRejectedValue(new Error('Type a Project or Job #')) })
    fireEvent.click(screen.getByRole('button', { name: /^Project for Flat Slab/ }))
    fireEvent.change(project(), { target: { value: 'P' } })
    fireEvent.keyDown(project(), { key: 'Enter' })
    expect((await screen.findByRole('alert')).textContent).toBe('Type a Project or Job #')
    expect(project().value).toBe('P')
  })

  it('Standards: a structure that already belongs to a job is plain text (the server never moves it)', () => {
    mount()
    expect(screen.queryByRole('button', { name: /^Project for G2 Inlet/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /^Job # for G2 Inlet/ })).toBeNull()
  })

  describe('Bar Entry', () => {
    const b = barlist('fs_1')
    const mountBar = async (list: JobSummary[] = [b]) => {
      fs.listJobs.mockResolvedValue(list)
      mount({ entries: [], barEntry: { onOpen: vi.fn() } })
      await screen.findByText(list[0].title)
    }
    const box = () => screen.getByRole('textbox', { name: 'Name of Barlist fs_1' }) as HTMLInputElement

    it('the title saves with the barlist\'s current version, and nothing else in it changes', async () => {
      await mountBar()
      const full = { ...fullJob(b), version: 9 }
      fs.getJob.mockResolvedValue(full)
      fs.saveJob.mockResolvedValue(full)
      fs.listJobs.mockResolvedValue([{ ...b, title: 'North wall' }])
      fireEvent.click(screen.getByRole('button', { name: /^Name of Barlist fs_1/ }))
      fireEvent.change(box(), { target: { value: 'North wall' } })
      fireEvent.keyDown(box(), { key: 'Enter' })
      await waitFor(() => expect(fs.saveJob).toHaveBeenCalledTimes(1))
      expect(fs.saveJob).toHaveBeenCalledWith('fs_1', { ...full.doc, job: { ...full.doc.job, job_name: 'North wall' } }, 9)
      expect(await screen.findByText('North wall')).toBeTruthy()
    })

    it('blur saves; Escape and an unchanged name do not', async () => {
      await mountBar()
      fs.getJob.mockResolvedValue(fullJob(b))
      fs.saveJob.mockResolvedValue(fullJob(b))
      fireEvent.click(screen.getByRole('button', { name: /^Name of Barlist fs_1/ }))
      fireEvent.change(box(), { target: { value: 'Typed' } })
      fireEvent.keyDown(box(), { key: 'Escape' })
      fireEvent.click(screen.getByRole('button', { name: /^Name of Barlist fs_1/ }))
      fireEvent.blur(box())
      expect(fs.getJob).not.toHaveBeenCalled()
      fireEvent.click(screen.getByRole('button', { name: /^Name of Barlist fs_1/ }))
      fireEvent.change(box(), { target: { value: 'South wall' } })
      fireEvent.blur(box())
      await waitFor(() => expect(fs.saveJob).toHaveBeenCalledTimes(1))
    })

    it('a version conflict is said plainly, in the row', async () => {
      await mountBar()
      fs.getJob.mockResolvedValue(fullJob(b))
      fs.saveJob.mockRejectedValue(new ApiError(409, 'This job was changed elsewhere. Reload it before saving.'))
      fireEvent.click(screen.getByRole('button', { name: /^Name of Barlist fs_1/ }))
      fireEvent.change(box(), { target: { value: 'North wall' } })
      fireEvent.keyDown(box(), { key: 'Enter' })
      expect((await screen.findByRole('alert')).textContent).toMatch(/changed somewhere else/)
      expect(box().value).toBe('North wall')
    })

    it('any other failure shows the server\'s reason', async () => {
      await mountBar()
      fs.getJob.mockRejectedValue(new ApiError(404, 'job not found'))
      fireEvent.click(screen.getByRole('button', { name: /^Name of Barlist fs_1/ }))
      fireEvent.change(box(), { target: { value: 'North wall' } })
      fireEvent.keyDown(box(), { key: 'Enter' })
      expect((await screen.findByRole('alert')).textContent).toBe('job not found')
      expect(fs.saveJob).not.toHaveBeenCalled()
    })

    it('an approved barlist is read-only', async () => {
      await mountBar([barlist('fs_1', { status: 'approved' })])
      expect(screen.queryByRole('button', { name: /^Name of Barlist fs_1/ })).toBeNull()
    })
  })

  it('Takeoff: the name is plain text', () => {
    mount({ entries: [], takeoff: { state: proState([proJob('Plans-A', 'completed')]), onOpen: vi.fn() } })
    expect(screen.getByText('Plans-A.pdf').tagName).toBe('SPAN')
    expect(screen.queryByRole('button', { name: /^Name of/ })).toBeNull()
  })
})

describe('History page: export toolbar', () => {
  it('appears above the table only while rows are ticked; Clear puts it away', () => {
    mount()
    expect(toolbar()).toBeNull()
    tick(/Box Culvert/)
    const bar = toolbar()!
    expect(within(bar).getByText('1 selected')).toBeTruthy()
    expect(bar.compareDocumentPosition(screen.getByRole('table')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(bar.querySelector('input')).toBeNull()                 // names are typed in the rows, never here
    fireEvent.click(within(bar).getByRole('button', { name: 'Clear' }))
    expect(toolbar()).toBeNull()
  })

  it('Standards: exports the ticked structures of one job, in list order', () => {
    const p = mount()
    tick(/Box Culvert/); tick(/Route 9, G2 Inlet/)
    expect(within(toolbar()!).getByText('2 selected')).toBeTruthy()
    fireEvent.click(exportBtn())
    expect(p.onPackage).toHaveBeenCalledWith('Route 9', '7788', [42, 43])
  })

  it('Standards: never combines two jobs, and says why in the toolbar', () => {
    const p = mount()
    tick(/G2 Inlet/); tick(/Junction Structure/)
    expect(exportBtn().disabled).toBe(true)
    expect(within(toolbar()!).getByText(/Standards: Pick structures from one job/)).toBeTruthy()
    fireEvent.click(exportBtn())
    expect(p.onPackage).not.toHaveBeenCalled()
  })

  it('Standards: an unnamed structure is named in its row, then exports', async () => {
    const p = mount()
    tick(/Flat Slab/)
    expect(exportBtn().disabled).toBe(true)
    expect(within(toolbar()!).getByText(/Standards: Add a project or job number in the row/)).toBeTruthy()
    tick(/Box Culvert/)
    expect(within(toolbar()!).getByText(/Some of these have no project or job number/)).toBeTruthy()
    // The fix is in the row: once it is named into the same job the export is offered.
    p.view.rerender(<HistoryPage {...p} entries={rows.map((r) => (r.id === 45 ? { ...r, project: 'Route 9', job_number: '7788' } : r))} />)
    expect(exportBtn().disabled).toBe(false)
    fireEvent.click(exportBtn())
    expect(p.onPackage).toHaveBeenCalledWith('Route 9', '7788', [43, 45])
  })

  it('Bar Entry: each ticked barlist exports as PDF through the builder\'s own export; CSV is offered too', async () => {
    fs.listJobs.mockResolvedValue([barlist('fs_1'), barlist('fs_2')])
    const p = mount({ entries: [], barEntry: { onOpen: vi.fn() } })
    await screen.findByText('Barlist fs_1')
    tick(/Barlist fs_1/); tick(/Barlist fs_2/)
    fireEvent.click(exportBtn())
    await waitFor(() => expect(exp.exportSavedJob.mock.calls).toEqual([['fs_1', 'pdf'], ['fs_2', 'pdf']]))
    expect(await within(toolbar()!).findByText('2 files downloaded.')).toBeTruthy()
    expect(p.onPackage).not.toHaveBeenCalled()
    fireEvent.click(within(toolbar()!).getByRole('button', { name: 'Bar Entry CSV' }))
    await waitFor(() => expect(exp.exportSavedJob).toHaveBeenLastCalledWith('fs_2', 'csv'))
  })

  it('Bar Entry: a barlist that could not be exported is named, with the reason', async () => {
    fs.listJobs.mockResolvedValue([barlist('fs_1'), barlist('fs_2')])
    exp.exportSavedJob.mockResolvedValueOnce({ ok: false, note: 'has no bars to export' })
      .mockRejectedValueOnce(new Error('job not found'))
    mount({ entries: [], barEntry: { onOpen: vi.fn() } })
    await screen.findByText('Barlist fs_1')
    tick(/Barlist fs_1/); tick(/Barlist fs_2/)
    fireEvent.click(exportBtn())
    expect(await within(toolbar()!).findByText('“Barlist fs_1” has no bars to export.')).toBeTruthy()
    expect(within(toolbar()!).getByText('“Barlist fs_2” was not exported: job not found')).toBeTruthy()
  })

  it('Takeoff: downloads the barlist of each ready job through its signed link; says so for the others', async () => {
    const fetchMock = vi.fn(async () => new Response(new Uint8Array([1, 2, 3])))
    vi.stubGlobal('fetch', fetchMock)
    mount({ entries: [], takeoff: { state: proState([proJob('Plans-A', 'completed'), proJob('Plans-B', 'rendered')]), onOpen: vi.fn() } })
    tick(/Plans-B/)
    expect(exportBtn().disabled).toBe(true)
    expect(within(toolbar()!).getByText('Takeoff: 1 job has no barlist yet, so there is nothing to export for it.')).toBeTruthy()
    tick(/Plans-A/)
    expect(exportBtn().disabled).toBe(false)
    fireEvent.click(exportBtn())
    await waitFor(() => expect(files.download).toHaveBeenCalledTimes(1))
    expect(pro.primeProJobToken).toHaveBeenCalledWith('Plans-A')
    expect(fetchMock).toHaveBeenCalledWith('https://pro.test/jobs/Plans-A/export/xlsx?sig=1')
    expect(files.download.mock.calls[0][0]).toBe('Plans-A barlist.xlsx')
    expect(pro.primeProJobToken).not.toHaveBeenCalledWith('Plans-B')
  })

  it('a mixed selection exports each row by its own tool\'s rule', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(new Uint8Array([1]))))
    fs.listJobs.mockResolvedValue([barlist('fs_1')])
    const p = mount({ takeoff: { state: proState([proJob('Plans-A', 'completed')]), onOpen: vi.fn() }, barEntry: { onOpen: vi.fn() } })
    await screen.findByText('Barlist fs_1')
    tick(/Barlist fs_1/); tick(/Plans-A/); tick(/Box Culvert/); tick(/Route 9, G2 Inlet/)
    expect(within(toolbar()!).getByText('4 selected')).toBeTruthy()
    fireEvent.click(exportBtn())
    await waitFor(() => expect(p.onPackage).toHaveBeenCalledWith('Route 9', '7788', [42, 43]))
    expect(exp.exportSavedJob.mock.calls).toEqual([['fs_1', 'pdf']])
    expect(files.download.mock.calls.map((c) => c[0])).toEqual(['Plans-A barlist.xlsx'])
  })

  it('a mixed selection with Standards rows from two jobs still exports the rest, and says what is held back', async () => {
    fs.listJobs.mockResolvedValue([barlist('fs_1')])
    const p = mount({ barEntry: { onOpen: vi.fn() } })
    await screen.findByText('Barlist fs_1')
    tick(/Barlist fs_1/); tick(/Box Culvert/); tick(/Junction Structure/)
    expect(within(toolbar()!).getByText(/Standards: Pick structures from one job/)).toBeTruthy()
    fireEvent.click(exportBtn())
    await waitFor(() => expect(exp.exportSavedJob).toHaveBeenCalledWith('fs_1', 'pdf'))
    expect(p.onPackage).not.toHaveBeenCalled()
  })

  it('select-all ticks the rows shown, and a deleted row does not stay ticked', () => {
    const p = mount()
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select all shown' }))
    expect(within(toolbar()!).getByText('4 selected')).toBeTruthy()
    p.view.rerender(<HistoryPage {...p} entries={rows.slice(0, 2)} />)
    expect(within(toolbar()!).getByText('2 selected')).toBeTruthy()
  })
})

describe('packageChoice', () => {
  const ids = (...n: number[]) => new Set(n)
  it('is one Project + Job #, in list order', () => {
    expect(packageChoice(rows, ids(43, 42))).toEqual({ ok: true, project: 'Route 9', jobNumber: '7788', ids: [42, 43] })
  })
  it('refuses two jobs, a mix of named and unnamed, and unnamed alone (which can be named)', () => {
    expect(packageChoice(rows, ids(42, 44))).toMatchObject({ ok: false, reason: expect.stringMatching(/one job/) })
    expect(packageChoice(rows, ids(42, 45))).toMatchObject({ ok: false, reason: expect.stringMatching(/Name them in their rows/) })
    expect(packageChoice(rows, ids(45))).toMatchObject({ ok: false, needsNames: true, ids: [45] })
    expect(packageChoice(rows, ids())).toEqual({ ok: false, reason: '' })
  })
})
