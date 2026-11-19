// @vitest-environment jsdom
//
// Classic → Cut Plan handoff at the App level: the Send to Cut Plan action
// hands CutPlanner the rows on screen (corrections included), switches mode,
// and builds nothing. Fixtures and API stubs mirror App.workspace.test.tsx.

import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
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

const noLegs = () => ({
  a: { in: null, fmt: '' }, b: { in: null, fmt: '' }, c: { in: null, fmt: '' },
  d: { in: null, fmt: '' }, e: { in: null, fmt: '' }, f: { in: null, fmt: '' },
  g: { in: null, fmt: '' }, o: { in: null, fmt: '' }, k: { in: null, fmt: '' },
  j: { in: null, fmt: '' }, r: { in: null, fmt: '' },
})

const bar = (over: Partial<Bar> & { mark: string; source_rule: string }): Bar => ({
  size: '#5', qty: 12, length_in: 48, length: `4'-0"`, shape: 'Str', bend_type: '',
  shape_uri: '', bend_num: '', legs: noLegs(), notes: '', ref: '', review_flag: '',
  rule_mark: over.mark, ...over,
})

const BARS: Bar[] = [
  bar({ mark: 'BM1', source_rule: 'rule_bottom_mat', rule_mark: 'BM1' }),
  bar({ mark: 'BM2', source_rule: 'rule_bottom_mat', rule_mark: 'BM2', qty: 10, length: `5'-0"` }),
  bar({
    mark: '600', source_rule: 'rule_wall_horz', rule_mark: '600', size: '#6',
    length: `6'-0"`, shape: 'U', bend_type: '2', bend_num: '2',
    legs: { ...noLegs(), a: { in: 24, fmt: `2'-0"` }, b: { in: 48, fmt: `4'-0"` }, g: { in: 24, fmt: `2'-0"` } },
  }),
  bar({ mark: 'HP1', source_rule: 'rule_hoop', rule_mark: 'HP1', qty: 4, shape: 'S6' }),
]

const RESULT: GenerateResult = {
  template: 'G2 Expanded Inlet',
  bars: BARS,
  total_weight_lb: 812,
  mark_count: 4,
  total_bars: 38,
  warnings: [],
  log: [],
}

const PNG = 'data:image/png;base64,iVBORw0KGgo='

const VIEWS: DiagramView[] = [
  {
    name: 'Plan & Section',
    image: PNG,
    zones: {
      bottom_mat: { x: 0.3, y: 0.7 },
      bottom_mat_b: { x: 0.35, y: 0.8 },
      wall: { x: 0.7, y: 0.4 },
      hoop: { x: 0.6, y: 0.2 },
    },
    barZones: {
      'rule_bottom_mat|BM1': ['bottom_mat', '@ 5" oc'],
      'rule_bottom_mat|BM2': ['bottom_mat_b', '@ 6" oc'],
      'rule_wall_horz|600': ['wall', 'each face'],
      'rule_hoop|HP1': ['hoop', 'at grate'],
    },
  },
  { name: 'Isometric', image: PNG },
]

// ── Module stubs ───────────────────────────────────────────────────────────

vi.mock('./lib/runtime', () => ({ IS_LAYOUT_PREVIEW: true }))

