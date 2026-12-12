// @vitest-environment jsdom
//
// Phase 1A: the detailer-approved barlist persists with the saved structure.
// Done stores the complete approved rows (bound to their engine run); reopening
// restores them only when the server says they are still current; Generate
// asks before replacing them. The API is stubbed at its boundary.

import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { Bar, GenerateResult, TemplateSchema } from './types'
import type { DiagramView } from './api'

// ── Fixtures ───────────────────────────────────────────────────────────────
// A G2 Expanded Inlet, the structure the redesign was worked against: several
// marks, straight bars and bent type-2 bars, tagged zones, two views.

const SCHEMA: TemplateSchema = {
  name: 'G2 Expanded Inlet',
  version: '1',
  inputs: [
    {
      name: 'x_ext_ft', dtype: 'str', label: 'X -- Exterior Width (ft)', min: null, max: null,
      choices: null, choice_labels: null, default: `5'-6"`, hint: '', group: 'Box',
      is_feet_inches: true,
    },
    {
      name: 'y_ext_ft', dtype: 'str', label: 'Y -- Exterior Depth (ft)', min: null, max: null,
      choices: null, choice_labels: null, default: `4'-6"`, hint: '', group: 'Box',
      is_feet_inches: true,
    },
    {
      name: 'wall_thick_in', dtype: 'float', label: 'Wall thickness (in)', min: 6, max: 12,
      choices: null, choice_labels: null, default: 9, hint: '', group: 'Box',
      is_feet_inches: false,
    },
    {
      name: 'grate_type', dtype: 'str', label: 'Grate type', min: null, max: null,
      choices: ['24', '24A'], choice_labels: { 24: 'Type 24', '24A': 'Type 24A' },
      default: '24', hint: '', group: 'Grate', is_feet_inches: false,
    },
  ],
}

const noLegs = () => Object.fromEntries([...'abcdefgokjr'].map(k => [k, { in: null, fmt: '' }])) as Bar['legs']
const bar = (mark: string, qty: number): Bar => ({
  mark, rule_mark: mark, source_rule: 'rule_verts', source_row_id: `run-A:${mark}`, trust_state: 'ENGINE_GENERATED',
  size: '#5', qty, length_in: 77, length: `6'-5"`, shape: 'Str', bend_type: '', bend_num: '', shape_uri: '',
  legs: noLegs(), notes: '', ref: '', review_flag: '',
})
const RESULT = {
  template: 'G2 Expanded Inlet', bars: [bar('501', 56), bar('S500', 15)], total_weight_lb: 1,
  mark_count: 2, total_bars: 71, warnings: [], log: [],
  source_run_id: 'run-A', source_input_revision: 'rev-A',
} as unknown as GenerateResult
const VIEWS: DiagramView[] = [{ name: 'Plan & Section', image: 'data:image/png;base64,iVBORw0KGgo=' }]

// ── Module stubs ───────────────────────────────────────────────────────────

vi.mock('./lib/runtime', () => ({ IS_LAYOUT_PREVIEW: true }))

const api = vi.hoisted(() => ({
  saveReview: vi.fn(),
  approveRun: vi.fn(),
  saveRun: vi.fn(),
  listJobInstances: vi.fn(),
  duplicateStructure: vi.fn(),
  downloadExport: vi.fn(),
  loadHistory: vi.fn(),
  listHistory: vi.fn(),
  generateBarlist: vi.fn(),
  fetchDiagram: vi.fn(),
  fetchTemplateSchema: vi.fn(),
}))

vi.mock('./api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./api')>()
  return {
    ...actual,
    fetchTemplatesReady: vi.fn(async () => ['G2 Expanded Inlet', 'Straight Headwall']),
    fetchTemplateIndex: vi.fn(async () => []),
    fetchTemplateSchema: api.fetchTemplateSchema,
    generateBarlist: api.generateBarlist,
    fetchDiagram: api.fetchDiagram,
    fetchStandardTable: vi.fn(async () => null),
    fetchMascot: vi.fn(async () => null),
    fetchMe: vi.fn(async () => ({ is_admin: false })),
    fetchProfile: vi.fn(async () => actual.EMPTY_PROFILE),
    listHistory: api.listHistory,
    loadHistory: api.loadHistory,
    listOrders: vi.fn(async () => ({ orders: [], newCount: 0 })),
    listReviews: vi.fn(async () => []),
    saveRun: api.saveRun,
    listJobInstances: api.listJobInstances,
    duplicateStructure: api.duplicateStructure,
    saveReview: api.saveReview,
    approveRun: api.approveRun,
    downloadExport: api.downloadExport,
    downloadBarsExport: vi.fn(async () => undefined),
    fetchOrderLinks: vi.fn(async () => []),
    assistantStatus: vi.fn(async () => false),
    fetchBendShapes: vi.fn(async () => ({
      canvas: { w: 92, h: 54 },
      shapes: {},
      figures: ['2'],
      bend_types: {},
    })),
  }
})

