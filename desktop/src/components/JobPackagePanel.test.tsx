// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import JobPackagePanel from './JobPackagePanel'
import type { JobInstance } from '../api'

const inst = (over: Partial<JobInstance>): JobInstance => ({
  run_id: 1, structure_instance_id: 'si_a', template: 'G2 Inlet', inputs: {},
  structure_label: '', bid_item: '', sub_code: '', duplicated_from: null, created_at: '2026-10-01',
  eligible: true, reason: 'approved', approved_at: '2026-10-01', approved_by: 'QA', row_count: 12,
  ...over,
})

const STRUCTURES: JobInstance[] = [
  inst({ run_id: 1, structure_instance_id: 'si_g2', structure_label: 'G2-1', bid_item: '045' }),
  inst({ run_id: 2, structure_instance_id: 'si_hw1', template: 'Straight Headwall', row_count: 9 }),
  inst({ run_id: 3, structure_instance_id: 'si_hw2', template: 'Straight Headwall', duplicated_from: 'si_hw1',
    eligible: false, reason: 'not approved: open it, Review & Correct, then Done', row_count: null }),
]

const PREVIEW = {
  project: 'Synthetic Job A', job_number: 'T-100',
  structures: [
    { run_id: 2, structure_instance_id: 'si_hw1', template: 'Straight Headwall', structure_label: '', bid_item: '',
      sub_code: '', row_count: 1, marks: ['S400'], weight_lb: 10 },
    { run_id: 1, structure_instance_id: 'si_g2', template: 'G2 Inlet', structure_label: 'G2-1', bid_item: '045',
      sub_code: '', row_count: 1, marks: ['S401'], weight_lb: 20 },
  ],
  mark_map: [
    { structure_instance_id: 'si_hw1', row_index: 0, source_row_id: 'r1', original_mark: 'S400', exported_mark: 'S400' },
    { structure_instance_id: 'si_g2', row_index: 0, source_row_id: 'r2', original_mark: 'S400', exported_mark: 'S401' },
  ],
  takeoff: [{ size: '#4', bars: 12, lin_ft: 40, weight_lb: 30 }],
}

type Call = { url: string; method: string; body: unknown }
let calls: Call[]
let respond: (c: Call) => Response

beforeEach(() => {
  calls = []
  respond = (c) => {
    if (c.url.startsWith('/api/jobs/package?')) return Response.json({ structures: STRUCTURES })
    if (c.url === '/api/jobs/package/preview') return Response.json(PREVIEW)
    if (c.url === '/api/export/job-pdf') return new Response('%PDF', {
      headers: { 'Content-Disposition': 'attachment; filename="T-100_Synthetic_Job_A_job_barlist.pdf"' } })
    if (c.url.endsWith('/meta')) return Response.json({ ok: true })
    if (c.url.endsWith('/duplicate')) return Response.json({ id: 4 })
    return new Response('nope', { status: 500 })
  }
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const c = { url, method: init?.method ?? 'GET', body: init?.body ? JSON.parse(String(init.body)) : null }
    calls.push(c)
    return respond(c)
  }))
  URL.createObjectURL = vi.fn(() => 'blob:x')
  URL.revokeObjectURL = vi.fn()
})

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

const renderPanel = (over: Partial<Parameters<typeof JobPackagePanel>[0]> = {}) => render(
  <JobPackagePanel project="Synthetic Job A" jobNumber="T-100" detailer="QA"
    onOpen={vi.fn()} onClose={vi.fn()} {...over} />)

