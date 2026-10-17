// @vitest-environment jsdom
//
// Classic Review & Correct, wired through the App: Save changes, Export
// reviewed CSV and Done all persist ONE correction session, keyed by the
// engine run (session_key = classic:<source_run_id>), before the reviewed CSV
// is exported. The API is stubbed at its boundary.

import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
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
    saveRun: vi.fn(async () => undefined),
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
  api.downloadExport.mockResolvedValue(undefined)
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

async function openReview() {
  const { default: App } = await import('./App')
  render(<App />)
  await screen.findByLabelText('X -- Exterior Width (ft)')
  fireEvent.click(await screen.findByRole('button', { name: /generate detail/i }))
  fireEvent.click(await screen.findByRole('button', { name: 'Review & correct' }))
  await screen.findByRole('heading', { name: 'Review & Correct' })
}
const click = (name: string) => fireEvent.click(screen.getByRole('button', { name }))

describe('Review & Correct persistence', () => {
  it('Export without Save stores the correction for Weekly Review, then exports the reviewed values', async () => {
    await openReview()
    fireEvent.change(screen.getByLabelText('qty for 501'), { target: { value: '57' } })
    click('Export reviewed CSV')
    await waitFor(() => expect(api.downloadExport).toHaveBeenCalled())
    expect(api.saveReview).toHaveBeenCalledTimes(1)
    const payload = api.saveReview.mock.calls[0][0]
    expect(payload).toMatchObject({ session_key: 'classic:run-A', source_run_id: 'run-A', source: 'classic' })
    expect(payload.rows).toEqual([expect.objectContaining({
      mark: '501', status: 'edited', source_row_id: 'run-A:501',
      original: expect.objectContaining({ qty: '56' }), corrected: expect.objectContaining({ qty: '57' }),
    })])
    const [format, , , , , edited] = api.downloadExport.mock.calls[0]
    expect(format).toBe('csv')
    expect(edited.sourceRunId).toBe('run-A')
    expect(edited.bars.find((b: Bar) => b.mark === '501').qty).toBe(57)
  })

  it('Save → Export → Done stores one session and folds the edit into the barlist', async () => {
    await openReview()
    fireEvent.change(screen.getByLabelText('qty for 501'), { target: { value: '57' } })
    click('Save changes')
    await screen.findByText('✓ Changes saved')
    click('Export reviewed CSV')
    await waitFor(() => expect(api.downloadExport).toHaveBeenCalled())
    click('Done')
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Review & Correct' })).toBeNull())
    expect(api.saveReview).toHaveBeenCalledTimes(1)
    expect(screen.getAllByText('57').length).toBeGreaterThan(0)
  })

  it('no edits: Export and Done never create a correction', async () => {
    await openReview()
    click('Export reviewed CSV')
    await waitFor(() => expect(api.downloadExport).toHaveBeenCalled())
    click('Done')
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Review & Correct' })).toBeNull())
    expect(api.saveReview).not.toHaveBeenCalled()
  })
})