vi.mock('./proApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./proApi')>()
  return { ...actual, proHealthOk: vi.fn(async () => false) }
})

// jsdom has no layout: the tag placer refuses to run against a zero-sized box
// and the row scroller has no scrollIntoView. Give it just enough geometry.
beforeAll(() => {
  class RO {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  vi.stubGlobal('ResizeObserver', RO)
  Element.prototype.scrollIntoView = vi.fn()
  for (const [prop, value] of [
    ['clientWidth', 760], ['clientHeight', 520], ['offsetWidth', 122], ['offsetHeight', 44],
  ] as const) {
    Object.defineProperty(HTMLElement.prototype, prop, { configurable: true, value })
  }
})


beforeEach(() => {
  window.history.replaceState({}, '', '/')
  api.listHistory.mockResolvedValue([])
  sessionStorage.clear()
  localStorage.clear()
  api.fetchTemplateSchema.mockResolvedValue(SCHEMA)
  api.generateBarlist.mockImplementation(async (_t: string, inputs: Record<string, unknown>) => ({ ...RESULT, source_inputs: inputs }))
  api.fetchDiagram.mockResolvedValue(VIEWS)
  api.saveReview.mockResolvedValue(41)
  api.approveRun.mockResolvedValue({ id: 7, approved_id: 'appr-1' })
  api.saveRun.mockResolvedValue(undefined)
  api.downloadExport.mockResolvedValue(undefined)
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})


const JOB_INPUTS = { x_ext_ft: `5'-6"`, y_ext_ft: `4'-6"`, wall_thick_in: 9, grate_type: '24' }
const SAVED = { id: 7, template: 'G2 Expanded Inlet', project: 'Demo', job_number: '1', created_at: '2026-10-04', total_bars: 71 }
const approvedRows = () => [{ ...bar('501', 57) }]          // S500 deleted, 501 edited
function savedRun(approved: unknown) {
  return { id: 7, created_at: '2026-10-04', template: 'G2 Expanded Inlet', inputs: JOB_INPUTS,
    job_info: { Project: 'Demo', 'Job #': '1', Detailer: 'Dane' }, mark_count: 2, total_bars: 71,
    total_weight_lb: 1, source_run_id: 'run-A', approved }
}

async function mount() {
  const { default: App } = await import('./App')
  render(<App />)
  await screen.findByLabelText('X -- Exterior Width (ft)')
}
const click = (name: string) => fireEvent.click(screen.getByRole('button', { name }))
// A fresh barlist ends any earlier review session in an effect that runs just
// after the result renders (App.tsx, the [resultNonce] effect). A click that
// lands between that render and the effect is undone by it, so let React
// finish the pending effects before opening review.
async function openReview() {
  const button = await screen.findByRole('button', { name: 'Review & correct' })
  await act(async () => {})
  fireEvent.click(button)
  await screen.findByRole('heading', { name: 'Review & Correct' })
}
async function reopen() {
  fireEvent.click(within(document.querySelector('header.topbar') as HTMLElement).getByRole('button', { name: /recent/i }))
  fireEvent.click(await screen.findByRole('menuitem', { name: /Demo/ }))
  await waitFor(() => expect(api.generateBarlist).toHaveBeenCalled())
}
const qtyOf = (mark: string) => {
  const row = [...document.querySelectorAll('tr')].find(r => r.textContent?.includes(mark))
  return row?.textContent ?? ''
}

describe('Phase 1A: persistent detailer-reviewed barlist', () => {
  it('Done persists the complete approved rows bound to the engine run and review session', async () => {
    await mount()
    fireEvent.click(await screen.findByRole('button', { name: /generate detail/i }))
    await openReview()
    fireEvent.change(screen.getByLabelText('qty for 501'), { target: { value: '57' } })
    click('Save changes')
    await screen.findByText('✓ Changes saved')
    click('Done')
    await waitFor(() => expect(api.approveRun).toHaveBeenCalledTimes(1))
    const req = api.approveRun.mock.calls[0][0]
    expect(req).toMatchObject({ template: 'G2 Expanded Inlet', sourceRunId: 'run-A',
      sourceInputRevision: 'rev-A', reviewId: 41 })
    expect(req.bars.map((b: Bar) => [b.mark, b.qty])).toEqual([['501', 57], ['S500', 15]])
  })

  it('no edits: Done approves the barlist as generated, against its own run', async () => {
    // Owner 2026-11-21: a barlist right the first time counts as approved.
    await mount()
    fireEvent.click(await screen.findByRole('button', { name: /generate detail/i }))
    await openReview()
    click('Done')
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Review & Correct' })).toBeNull())
    await waitFor(() => expect(api.approveRun).toHaveBeenCalledTimes(1))
    const req = api.approveRun.mock.calls[0][0]
    expect(req.sourceRunId).toBe(RESULT.source_run_id)
    expect(req.bars.map((b: Bar) => [b.mark, b.qty])).toEqual(RESULT.bars.map((b: Bar) => [b.mark, b.qty]))
  })

  it('no edits on an already approved barlist: Done does not approve it again', async () => {
    await mount()
    fireEvent.click(await screen.findByRole('button', { name: /generate detail/i }))
    await openReview(); click('Done')
    await waitFor(() => expect(api.approveRun).toHaveBeenCalledTimes(1))
    await openReview(); click('Done')
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Review & Correct' })).toBeNull())
    expect(api.approveRun).toHaveBeenCalledTimes(1)
  })

  it('reopen restores the approved rows and exports them against their own engine run', async () => {
    api.listHistory.mockResolvedValue([SAVED])
    api.loadHistory.mockResolvedValue(savedRun({ status: 'current', approved_id: 'appr-1',
      approved_at: '2026-10-04T09:30:00+00:00', approved_by: 'Dane', review_id: 41,
      source_run_id: 'run-A', source_input_revision: 'rev-A', rows: approvedRows() }))
    // Reopening runs the engine again (new run id): that result must NOT win.
    api.generateBarlist.mockImplementation(async (_t: string, inputs: Record<string, unknown>) =>
      ({ ...RESULT, source_run_id: 'run-B', source_input_revision: 'rev-A', source_inputs: inputs }))
    await mount()
    await reopen()
    await screen.findByText(/Reviewed barlist restored/)
    await waitFor(() => expect(qtyOf('501')).toContain('57'))
    expect(qtyOf('S500')).toBe('')                               // deleted row stays deleted
    fireEvent.click(screen.getByRole('button', { name: /^export/i }))
    fireEvent.click(screen.getByRole('menuitem', { name: 'PDF' }))
    await waitFor(() => expect(api.downloadExport).toHaveBeenCalled())
    const [format, , , , , edited] = api.downloadExport.mock.calls[0]
    expect(format).toBe('pdf')
    expect(edited.sourceRunId).toBe('run-A')
    expect(edited.bars.map((b: Bar) => [b.mark, b.qty])).toEqual([['501', 57]])
  })

  it.each([
    ['superseded', /regenerated after its barlist was reviewed/],
    ['engine_changed', /engine was updated after this barlist was reviewed/],
    ['inputs_changed', /no longer match the reviewed barlist/],
  ])('reopen with a %s approval shows the engine result and says why', async (status, text) => {
    api.listHistory.mockResolvedValue([SAVED])
    api.loadHistory.mockResolvedValue(savedRun({ status, approved_id: 'appr-1' }))
    await mount()
    await reopen()
    await screen.findByText(text)
    await waitFor(() => expect(qtyOf('S500')).toContain('15'))
    expect(qtyOf('501')).toContain('56')
    expect(screen.queryByText(/Reviewed barlist restored/)).toBeNull()
  })

  it('the CNSTRUCT mark unfolds a generated structure back to the template picker', async () => {
    api.listHistory.mockResolvedValue([SAVED])
    api.loadHistory.mockResolvedValue(savedRun({ status: 'current', approved_id: 'appr-1',
      source_run_id: 'run-A', source_input_revision: 'rev-A', rows: approvedRows() }))
    await mount()
    await reopen()
    await screen.findByRole('button', { name: 'Edit dimensions' })          // folded: picker hidden
    fireEvent.click(screen.getByRole('button', { name: /back to the structure templates/i }))
    expect(await screen.findByRole('button', { name: 'Hide dimensions' })).toBeTruthy()  // unfolded
    expect(await screen.findByRole('navigation', { name: 'Structure selection' })).toBeTruthy()
  })

  it('Generate over a reviewed barlist warns first; cancel keeps it, continue replaces it', async () => {
    api.listHistory.mockResolvedValue([SAVED])
    api.loadHistory.mockResolvedValue(savedRun({ status: 'current', approved_id: 'appr-1',
      source_run_id: 'run-A', source_input_revision: 'rev-A', rows: approvedRows() }))
    await mount()
    await reopen()
    await screen.findByText(/Reviewed barlist restored/)
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false)
    fireEvent.click(screen.getByRole('button', { name: 'Edit dimensions' }))
    fireEvent.click(await screen.findByRole('button', { name: /generate detail/i }))
    expect(confirm).toHaveBeenCalledTimes(1)
    expect(confirm.mock.calls[0][0]).toMatch(/new engine result/i)
    expect(api.generateBarlist).toHaveBeenCalledTimes(1)          // only the reopen
    expect(qtyOf('501')).toContain('57')
    confirm.mockReturnValueOnce(true)
    fireEvent.click(screen.getByRole('button', { name: /generate detail/i }))
    await waitFor(() => expect(api.generateBarlist).toHaveBeenCalledTimes(2))
    await waitFor(() => expect(qtyOf('501')).toContain('56'))     // new engine result
    fireEvent.click(screen.getByRole('button', { name: 'Edit dimensions' }))
    fireEvent.click(await screen.findByRole('button', { name: /generate detail/i }))
    await waitFor(() => expect(api.generateBarlist).toHaveBeenCalledTimes(3))
    expect(confirm).toHaveBeenCalledTimes(2)                     // nothing reviewed any more
    confirm.mockRestore()
  })

  // Whole-job export: a job can hold several instances of one template, so a
  // reopened structure saves and approves against its own saved instance.
  it('a reopened structure saves and approves against its own instance (run_id)', async () => {
    api.listHistory.mockResolvedValue([SAVED])
    api.loadHistory.mockResolvedValue(savedRun({ status: 'superseded', approved_id: 'appr-1' }))
    await mount()
    await reopen()
    expect(api.saveRun).not.toHaveBeenCalled()                 // opening is not a save
    fireEvent.click(await screen.findByRole('button', { name: /generate detail/i }))
    await waitFor(() => expect(api.saveRun).toHaveBeenCalled())
    expect(api.saveRun.mock.calls.at(-1)?.[5]).toBe(7)
    await openReview()
    fireEvent.change(screen.getByLabelText('qty for 501'), { target: { value: '57' } })
    click('Save changes')
    await screen.findByText('✓ Changes saved')
    click('Done')
    await waitFor(() => expect(api.approveRun).toHaveBeenCalledTimes(1))
    expect(api.approveRun.mock.calls[0][0].runId).toBe(7)
  })

  it('a fresh workspace sends no run_id; an ambiguous save (409) asks which instance, never guesses', async () => {
    const { ApiError } = await import('./api')
    const inst = (run_id: number, structure_label: string) => ({
      run_id, structure_instance_id: `si_${run_id}`, template: 'G2 Expanded Inlet', inputs: {}, structure_label,
      bid_item: '', sub_code: '', duplicated_from: null, created_at: '2026-10-04', eligible: true,
      reason: 'approved', approved_at: null, approved_by: null, row_count: 2 })
    api.listJobInstances.mockResolvedValue([inst(7, 'North'), inst(8, 'South')])
    api.duplicateStructure.mockResolvedValue(9)
    api.saveRun.mockRejectedValueOnce(new ApiError(409, 'This job has 2 saved structures of this type'))
    await mount()
    fireEvent.click(await screen.findByRole('button', { name: /generate detail/i }))
    await waitFor(() => expect(api.saveRun).toHaveBeenCalledTimes(1))
    expect(api.saveRun.mock.calls[0][5]).toBeNull()
    const box = await screen.findByTestId('instance-choice')
    expect(await within(box).findByRole('button', { name: 'Open North' })).toBeTruthy()
    expect(within(box).getByRole('button', { name: 'Open South' })).toBeTruthy()
    // Save as new: an explicit new instance, then a save aimed at exactly it.
    api.saveRun.mockResolvedValueOnce(9)
    fireEvent.click(within(box).getByRole('button', { name: 'Save as a new instance' }))
    await waitFor(() => expect(api.saveRun).toHaveBeenCalledTimes(2))
    // One atomic request: no separate duplicate call, no run_id, origin = 7.
    expect(api.duplicateStructure).not.toHaveBeenCalled()
    expect(api.saveRun.mock.calls[1][5]).toBeNull()
    expect(api.saveRun.mock.calls[1][6]).toBe(7)
    await waitFor(() => expect(screen.queryByTestId('instance-choice')).toBeNull())
  })

  it('an ambiguous save offers to open an existing instance instead', async () => {
    const { ApiError } = await import('./api')
    api.listJobInstances.mockResolvedValue([{ run_id: 7, structure_instance_id: 'si_7', template: 'G2 Expanded Inlet',
      inputs: {}, structure_label: 'North', bid_item: '', sub_code: '', duplicated_from: null, created_at: '2026-10-04',
      eligible: false, reason: 'not approved', approved_at: null, approved_by: null, row_count: null }])
    api.loadHistory.mockResolvedValue(savedRun(null))
    api.saveRun.mockRejectedValueOnce(new ApiError(409, 'ambiguous'))
    await mount()
    fireEvent.click(await screen.findByRole('button', { name: /generate detail/i }))
    fireEvent.click(await screen.findByRole('button', { name: 'Open North' }))
    await waitFor(() => expect(api.loadHistory).toHaveBeenCalledWith(7))
    await waitFor(() => expect(screen.queryByTestId('instance-choice')).toBeNull())
    expect(api.duplicateStructure).not.toHaveBeenCalled()
  })

})

