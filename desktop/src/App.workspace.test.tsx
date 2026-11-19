// @vitest-environment jsdom
//
// Classic detailing workspace: the setup → detailing transition, and the
// drawing ↔ barlist relationship the layout exists for. Everything the engine
// produces is stubbed at the API boundary — these tests are about the
// workspace, not about the bars.

import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { Bar, GenerateResult, TemplateSchema } from './types'
import type { DiagramView } from './api'
import { SPLIT_DEFAULT, SPLIT_STEP } from './lib/workspace'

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
  api.phone = false
  api.listHistory.mockResolvedValue([])
  sessionStorage.clear()
  localStorage.clear()
  api.fetchTemplateSchema.mockResolvedValue(SCHEMA)
  api.generateBarlist.mockResolvedValue(RESULT)
  api.fetchDiagram.mockResolvedValue(VIEWS)
})

// The structure trigger shows the loaded picker name; picking goes category → structure.
function currentStructure(scope: { getByRole: typeof screen.getByRole } = screen) {
  return scope.getByRole('button', { name: /^Structure type:/ }).getAttribute('data-template')
}
function pickStructure(category: string, structure: string) {
  fireEvent.click(screen.getByRole('button', { name: /^Structure type:/ }))
  const menu = within(screen.getByRole('navigation', { name: 'Structure selection' }))
  fireEvent.click(menu.getByRole('button', { name: category }))
  fireEvent.click(menu.getByRole('button', { name: structure }))
}

