// @vitest-environment jsdom
//
// Circular Cage at the App level: while the Cage Callout has open questions,
// Generate is held AND the live preview diagram is marked "Unconfirmed —
// review cage inputs". The drawing itself stays; the mark goes away by itself
// once every question is settled. Stubs mirror App.cutHandoff.test.tsx.

import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { TemplateSchema } from './types'
import type { CageCalloutResult, DiagramView } from './api'

const field = (name: string, label: string, over: Record<string, unknown> = {}) => ({
  name, dtype: 'float', label, min: null, max: null, choices: null, choice_labels: null,
  default: 3, hint: '', group: '', is_feet_inches: false, advanced: false, ...over,
})

const SCHEMA = {
  name: 'Circular Cage',
  version: '3.0',
  inputs: [
    field('cage_depth_ft', 'Hole Depth (ft)', { default: `5'-0"`, dtype: 'float', is_feet_inches: true }),
    field('hole_diameter_ft', 'Hole Diameter (ft)', { default: `3'-0"`, dtype: 'float', is_feet_inches: true }),
    field('vert_count', 'Number of Vertical Bars', { default: 4 }),
    field('ring_bar_size', 'Ring / Spiral Bar Size', { dtype: 'str', choices: ['#3', '#4', '#5'], default: '#5' }),
    field('ring_schedule', 'Ring Schedule', { dtype: 'str', default: '' }),
    field('cover_in', 'Side Clearance / Cover (in)', { advanced: true }),
  ],
} as unknown as TemplateSchema

const PNG = 'data:image/png;base64,iVBORw0KGgo='
const VIEWS: DiagramView[] = [{ name: 'Elevation & Plan', image: PNG }]

const EX8: CageCalloutResult = {
  fields: { vert_count: 4, ring_schedule: '3@2, bal@6', ring_bar_size: '#3' },
  understood: ['cage width 2\'-0" (confirm below)'],
  unparsed: '',
  needs_confirmation: [{
    id: 'cage_dims', fields: ['hole_diameter_ft', 'cage_depth_ft'],
    message: 'The callout gives the CAGE size. Which is it?',
    options: [
      { label: 'Treat as hole size: hole 2\'-0" dia, 5\'-0" deep', fields: { hole_diameter_ft: 2, cage_depth_ft: 5 } },
      { label: 'Treat as cage size: hole 2\'-6" dia', fields: { hole_diameter_ft: 2.5, cage_depth_ft: 5.5 } },
    ],
  }],
  missing: [],
  notes: [],
  ring_plan: null,
}

// ── Module stubs ───────────────────────────────────────────────────────────

vi.mock('./lib/runtime', () => ({ IS_LAYOUT_PREVIEW: true }))

const api = vi.hoisted(() => ({
  generateBarlist: vi.fn(),
  fetchDiagram: vi.fn(),
  fetchTemplateSchema: vi.fn(),
  parseCageCallout: vi.fn(),
}))

vi.mock('./api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./api')>()
  return {
    ...actual,
    fetchTemplatesReady: vi.fn(async () => ['Circular Cage']),
    fetchTemplateIndex: vi.fn(async () => []),
    fetchTemplateSchema: api.fetchTemplateSchema,
    generateBarlist: api.generateBarlist,
    fetchDiagram: api.fetchDiagram,
    parseCageCallout: api.parseCageCallout,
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
  api.fetchDiagram.mockResolvedValue(VIEWS)
  api.parseCageCallout.mockResolvedValue(EX8)
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

async function mountCage() {
  const { default: App } = await import('./App')
  render(<App />)
  await screen.findByLabelText('Cage Callout')
  await waitFor(() => expect(document.querySelector('img.diagram-img')).toBeTruthy())
}
const badge = () => screen.queryByTestId('diagram-unconfirmed')
const generateBtn = () => screen.getByRole('button', { name: /generate detail/i }) as HTMLButtonElement

describe('Circular Cage preview while callout questions are open', () => {
  it('marks the preview Unconfirmed, keeps the drawing, and clears the mark once resolved', async () => {
    await mountCage()
    expect(badge()).toBeNull()
    expect(generateBtn().disabled).toBe(false)

    fireEvent.change(screen.getByLabelText('Cage Callout'), { target: { value: '2 foot wide cage ...' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply to Inputs' }))

    await waitFor(() => expect(badge()).toBeTruthy())
    expect(badge()!.textContent).toBe('Unconfirmed — review cage inputs')
    expect(generateBtn().disabled).toBe(true)
    // the drawing is still there, only washed
    const stage = document.querySelector('.diagram-stage')!
    expect(stage.classList.contains('is-unconfirmed')).toBe(true)
    expect(stage.querySelector('img.diagram-img')).toBeTruthy()

    fireEvent.click(within(screen.getByTestId('confirm-cage_dims'))
      .getByRole('button', { name: /Treat as hole size/ }))

    await waitFor(() => expect(badge()).toBeNull())
    expect(document.querySelector('.diagram-stage')!.classList.contains('is-unconfirmed')).toBe(false)
    expect(document.querySelector('img.diagram-img')).toBeTruthy()
    expect(generateBtn().disabled).toBe(false)
  })

  it('also clears when the open values are set by hand in the form', async () => {
    await mountCage()
    fireEvent.change(screen.getByLabelText('Cage Callout'), { target: { value: 'x' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply to Inputs' }))
    await waitFor(() => expect(badge()).toBeTruthy())
    fireEvent.change(document.getElementById('f_hole_diameter_ft')!, { target: { value: `2'-3"` } })
    expect(badge()).toBeTruthy()                       // one of two is not enough
    fireEvent.change(document.getElementById('f_cage_depth_ft')!, { target: { value: `5'-3"` } })
    await waitFor(() => expect(badge()).toBeNull())
  })
})

describe('Circular Cage: Apply to Inputs and values the detailer entered', () => {
  const ringSize = () => document.getElementById('f_ring_bar_size') as HTMLSelectElement

  it('keeps a ring size picked by hand even when it equals the template default', async () => {
    await mountCage()
    expect(ringSize().value).toBe('#5')                  // template default
    fireEvent.change(ringSize(), { target: { value: '#4' } })
    fireEvent.change(ringSize(), { target: { value: '#5' } })   // detailer settles on #5
    fireEvent.change(screen.getByLabelText('Cage Callout'), { target: { value: 'x' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply to Inputs' }))   // callout says #3
    expect((await screen.findByTestId('kept-ring_bar_size')).textContent)
      .toContain('The callout says #3; the form keeps your typed #5')
    expect(ringSize().value).toBe('#5')
    // The conflict holds Generate. The hold reaches App through CageCallout's
    // onPendingChange effect, one render after the kept item appears: wait.
    await waitFor(() => expect(generateBtn().disabled).toBe(true))
  })

  it('an untouched default is still filled from the callout', async () => {
    await mountCage()
    fireEvent.change(screen.getByLabelText('Cage Callout'), { target: { value: 'x' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply to Inputs' }))
    await waitFor(() => expect(ringSize().value).toBe('#3'))
    expect(screen.queryByTestId('kept-ring_bar_size')).toBeNull()
  })
})