const api = vi.hoisted(() => ({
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
    listHistory: vi.fn(async () => []),
    listOrders: vi.fn(async () => ({ orders: [], newCount: 0 })),
    listReviews: vi.fn(async () => []),
    saveRun: vi.fn(async () => undefined),
    saveReview: vi.fn(async () => 1),
    downloadExport: vi.fn(async () => undefined),
    downloadBarsExport: vi.fn(async () => undefined),
    fetchOrderLinks: vi.fn(async () => []),
    assistantStatus: vi.fn(async () => false),
    fetchCutPlanFromTags: vi.fn(),
    downloadCutPlanTags: vi.fn(async () => undefined),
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
  sessionStorage.clear()
  localStorage.clear()
  api.fetchTemplateSchema.mockResolvedValue(SCHEMA)
  api.generateBarlist.mockResolvedValue(RESULT)
  api.fetchDiagram.mockResolvedValue(VIEWS)
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})


async function mountApp() {
  const { default: App } = await import('./App')
  render(<App />)
  await screen.findByLabelText('X -- Exterior Width (ft)')
  await waitFor(() => expect(document.querySelector('img.diagram-img')).toBeTruthy())
}
async function generate() {
  fireEvent.click(screen.getByRole('button', { name: /generate detail/i }))
  await screen.findByRole('button', { name: /edit dimensions/i })
}
const cutRows = () => ({
  marks: (screen.getAllByLabelText(/Tag or mark, row/) as HTMLInputElement[]).map((i) => i.value),
  qtys: (screen.getAllByLabelText(/Quantity, row/) as HTMLInputElement[]).map((i) => i.value),
  lengths: (screen.getAllByLabelText(/Cut length, row/) as HTMLInputElement[]).map((i) => i.value),
})

describe('Send to Cut Plan', () => {
  it('is offered only once a barlist exists, and fills the Cut Plan tag table without building', async () => {
    const { fetchCutPlanFromTags } = await import('./api')
    await mountApp()
    expect(screen.queryByRole('button', { name: 'Send to Cut Plan' })).toBeNull()
    await generate()
    fireEvent.change(screen.getByPlaceholderText('Job #'), { target: { value: '7788' } })

    fireEvent.click(screen.getByRole('button', { name: 'Send to Cut Plan' }))

    // Cut mode, existing tag table, our rows, nothing optimised.
    expect(document.querySelector('.app')!.classList.contains('mode-cuts')).toBe(true)
    expect(cutRows()).toEqual({
      marks: ['BM1', 'BM2', '600', 'HP1'],
      qtys: ['12', '10', '12', '4'],
      lengths: [`4'-0"`, `5'-0"`, `6'-0"`, `4'-0"`],
    })
    expect(screen.getByText('4 tags imported from G2 Expanded Inlet · Job 7788')).toBeTruthy()
    expect(vi.mocked(fetchCutPlanFromTags)).not.toHaveBeenCalled()
    expect(api.generateBarlist).toHaveBeenCalledTimes(1)

    // Coming back to Classic and to Cut again: the rows are CutPlanner's now,
    // and an edit made to them survives the round trip.
    fireEvent.change(screen.getAllByLabelText(/Quantity, row/)[0], { target: { value: '99' } })
    fireEvent.click(screen.getByRole('tab', { name: 'Caltrans Structures' }))
    fireEvent.click(screen.getByRole('tab', { name: 'CUT' }))
    expect(screen.queryByRole('alertdialog')).toBeNull()
    expect(cutRows().qtys[0]).toBe('99')

    // A second Send onto a table that already holds tags asks first; Cancel
    // keeps the worker's rows, Replace takes the new ones.
    fireEvent.click(screen.getByRole('tab', { name: 'Caltrans Structures' }))
    fireEvent.click(screen.getByRole('button', { name: 'Send to Cut Plan' }))
    expect(screen.getByRole('alertdialog').textContent).toContain('already contains 4 tags')
    expect(cutRows().qtys[0]).toBe('99')
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(cutRows().qtys[0]).toBe('99')
    fireEvent.click(screen.getByRole('tab', { name: 'Caltrans Structures' }))
    fireEvent.click(screen.getByRole('button', { name: 'Send to Cut Plan' }))
    fireEvent.click(screen.getByRole('button', { name: 'Replace tags' }))
    expect(cutRows().qtys[0]).toBe('12')
    expect(vi.mocked(fetchCutPlanFromTags)).not.toHaveBeenCalled()
  })

  it('B: sends the corrected on-screen rows, not the engine originals', async () => {
    api.generateBarlist.mockResolvedValueOnce({
      ...RESULT, source_run_id: 'run-A', source_input_revision: 'revision-A',
      bars: BARS.map((b, i) => ({ ...b, source_row_id: `A-${i}` })),
    })
    await mountApp()
    await generate()
    fireEvent.click(screen.getByRole('button', { name: /review & correct/i }))
    const grid = document.querySelector('.review-wrap')!
    const qty = [...grid.querySelectorAll('tbody input')].find((i) => (i as HTMLInputElement).value === '12')!
    fireEvent.change(qty, { target: { value: '99' } })
    fireEvent.click(within(grid as HTMLElement).getByRole('button', { name: 'Done' }))
    // Done stores the correction first, then folds it into the barlist.
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Review & Correct' })).toBeNull())

    fireEvent.click(screen.getByRole('button', { name: 'Send to Cut Plan' }))
    expect(cutRows().qtys).toEqual(['99', '10', '12', '4'])
    expect(screen.getByText(/includes review corrections/)).toBeTruthy()
    expect(api.generateBarlist).toHaveBeenCalledTimes(1)
  })
})