describe('mode switches preserve mounted workspaces', () => {
  it.each([
    ['PRO', false], ['CUT', false], ['PRO', true], ['CUT', true],
  ] as const)('keeps Classic corrections, notes and geometry through %s (phone=%s)', async (destination, phone) => {
    api.phone = phone
    const calls = await import('./api')
    const pro = await import('./proApi')
    await mountApp()
    fireEvent.change(screen.getByLabelText('X -- Exterior Width (ft)'), { target: { value: `6'-3"` } })
    fireEvent.change(screen.getByPlaceholderText('Project'), { target: { value: 'Bridge' } })
    fireEvent.change(screen.getByPlaceholderText('Job #'), { target: { value: '42' } })
    await generate()
    if (!phone) fireEvent.click(screen.getByRole('button', { name: /next view: isometric/i }))
    fireEvent.click(screen.getByRole('button', { name: /review & correct/i }))
    let qty = screen.getByLabelText('qty for BM1') as HTMLInputElement
    fireEvent.change(qty, { target: { value: '27' } })
    qty = screen.getByLabelText('qty for BM1') as HTMLInputElement
    fireEvent.click(screen.getByRole('button', { name: 'Review changes' }))
    fireEvent.change(screen.getByLabelText('Note about these changes'), { target: { value: 'Check plan note 5' } })
    fireEvent.click(screen.getByLabelText('Note for BM1'))
    const note = screen.getByPlaceholderText('Why did BM1 need changing? (optional)') as HTMLTextAreaElement
    fireEvent.change(note, { target: { value: 'Unconfirmed quantity' } })
    await waitFor(() => expect(calls.saveRun).toHaveBeenCalledTimes(1))
    fireEvent.click(screen.getByRole('tab', { name: destination }))
    expect(qty.closest('[hidden]')).toBeTruthy()
    expect(screen.queryByRole('button', { name: /exit review/i })).toBeNull()
    fireEvent.click(screen.getByRole('tab', { name: 'Caltrans Structures' }))
    expect(screen.getByLabelText('qty for BM1')).toBe(qty)
    expect(qty.value).toBe('27')
    expect(note.value).toBe('Unconfirmed quantity')
    expect((screen.getByLabelText('Note about these changes') as HTMLTextAreaElement).value).toBe('Check plan note 5')
    expect((screen.getByLabelText('X -- Exterior Width (ft)') as HTMLInputElement).value).toBe(`6'-3"`)
    expect(currentStructure(screen)).toBe(SCHEMA.name)
    expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Bridge')
    expect((screen.getByPlaceholderText('Job #') as HTMLInputElement).value).toBe('42')
    if (!phone) expect(document.querySelector('.diagram-view-name')!.textContent).toBe('Isometric')
    expect(api.generateBarlist).toHaveBeenCalledTimes(1)
    expect(calls.saveRun).toHaveBeenCalledTimes(1)
    for (const fn of [calls.approveRun, calls.saveReview, calls.assistantChat, calls.assistantExplain,
      calls.assistantExplainStream, calls.assistantProChat, pro.uploadProJob, pro.extractProJob]) expect(fn).not.toHaveBeenCalled()
  })

  it('keeps Classic table selection and an open bend detail', async () => {
    await mountApp()
    await generate()
    fireEvent.click(markRow('600'))
    const table = document.querySelector('table.barlist')
    fireEvent.click(screen.getByRole('tab', { name: 'PRO' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Caltrans Structures' }))
    expect(document.querySelector('table.barlist')).toBe(table)
    expect(markRow('600').classList.contains('row-selected')).toBe(true)
    expect(within(markRow('600')).getByTitle('Hide bend detail')).toBeTruthy()
  })

  it('preserves a partially selected standard table without applying its dimensions', async () => {
    const calls = await import('./api')
    vi.mocked(calls.fetchStandardTable).mockResolvedValueOnce({
      template: SCHEMA.name, title: 'Standard dimensions', note: '', rows: [],
      axes: [
        { key: 'x', label: 'Width', field: 'x_ext_ft', fmt: 'str' },
        { key: 'y', label: 'Depth', field: 'y_ext_ft', fmt: 'str' },
      ], columns: [{ x: '6', y: '7', values: {} }],
    })
    await mountApp()
    const cell = document.querySelector('.pick-cell')!
    fireEvent.click(cell)
    expect(cell.classList.contains('sel')).toBe(true)
    for (const mode of ['PRO', 'Caltrans Structures', 'CUT', 'Caltrans Structures']) fireEvent.click(screen.getByRole('tab', { name: mode }))
    expect(document.querySelector('.pick-cell')).toBe(cell)
    expect(cell.classList.contains('sel')).toBe(true)
    expect((screen.getByRole('button', { name: 'Use these dimensions' }) as HTMLButtonElement).disabled).toBe(true)
    expect((screen.getByLabelText('X -- Exterior Width (ft)') as HTMLInputElement).value).toBe(`5'-6"`)
    expect(api.generateBarlist).not.toHaveBeenCalled()
  })

  it('keeps a seeded PRO job and its unsaved row edit without reopening or extracting', async () => {
    const pro = await import('./proApi')
    vi.mocked(pro.listProMarkups).mockResolvedValueOnce([
      { id: 'note-1', page: 1, type: 'note', geometry: { x: 50, y: 50 }, source: 'user', metadata: { text: 'Check anchorage' } },
    ])
    vi.mocked(pro.getProCalibrations).mockResolvedValueOnce({
      1: { inches_per_page_px: 0.5, ref_page_px: 100, ref_inches: 50 },
    })
    window.history.replaceState({}, '', '/?job=PRO-JOB')
    try {
      await mountApp()
      expect(pro.getProJob).not.toHaveBeenCalled()
      fireEvent.click(screen.getByRole('tab', { name: 'PRO' }))
      const mark = await screen.findByText('PRO-1', { selector: 'td span, td' })
      fireEvent.click(mark.closest('tr')!)
      fireEvent.click(await screen.findByRole('button', { name: 'Edit' }))
      const qty = screen.getByLabelText('Qty') as HTMLInputElement
      fireEvent.change(qty, { target: { value: '31' } })
      fireEvent.change(screen.getByLabelText('Explanation (optional)'), { target: { value: 'Pending review' } })
      const viewer = document.querySelector('.pro-view')
      await screen.findByText('Check anchorage')
      const scale = viewer!.querySelector('.plan-cal.ok')!
      expect(scale.getAttribute('title')).toContain('over 100 page px')
      fireEvent.click(screen.getByRole('tab', { name: 'Caltrans Structures' }))
      expect(qty.closest('[hidden]')).toBeTruthy()
      fireEvent.click(screen.getByRole('tab', { name: 'PRO' }))
      expect(document.querySelector('.pro-view')).toBe(viewer)
      expect(screen.getByLabelText('Qty')).toBe(qty)
      expect(qty.value).toBe('31')
      expect((screen.getByLabelText('Explanation (optional)') as HTMLTextAreaElement).value).toBe('Pending review')
      expect(screen.getByText('Check anchorage')).toBeTruthy()
      expect(viewer!.querySelector('.plan-cal.ok')).toBe(scale)
      expect(scale.getAttribute('title')).toContain('over 100 page px')
      expect(pro.getProJob).toHaveBeenCalledTimes(1)
      expect(pro.getProJob).toHaveBeenCalledWith('PRO-JOB')
      expect(pro.loadProRowsWithReview).toHaveBeenCalledTimes(1)
      expect(pro.listProMarkups).toHaveBeenCalledTimes(1)
      expect(pro.getProCalibrations).toHaveBeenCalledTimes(1)
      for (const fn of [pro.uploadProJob, pro.extractProJob, pro.overrideProRow, pro.reviewProRow]) expect(fn).not.toHaveBeenCalled()
    } finally {
      window.history.replaceState({}, '', '/')
    }
  })

  it('keeps an in-flight Classic generation in Classic while PRO is active', async () => {
    await mountApp()
    const late = deferred<GenerateResult>()
    api.generateBarlist.mockReturnValueOnce(late.promise)
    fireEvent.click(screen.getByRole('button', { name: /generate detail/i }))
    fireEvent.click(screen.getByRole('tab', { name: 'PRO' }))
    await act(async () => late.resolve(RESULT))
    expect(screen.getByRole('tab', { name: 'PRO' }).getAttribute('aria-selected')).toBe('true')
    expect(document.querySelector('table.barlist')!.closest('[hidden]')).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Caltrans Structures' }))
    expect(markRow('BM1')).toBeTruthy()
    expect(api.generateBarlist).toHaveBeenCalledTimes(1)
  })

  it('lets an already requested PRO job finish in PRO while Classic remains active', async () => {
    const pro = await import('./proApi')
    const late = deferred<Awaited<ReturnType<typeof pro.getProJob>>>()
    vi.mocked(pro.getProJob).mockReturnValueOnce(late.promise)
    window.history.replaceState({}, '', '/?job=PENDING')
    try {
      await mountApp()
      fireEvent.click(screen.getByRole('tab', { name: 'PRO' }))
      await waitFor(() => expect(pro.getProJob).toHaveBeenCalledWith('PENDING'))
      fireEvent.click(screen.getByRole('tab', { name: 'Caltrans Structures' }))
      fireEvent.change(screen.getByPlaceholderText('Project'), { target: { value: 'Still Classic' } })
      await act(async () => late.resolve({ job_id: 'PENDING', status: 'completed', page_count: 1 }))
      await waitFor(() => expect(pro.loadProRowsWithReview).toHaveBeenCalledWith('PENDING'))
      expect(screen.getByRole('tab', { name: 'Caltrans Structures' }).getAttribute('aria-selected')).toBe('true')
      expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Still Classic')
      fireEvent.click(screen.getByRole('tab', { name: 'PRO' }))
      expect(await screen.findByText('PRO-1', { selector: 'td span, td' })).toBeTruthy()
      expect(pro.getProJob).toHaveBeenCalledTimes(1)
      expect(pro.extractProJob).not.toHaveBeenCalled()
    } finally {
      window.history.replaceState({}, '', '/')
    }
  })

  it('does not replay a previous Ask Ray request on return to Classic', async () => {
    const calls = await import('./api')
    await mountApp()
    await generate()
    fireEvent.click(within(markRow('BM1')).getByTitle('Ask Ray how this bar was derived'))
    await waitFor(() => expect(calls.assistantChat).toHaveBeenCalledTimes(1))
    for (const mode of ['PRO', 'Caltrans Structures', 'CUT', 'Caltrans Structures']) fireEvent.click(screen.getByRole('tab', { name: mode }))
    expect(calls.assistantChat).toHaveBeenCalledTimes(1)
    expect(api.generateBarlist).toHaveBeenCalledTimes(1)
  })

  it('keeps Cut tags and its computed plan through other modes', async () => {
    const calls = await import('./api')
    vi.mocked(calls.fetchCutPlanFromTags).mockResolvedValueOnce({
      stock_len_ft: 60, stock_len: `60'-0"`, kerf_in: 0, total_weight_lb: 1, scrap_weight_lb: 0,
      remnant_weight_lb: 0, remnant_min_in: 12, total_bars: 3, total_loads: 3, sizes: [], notes: [],
    })
    await mountApp()
    fireEvent.click(screen.getByRole('tab', { name: 'CUT' }))
    const tag = screen.getByLabelText('Tag or mark, row 1') as HTMLInputElement
    fireEvent.change(tag, { target: { value: 'CUT-1' } })
    fireEvent.change(screen.getByLabelText('Cut length, row 1'), { target: { value: '4-0' } })
    fireEvent.change(screen.getByLabelText('Quantity, row 1'), { target: { value: '3' } })
    fireEvent.click(screen.getByRole('button', { name: 'Build cut plan' }))
    await waitFor(() => expect(document.querySelector('.cutplan')).toBeTruthy())
    const output = document.querySelector('.cutplan')
    for (const mode of ['Caltrans Structures', 'PRO', 'CUT']) fireEvent.click(screen.getByRole('tab', { name: mode }))
    expect(screen.getByLabelText('Tag or mark, row 1')).toBe(tag)
    expect(tag.value).toBe('CUT-1')
    expect(document.querySelector('.cutplan')).toBe(output)
    expect(calls.fetchCutPlanFromTags).toHaveBeenCalledTimes(1)
    expect(api.generateBarlist).not.toHaveBeenCalled()
  })
})

async function traverseHistory(direction: 'back' | 'forward') {
  await act(async () => {
    await new Promise<void>(resolve => {
      window.addEventListener('popstate', () => resolve(), { once: true })
      window.history[direction]()
    })
  })
}

const G_REGISTRY = ['G2 Expanded Inlet', 'G Inlet', 'G2 Inlet', 'G2 Inlet Top', 'G2 Expanded Inlet Top', 'Straight Headwall']
const activeClassic = () => within(document.querySelector('.layout') as HTMLElement)
const structureFolders = () => within(screen.getByRole('navigation', { name: 'Structure selection' }))
function openG2Folder() {
  fireEvent.click(screen.getByRole('button', { name: /^Structure type:/ }))
  fireEvent.click(structureFolders().getByRole('button', { name: 'G Inlets' }))
  fireEvent.click(structureFolders().getByRole('button', { name: 'G2 Inlet' }))
}

describe('G Inlet folder navigation', () => {
  it.each([false, true])('browses menu levels without history entries or touching a Classic draft (phone=%s)', async phone => {
    api.phone = phone
    const calls = await import('./api')
    const pro = await import('./proApi')
    vi.mocked(calls.fetchTemplatesReady).mockResolvedValueOnce(G_REGISTRY)
    await mountApp()
    fireEvent.change(screen.getByLabelText('X -- Exterior Width (ft)'), { target: { value: '6-3' } })
    await generate()
    fireEvent.click(screen.getByRole('button', { name: 'Edit dimensions' }))
    fireEvent.click(screen.getByRole('button', { name: 'Review & correct' }))
    fireEvent.change(screen.getByLabelText('qty for BM1'), { target: { value: '27' } })
    fireEvent.click(screen.getByRole('button', { name: 'Review changes' }))
    fireEvent.change(screen.getByLabelText('Note about these changes'), { target: { value: 'Still unconfirmed' } })
    const qty = screen.getByLabelText('qty for BM1')
    await waitFor(() => expect(calls.saveRun).toHaveBeenCalledTimes(1))
    const push = vi.spyOn(window.history, 'pushState')
    const entries = window.history.length
    openG2Folder()
    expect(currentStructure()).toBe(SCHEMA.name)
    expect(screen.getByLabelText('qty for BM1')).toBe(qty)
    expect(api.fetchTemplateSchema).toHaveBeenCalledTimes(1)
    // Re-picking the loaded structure just closes the menu.
    fireEvent.click(structureFolders().getByRole('button', { name: 'G2 Expanded' }))
    expect(screen.queryByRole('navigation', { name: 'Structure selection' })).toBeNull()
    expect(new URLSearchParams(window.location.search).has('cnSelect')).toBe(false)
    expect(push).not.toHaveBeenCalled()
    expect(window.history.length).toBe(entries)
    push.mockRestore()
    expect(screen.getByLabelText('qty for BM1')).toBe(qty)
    expect((qty as HTMLInputElement).value).toBe('27')
    expect((screen.getByLabelText('Note about these changes') as HTMLInputElement).value).toBe('Still unconfirmed')
    expect((screen.getByLabelText('X -- Exterior Width (ft)') as HTMLInputElement).value).toBe('6-3')
    expect(api.generateBarlist).toHaveBeenCalledTimes(1)
    expect(calls.saveRun).toHaveBeenCalledTimes(1)
    for (const fn of [calls.approveRun, calls.saveReview, calls.assistantChat, calls.assistantProChat,
      calls.assistantExplain, calls.assistantExplainStream, pro.uploadProJob, pro.extractProJob]) expect(fn).not.toHaveBeenCalled()
  })

  it.each([false, true])('retains visited G2 variants; one Back returns to the previous structure (phone=%s)', async phone => {
    api.phone = phone
    const calls = await import('./api')
    vi.mocked(calls.fetchTemplatesReady).mockResolvedValueOnce(G_REGISTRY)
    api.fetchTemplateSchema.mockImplementation(async name => name === 'G2 Inlet Top'
      ? { ...SCHEMA, name, inputs: [{ ...SCHEMA.inputs[0], name: 'x_dim_ft' }] } : SCHEMA)
    await mountApp()
    fireEvent.change(screen.getByLabelText('X -- Exterior Width (ft)'), { target: { value: '6-3' } })
    await generate()
    fireEvent.click(screen.getByRole('button', { name: 'Edit dimensions' }))
    fireEvent.click(screen.getByRole('button', { name: 'Review & correct' }))
    fireEvent.change(screen.getByLabelText('qty for BM1'), { target: { value: '28' } })
    const qty = screen.getByLabelText('qty for BM1')
    openG2Folder()
    fireEvent.click(structureFolders().getByRole('button', { name: 'G2 Top' }))
    await waitFor(() => expect((activeClassic().getByLabelText('X -- Exterior Width (ft)') as HTMLInputElement).value).toBe(`5'-6"`))
    fireEvent.change(activeClassic().getByLabelText('X -- Exterior Width (ft)'), { target: { value: '9-0' } })
    await traverseHistory('back')
    expect(currentStructure(activeClassic())).toBe(SCHEMA.name)
    expect(screen.queryByRole('navigation', { name: 'Structure selection' })).toBeNull()
    expect(activeClassic().getByLabelText('qty for BM1')).toBe(qty)
    expect((qty as HTMLInputElement).value).toBe('28')
    expect((activeClassic().getByLabelText('X -- Exterior Width (ft)') as HTMLInputElement).value).toBe('6-3')
    openG2Folder()
    fireEvent.click(structureFolders().getByRole('button', { name: 'G2 Top' }))
    expect((activeClassic().getByLabelText('X -- Exterior Width (ft)') as HTMLInputElement).value).toBe('9-0')
    expect(api.fetchTemplateSchema).toHaveBeenCalledTimes(2)
    expect(api.generateBarlist).toHaveBeenCalledTimes(1)
  })

  it('walks Classic > G Inlets > G2 > G2 Top with one history entry and reverses it in one Back', async () => {
    const calls = await import('./api')
    const pro = await import('./proApi')
    vi.mocked(calls.fetchTemplatesReady).mockResolvedValueOnce(G_REGISTRY)
    await mountApp()
    fireEvent.change(screen.getByLabelText('X -- Exterior Width (ft)'), { target: { value: '6-3' } })
    await generate()
    const generated = api.generateBarlist.mock.calls.length
    const saved = vi.mocked(calls.saveRun).mock.calls.length
    const route = () => Object.fromEntries(new URLSearchParams(window.location.search))
    const push = vi.spyOn(window.history, 'pushState')
    const entries = window.history.length
    // Menu levels replace the current entry (deep links still work).
    fireEvent.click(screen.getByRole('button', { name: /^Structure type:/ }))
    expect(route()).toMatchObject({ cnSelect: '1' })
    fireEvent.click(structureFolders().getByRole('button', { name: 'G Inlets' }))
    expect(route()).toMatchObject({ cnSelect: '1', cnFamily: 'G Inlets' })
    fireEvent.click(structureFolders().getByRole('button', { name: 'G2 Inlet' }))
    expect(route()).toMatchObject({ cnFamily: 'G Inlets', cnType: 'G2' })
    fireEvent.click(structureFolders().getByRole('button', { name: 'Back to G Inlets' }))
    fireEvent.click(structureFolders().getByRole('button', { name: 'G2 Inlet' }))
    expect(push).not.toHaveBeenCalled()
    expect(window.history.length).toBe(entries)
    // Picking a different structure is the one meaningful entry.
    fireEvent.click(structureFolders().getByRole('button', { name: 'G2 Top' }))
    await waitFor(() => expect(currentStructure(activeClassic())).toBe('G2 Inlet Top'))
    expect(push).toHaveBeenCalledTimes(1)
    expect(window.history.length).toBe(entries + 1)
    expect(route()).toMatchObject({ cnMode: 'classic', cnTemplate: 'G2 Inlet Top' })
    expect(route().cnSelect).toBeUndefined()

    // One Back: the previous structure, menu closed, input and result intact.
    await traverseHistory('back')
    expect(route()).toMatchObject({ cnTemplate: SCHEMA.name })
    expect(route().cnSelect).toBeUndefined()
    expect(screen.queryByRole('navigation', { name: 'Structure selection' })).toBeNull()
    expect(currentStructure(activeClassic())).toBe(SCHEMA.name)
    fireEvent.click(activeClassic().getByRole('button', { name: 'Edit dimensions' }))
    expect((activeClassic().getByLabelText('X -- Exterior Width (ft)') as HTMLInputElement).value).toBe('6-3')
    // One Forward: back on G2 Inlet Top.
    await traverseHistory('forward')
    expect(currentStructure(activeClassic())).toBe('G2 Inlet Top')
    expect(screen.queryByRole('navigation', { name: 'Structure selection' })).toBeNull()
    push.mockRestore()

    expect(api.generateBarlist).toHaveBeenCalledTimes(generated)
    expect(calls.saveRun).toHaveBeenCalledTimes(saved)
    for (const fn of [calls.approveRun, calls.saveReview, calls.assistantChat, calls.assistantProChat,
      calls.assistantExplain, calls.assistantExplainStream, pro.uploadProJob, pro.extractProJob]) expect(fn).not.toHaveBeenCalled()
  })

  it.each(['G Inlet', 'G4 Inlet'])('reopens a saved %s job through the existing alias/restore path', async template => {
    const calls = await import('./api')
    vi.mocked(calls.fetchTemplatesReady).mockResolvedValueOnce(G_REGISTRY)
    api.listHistory.mockResolvedValue([{ id: 9, template, project: 'Legacy', created_at: '2026-10-15', total_bars: 1, total_weight_lb: 1 }])
    const inputs = { x_ext_ft: '7', inlet_type: 'G4' }
    api.loadHistory.mockResolvedValue({ template, inputs, job_info: { Project: 'Legacy' } })
    await mountApp()
    openG2Folder()
    await openSavedJob('Legacy')
    await waitFor(() => expect(currentStructure(activeClassic())).toBe('G4 Inlet'))
    expect(screen.queryByRole('navigation', { name: 'Structure selection' })).toBeNull()
    await waitFor(() => expect(api.generateBarlist).toHaveBeenCalledWith(template, inputs))
    expect((activeClassic().getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Legacy')
  })

  it('restores a folder deep link without inventing history parents', async () => {
    const calls = await import('./api')
    vi.mocked(calls.fetchTemplatesReady).mockResolvedValueOnce(G_REGISTRY)
    window.history.replaceState({}, '', '/?cnMode=classic&cnTemplate=G2+Expanded+Inlet&cnSelect=1&cnFamily=G+Inlets&cnType=G2&job=keep')
    const push = vi.spyOn(window.history, 'pushState')
    await mountApp()
    expect(structureFolders().getByRole('button', { name: 'G2 Top' })).toBeTruthy()
    expect(new URLSearchParams(window.location.search).get('job')).toBe('keep')
    expect(api.generateBarlist).not.toHaveBeenCalled()
    expect(push).not.toHaveBeenCalled()
    // Picking from the deep-linked menu: one entry, and Back lands on the
    // previous structure with the menu closed.
    fireEvent.click(structureFolders().getByRole('button', { name: 'G2 Top' }))
    await waitFor(() => expect(currentStructure(activeClassic())).toBe('G2 Inlet Top'))
    expect(push).toHaveBeenCalledTimes(1)
    await traverseHistory('back')
    expect(currentStructure(activeClassic())).toBe('G2 Expanded Inlet')
    expect(screen.queryByRole('navigation', { name: 'Structure selection' })).toBeNull()
    expect(new URLSearchParams(window.location.search).get('job')).toBe('keep')
    push.mockRestore()
  })
})

describe('native browser navigation', () => {
  it.each([['PRO', false], ['CUT', false], ['PRO', true], ['CUT', true]] as const)(
    'restores Classic drafts through Back/Forward from %s (phone=%s)', async (destination, phone) => {
      api.phone = phone
      const calls = await import('./api')
      const pro = await import('./proApi')
      await mountApp()
      fireEvent.change(screen.getByLabelText('X -- Exterior Width (ft)'), { target: { value: '6-3' } })
      await generate()
      fireEvent.click(screen.getByRole('button', { name: 'Review & correct' }))
      fireEvent.change(screen.getByLabelText('qty for BM1'), { target: { value: '29' } })
      fireEvent.click(screen.getByRole('button', { name: 'Review changes' }))
      fireEvent.change(screen.getByLabelText('Note about these changes'), { target: { value: 'Draft note' } })
      const review = screen.getByLabelText('qty for BM1')
      await waitFor(() => expect(calls.saveRun).toHaveBeenCalledTimes(1))
      const push = vi.spyOn(window.history, 'pushState')
      fireEvent.click(screen.getByRole('tab', { name: destination }))
      await traverseHistory('back')
      expect(screen.getByRole('tab', { name: 'Caltrans Structures' }).getAttribute('aria-selected')).toBe('true')
      expect(screen.getByLabelText('qty for BM1')).toBe(review)
      expect((review as HTMLInputElement).value).toBe('29')
      expect((screen.getByLabelText('Note about these changes') as HTMLInputElement).value).toBe('Draft note')
      expect((screen.getByLabelText('X -- Exterior Width (ft)') as HTMLInputElement).value).toBe('6-3')
      await traverseHistory('forward')
      expect(screen.getByRole('tab', { name: destination }).getAttribute('aria-selected')).toBe('true')
      expect(push).toHaveBeenCalledTimes(1)
      push.mockRestore()
      expect(api.generateBarlist).toHaveBeenCalledTimes(1)
      expect(calls.saveRun).toHaveBeenCalledTimes(1)
      for (const fn of [calls.approveRun, calls.saveReview, calls.assistantChat, calls.assistantProChat,
        pro.uploadProJob, pro.extractProJob]) expect(fn).not.toHaveBeenCalled()
    },
  )

  it('retains distinct Classic template workspaces including mounted review drafts', async () => {
    const calls = await import('./api')
    api.fetchTemplateSchema.mockImplementation(async name => name === 'Straight Headwall' ? {
      name, version: '1', inputs: [{ ...SCHEMA.inputs[2], name: 'pipe_dia_in', label: 'Pipe diameter (in)', default: 24 }],
    } : SCHEMA)
    await mountApp()
    fireEvent.change(screen.getByPlaceholderText('Project'), { target: { value: 'Original project' } })
    await generate()
    fireEvent.click(screen.getByRole('button', { name: 'Review & correct' }))
    fireEvent.change(screen.getByLabelText('qty for BM1'), { target: { value: '33' } })
    const review = screen.getByLabelText('qty for BM1')
    const push = vi.spyOn(window.history, 'pushState')
    pickStructure('Headwalls & Walls', 'Straight Headwall')
    const active = () => within(document.querySelector('.layout') as HTMLElement)
    await waitFor(() => expect(api.fetchTemplateSchema).toHaveBeenCalledWith('Straight Headwall'))
    await waitFor(() => expect((active().getByLabelText('Pipe diameter (in)') as HTMLInputElement).value).toBe('24'))
    fireEvent.change(active().getByLabelText('Pipe diameter (in)'), { target: { value: '36' } })
    fireEvent.change(active().getByPlaceholderText('Project'), { target: { value: 'Other project' } })
    await traverseHistory('back')
    expect(currentStructure(active())).toBe(SCHEMA.name)
    expect(active().getByLabelText('qty for BM1')).toBe(review)
    expect((review as HTMLInputElement).value).toBe('33')
    expect((active().getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Original project')
    await traverseHistory('forward')
    expect(currentStructure(active())).toBe('Straight Headwall')
    expect((active().getByLabelText('Pipe diameter (in)') as HTMLInputElement).value).toBe('36')
    expect((active().getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Other project')
    expect(api.generateBarlist).toHaveBeenCalledTimes(1)
    expect(api.fetchTemplateSchema).toHaveBeenCalledTimes(2)
    expect(calls.approveRun).not.toHaveBeenCalled()
    expect(push).toHaveBeenCalledTimes(1)
    push.mockRestore()
  })

  it('finding a structure by sheet mid-fill keeps the half-filled form (fix 93a0458)', async () => {
    const calls = await import('./api')
    vi.mocked(calls.fetchTemplateIndex).mockResolvedValueOnce([
      { name: 'Straight Headwall', plans: ['D89A', 'D89B'], terms: ['headwall'] },
    ])
    api.fetchTemplateSchema.mockImplementation(async name => name === 'Straight Headwall' ? {
      name, version: '1', inputs: [{ ...SCHEMA.inputs[2], name: 'pipe_dia_in', label: 'Pipe diameter (in)', default: 24 }],
    } : SCHEMA)
    await mountApp()
    fireEvent.change(screen.getByLabelText('X -- Exterior Width (ft)'), { target: { value: `6'-3"` } })
    fireEvent.change(screen.getByPlaceholderText('Project'), { target: { value: 'Half filled' } })
    const search = screen.getByRole('searchbox', { name: /find structure/i })
    fireEvent.change(search, { target: { value: 'd89a' } })
    fireEvent.keyDown(search, { key: 'Enter' })
    const active = () => within(document.querySelector('.layout') as HTMLElement)
    await waitFor(() => expect(currentStructure(active())).toBe('Straight Headwall'))
    await waitFor(() => expect(active().getByLabelText('Pipe diameter (in)')).toBeTruthy())
    await traverseHistory('back')
    expect(currentStructure(active())).toBe(SCHEMA.name)
    expect((active().getByLabelText('X -- Exterior Width (ft)') as HTMLInputElement).value).toBe(`6'-3"`)
    expect((active().getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Half filled')
    expect((active().getByRole('searchbox', { name: /find structure/i }) as HTMLInputElement).value).toBe('')  // no stale search on return
    expect(api.generateBarlist).not.toHaveBeenCalled()
  })

  it('lists a half-filled structure of this job as unsaved and switches back to it', async () => {
    api.fetchTemplateSchema.mockImplementation(async name => name === 'Straight Headwall' ? {
      name, version: '1', inputs: [{ ...SCHEMA.inputs[2], name: 'pipe_dia_in', label: 'Pipe diameter (in)', default: 24 }],
    } : SCHEMA)
    await mountApp()
    fireEvent.change(screen.getByPlaceholderText('Project'), { target: { value: 'Bridge' } })
    fireEvent.change(screen.getByPlaceholderText('Job #'), { target: { value: '42' } })
    fireEvent.change(screen.getByLabelText('X -- Exterior Width (ft)'), { target: { value: `6'-3"` } })
    pickStructure('Headwalls & Walls', 'Straight Headwall')
    const active = () => within(document.querySelector('.layout') as HTMLElement)
    await waitFor(() => expect(active().getByLabelText('Pipe diameter (in)')).toBeTruthy())
    expect((active().getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Bridge')   // same job carries over
    const unsaved = within(await active().findByRole('list', { name: 'Unsaved work in this job' }))
    expect(unsaved.getByText(SCHEMA.name, { exact: false }).textContent).toMatch(/not generated yet/)
    fireEvent.click(unsaved.getByRole('button', { name: `Switch to unsaved ${SCHEMA.name}` }))
    await waitFor(() => expect(currentStructure(active())).toBe(SCHEMA.name))
    expect((active().getByLabelText('X -- Exterior Width (ft)') as HTMLInputElement).value).toBe(`6'-3"`)
    expect(api.generateBarlist).not.toHaveBeenCalled()
  })

  it('keeps the job on screen once the form folds, and opens the job panel from it', async () => {
    await mountApp()
    fireEvent.change(screen.getByPlaceholderText('Project'), { target: { value: 'Bridge' } })
    fireEvent.change(screen.getByPlaceholderText('Job #'), { target: { value: '42' } })
    await generate()
    const jobLine = screen.getByRole('button', { name: 'Job Bridge, 42: show its structures' })
    expect(jobLine.textContent).toBe('Bridge · Job 42')
    expect(screen.getByRole('button', { name: /edit dimensions/i }).getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(jobLine)
    expect(screen.getByRole('button', { name: /hide dimensions/i }).getAttribute('aria-expanded')).toBe('true')
    expect(screen.getByRole('region', { name: 'This job' })).toBeTruthy()
  })

  it('restores the URL route on refresh without generating and preserves legacy job/query parameters', async () => {
    const push = vi.spyOn(window.history, 'pushState')
    window.history.replaceState({ auth: 'keep' }, '', '/?job=J&checkout=success&cnMode=classic&cnTemplate=Straight+Headwall#drawing')
    api.fetchTemplateSchema.mockResolvedValue({ name: 'Straight Headwall', version: '1',
      inputs: [{ ...SCHEMA.inputs[2], name: 'pipe_dia_in', label: 'Pipe diameter (in)', default: 24 }] })
    const view = await mountApp('Pipe diameter (in)')
    expect(currentStructure(screen)).toBe('Straight Headwall')
    expect(new URLSearchParams(window.location.search).get('job')).toBe('J')
    expect(new URLSearchParams(window.location.search).get('checkout')).toBe('success')
    expect(window.location.hash).toBe('#drawing')
    expect(window.history.state.auth).toBe('keep')
    view.unmount()
    localStorage.setItem('cnstruct.mode', 'cuts')
    await mountApp('Pipe diameter (in)')
    expect(screen.getByRole('tab', { name: 'Caltrans Structures' }).getAttribute('aria-selected')).toBe('true')
    expect(currentStructure(screen)).toBe('Straight Headwall')
    expect(api.generateBarlist).not.toHaveBeenCalled()
    expect(push).not.toHaveBeenCalled()
    push.mockRestore()
  })

  it('keeps a legacy PRO job and its unsaved edit through Back and Forward', async () => {
    const pro = await import('./proApi')
    window.history.replaceState({}, '', '/?job=LEGACY&cnMode=pro')
    await mountApp()
    const mark = await screen.findByText('PRO-1', { selector: 'td span, td' })
    fireEvent.click(mark.closest('tr')!)
    fireEvent.click(await screen.findByRole('button', { name: 'Edit' }))
    fireEvent.change(screen.getByLabelText('Qty'), { target: { value: '34' } })
    const qty = screen.getByLabelText('Qty')
    fireEvent.click(screen.getByRole('tab', { name: 'Caltrans Structures' }))
    await traverseHistory('back')
    expect(screen.getByLabelText('Qty')).toBe(qty)
    expect((qty as HTMLInputElement).value).toBe('34')
    await traverseHistory('forward')
    expect(screen.getByRole('tab', { name: 'Caltrans Structures' }).getAttribute('aria-selected')).toBe('true')
    expect(pro.getProJob).toHaveBeenCalledTimes(1)
    expect(pro.getProJob).toHaveBeenCalledWith('LEGACY')
    expect(pro.extractProJob).not.toHaveBeenCalled()
    expect(pro.uploadProJob).not.toHaveBeenCalled()
    expect(pro.overrideProRow).not.toHaveBeenCalled()
  })

  it('does not add history entries for typing, drawings, review edits or confirmations', async () => {
    const push = vi.spyOn(window.history, 'pushState')
    await mountApp()
    fireEvent.change(screen.getByLabelText('X -- Exterior Width (ft)'), { target: { value: '6-0' } })
    await generate()
    fireEvent.click(screen.getByRole('button', { name: 'Review & correct' }))
    fireEvent.change(screen.getByLabelText('qty for BM1'), { target: { value: '17' } })
    fireEvent.click(screen.getByRole('button', { name: 'Done' }))
    await screen.findByRole('button', { name: 'Review & correct' })
    expect(push).not.toHaveBeenCalled()
    push.mockRestore()
  })

  it('ignores a departed template response after Back restores a reviewed workspace', async () => {
    await mountApp()
    await generate()
    fireEvent.click(screen.getByRole('button', { name: 'Review & correct' }))
    fireEvent.change(screen.getByLabelText('qty for BM1'), { target: { value: '38' } })
    const late = deferred<TemplateSchema>()
    api.fetchTemplateSchema.mockReturnValueOnce(late.promise)
    pickStructure('Headwalls & Walls', 'Straight Headwall')
    await waitFor(() => expect(api.fetchTemplateSchema).toHaveBeenCalledWith('Straight Headwall'))
    await traverseHistory('back')
    await act(async () => late.resolve({ name: 'Straight Headwall', version: '1', inputs: [] }))
    const active = within(document.querySelector('.layout') as HTMLElement)
    expect(currentStructure(active)).toBe(SCHEMA.name)
    expect((active.getByLabelText('qty for BM1') as HTMLInputElement).value).toBe('38')
    expect(active.getByLabelText('X -- Exterior Width (ft)')).toBeTruthy()
    expect(api.generateBarlist).toHaveBeenCalledTimes(1)
  })

  it('hides a retained Ray portal and does not replay its question on Back', async () => {
    const calls = await import('./api')
    await mountApp()
    await generate()
    fireEvent.click(within(markRow('BM1')).getByTitle('Ask Ray how this bar was derived'))
    await waitFor(() => expect(calls.assistantChat).toHaveBeenCalledTimes(1))
    expect(screen.getByRole('dialog', { name: /^Ray$/ })).toBeTruthy()
    pickStructure('Headwalls & Walls', 'Straight Headwall')
    expect(screen.queryByRole('dialog', { name: /^Ray$/ })).toBeNull()
    await traverseHistory('back')
    expect(screen.getByRole('dialog', { name: /^Ray$/ })).toBeTruthy()
    expect(calls.assistantChat).toHaveBeenCalledTimes(1)
  })
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

// ── Helpers ────────────────────────────────────────────────────────────────

// Saved jobs are reopened from the desktop top-bar Recent menu (Phase 1D).
async function openSavedJob(name: string) {
  fireEvent.click(within(document.querySelector('header.topbar') as HTMLElement).getByRole('button', { name: /recent/i }))
  fireEvent.click(await screen.findByRole('menuitem', { name: new RegExp(name) }))
}

async function mountApp(label = 'X -- Exterior Width (ft)') {
  const { default: App } = await import('./App')
  const view = render(<App />)
  // The form only exists once the template's schema has landed, and the
  // drawing only after the debounced diagram render.
  await screen.findByLabelText(label)
  await waitFor(() => expect(document.querySelector('img.diagram-img')).toBeTruthy())
  return view
}

const inputsPanel = () => document.querySelector('aside.inputs') as HTMLElement
const formIsVisible = () => {
  const layout = document.querySelector('.layout') as HTMLElement
  return !!inputsPanel() && !layout.classList.contains('inputs-folded')
}
const drawingPane = () => document.querySelector('.layout')?.querySelector('.ws-drawing') as HTMLElement | null
const barlistPane = () => document.querySelector('.layout')?.querySelector('.ws-barlist') as HTMLElement | null
const tags = () => Array.from(document.querySelectorAll('.bar-tag')) as HTMLElement[]
const tagFor = (mark: string) =>
  tags().find((t) => t.querySelector('.bar-tag-mark')!.textContent!.trim().endsWith(mark))!
// Hover/selection emphasis is a state class the CSS keys off; jsdom applies
// no stylesheet, so assert on the classes rather than on computed style.
const expandedTags = () =>
  tags().filter((t) => t.classList.contains('is-on') || t.classList.contains('is-selected'))
const bodyRows = () =>
  Array.from(document.querySelectorAll('table.barlist tbody tr')) as HTMLTableRowElement[]
const markRow = (mark: string) =>
  bodyRows().find((r) => r.querySelector('td')?.nextElementSibling?.textContent?.trim() === mark)!

async function generate() {
  fireEvent.click(screen.getByRole('button', { name: /generate detail/i }))
  await screen.findByRole('button', { name: /edit dimensions/i })
}

// ── Setup state ────────────────────────────────────────────────────────────

describe('setup state', () => {
  it('opens with the input form and no barlist pane', async () => {
    await mountApp()
    expect(formIsVisible()).toBe(true)
    expect(barlistPane()).toBeNull()
    expect(screen.queryByRole('button', { name: /edit dimensions/i })).toBeNull()
    expect(document.querySelector('.ws-split.is-split')).toBeNull()
  })

  it('keeps every existing input on screen', async () => {
    await mountApp()
    for (const label of ['X -- Exterior Width (ft)', 'Y -- Exterior Depth (ft)', 'Wall thickness (in)', 'Grate type']) {
      expect(screen.getByLabelText(label)).toBeTruthy()
    }
    expect(screen.getByPlaceholderText('Project')).toBeTruthy()
    expect(screen.getByPlaceholderText('Job #')).toBeTruthy()
    expect(screen.getByText('Geometry')).toBeTruthy()
    expect(screen.getByText('Configuration')).toBeTruthy()
    expect(screen.getByText('Project / Job')).toBeTruthy()
    expect(Array.from(document.querySelectorAll('.field-symbol')).map((el) => el.textContent)).toEqual(['X', 'Y'])
  })

  it('scopes the Classic visual system to the active product mode', async () => {
    await mountApp()
    expect(document.querySelector('.app')!.classList.contains('mode-classic')).toBe(true)

    fireEvent.click(screen.getByRole('tab', { name: 'PRO' }))
    expect(document.querySelector('.app')!.classList.contains('mode-pro')).toBe(true)
    expect(document.querySelector('.app')!.classList.contains('mode-classic')).toBe(false)

    fireEvent.click(screen.getByRole('tab', { name: 'CUT' }))
    expect(document.querySelector('.app')!.classList.contains('mode-cuts')).toBe(true)
    expect(document.querySelector('.app')!.classList.contains('mode-classic')).toBe(false)
  })
})

// ── Setup → detailing ──────────────────────────────────────────────────────

describe('setup → detailing', () => {
  it('folds the form into a summary strip once a barlist exists', async () => {
    await mountApp()
    await generate()

    expect(formIsVisible()).toBe(false)
    const strip = document.querySelector('.ws-bar') as HTMLElement
    expect(within(strip).getByText('G2 Expanded Inlet')).toBeTruthy()
    // A detail-sheet header, not the schema read back out: the plan axes as one
    // dimension, the wall thickness carrying its own inch mark.
    const chips = Array.from(strip.querySelectorAll('.ws-chip')).map((c) => c.textContent)
    expect(chips).toContain(`5'-6" × 4'-6"`)
    expect(chips).toContain('9" Wall')
    expect(chips).toContain('Type 24')
    expect(chips.join(' ')).not.toContain('Wall Thickness')
  })

  it('shows the drawing and the barlist at the same time', async () => {
    await mountApp()
    await generate()

    expect(drawingPane()).toBeTruthy()
    expect(barlistPane()).toBeTruthy()
    expect(drawingPane()!.querySelector('img.diagram-img')).toBeTruthy()
    expect(barlistPane()!.querySelector('table.barlist')).toBeTruthy()
    // Two independently scrolling panes, side by side in one grid.
    const split = document.querySelector('.ws-split') as HTMLElement
    expect(split.classList.contains('is-split')).toBe(true)
    expect(split.style.gridTemplateColumns).toContain('fr')
  })

  it('does not wedge a stat block between the drawing and the barlist', async () => {
    await mountApp()
    await generate()
    // Mark-type and total-bar counts were dropped (Waldo): the strip carries
    // the structure and its dimensions, nothing else.
    expect(document.querySelector('.summary-cards')).toBeNull()
    expect(document.querySelector('.ws-counts')).toBeNull()
    expect(document.querySelector('.ws-bar')!.textContent).not.toMatch(/mark type|bars/i)
  })

  it('falls back to setup when generation fails', async () => {
    await mountApp()
    api.generateBarlist.mockRejectedValueOnce(new Error('H must be at most 6-6'))
    fireEvent.click(screen.getByRole('button', { name: /generate detail/i }))

    await screen.findByText(/H must be at most 6-6/)
    expect(formIsVisible()).toBe(true)
    expect(barlistPane()).toBeNull()
  })

  it('returns to setup when the structure type changes', async () => {
    await mountApp()
    await generate()
    expect(formIsVisible()).toBe(false)

    pickStructure('Headwalls & Walls', 'Straight Headwall')

    await waitFor(() => expect(formIsVisible()).toBe(true))
    expect(barlistPane()).toBeNull()
  })
})

// ── Editing from the detailing state ───────────────────────────────────────

describe('edit dimensions', () => {
  it('invalidates a source-bound edited result when inputs change, then exports only run B', async () => {
    const { downloadExport } = await import('./api')
    api.generateBarlist.mockImplementationOnce(async (_template, inputs) => ({
      ...RESULT, source_inputs: inputs, source_run_id: 'run-A', source_input_revision: 'revision-A',
      bars: BARS.map((b, i) => ({ ...b, source_row_id: `A-${i}` })),
    }))
    await mountApp()
    await generate()
    fireEvent.click(screen.getByRole('button', { name: /review & correct/i }))
    const grid = document.querySelector('.review-wrap')!
    const qty = [...grid.querySelectorAll('tbody input')].find(i => (i as HTMLInputElement).value === '12')!
    fireEvent.change(qty, { target: { value: '99' } })
    fireEvent.click(within(grid as HTMLElement).getByRole('button', { name: 'Done' }))
    fireEvent.click(screen.getByRole('button', { name: /edit dimensions/i }))
    fireEvent.change(screen.getByLabelText('Y -- Exterior Depth (ft)'), { target: { value: `7'-0"` } })
    await waitFor(() => expect(barlistPane()).toBeNull())
    expect(screen.getByText(/Previous corrections belong to the earlier run/)).toBeTruthy()
    api.generateBarlist.mockImplementationOnce(async (_template, inputs) => ({
      ...RESULT, source_inputs: inputs, source_run_id: 'run-B', source_input_revision: 'revision-B',
      bars: BARS.map((b, i) => ({ ...b, source_row_id: `B-${i}` })),
    }))
    // Done persisted the reviewed rows, so Generate asks first (Phase 1A).
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    await generate()
    expect(confirm).toHaveBeenCalledTimes(1)
    confirm.mockRestore()
    const workspace = document.querySelector('.ws-bar') as HTMLElement
    fireEvent.click(within(workspace).getByRole('button', { name: /^export/i }))
    fireEvent.click(within(workspace).getByRole('menuitem', { name: 'CSV' }))
    await waitFor(() => expect(downloadExport).toHaveBeenCalled())
    const payload = vi.mocked(downloadExport).mock.calls[0][5]!
    expect(payload.sourceRunId).toBe('run-B')
    expect(payload.sourceInputRevision).toBe('revision-B')
    expect(payload.bars[0].qty).toBe(12)
    expect(payload.bars.every(b => b.source_row_id?.startsWith('B-'))).toBe(true)
  })

  it('reopens the same form, with what was typed still in it', async () => {
    await mountApp()
    fireEvent.change(screen.getByLabelText('X -- Exterior Width (ft)'), { target: { value: `6'-0"` } })
    await generate()
    expect(formIsVisible()).toBe(false)

    fireEvent.click(screen.getByRole('button', { name: /edit dimensions/i }))

    expect(formIsVisible()).toBe(true)
    expect((screen.getByLabelText('X -- Exterior Width (ft)') as HTMLInputElement).value).toBe(`6'-0"`)
    // Reopening does not throw the barlist away.
    expect(barlistPane()).toBeTruthy()
  })

  it('regenerates from the edited inputs and folds back', async () => {
    await mountApp()
    await generate()
    fireEvent.click(screen.getByRole('button', { name: /edit dimensions/i }))

    fireEvent.change(screen.getByLabelText('Y -- Exterior Depth (ft)'), { target: { value: `7'-0"` } })
    api.generateBarlist.mockResolvedValueOnce({
      ...RESULT, bars: [bar({ mark: 'BM9', source_rule: 'rule_bottom_mat' })],
    })
    fireEvent.click(screen.getByRole('button', { name: /generate detail/i }))

    await waitFor(() =>
      expect(document.querySelector('.ws-bar')!.textContent).toContain(`7'-0"`))

    expect(api.generateBarlist).toHaveBeenLastCalledWith(
      'G2 Expanded Inlet', expect.objectContaining({ y_ext_ft: `7'-0"` }))
    expect(formIsVisible()).toBe(false)
    expect(markRow('BM9')).toBeTruthy()
  })

  it('does not fold the panel out from under someone mid-edit', async () => {
    await mountApp()
    await generate()
    fireEvent.click(screen.getByRole('button', { name: /edit dimensions/i }))

    // Typing, and the debounced diagram re-render that follows, must not
    // collapse the form: only a fresh barlist does that.
    const before = api.fetchDiagram.mock.calls.length
    fireEvent.change(screen.getByLabelText('X -- Exterior Width (ft)'), { target: { value: `6'-6"` } })
    await waitFor(
      () => expect(api.fetchDiagram.mock.calls.length).toBeGreaterThan(before),
      { timeout: 3000 },
    )
    expect(formIsVisible()).toBe(true)
  })
})

// ── The drawing ↔ barlist relationship ─────────────────────────────────────

describe('drawing and barlist', () => {
  it('labels every taggable bar by default, compactly', async () => {
    await mountApp()
    await generate()

    await waitFor(() => expect(tags().length).toBe(4))
    for (const mark of ['BM1', 'BM2', '600', 'HP1']) expect(tagFor(mark)).toBeTruthy()

    // A tag reads like a hand mark: "MK 600" and the family/spacing line
    // derived from the placement note, nothing else. Qty x size x length and
    // the full note live in the schedule row and the tag's tooltip.
    const t600 = tagFor('600')
    expect(t600.querySelector('.bar-tag-mark')!.textContent!.trim()).toBe('MK 600')
    expect(t600.querySelector('.bar-tag-family')!.textContent!.trim()).toBe('each face')
    expect(tagFor('BM1').querySelector('.bar-tag-family')!.textContent!.trim()).toBe('@5oc')
    expect(expandedTags()).toHaveLength(0)
  })

  it('keeps the fabrication line off the drawing, in the tooltip', async () => {
    await mountApp()
    await generate()
    await waitFor(() => expect(tags().length).toBe(4))

    // No persistent qty/size/length block on any tag (it used to cover the
    // leader and the steel when pinned); the note is still one hover away.
    for (const t of tags()) {
      expect(t.querySelector('.bar-tag-detail')).toBeNull()
      expect(t.querySelector('.bar-tag-qty')).toBeNull()
      expect(t.getAttribute('title')).toMatch(/ x #\d+ x /)
    }
    const titles = tags().map((t) => t.getAttribute('title')!)
    for (const note of ['@ 5" oc', '@ 6" oc', 'each face', 'at grate'])
      expect(titles.some((x) => x.includes(note))).toBe(true)
  })

  it('emphasises one callout while its row is hovered', async () => {
    await mountApp()
    await generate()
    await waitFor(() => expect(tags().length).toBe(4))

    fireEvent.mouseEnter(markRow('600'))

    const wrap = document.querySelector('.bar-tags') as HTMLElement
    expect(wrap.classList.contains('is-focused')).toBe(true)
    const on = tags().filter((t) => t.classList.contains('is-on'))
    expect(on).toHaveLength(1)
    expect(on[0].textContent).toContain('600')
    // Exactly one tag is expanded; the others are dimmed, not removed.
    expect(expandedTags()).toEqual(on)
    expect(tags()).toHaveLength(4)

    fireEvent.mouseLeave(markRow('600'))
    expect((document.querySelector('.bar-tags') as HTMLElement)
      .classList.contains('is-focused')).toBe(false)
  })

  it('locks the selection when a row is clicked', async () => {
    await mountApp()
    await generate()
    await waitFor(() => expect(tags().length).toBe(4))

    fireEvent.click(markRow('BM2'))

    expect(markRow('BM2').classList.contains('row-selected')).toBe(true)
    const selected = tags().filter((t) => t.classList.contains('is-selected'))
    expect(selected).toHaveLength(1)
    expect(selected[0].textContent).toContain('BM2')
    // Selection survives the pointer leaving the row, and so does the tag's
    // expanded state — it stays locked until another bar is picked.
    fireEvent.mouseLeave(markRow('BM2'))
    expect(markRow('BM2').classList.contains('row-selected')).toBe(true)
    expect(expandedTags().map((t) => t.textContent!.includes('BM2'))).toEqual([true])

    fireEvent.click(markRow('600'))
    expect(expandedTags().map((t) => t.textContent!.includes('600'))).toEqual([true])
  })

  it('selects and scrolls to the row when its callout is clicked', async () => {
    await mountApp()
    await generate()
    await waitFor(() => expect(tags().length).toBe(4))

    const tag = tags().find((t) => t.textContent?.includes('HP1'))!
    fireEvent.click(tag)

    expect(markRow('HP1').classList.contains('row-selected')).toBe(true)
    expect(Element.prototype.scrollIntoView).toHaveBeenCalled()
  })

  it('keeps the drawing on screen while a bend detail is open', async () => {
    await mountApp()
    await generate()

    const row = markRow('600')
    fireEvent.click(within(row).getByTitle('Show bend detail'))

    const detail = await waitFor(() => {
      const d = barlistPane()!.querySelector('.bend-detail, .bend-detail-msg')
      expect(d).toBeTruthy()
      return d!
    })
    // The large bend geometry lives inside the barlist pane; the structure
    // drawing is still mounted beside it.
    expect(barlistPane()!.contains(detail)).toBe(true)
    expect(drawingPane()!.querySelector('img.diagram-img')).toBeTruthy()
  })
})

// ── Preserved controls ─────────────────────────────────────────────────────

describe('existing controls still work', () => {
  it('pages the diagram views without leaving the workspace', async () => {
    await mountApp()
    await generate()

    expect(document.querySelector('.diagram-view-name')!.textContent).toBe('Plan & Section')
    fireEvent.click(screen.getByRole('button', { name: /next view: isometric/i }))
    expect(document.querySelector('.diagram-view-name')!.textContent).toBe('Isometric')

    const dots = Array.from(document.querySelectorAll('.diagram-dot'))
    expect(dots).toHaveLength(2)
    fireEvent.click(dots[0])
    expect(document.querySelector('.diagram-view-name')!.textContent).toBe('Plan & Section')
    // Still in the two-pane workspace, not scrolled off somewhere.
    expect(barlistPane()).toBeTruthy()
  })

  it('exports from the workspace bar', async () => {
    const { downloadExport } = await import('./api')
    await mountApp()
    await generate()

    const bar = document.querySelector('.ws-bar') as HTMLElement
    fireEvent.click(within(bar).getByRole('button', { name: /^export/i }))
    fireEvent.click(within(bar).getByRole('menuitem', { name: 'CSV' }))

    await waitFor(() => expect(downloadExport).toHaveBeenCalled())
    expect(vi.mocked(downloadExport).mock.calls[0][0]).toBe('csv')
  })

  it('opens Review & correct from the workspace bar', async () => {
    await mountApp()
    await generate()

    fireEvent.click(screen.getByRole('button', { name: /review & correct/i }))

    expect(barlistPane()!.querySelector('.review-wrap')).toBeTruthy()
    expect(drawingPane()!.querySelector('img.diagram-img')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /exit review/i }))
    expect(barlistPane()!.querySelector('table.barlist')).toBeTruthy()
  })

  it('keeps every fabrication column in the main table', async () => {
    await mountApp()
    await generate()

    const heads = Array.from(barlistPane()!.querySelectorAll('table.barlist thead th'))
      .map((th) => th.textContent?.trim())
    for (const col of ['Mark', 'Size', 'Qty', 'Length', 'Type', 'Bend #', 'A', 'B', 'C', 'D', 'G', 'Notes']) {
      expect(heads).toContain(col)
    }

    // A/B/C/D/G are fabrication data, so they live in the ROW — the expanded
    // bend view explains them, it is not where they hide. Mark 600 carries
    // A/B/G, and they are readable without opening anything.
    const row = markRow('600')
    const cells = Array.from(row.querySelectorAll('td.dim')).map((td) => td.textContent)
    expect(cells).toEqual([`2'-0"`, `4'-0"`, '', '', `2'-0"`])

    // And they stay there once the bend detail is open.
    fireEvent.click(within(row).getByTitle('Show bend detail'))
    expect(Array.from(markRow('600').querySelectorAll('td.dim')).map((td) => td.textContent))
      .toEqual(cells)
  })
})

// ── Divider ────────────────────────────────────────────────────────────────

describe('divider', () => {
  const cols = () => (document.querySelector('.ws-split') as HTMLElement).style.gridTemplateColumns

  it('nudges with the arrow keys and remembers the position', async () => {
    await mountApp()
    await generate()

    const before = cols()
    const gutter = screen.getByRole('separator', { name: /resize/i })
    fireEvent.keyDown(gutter, { key: 'ArrowLeft' })

    expect(cols()).not.toBe(before)
    expect(Number(sessionStorage.getItem('cnstruct.classicSplit')))
      .toBeCloseTo(SPLIT_DEFAULT - SPLIT_STEP, 5)
  })

  it('stops either pane from collapsing', async () => {
    await mountApp()
    await generate()

    const gutter = screen.getByRole('separator', { name: /resize/i })
    for (let i = 0; i < 40; i++) fireEvent.keyDown(gutter, { key: 'ArrowLeft' })
    expect(Number(sessionStorage.getItem('cnstruct.classicSplit'))).toBeCloseTo(0.35, 5)

    for (let i = 0; i < 80; i++) fireEvent.keyDown(gutter, { key: 'ArrowRight' })
    expect(Number(sessionStorage.getItem('cnstruct.classicSplit'))).toBeCloseTo(0.75, 5)
  })

  it('restores the session position on the next visit', async () => {
    sessionStorage.setItem('cnstruct.classicSplit', '0.4')
    await mountApp()
    await generate()
    // Fractions are printed to 4dp so 1 - 0.55 does not land on 0.44999999996.
    expect(cols()).toContain('0.4000fr')
    expect(cols()).toContain('0.6000fr')
  })
})

// ── Not hard-coded to one structure ────────────────────────────────────────

describe('another structure', () => {
  it('summarises whatever inputs that template declares', async () => {
    api.fetchTemplateSchema.mockResolvedValue({
      name: 'Straight Headwall',
      version: '1',
      inputs: [
        {
          name: 'pipe_dia_in', dtype: 'float', label: 'Pipe diameter (in)', min: 12, max: 96,
          choices: null, choice_labels: null, default: 18, hint: '', group: 'Pipe',
          is_feet_inches: false,
        },
        {
          name: 'headwall_h_ft', dtype: 'str', label: 'Headwall height', min: null, max: null,
          choices: null, choice_labels: null, default: `4'-0"`, hint: '', group: 'Wall',
          is_feet_inches: true,
        },
      ],
    } satisfies TemplateSchema)
    api.generateBarlist.mockResolvedValue({
      ...RESULT, template: 'Straight Headwall', mark_count: 3, total_bars: 21,
    })
    api.fetchDiagram.mockResolvedValue([{ name: 'Elevation', image: PNG }])

    const { default: App } = await import('./App')
    render(<App />)
    await screen.findByLabelText('Pipe diameter (in)')
    await waitFor(() => expect(document.querySelector('img.diagram-img')).toBeTruthy())
    fireEvent.click(screen.getByRole('button', { name: /generate detail/i }))
    await screen.findByRole('button', { name: /edit dimensions/i })

    const chips = Array.from(document.querySelectorAll('.ws-chip')).map((c) => c.textContent)
    expect(chips).toContain('Pipe diameter 18"')
    expect(chips).toContain(`Headwall height 4'-0"`)
    // A view with no zone data simply gets no tags — and no crash.
    expect(tags()).toHaveLength(0)
    expect(barlistPane()).toBeTruthy()
  })
})


function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (error: Error) => void
  const promise = new Promise<T>((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}

describe('Classic job request ownership', () => {
  it.each(['history', 'schema', 'generation', 'diagram', 'failure', 'history-other', 'schema-other', 'generation-other'])('keeps all of Job B when Job A finishes late at %s', async (scenario) => {
    const stage = scenario.replace('-other', '')
    const jobA = { template: SCHEMA.name, inputs: { x_ext_ft: '7', y_ext_ft: '4', wall_thick_in: '9', grate_type: '24' },
      job_info: { Project: 'Project A', 'Job #': 'A', Detailer: 'Detailer A' } }
    const jobB = { ...jobA, template: scenario.endsWith('-other') ? 'Straight Headwall' : jobA.template, inputs: { ...jobA.inputs, x_ext_ft: '9' },
      job_info: { Project: 'Project B', 'Job #': 'B', Detailer: 'Detailer B' } }
    api.listHistory.mockResolvedValue([1, 2].map(id => ({ id, template: SCHEMA.name,
      project: id === 1 ? 'Project A' : 'Project B', job_number: id === 1 ? 'A' : 'B', created_at: '2026-09-19', total_bars: 1 })))
    await mountApp()
    const late = deferred<unknown>()
    api.loadHistory.mockImplementation(async (id) => id === 1 && (stage === 'history' || stage === 'failure') ? late.promise : id === 1 ? jobA : jobB)
    if (stage === 'schema') api.fetchTemplateSchema.mockImplementationOnce(() => late.promise)
    const aResult = { ...RESULT, bars: [{ ...BARS[0], mark: 'JOB-A' }] }
    const bResult = { ...RESULT, bars: [{ ...BARS[0], mark: 'JOB-B' }] }
    api.generateBarlist.mockImplementation(async (_name, inputs) => inputs.x_ext_ft === '7'
      ? stage === 'generation' ? late.promise : aResult : bResult)
    api.fetchDiagram.mockImplementation(async (_name, inputs) => inputs.x_ext_ft === '7' && stage === 'diagram'
      ? late.promise : [{ name: 'Job B diagram', image: PNG + 'B' }])
    await openSavedJob('Project A')
    if (stage === 'schema') await waitFor(() => expect(api.fetchTemplateSchema).toHaveBeenCalledTimes(2))
    if (stage === 'generation') await waitFor(() => expect(api.generateBarlist).toHaveBeenCalled())
    if (stage === 'diagram') await waitFor(() => expect(api.fetchDiagram.mock.calls.some(call => call[1].x_ext_ft === '7')).toBe(true))
    await openSavedJob('Project B')
    await waitFor(() => expect(markRow('JOB-B')).toBeTruthy())
    await waitFor(() => expect(document.querySelector('img.diagram-img')?.getAttribute('src')).toBe(PNG + 'B'))
    fireEvent.click(screen.getByRole('button', { name: 'Review & correct' }))
    fireEvent.change(screen.getByLabelText('qty for JOB-B'), { target: { value: '17' } })
    await act(async () => {
      if (stage === 'failure') late.reject(new Error('Job A failed'))
      else late.resolve(stage === 'history' ? jobA : stage === 'schema' ? SCHEMA : stage === 'diagram'
        ? [{ name: 'Job A diagram', image: PNG + 'A' }] : aResult)
    })
    expect(currentStructure(screen)).toBe(jobB.template)
    expect((screen.getByPlaceholderText('Project') as HTMLInputElement).value).toBe('Project B')
    expect((screen.getByPlaceholderText('Job #') as HTMLInputElement).value).toBe('B')
    if (!scenario.endsWith('-other')) {
      expect((screen.getByLabelText('X -- Exterior Width (ft)') as HTMLInputElement).value).toBe('9')
    }
    expect(api.generateBarlist).toHaveBeenLastCalledWith(jobB.template, jobB.inputs)
    expect(api.fetchDiagram).toHaveBeenLastCalledWith(jobB.template, jobB.inputs)
    expect((screen.getByLabelText('qty for JOB-B') as HTMLInputElement).value).toBe('17')
    expect(screen.queryByLabelText('qty for JOB-A')).toBeNull()
    expect(screen.queryByText(/Job A failed/)).toBeNull()
    expect(document.querySelector('img.diagram-img')?.getAttribute('src')).toBe(PNG + 'B')
  })
})