describe('Job workspace panel', () => {
  const inst = (run_id: number, structure_label: string, eligible: boolean) => ({
    run_id, structure_instance_id: `si_${run_id}`, template: 'G2 Expanded Inlet', inputs: {}, structure_label,
    bid_item: '', sub_code: '', duplicated_from: run_id === 8 ? 'si_7' : null, created_at: '2026-10-04', eligible,
    reason: eligible ? 'approved' : 'not approved: open it, Review & Correct, then Done',
    approved_at: null, approved_by: null, row_count: eligible ? 2 : null })

  it('lists the typed job in the sidebar, opens a structure, and starts the job PDF', async () => {
    api.listJobInstances.mockResolvedValue([inst(7, 'North', true), inst(8, 'South', false)])
    api.loadHistory.mockResolvedValue(savedRun(null))
    await mount()
    expect(screen.queryByText(/Enter a Project and Job #/)).toBeNull()
    fireEvent.change(screen.getByPlaceholderText('Project'), { target: { value: 'Demo' } })
    fireEvent.change(screen.getByPlaceholderText('Job #'), { target: { value: '1' } })
    const panel = await screen.findByRole('region', { name: 'This job' })
    expect(await within(panel).findByText('North')).toBeTruthy()
    expect(api.listJobInstances).toHaveBeenLastCalledWith('Demo', '1')
    expect(within(panel).getByText('Approved')).toBeTruthy()
    expect(within(panel).getByText('Draft')).toBeTruthy()

    fireEvent.click(within(panel).getByRole('button', { name: 'Open North' }))
    await waitFor(() => expect(api.loadHistory).toHaveBeenCalledWith(7))

    fireEvent.click(within(await screen.findByRole('region', { name: 'This job' })).getByRole('button', { name: 'Job PDF…' }))
    expect(await screen.findByRole('dialog', { name: 'Job PDF' })).toBeTruthy()
  })

  it('Add structure keeps the job and opens the structure picker', async () => {
    api.listJobInstances.mockResolvedValue([inst(7, 'North', true)])
    await mount()
    fireEvent.change(screen.getByPlaceholderText('Project'), { target: { value: 'Demo' } })
    const panel = await screen.findByRole('region', { name: 'This job' })
    fireEvent.click(within(panel).getByRole('button', { name: '+ Add structure' }))
    expect(await screen.findByText('Structure categories')).toBeTruthy()
    expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Demo')
  })
})
