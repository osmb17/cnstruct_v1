// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import JobUnitsPanel from './JobUnitsPanel'
import { feetInches } from '../lib/feetInches'
import type { JobUnitBoard, UnitStructure } from '../api'

// Synthetic job: no customer, job name or job number from a real request.
const structure = (over: Partial<UnitStructure>): UnitStructure => ({
  run_id: 1, structure_instance_id: 'si_a', template: 'G2 Inlet Top', structure_label: '',
  status: 'approved', reason: 'approved', approved_at: '2026-11-01', approved_by: 'QA', row_count: 7,
  takeoff: [{ size: '#4', bars: 20, lin_ft: 90, weight_lb: 60.1 }], weight_lb: 60.1,
  saved_bars: 20, saved_weight_lb: 60.1, ...over,
})

const ROSTER = {
  version: 1,
  units: [
    { label: 'DI 1', structure: 'G2 top', template: '', source_note: '', open_items: [] },
    { label: 'DI 2', structure: 'G2 top', template: '', source_note: '', open_items: [] },
    { label: 'DI 3', structure: '', template: '', source_note: '', open_items: [] },
  ],
  sections: [{ label: 'Additional #4 straight bars', route: 'barlist_inputter' as const, unit: '', open_items: [],
    bars: [{ qty: 13, size: '#4', length_in: 264, shape: 'Str', grade: null, mark: '', as_written: '' }] }],
  source: { frontdesk_order_id: '', subject: '', received: '', attachments: [], note: '' },
}

const BOARD: JobUnitBoard = {
  project: 'Sample Rd Storm Drain', job_number: 'T-1001', revision: 3, roster: ROSTER,
  units: [
    { ...ROSTER.units[0], declared: true, state: 'approved', structures: [structure({ run_id: 11 })] },
    { ...ROSTER.units[1], declared: true, state: 'needs_review', structures: [structure({
      run_id: 12, structure_instance_id: 'si_b', status: 'draft', row_count: null, weight_lb: null, takeoff: [],
      reason: 'not approved: open it, Review & Correct, then Done', saved_bars: 22, saved_weight_lb: 71.4 })] },
    { ...ROSTER.units[2], declared: true, state: 'unresolved', structures: [],
      open_items: ['No structure generated: structure variation and dimensions must be confirmed from the documents first'] },
  ],
  no_unit: [],
  sections: [{ ...ROSTER.sections[0], route_label: 'Manual bars, to be entered in Barlist Inputter',
    state: 'needs_review', weight_lb: 191, takeoff: [{ size: '#4', bars: 13, lin_ft: 286, weight_lb: 191 }],
    open_items: ['Not assigned to a unit'],
    bars: [{ ...ROSTER.sections[0].bars[0], weight_lb: 191, open_items: ['grade not stated', 'no bar mark assigned'] }] }],
  source: ROSTER.source,
  summary: {
    units: 3, approved: 1, needs_review: 1, unresolved: 1, complete: false,
    per_unit: [{ label: 'DI 1', state: 'approved', bars: 20, weight_lb: 60.1 },
      { label: 'DI 2', state: 'needs_review', bars: null, weight_lb: null },
      { label: 'DI 3', state: 'unresolved', bars: null, weight_lb: null }],
    approved_takeoff: [{ size: '#4', bars: 20, lin_ft: 90, weight_lb: 60.1 }], approved_bars: 20, approved_weight_lb: 60.1,
    manual_takeoff: [{ size: '#4', bars: 13, lin_ft: 286, weight_lb: 191 }], manual_bars: 13, manual_weight_lb: 191,
    note: "Summary only. Fabrication uses each unit's own approved barlist.",
  },
}

type Call = { url: string; method: string; body: any }
let calls: Call[]
let respond: (c: Call) => Response