describe('JobPackagePanel', () => {
  it('lists the job with eligibility and only eligible structures selectable', async () => {
    renderPanel()
    await screen.findByTestId('jp-row-1')
    expect(calls[0].url).toBe('/api/jobs/package?project=Synthetic+Job+A&job_number=T-100')
    const inc = (n: string) => screen.getByRole('checkbox', { name: `Include ${n}` }) as HTMLInputElement
    expect(inc('G2-1').checked).toBe(true)
    const rows = screen.getAllByRole('checkbox') as HTMLInputElement[]
    expect(rows.map(r => [r.checked, r.disabled])).toEqual([[true, false], [true, false], [false, true]])
    expect(within(screen.getByTestId('jp-row-3')).getByText(/not approved/)).toBeTruthy()
    // two instances of one template are told apart by instance, not by label
    expect(screen.getAllByText(/instance \d/)).toHaveLength(2)
    expect(screen.getByText('2 of 3 selected')).toBeTruthy()
  })

  it('export needs a preview of the current selection and order, and sends that order', async () => {
    renderPanel()
    await screen.findByTestId('jp-row-1')
    const exportBtn = screen.getByRole('button', { name: 'Export job PDF' }) as HTMLButtonElement
    expect(exportBtn.disabled).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'Move G2-1 down' }))
    fireEvent.click(screen.getByRole('button', { name: 'Preview marks' }))
    await screen.findByTestId('jp-preview')
    const prev = calls.find(c => c.url === '/api/jobs/package/preview')!
    expect(prev.body).toMatchObject({ project: 'Synthetic Job A', job_number: 'T-100', detailer: 'QA' })
    const sentOrder = (prev.body as { run_ids: number[] }).run_ids
    expect(sentOrder).toEqual([2, 1])                 // reordered, unapproved instance left out
    // original -> exported marks are shown before export
    expect(screen.getAllByText('S401')).toHaveLength(1)
    expect(exportBtn.disabled).toBe(false)
    fireEvent.click(exportBtn)
    await screen.findByText('Downloaded T-100_Synthetic_Job_A_job_barlist.pdf')
    const exp = calls.find(c => c.url === '/api/export/job-pdf')!
    expect((exp.body as { run_ids: number[] }).run_ids).toEqual(sentOrder)
    // changing the selection invalidates the preview
    fireEvent.click(screen.getByRole('checkbox', { name: 'Include G2-1' }))
    expect(screen.queryByTestId('jp-preview')).toBeNull()
    expect(exportBtn.disabled).toBe(true)
  })

  it('shows per-structure reasons when the server blocks the package', async () => {
    respond = (c) => c.url.startsWith('/api/jobs/package?')
      ? Response.json({ structures: STRUCTURES })
      : Response.json({ detail: { message: 'Job package blocked', problems: [
        { run_id: 2, reason: 'Straight Headwall: approval is out of date: the structure was regenerated after it was approved' }] } },
      { status: 422 })
    renderPanel()
    await screen.findByTestId('jp-row-1')
    fireEvent.click(screen.getByRole('button', { name: 'Preview marks' }))
    await screen.findByText(/Cannot export this package/)
    expect(screen.getByText(/approval is out of date/)).toBeTruthy()
    expect((screen.getByRole('button', { name: 'Export job PDF' }) as HTMLButtonElement).disabled).toBe(true)
  })

  it('saves labels on blur without touching anything else, and adds an instance', async () => {
    const onChanged = vi.fn()
    renderPanel({ onChanged })
    await screen.findByTestId('jp-row-2')
    const label = screen.getByRole('textbox', { name: 'structure label for Straight Headwall 2' })
    fireEvent.change(label, { target: { value: 'HW north' } })
    fireEvent.blur(label)
    await waitFor(() => expect(calls.some(c => c.url === '/api/history/2/meta')).toBe(true))
    const meta = calls.find(c => c.url === '/api/history/2/meta')!
    expect(meta.method).toBe('PATCH')
    expect(meta.body).toEqual({ structure_label: 'HW north', bid_item: '', sub_code: '' })
    // blur with no change sends nothing
    fireEvent.blur(screen.getByRole('textbox', { name: 'bid item for G2 Inlet 1' }))
    expect(calls.filter(c => c.url.endsWith('/meta'))).toHaveLength(1)

    fireEvent.click(within(screen.getByTestId('jp-row-1')).getByRole('button', { name: 'Add instance' }))
    await waitFor(() => expect(calls.some(c => c.url === '/api/history/1/duplicate' && c.method === 'POST')).toBe(true))
    await waitFor(() => expect(calls.filter(c => c.url.startsWith('/api/jobs/package?'))).toHaveLength(2))
    expect(onChanged).toHaveBeenCalled()
  })

  it('starts from the structures ticked in History and prints who the job is for', async () => {
    localStorage.clear()
    renderPanel({ initialIds: [2, 3] })
    await screen.findByTestId('jp-row-1')
    expect((screen.getByRole('checkbox', { name: 'Include G2-1' }) as HTMLInputElement).checked).toBe(false)
    // Run 2 is ticked; run 3 was ticked in History too but is not approved, so it stays out.
    expect(screen.getAllByRole('checkbox', { name: 'Include Straight Headwall' }).map((c) => (c as HTMLInputElement).checked)).toEqual([true, false])
    fireEvent.change(screen.getByLabelText('Customer'), { target: { value: 'Synthetic Builders Inc' } })
    fireEvent.click(screen.getByRole('button', { name: 'Preview marks' }))
    await screen.findByTestId('jp-preview')
    // Who it is for never changes the marks, so typing it keeps the preview.
    fireEvent.change(screen.getByLabelText('Ship to'), { target: { value: '100 Example Rd' } })
    const exportBtn = screen.getByRole('button', { name: 'Export job PDF' }) as HTMLButtonElement
    expect(exportBtn.disabled).toBe(false)
    fireEvent.click(exportBtn)
    await screen.findByText(/^Downloaded/)
    expect(calls.find(c => c.url === '/api/export/job-pdf')!.body).toMatchObject({
      run_ids: [2], customer: 'Synthetic Builders Inc', ship_to: '100 Example Rd' })
    // The same job asks once: the next export of it starts filled in.
    cleanup()
    renderPanel()
    await screen.findByTestId('jp-row-1')
    expect((screen.getByLabelText('Customer') as HTMLInputElement).value).toBe('Synthetic Builders Inc')
    localStorage.clear()
  })
})
