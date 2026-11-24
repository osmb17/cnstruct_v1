// @vitest-environment jsdom
//
// Leaving Front Desk while Markup is open (C3 fix round 1, R34): every exit
// (tool tab, logo, Takeoff jobs tray, Back) asks the open Markup view first and
// stays when it says no. The App harness is copied from App.bidSearch.test.tsx;
// Front Desk is a stub that registers a leave check, as an open MarkupView does.

import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { TOOL_NAMES } from './lib/toolNames'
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

vi.mock('./proApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./proApi')>()
  return {
    ...actual, proHealthOk: vi.fn(async () => true),   // Takeoff reachable: the jobs tray shows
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


// Front Desk with a Markup view open: registers its "may we leave?" check.
const fd = vi.hoisted(() => ({ answer: true, asked: 0 }))
vi.mock('./frontdesk/FrontDeskPanel', async () => {
  const { useEffect } = await import('react')
  const { setLeaveCheck } = await import('./frontdesk/markup/leaveGuard')
  return {
    default: function FrontDeskStub() {
      useEffect(() => setLeaveCheck(async () => { fd.asked++; return fd.answer }), [])
      return <div role="region" aria-label="Front Desk stub">Markup open</div>
    },
  }
})
// The recent-jobs menu behind the clock: one button per way it can leave Front Desk.
vi.mock('./components/RecentJobsMenu', () => ({
  default: ({ onOpenJob, onAllJobs, takeoff, barEntry }: {
    onOpenJob: (id: number) => void
    onAllJobs: () => void
    takeoff?: { onOpen: (id: string) => void }
    barEntry?: { onOpen: (id: string) => void }
  }) => (
    <div>
      <button type="button" onClick={() => onOpenJob(7)}>Open recent job</button>
      <button type="button" onClick={onAllJobs}>All jobs</button>
      {takeoff && <button type="button" onClick={() => takeoff.onOpen('job_1')}>Open Takeoff job</button>}
      {barEntry && <button type="button" onClick={() => barEntry.onOpen('fj_1')}>Open Bar Entry job</button>}
    </div>
  ),
}))
vi.mock('./freestyle/FreestyleBuilder', () => ({
  default: () => <div role="region" aria-label="Bar Entry stub" />,
}))

beforeEach(() => {
  window.history.replaceState({}, '', '/')
  window.history.pushState({}, '', '/?cnPanel=frontdesk')
  api.phone = false
  sessionStorage.clear()
  localStorage.clear()
  fd.answer = true
  fd.asked = 0
  api.listHistory.mockResolvedValue([])
  api.fetchTemplateSchema.mockResolvedValue(SCHEMA)
  api.generateBarlist.mockResolvedValue(RESULT)
  api.fetchDiagram.mockResolvedValue(VIEWS)
})

async function mountApp() {
  const { default: App } = await import('./App')
  render(<App />)
  await screen.findByRole('region', { name: 'Front Desk stub' })
}
const topbar = () => within(document.querySelector('header.topbar') as HTMLElement)
const frontDeskShown = () => screen.queryByRole('region', { name: 'Front Desk stub' }) !== null
const settle = () => act(async () => { for (let i = 0; i < 10; i++) await Promise.resolve() })

/** One exit: refused first (Front Desk stays, address unchanged, nothing
 *  else happened: `refused`), then allowed. */
async function exitIsGuarded(leave: () => void, refused: () => void = () => {}) {
  fd.answer = false
  leave()
  await settle()
  expect(fd.asked).toBe(1)
  expect(frontDeskShown()).toBe(true)
  expect(new URL(window.location.href).searchParams.get('cnPanel')).toBe('frontdesk')
  refused()
  fd.answer = true
  leave()
  await waitFor(() => expect(frontDeskShown()).toBe(false))
  expect(fd.asked).toBe(2)
}

describe('Leaving Front Desk with Markup open', () => {
  it('a tool tab asks first', async () => {
    await mountApp()
    await exitIsGuarded(() => fireEvent.click(topbar().getByRole('tab', { name: TOOL_NAMES.pro })))
  })

  it('the CNSTRUCT logo asks first', async () => {
    await mountApp()
    await exitIsGuarded(() => fireEvent.click(topbar().getByRole('button', { name: /back to the structure templates/ })))
  })

  it('a Takeoff job from the recent-jobs menu asks first', async () => {
    await mountApp()
    const open = await screen.findByRole('button', { name: 'Open Takeoff job' })
    await exitIsGuarded(() => fireEvent.click(open))
  })

  it('a saved job from the recent-jobs menu loads only after a yes', async () => {
    api.loadHistory.mockRejectedValue(new Error('gone'))   // a failing load leaves the screen as it was
    await mountApp()
    const open = screen.getByRole('button', { name: 'Open recent job' })
    await exitIsGuarded(() => fireEvent.click(open), () => expect(api.loadHistory).not.toHaveBeenCalled())
    await waitFor(() => expect(api.loadHistory).toHaveBeenCalledWith(7))
  })

  it('All jobs opens the history only after a yes', async () => {
    await mountApp()
    await settle()
    const before = api.listHistory.mock.calls.length
    const all = screen.getByRole('button', { name: 'All jobs' })
    await exitIsGuarded(() => fireEvent.click(all), () => expect(api.listHistory.mock.calls.length).toBe(before))
    await waitFor(() => expect(api.listHistory.mock.calls.length).toBeGreaterThan(before))
  })

  it('a Bar Entry job from the recent-jobs menu opens only after a yes', async () => {
    await mountApp()
    const open = screen.getByRole('button', { name: 'Open Bar Entry job' })
    const barEntryShown = () => screen.queryByRole('region', { name: 'Bar Entry stub' }) !== null
    await exitIsGuarded(() => fireEvent.click(open), () => expect(barEntryShown()).toBe(false))
    expect(barEntryShown()).toBe(true)
  })

  it('Back asks first, keeps Front Desk on a no, and leaves on a yes', async () => {
    await mountApp()
    fd.answer = false
    await act(async () => { window.history.back() })
    await waitFor(() => expect(fd.asked).toBe(1))
    await settle()
    expect(frontDeskShown()).toBe(true)
    expect(new URL(window.location.href).searchParams.get('cnPanel')).toBe('frontdesk')   // put back
    fd.answer = true
    await act(async () => { window.history.back() })
    await waitFor(() => expect(frontDeskShown()).toBe(false))
    expect(fd.asked).toBe(2)
    expect(new URL(window.location.href).searchParams.get('cnPanel')).toBeNull()
  })
})
