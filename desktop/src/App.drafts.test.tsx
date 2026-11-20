// @vitest-environment jsdom
//
// Phase 1E: Classic draft recovery. Engine and API are stubbed; drafts live in
// jsdom's localStorage, a "refresh" is an unmount + remount with the same
// sessionStorage, a browser restart also clears sessionStorage.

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
  source_run_id: 'run-src-1',
  source_input_revision: 'rev-1',
  engine_version: 'eng-1',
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
  getClassicEvidence: vi.fn(),
  fetchStandardTable: vi.fn(),
  saveRun: vi.fn(),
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
    fetchStandardTable: api.fetchStandardTable,
    fetchMascot: vi.fn(async () => null),
    fetchMe: vi.fn(async () => ({ is_admin: false })),
    fetchProfile: vi.fn(async () => actual.EMPTY_PROFILE),
    listHistory: api.listHistory,
    loadHistory: api.loadHistory,
    listOrders: vi.fn(async () => ({ orders: [], newCount: 0 })),
    listReviews: vi.fn(async () => []),
    saveRun: api.saveRun,
    getClassicEvidence: api.getClassicEvidence,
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
  // The API always returns Unit in job_info ('' when none was typed).
  job_info: { Project: project, 'Job #': jobNo, Detailer: 'D', Unit: '' },
})
const SAVED = [
  { id: 1, template: SCHEMA.name, project: 'Project A', job_number: '4521', detailer: 'D', unit: '',
    created_at: '2026-10-15 09:00', mark_count: 1, total_bars: 1, total_weight_lb: 1 },
  { id: 2, template: SCHEMA.name, project: 'Project B', job_number: '4522', detailer: 'D', unit: '',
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
  api.saveRun.mockResolvedValue(undefined)
  api.getClassicEvidence.mockResolvedValue({ id: 'run-src-1', kind: 'source', template: SCHEMA.name,
    inputs: {}, source_input_revision: 'rev-1', engine_version: 'eng-1' })
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  api.fetchStandardTable.mockResolvedValue(null)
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


import { act as act2 } from '@testing-library/react'
import { heartbeat, storageKeyFor, writeDraft, type ClassicDraft } from './lib/drafts'

const USER = 'layout-preview'
const stored = () => Object.keys(localStorage).filter(k => k.startsWith('cnstruct.draft.v1:'))
  .map(k => ({ k, d: JSON.parse(localStorage.getItem(k)!) as ClassicDraft }))
async function waitForDraft(pred: (d: ClassicDraft) => boolean) {
  await waitFor(() => expect(stored().some(s => pred(s.d))).toBe(true), { timeout: 3000 })
}
function leavePage() {
  act2(() => { window.dispatchEvent(new Event('pagehide')) })
  cleanup()
}
// Unfinished work is listed in the saved-jobs history (owner, 2026-11-20), not
// in a strip over the page: open the history, then read the list there.
const noStrip = () => expect(screen.queryByRole('region', { name: 'Unsaved drafts' })).toBeNull()
async function banner() {
  noStrip()
  const open = screen.queryByRole('region', { name: 'Not finished' })
  if (open) return open
  const phone = screen.queryByRole('button', { name: 'Jobs and history' })
  if (phone) fireEvent.click(phone)
  else {
    fireEvent.click(topbar().getByRole('button', { name: /recent/i }))
    fireEvent.click(await screen.findByRole('menuitem', { name: /All saved jobs/ }))
  }
  return screen.findByRole('region', { name: 'Not finished' })
}
async function generateNow() {
  fireEvent.click(screen.getByRole('button', { name: /generate detail/i }))
  await screen.findByRole('button', { name: /edit dimensions/i })
}
async function openSavedJob(name: string) {
  fireEvent.click(topbar().getByRole('button', { name: /recent/i }))
  fireEvent.click(await screen.findByRole('menuitem', { name: new RegExp(name) }))
}
function seed(over: Partial<ClassicDraft>) {
  const d: Omit<ClassicDraft, 'rev'> = { v: 1, user: USER, key: 'run-1', tab: 'old-tab', createdAt: 1, updatedAt: Date.now() - 60_000,
    baseRunId: 1, baseSavedAt: SAVED[0].created_at, baseline: null, template: SCHEMA.name,
    values: JOB('Project A', '4521', '7').inputs, job: { detailer: 'D', project: 'Project A', jobNo: '4521' },
    result: null, edited: false, reviewId: null, reviewing: false, review: null, ...over }
  const w = writeDraft(d, undefined)
  expect(w.ok).toBe(true)
}

describe('Classic draft recovery', () => {
  it('restores review corrections after a refresh, with the original engine run', async () => {
    await mountApp()
    await generateNow()
    fireEvent.click(screen.getByRole('button', { name: /review & correct/i }))
    fireEvent.change(screen.getByLabelText('qty for BM1'), { target: { value: '17' } })
    await waitForDraft(d => d.review?.changeCount === 1 && d.result?.source_run_id === 'run-src-1')
    const leave = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(leave)
    expect(leave.defaultPrevented).toBe(true)                 // leave-page warning
    const saves = api.saveRun.mock.calls.length
    leavePage()

    await mountApp()                                          // same tab after refresh
    const b = await banner()
    expect(b.textContent).toMatch(/Not finished/)
    expect(b.textContent).toMatch(/1 review change/)
    fireEvent.click(within(b).getByRole('button', { name: 'Open' }))
    await waitFor(() => expect((screen.getByLabelText('qty for BM1') as HTMLInputElement).value).toBe('17'))
    expect((document.querySelector('.ws-table') as HTMLElement).style.display).toBe('')   // back in review mode
    await waitFor(() => expect(document.querySelector('img.diagram-img')).toBeTruthy())   // drawing re-rendered
    await waitFor(() => expect(api.getClassicEvidence).toHaveBeenCalledWith('run-src-1'))
    await waitFor(() => expect(screen.queryByText(/Checking the restored barlist/)).toBeNull())
    expect(screen.queryByText(/approval and export are off/i)).toBeNull()   // run verified
    expect(api.saveRun.mock.calls.length).toBe(saves)          // restore never writes the saved job
    expect(screen.getByText(/Restored draft\. Nothing has been saved yet/)).toBeTruthy()
  })

  it('restores after the browser was closed and reopened (new tab)', async () => {
    await mountApp()
    fireEvent.change(screen.getByPlaceholderText('Project'), { target: { value: 'Night shift' } })
    await waitForDraft(d => d.job.project === 'Night shift')
    leavePage()
    sessionStorage.clear()                                    // browser restart
    await mountApp()
    fireEvent.click(within(await banner()).getByRole('button', { name: 'Open' }))
    await waitFor(() => expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Night shift'))
    const tab = sessionStorage.getItem('cnstruct.draftTab')
    expect(stored().map(s => s.d.tab)).toEqual([tab])          // adopted by this tab, original removed
  })

  it('offers the draft of a saved job when that job is reopened, without saving over it', async () => {
    await mountApp()
    await openSavedJob('Project A')
    await waitFor(() => expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Project A'))
    fireEvent.change(screen.getByPlaceholderText('Job #'), { target: { value: '4521-B' } })
    await waitForDraft(d => d.key === 'run-1' && d.job.jobNo === '4521-B')
    leavePage()
    await mountApp()
    await openSavedJob('Project A')
    const b = await banner()
    await waitFor(() => expect(b.textContent).toMatch(/Unsaved changes to this job/))
    const saves = api.saveRun.mock.calls.length
    fireEvent.click(within(b).getByRole('button', { name: 'Open' }))
    await waitFor(() => expect((screen.getByPlaceholderText('Job #') as HTMLInputElement).value).toBe('4521-B'))
    expect(api.saveRun.mock.calls.length).toBe(saves)
  })

  it('keeps unsaved changes as a draft when another saved job is opened, and asks before replacing', async () => {
    await mountApp()
    await openSavedJob('Project A')
    await waitFor(() => expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Project A'))
    fireEvent.change(screen.getByPlaceholderText('Job #'), { target: { value: 'A-rev' } })
    await openSavedJob('Project B')
    await waitFor(() => expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Project B'))
    await waitForDraft(d => d.key === 'run-1' && d.job.jobNo === 'A-rev')
    const b = await banner()
    await waitFor(() => expect(b.textContent).toMatch(/Project A/))
    // Now job B has unsaved work too: restoring A must ask first.
    fireEvent.change(screen.getByPlaceholderText('Job #'), { target: { value: 'B-rev' } })
    vi.mocked(window.confirm).mockReturnValueOnce(false)
    fireEvent.click(within(b).getByRole('button', { name: 'Open' }))
    expect(window.confirm).toHaveBeenCalled()
    expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Project B')
    await waitForDraft(d => d.key === 'run-2' && d.job.jobNo === 'B-rev')   // both kept
    expect(stored().some(s => s.d.key === 'run-1' && s.d.job.jobNo === 'A-rev')).toBe(true)
  })

  it('never takes over or overwrites a draft another open tab is editing', async () => {
    seed({ tab: 'other-tab', job: { detailer: 'D', project: 'Project A', jobNo: 'other' } })
    heartbeat(USER, 'other-tab')
    const before = localStorage.getItem(storageKeyFor(USER, 'run-1', 'other-tab'))
    await mountApp()
    const b = await banner()
    expect(b.textContent).toMatch(/1 draft is open in another tab/)
    expect(within(b).queryByRole('button', { name: 'Open' })).toBeNull()
    await openSavedJob('Project A')
    await waitFor(() => expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Project A'))
    fireEvent.change(screen.getByPlaceholderText('Job #'), { target: { value: 'mine' } })
    await waitForDraft(d => d.key === 'run-1' && d.job.jobNo === 'mine')
    expect(localStorage.getItem(storageKeyFor(USER, 'run-1', 'other-tab'))).toBe(before)
    expect(stored().filter(s => s.d.key === 'run-1')).toHaveLength(2)
  })

  it('warns, without blocking, when the draft cannot be stored', async () => {
    await mountApp()
    const real = Storage.prototype.setItem
    const spy = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(function (this: Storage, k: string, v: string) {
      if (k.startsWith('cnstruct.draft.v1:')) throw new DOMException('full', 'QuotaExceededError')
      return real.call(this, k, v)
    })
    fireEvent.change(screen.getByPlaceholderText('Project'), { target: { value: 'Too big' } })
    expect(await screen.findByText(/Unsaved work here is not protected/, undefined, { timeout: 3000 })).toBeTruthy()
    spy.mockRestore()
    fireEvent.change(screen.getByPlaceholderText('Project'), { target: { value: 'Fits now' } })
    await waitForDraft(d => d.job.project === 'Fits now')
    await waitFor(() => expect(screen.queryByText(/Unsaved work here is not protected/)).toBeNull())
  })

  it('drops expired drafts and keeps incompatible ones for download or discard', async () => {
    seed({ key: 'run-1', updatedAt: Date.now() - 15 * 24 * 3600_000 })
    localStorage.setItem(storageKeyFor(USER, 'run-2', 'old-tab'), JSON.stringify({ v: 9, user: USER, note: 'future' }))
    const urls: string[] = []
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => { urls.push('blob'); return 'blob:x' }, revokeObjectURL: () => {} }))
    await mountApp()
    const b = await banner()
    expect(b.textContent).toMatch(/can’t be opened/)
    expect(within(b).queryByRole('button', { name: 'Open' })).toBeNull()
    expect(stored().map(s => s.k)).toEqual([storageKeyFor(USER, 'run-2', 'old-tab')])   // expired one gone
    fireEvent.click(within(b).getByRole('button', { name: 'Download' }))
    expect(urls).toHaveLength(1)
    fireEvent.click(within(b).getByRole('button', { name: 'Discard' }))
    expect(stored()).toEqual([])
  })

  it.each([
    ['missing run', () => api.getClassicEvidence.mockRejectedValue(new (class extends Error { status = 404 })('gone')), /engine run no longer exists/],
    ['engine changed', () => api.generateBarlist.mockResolvedValue({ ...RESULT, engine_version: 'eng-2' }), /engine changed/],
  ])('keeps a draft with an invalid engine run for inspection (%s) and turns approval and export off', async (_label, arrange, why) => {
    const { ApiError } = await import('./api')
    seed({ key: 'new-x', baseRunId: null, baseSavedAt: null, result: { ...RESULT, source_run_id: 'run-old' }, edited: true })
    await mountApp()
    arrange()
    if (_label === 'missing run') api.getClassicEvidence.mockRejectedValue(new ApiError(404, 'Evidence not found'))
    fireEvent.click(within(await banner()).getByRole('button', { name: 'Open' }))
    expect(await screen.findByText(why, undefined, { timeout: 3000 })).toBeTruthy()
    expect((document.querySelector('.btn-export-main') as HTMLButtonElement).disabled).toBe(true)
    await waitForDraft(d => d.result?.source_run_id === 'run-old')             // still kept
  })

  it('opens unfinished work from the history while the Caltrans table picker is open', async () => {
    seed({ key: 'new-pick', baseRunId: null, baseSavedAt: null, job: { detailer: '', project: 'Picker job', jobNo: '' } })
    api.fetchStandardTable.mockResolvedValue({ template: SCHEMA.name, title: 'Caltrans D80 test table', note: '',
      axes: [{ key: 'span', label: 'Span', field: 'x_ext_ft', fmt: 'str' }], rows: [{ key: 'r1', label: 'Bars' }],
      columns: [{ span: 4, values: { r1: '#5' } }] })
    await mountApp()
    expect(await screen.findByRole('heading', { name: 'Caltrans D80 test table' })).toBeTruthy()   // picker open
    const b = await banner()
    expect(b.textContent).toMatch(/Picker job/)
    fireEvent.click(within(b).getByRole('button', { name: 'Open' }))
    await waitFor(() => expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Picker job'))
    expect(screen.queryByRole('heading', { name: 'Caltrans D80 test table' })).toBeNull()       // picker closed by restore
  })

  it('on a phone, loading the drawing views never scrolls the page, and unfinished work is in Jobs', async () => {
    api.phone = true
    seed({ key: 'new-phone', baseRunId: null, baseSavedAt: null, job: { detailer: '', project: 'Phone job', jobNo: '' } })
    api.fetchStandardTable.mockResolvedValue({ template: SCHEMA.name, title: 'Caltrans D80 test table', note: '',
      axes: [{ key: 'span', label: 'Span', field: 'x_ext_ft', fmt: 'str' }], rows: [{ key: 'r1', label: 'Bars' }],
      columns: [{ span: 4, values: { r1: '#5' } }] })
    api.fetchDiagram.mockResolvedValue([...VIEWS, { name: 'Isometric', image: PNG }])   // two views: the strip shows
    const pageScroll = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    await mountApp()
    await screen.findByRole('heading', { name: 'Caltrans D80 test table' })
    await waitFor(() => expect(document.querySelector('.m-view.is-active')).toBeTruthy())
    // The strip scrolls sideways itself; scrollIntoView (which also moves the
    // page to reach a strip below the fold) is never used for it.
    const intoView = vi.mocked(Element.prototype.scrollIntoView)
    expect(intoView.mock.contexts.some(el => (el as Element).classList?.contains('m-view'))).toBe(false)
    expect(pageScroll).not.toHaveBeenCalled()
    expect((await banner()).textContent).toMatch(/Phone job/)
  })
})

// Unit (export header / filename) is job metadata like Project and Job #: a
// change to it alone is unsaved work worth a draft, and it never touches the
// inputs that drive the engine.
describe('Unfinished work lives in history, not in a strip', () => {
  it('shows no strip over the page and lists never-saved work in the Recent menu', async () => {
    seed({ key: 'new-recent', baseRunId: null, baseSavedAt: null, job: { detailer: '', project: 'Started job', jobNo: '' } })
    await mountApp()
    await waitFor(() => expect(screen.getByPlaceholderText('Project')).toBeTruthy())
    noStrip()
    expect(screen.queryByText(/Started job/)).toBeNull()                 // nothing about it on the page itself
    fireEvent.click(topbar().getByRole('button', { name: /recent/i }))
    const item = await screen.findByRole('menuitem', { name: /Started job/ })
    expect(item.textContent).toMatch(/Not finished/)
    fireEvent.click(item)
    await waitFor(() => expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Started job'))
  })
})

describe('Classic draft recovery: Unit', () => {
  const unitBox = () => screen.getByPlaceholderText('Unit') as HTMLInputElement

  it('a Unit change alone is kept as a draft and comes back on restore', async () => {
    await mountApp()
    const gens = api.generateBarlist.mock.calls.length
    fireEvent.change(unitBox(), { target: { value: 'Unit 3' } })
    await waitForDraft(d => d.job.unit === 'Unit 3')
    expect(api.generateBarlist.mock.calls.length).toBe(gens)      // no engine run from metadata
    const d = stored().find(s => s.d.job.unit === 'Unit 3')!.d
    expect(d.values).toEqual(d.baseline!.values)                 // inputs unchanged
    leavePage()
    await mountApp()
    fireEvent.click(within(await banner()).getByRole('button', { name: 'Open' }))
    await waitFor(() => expect(unitBox().value).toBe('Unit 3'))
  })

  it('on a reopened saved job, typing a Unit is dirty and clearing it again is clean', async () => {
    await mountApp()
    await openSavedJob('Project A')
    await waitFor(() => expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Project A'))
    fireEvent.change(unitBox(), { target: { value: 'G2-1' } })
    await waitForDraft(d => d.key === 'run-1' && d.job.unit === 'G2-1')
    fireEvent.change(unitBox(), { target: { value: '' } })
    await waitFor(() => expect(stored().some(s => s.d.key === 'run-1')).toBe(false), { timeout: 3000 })
  })

  it('a saved job that already has a Unit reopens clean, and a Unit edit is dirty', async () => {
    api.loadHistory.mockImplementation(async (id: number) => {
      const j = id === 1 ? JOB('Project A', '4521', '7') : JOB('Project B', '4522', '9')
      return { ...j, job_info: { ...j.job_info, Unit: 'Unit 3' } }
    })
    await mountApp()
    await openSavedJob('Project A')
    await waitFor(() => expect(unitBox().value).toBe('Unit 3'))
    await new Promise(r => setTimeout(r, 400))
    expect(stored().some(s => s.d.key === 'run-1')).toBe(false)   // nothing unsaved
    fireEvent.change(unitBox(), { target: { value: 'Unit 4' } })
    await waitForDraft(d => d.key === 'run-1' && d.job.unit === 'Unit 4')
  })
})