beforeEach(() => {
  calls = []
  respond = (c) => {
    if (c.url.startsWith('/api/jobs/units?')) return Response.json(BOARD)
    if (c.url === '/api/jobs/units') return Response.json({ ...BOARD, revision: BOARD.revision + 1, roster: c.body.roster })
    if (c.url === '/api/export/unit-pdf') return new Response('%PDF', {
      headers: { 'Content-Disposition': 'attachment; filename="T-1001_DI_1_G2_Inlet_Top.pdf"' } })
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

function open(over: Partial<Parameters<typeof JobUnitsPanel>[0]> = {}) {
  const props = { project: 'Sample Rd Storm Drain', jobNumber: 'T-1001', detailer: 'QA',
    onOpen: vi.fn(), onStartUnit: vi.fn(), onClose: vi.fn(), ...over }
  render(<JobUnitsPanel {...props} />)
  return props
}

describe('JobUnitsPanel', () => {
  it('lists every unit by its own label with its own state', async () => {
    open()
    const one = await screen.findByTestId('ju-unit-DI 1')
    expect(within(one).getAllByText('Approved').length).toBeGreaterThan(0)
    expect(within(screen.getByTestId('ju-unit-DI 2')).getByText('Needs review')).toBeTruthy()
    const three = screen.getByTestId('ju-unit-DI 3')
    expect(within(three).getByText('Unresolved')).toBeTruthy()
    expect(within(three).getByText(/must be confirmed from the documents/)).toBeTruthy()
    expect(screen.getByTestId('ju-counts').textContent).toMatch(/3 units.*1 approved.*1 need review.*1 unresolved/)
  })

  it('gives a PDF only to the approved unit, and asks for that unit alone', async () => {
    open()
    await screen.findByTestId('ju-unit-DI 1')
    const draftPdf = screen.getByRole('button', { name: 'PDF for DI 2 G2 Inlet Top' }) as HTMLButtonElement
    expect(draftPdf.disabled).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'PDF for DI 1 G2 Inlet Top' }))
    await screen.findByText(/Downloaded T-1001_DI_1_G2_Inlet_Top.pdf/)
    const sent = calls.find(c => c.url === '/api/export/unit-pdf')!
    expect(sent.body).toEqual({ project: 'Sample Rd Storm Drain', job_number: 'T-1001', run_id: 11, detailer: 'QA' })
  })

  it('has no approve control: units are approved in Review & Correct, one at a time', async () => {
    open()
    await screen.findByTestId('ju-unit-DI 1')
    expect(screen.queryByRole('button', { name: /approve/i })).toBeNull()
  })

  it('keeps the extra bars in their own flagged section, marked for Barlist Inputter', async () => {
    open()
    const section = await screen.findByTestId('ju-section-Additional #4 straight bars')
    expect(within(section).getByText('Manual bars, to be entered in Barlist Inputter')).toBeTruthy()
    expect(within(section).getByText("22'-0\"")).toBeTruthy()
    expect(within(section).getByText('grade not stated; no bar mark assigned')).toBeTruthy()
    expect(within(section).getByText('Not assigned to a unit')).toBeTruthy()
    expect(within(section).getByText('Needs review')).toBeTruthy()
  })

  it('shows the summary as optional and says it is not a complete total', async () => {
    open()
    const summary = await screen.findByTestId('ju-summary')
    expect((summary as HTMLDetailsElement).open).toBe(false)
    expect(within(summary).getByText(/Fabrication uses each unit's own approved barlist/)).toBeTruthy()
    expect(within(summary).getByText(/2 of 3 units are not approved/)).toBeTruthy()
    expect(within(summary).getByText(/not in any unit's barlist/)).toBeTruthy()
  })

  it('adds a unit by the typed label without touching the others', async () => {
    open()
    await screen.findByTestId('ju-unit-DI 1')
    fireEvent.change(screen.getByLabelText('Unit label'), { target: { value: 'DS-4 Lt' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add unit' }))
    await waitFor(() => expect(calls.some(c => c.method === 'PUT')).toBe(true))
    const put = calls.find(c => c.method === 'PUT')!
    expect(put.body.revision).toBe(3)
    expect(put.body.roster.units.map((u: { label: string }) => u.label)).toEqual(['DI 1', 'DI 2', 'DI 3', 'DS-4 Lt'])
    expect(put.body.roster.units.slice(0, 3)).toEqual(ROSTER.units)
  })

  it('reloads instead of overwriting when the list changed elsewhere', async () => {
    open()
    await screen.findByTestId('ju-unit-DI 1')
    respond = (c) => (c.method === 'PUT'
      ? Response.json({ detail: "This job's unit list was changed somewhere else." }, { status: 409 })
      : Response.json(BOARD))
    fireEvent.change(screen.getByLabelText('Unit label'), { target: { value: 'DI 4' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add unit' }))
    expect((await screen.findByRole('alert')).textContent).toMatch(/changed somewhere else/)
    await waitFor(() => expect(calls.filter(c => c.url.startsWith('/api/jobs/units?')).length).toBe(2))
  })

  it('starts a unit by handing its label to the workspace', async () => {
    const props = open()
    await screen.findByTestId('ju-unit-DI 3')
    fireEvent.click(screen.getByRole('button', { name: 'Add a structure to DI 3' }))
    expect(props.onStartUnit).toHaveBeenCalledWith('DI 3')
  })

  it('formats lengths in feet and inches', () => {
    expect(feetInches(264)).toBe("22'-0\"")
    expect(feetInches(105.5)).toBe("8'-9 1/2\"")
    expect(feetInches(30.0625)).toBe("2'-6 1/16\"")
    expect(feetInches(30.375)).toBe("2'-6 3/8\"")
  })
})
