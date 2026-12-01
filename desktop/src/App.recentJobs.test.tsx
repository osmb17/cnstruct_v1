// @vitest-environment jsdom
//
// Phase 1D: the desktop top-bar Recent jobs menu. Engine and API are stubbed;
// these tests are about which saved job is listed, reopened and kept on screen.

import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { Bar, GenerateResult, TemplateSchema } from './types'
import type { DiagramView } from './api'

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
const VIEWS: DiagramView[] = [{ name: 'Plan & Section', image: PNG }]

// ── Module stubs ───────────────────────────────────────────────────────────

vi.mock('./lib/runtime', () => ({ IS_LAYOUT_PREVIEW: true }))

const api = vi.hoisted(() => ({
  loadHistory: vi.fn(),
  listHistory: vi.fn(),
  generateBarlist: vi.fn(),
  fetchDiagram: vi.fn(),
  fetchTemplateSchema: vi.fn(),
  phone: false,
}))

vi.mock('./lib/useIsPhone', () => ({ useIsPhone: () => api.phone }))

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
    saveReview: vi.fn(async () => 1),
    approveRun: vi.fn(async () => ({ id: 1, approved_id: 'appr-1' })),
    downloadExport: vi.fn(async () => undefined),
    downloadBarsExport: vi.fn(async () => undefined),
    fetchOrderLinks: vi.fn(async () => []),
    assistantStatus: vi.fn(async () => false),
    assistantChat: vi.fn(async () => 'Saved conversation'),
    assistantProChat: vi.fn(),
    assistantExplain: vi.fn(),
    assistantExplainStream: vi.fn(),
    fetchCutPlanFromTags: vi.fn(),
    fetchBendShapes: vi.fn(async () => ({
      canvas: { w: 92, h: 54 },
      shapes: {},
      figures: ['2'],
      bend_types: {},
    })),
  }
})

// The job history lists Bar Entry barlists for staff; never let that reach the network here.
vi.mock('./freestyle/freestyleApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./freestyle/freestyleApi')>()),
  listJobs: vi.fn(async () => []),
}))
vi.mock('./proApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./proApi')>()
  return {
    ...actual, proHealthOk: vi.fn(async () => false),
    getProJob: vi.fn(async (job_id: string) => ({ job_id, status: 'completed', filename: 'Bridge.pdf', page_count: 1 })),
    getProArtifacts: vi.fn(async () => []),
    getProProgress: vi.fn(async () => null),
    primeProJobToken: vi.fn(async () => undefined),
    getProSheets: vi.fn(async () => []),
    getProPageInfo: vi.fn(async () => null),
    listProMarkups: vi.fn(async () => []),
    getProCalibrations: vi.fn(async () => ({})),
    getJobFeedback: vi.fn(async () => ({ low_confidence: false, comment: '' })),
    loadProRowsWithReview: vi.fn(async () => ({ engineReview: [], rows: [
      { _row_idx: 0, BarMark: 'PRO-1', BarSize: '#5', Quantity: 12, CutLength: '4-0', PageNumber: 1 },
    ] })),
    uploadProJob: vi.fn(), extractProJob: vi.fn(), overrideProRow: vi.fn(), reviewProRow: vi.fn(),
  }
})

// jsdom has no layout: the tag placer refuses to run against a zero-sized box
// and the row scroller has no scrollIntoView. Give it just enough geometry.
afterEach(cleanup)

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

const JOB = (project: string, jobNo: string, x: string) => ({
  template: SCHEMA.name,
  inputs: { x_ext_ft: x, y_ext_ft: '4', wall_thick_in: '9', grate_type: '24' },
  job_info: { Project: project, 'Job #': jobNo, Detailer: 'D' },
})
const SAVED = [
  { id: 1, template: SCHEMA.name, project: 'Project A', job_number: '4521', detailer: 'D',
    created_at: '2026-10-15 09:00', mark_count: 1, total_bars: 1, total_weight_lb: 1 },
  { id: 2, template: SCHEMA.name, project: 'Project B', job_number: '4522', detailer: 'D',
    created_at: '2026-10-14 09:00', mark_count: 1, total_bars: 1, total_weight_lb: 1 },
]

beforeEach(() => {
  window.history.replaceState({}, '', '/')
  api.phone = false
  sessionStorage.clear()
  localStorage.clear()
  api.listHistory.mockResolvedValue(SAVED)
  api.loadHistory.mockImplementation(async (id: number) => id === 1 ? JOB('Project A', '4521', '7') : JOB('Project B', '4522', '9'))
  api.fetchTemplateSchema.mockResolvedValue(SCHEMA)
  api.generateBarlist.mockResolvedValue(RESULT)
  api.fetchDiagram.mockResolvedValue(VIEWS)
})

afterEach(cleanup)

beforeAll(() => {
  class RO { observe() {} unobserve() {} disconnect() {} }
  vi.stubGlobal('ResizeObserver', RO)
  Element.prototype.scrollIntoView = vi.fn()
})

async function mountApp() {
  const { default: App } = await import('./App')
  render(<App />)
  await screen.findByLabelText('X -- Exterior Width (ft)')
}
const topbar = () => within(document.querySelector('header.topbar') as HTMLElement)
function openRecent() {
  fireEvent.click(topbar().getByRole('button', { name: /recent/i }))
  return screen.getAllByRole('menuitem')
}

