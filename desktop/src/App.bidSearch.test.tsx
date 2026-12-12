// @vitest-environment jsdom
//
// Bid Search in the CNSTRUCT top bar. The App harness (stubs, geometry, mount)
// is copied verbatim from App.recentJobs.test.tsx so Bid Search is exercised in
// the same App the Job History tests use. Layout-preview mode = admin.

import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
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

function openBidSearch() {
  fireEvent.click(topbar().getByRole('button', { name: 'Account menu' }))
  fireEvent.click(screen.getByRole('menuitem', { name: 'Bid Search' }))
}

const bids = vi.hoisted(() => ({ listOpportunities: vi.fn(), setReview: vi.fn() }))
vi.mock('./bids/bidsApi', () => bids)

const OPP = {
  id: 7, project_id: 'caltrans:05-1K680', display_id: '05-1K6804', title: 'Construct maintenance station.',
  agency: 'Caltrans District 05', county: 'San Luis Obispo', cross_county: false, route: null,
  ad_state: 'advertised', status_text: 'Advertised',
  key_date: { kind: 'bids_open', date: '2026-11-18', text: '2026-11-18' },
  rebar: { pounds: null, short_tons: null, established: false, label: 'Rebar quantity not established', basis: 'no quantity published' },
  structural_concrete_cy: null, estimate_text: null, confidence: { tier: 'unknown', reasons: [] },
  priority: { label: 'High', points: 50, reasons: ['advertised now'] }, contractors: [],
  contractor_note: 'Not collected yet: check the plan-holder list on the official listing.',
  review: { status: 'new', updated_at: null }, updated_since_review: false, changes_since_review: [],
  official_url: 'https://cdotprod.service-now.com/cc?id=cc_advertisement_details&ad_id=05-1K6804&active=true',
  official_url_kind: 'advertisement', sources: [],
  location: null, distance_miles: null, within_radius: null,
  links: {
    official: { url: 'https://cdotprod.service-now.com/cc?id=cc_advertisement_details&ad_id=05-1K6804&active=true',
                kind: 'advertisement', label: 'official advertisement', is_project_page: true, platforms: [] },
    official_missing_reason: '', sources: [], documents: [],
  },
}

describe('Bid Search (top bar)', () => {
  beforeEach(() => {
    bids.listOpportunities.mockResolvedValue({
      opportunities: [OPP], counties: ['San Luis Obispo'],
      counts: { new: 1, reviewed: 0, interested: 0, not_interested: 0, all: 1, excluded: 0, location_unknown: 1 },
      origin: null, default_origin_zip: '93101', default_radius_miles: 60,
    })
    bids.setReview.mockResolvedValue(undefined)
  })

  it('opens from its icon beside Recent', async () => {
    await mountApp()
    expect(topbar().getByRole('button', { name: 'Front Desk' })).toBeTruthy()
    fireEvent.click(topbar().getByRole('button', { name: 'Bid Search' }))
    expect(await screen.findByRole('dialog', { name: 'Bid Search' })).toBeTruthy()
  })

  it('also lives in the account menu, opens the dashboard and saves a review', async () => {
    await mountApp()
    openBidSearch()
    const dialog = await screen.findByRole('dialog', { name: 'Bid Search' })
    expect(await within(dialog).findByText('Construct maintenance station.')).toBeTruthy()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Reviewed' }))
    await waitFor(() => expect(bids.setReview).toHaveBeenCalledWith(7, 'reviewed'))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('dialog', { name: 'Bid Search' })).toBeNull()
  })

  it('leaves Job History alone: separate records, Recent jobs still works', async () => {
    await mountApp()
    const before = api.listHistory.mock.calls.length
    openBidSearch()
    await screen.findByRole('dialog', { name: 'Bid Search' })
    expect(api.listHistory.mock.calls.length).toBe(before)          // no job-history traffic
    expect(screen.queryByRole('heading', { name: 'History' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    const items = openRecent()
    expect(items.map(i => i.textContent)).toEqual([
      expect.stringContaining('Project A'), expect.stringContaining('Project B'), '⋯ All history'])
  })

  it('stays available on phones, from the account menu', async () => {
    api.phone = true
    await mountApp()
    expect(topbar().queryByRole('button', { name: 'Bid Search' })).toBeNull()   // the one-row bar stays one row
    openBidSearch()
    expect(await screen.findByRole('dialog', { name: 'Bid Search' })).toBeTruthy()
    expect(topbar().getByRole('button', { name: /jobs and history/i })).toBeTruthy()   // phone Jobs untouched
  })
})

describe('CNSTRUCT mark (top bar)', () => {
  it('is the way home: one click opens the structure templates', async () => {
    await mountApp()
    expect(screen.queryByRole('navigation', { name: 'Structure selection' })).toBeNull()
    fireEvent.click(topbar().getByRole('button', { name: /back to the structure templates/i }))
    expect(await screen.findByRole('navigation', { name: 'Structure selection' })).toBeTruthy()
  })
})