describe('Recent jobs (desktop top bar)', () => {
  it('reopens a saved job and lists it first, marked as open, once', async () => {
    await mountApp()
    let items = openRecent()
    expect(items.map(i => i.textContent)).toEqual([
      expect.stringContaining('Project A'), expect.stringContaining('Project B'), '⋯ All history'])
    fireEvent.click(items[1])
    await waitFor(() => expect(api.generateBarlist).toHaveBeenCalledWith(SCHEMA.name, JOB('Project B', '4522', '9').inputs))
    await waitFor(() => expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Project B'))
    await screen.findByRole('button', { name: /edit dimensions/i })
    items = openRecent()
    expect(items).toHaveLength(3)                                   // no duplicate entry (+ All history)
    expect(items[0].textContent).toContain('Project B')
    expect(items[0].textContent).toContain('Job 4522')
    expect(items[0].getAttribute('aria-current')).toBe('true')
    expect(items[1].textContent).toContain('Project A')
  })

  it('keeps the current workspace when a recent job was deleted', async () => {
    const { ApiError } = await import('./api')
    await mountApp()
    fireEvent.change(screen.getByPlaceholderText('Project'), { target: { value: 'Bridge' } })
    fireEvent.click(screen.getByRole('button', { name: /generate detail/i }))
    await screen.findByRole('button', { name: /edit dimensions/i })
    api.loadHistory.mockRejectedValueOnce(new ApiError(404, 'Run not found'))
    api.listHistory.mockResolvedValue([SAVED[1]])                  // job 1 is gone on the server
    fireEvent.click(openRecent()[0])
    await screen.findByText(/deleted or is no longer available/i)
    expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Bridge')
    expect(screen.getByRole('button', { name: /edit dimensions/i })).toBeTruthy()
    await waitFor(() => expect(openRecent().map(i => i.textContent)).toEqual([
      expect.stringContaining('Project B'), '⋯ All history']))
  })

  it('works while the inputs are folded and replaces the old sidebar block', async () => {
    await mountApp()
    expect(document.querySelector('.side-jobs')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /generate detail/i }))
    await screen.findByRole('button', { name: /edit dimensions/i })
    expect(document.querySelector('.layout.inputs-folded')).toBeTruthy()
    let items = openRecent()
    fireEvent.keyDown(screen.getByRole('menu'), { key: 'Escape' })
    expect(screen.queryByRole('menu')).toBeNull()
    items = openRecent()
    fireEvent.click(items[0])
    expect(screen.queryByRole('menu')).toBeNull()
    await waitFor(() => expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Project A'))
    await waitFor(() => expect(api.generateBarlist).toHaveBeenLastCalledWith(SCHEMA.name, JOB('Project A', '4521', '7').inputs))
  })

  it('"All history" opens the History page as its own step; Back returns to the workspace', async () => {
    await mountApp()
    const steps = window.history.length
    fireEvent.click(openRecent().find((i) => i.textContent === '⋯ All history')!)
    const page = await screen.findByRole('region', { name: 'History' })
    expect(within(page).getByRole('heading', { name: 'History' })).toBeTruthy()
    expect(new URL(window.location.href).searchParams.get('cnPanel')).toBe('history')
    expect(window.history.length).toBe(steps + 1)
    // Every saved job is a row, and nothing is typed at the bottom of the page.
    expect(within(page).getAllByRole('row')).toHaveLength(1 + SAVED.length)
    expect(document.querySelector('.history-pickbar')).toBeNull()
    act(() => { window.history.back() })
    await waitFor(() => expect(screen.queryByRole('region', { name: 'History' })).toBeNull())
    expect(new URL(window.location.href).searchParams.get('cnPanel')).toBeNull()
    expect(screen.getByLabelText('X -- Exterior Width (ft)')).toBeTruthy()
  })

  it('Backspace on the History page goes back to the workspace, never out of the app', async () => {
    await mountApp()
    fireEvent.click(openRecent().find((i) => i.textContent === '⋯ All history')!)
    await screen.findByRole('region', { name: 'History' })
    fireEvent.keyDown(document.body, { key: 'Backspace' })
    await waitFor(() => expect(screen.queryByRole('region', { name: 'History' })).toBeNull())
    expect(document.querySelector('.cn-back-hint')).toBeNull()
  })

  it('opening a job from the History page leaves the page and loads the job', async () => {
    await mountApp()
    fireEvent.click(openRecent().find((i) => i.textContent === '⋯ All history')!)
    const page = await screen.findByRole('region', { name: 'History' })
    fireEvent.click(within(page).getByRole('button', { name: /^Open Project B/ }))
    await waitFor(() => expect(screen.queryByRole('region', { name: 'History' })).toBeNull())
    await waitFor(() => expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Project B'))
    expect(new URL(window.location.href).searchParams.get('cnPanel')).toBeNull()
  })

  it('is not shown on phones (the mobile Jobs button is unchanged)', async () => {
    api.phone = true
    await mountApp()
    expect(topbar().queryByRole('button', { name: /^recent/i })).toBeNull()
    expect(topbar().getByRole('button', { name: /jobs and history/i })).toBeTruthy()
  })
})
