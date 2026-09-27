// @vitest-environment jsdom
//
// Classic → G2 Expanded Inlet Top: the Total Height input binds straight to
// total_height_ft, reads feet-inches like the other dimensions, starts blank
// (never back-filled from H), and an edit reaches BOTH the live diagram
// request and the barlist regenerate. The engine is stubbed at the API
// boundary: the stub answers Table C's rows the way the engine does
// (<= 8'-0" #5 @ 5, over 8'-0" #6 @ 4.5), and the real mapping is pinned by
// vistadetail/tests/test_g2exptop_total_height.py.

import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { Bar, GenerateResult, InputField, TemplateSchema } from './types'
import type { DiagramView } from './api'
import { parseFtInFeet } from './lib/fmt'

const dim = (name: string, label: string, def: string | null): InputField => ({
  name, dtype: 'float', label, min: 1, max: 40, choices: null, choice_labels: null,
  default: def, hint: '', group: '', is_feet_inches: true,
} as unknown as InputField)

const SCHEMA: TemplateSchema = {
  name: 'G2 Expanded Inlet Top',
  version: '3.0',
  inputs: [
    dim('x_dim_ft', 'X -- Exterior Width (ft)', `5'-8"`),
    dim('y_dim_ft', 'Y -- Exterior (ft)', `5'-8"`),
    { name: 'wall_thick_in', dtype: 'int', label: 'Wall Thickness (in)', min: 9, max: 12,
      choices: null, choice_labels: null, default: 9, hint: '', group: '',
      is_feet_inches: false } as unknown as InputField,
    dim('wall_height_ft', 'Height', `5'-11"`),
    dim('total_height_ft', 'Total Height', null),       // optional, no default
  ],
}

const noLegs = () => ({
  a: { in: null, fmt: '' }, b: { in: null, fmt: '' }, c: { in: null, fmt: '' },
  d: { in: null, fmt: '' }, e: { in: null, fmt: '' }, f: { in: null, fmt: '' },
  g: { in: null, fmt: '' }, o: { in: null, fmt: '' }, k: { in: null, fmt: '' },
  j: { in: null, fmt: '' }, r: { in: null, fmt: '' },
})
const vert = (mark: string, size: string, sp: string): Bar => ({
  mark, rule_mark: mark === '501' || mark === '601' ? 'V1' : 'V2',
  source_rule: 'rule_g2exptop_verticals', size, qty: 16, length_in: 83, length: `6'-11"`,
  shape: 'Str', bend_type: '', shape_uri: '', bend_num: '', legs: noLegs(),
  notes: `verts @${sp}oc`, ref: '', review_flag: '',
})

// Engine stub: the D72G Table C row from the total height the form sent.
function engine(inputs: Record<string, unknown>): GenerateResult {
  const raw = String(inputs.total_height_ft ?? '').trim()
  const hBox = raw ? parseFtInFeet(raw) : parseFtInFeet(String(inputs.wall_height_ft))
  const tall = (hBox ?? 0) * 12 > 96 + 1e-6
  const bars = tall ? [vert('601', '#6', '4.5'), vert('S600', '#6', '4.5')]
                    : [vert('501', '#5', '5'), vert('S500', '#5', '5')]
  return {
    template: 'G2 Expanded Inlet Top', bars, total_weight_lb: 1, mark_count: 2,
    total_bars: 32, log: [],
    warnings: raw ? [] : ['Total Height not entered — using H to pick the D72G Table C row.'],
    source_inputs: inputs,
  } as unknown as GenerateResult
}

const PNG = 'data:image/png;base64,iVBORw0KGgo='
const VIEWS: DiagramView[] = [{ name: 'Top Slab Plan', image: PNG }]

// ── Module stubs ───────────────────────────────────────────────────────────

vi.mock('./lib/runtime', () => ({ IS_LAYOUT_PREVIEW: true }))

const api = vi.hoisted(() => ({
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
    fetchTemplatesReady: vi.fn(async () => ['G2 Expanded Inlet Top']),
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
    downloadExport: vi.fn(async () => undefined),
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

beforeAll(() => {
  class RO { observe() {} unobserve() {} disconnect() {} }
  vi.stubGlobal('ResizeObserver', RO)
  Element.prototype.scrollIntoView = vi.fn()
})

beforeEach(() => {
  api.listHistory.mockResolvedValue([])
  sessionStorage.clear()
  localStorage.clear()
  api.fetchTemplateSchema.mockResolvedValue(SCHEMA)
  api.generateBarlist.mockImplementation(async (_t: string, inputs: Record<string, unknown>) => engine(inputs))
  api.fetchDiagram.mockResolvedValue(VIEWS)
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

async function mountTop() {
  const { default: App } = await import('./App')
  render(<App />)
  await waitFor(() => expect(document.getElementById('f_total_height_ft')).toBeTruthy())
  return document.getElementById('f_total_height_ft') as HTMLInputElement
}

const lastDiagramInputs = () =>
  api.fetchDiagram.mock.calls.at(-1)?.[1] as Record<string, unknown> | undefined
const lastGenerateInputs = () =>
  api.generateBarlist.mock.calls.at(-1)?.[1] as Record<string, unknown> | undefined

async function setTotal(input: HTMLInputElement, typed: string) {
  fireEvent.change(input, { target: { value: typed } })
  await waitFor(() => expect(lastDiagramInputs()?.total_height_ft).toBe(typed))
}

async function generate() {
  fireEvent.click(screen.getByRole('button', { name: 'Generate detail' }))
  await waitFor(() => expect(api.generateBarlist).toHaveBeenCalled())
}

describe('Classic G2 Expanded Inlet Top — Total Height', () => {
  it('is a visible feet-inches geometry input, labelled, with its sub-label, next to H', async () => {
    const input = await mountTop()
    const field = input.closest('.field') as HTMLElement
    expect(field.dataset.kind).toBe('dim')                     // same ft-in control as X/Y/H
    expect(field.textContent).toContain('Total Height')
    expect(field.textContent).toContain('Bottom of box to top of grade')
    expect(input.placeholder).toBe(`e.g. 5'-6"`)
    expect(field.closest('.form-group--geometry')).toBeTruthy()  // not Advanced
    const ids = Array.from(document.querySelectorAll('.form-group--geometry input')).map((e) => e.id)
    expect(ids.indexOf('f_total_height_ft')).toBe(ids.indexOf('f_wall_height_ft') + 1)
  })

  it('starts blank and is not back-filled from H (blank -> H fallback in the engine)', async () => {
    const input = await mountTop()
    expect(input.value).toBe('')
    await waitFor(() => expect(api.fetchDiagram).toHaveBeenCalled())
    expect(lastDiagramInputs()?.total_height_ft ?? '').toBe('')
    await generate()
    expect(lastGenerateInputs()?.total_height_ft ?? '').toBe('')
    expect(await screen.findAllByText('#5')).not.toHaveLength(0)
    expect(input.value).toBe('')
  })

  it("editing only Total Height 8'-0\" -> 8'-1\" re-renders the diagram and regenerates #5 @ 5 -> #6 @ 4.5", async () => {
    const input = await mountTop()

    // Case A
    await setTotal(input, `8'-0"`)
    await generate()
    expect(lastGenerateInputs()).toMatchObject({ total_height_ft: `8'-0"`, wall_height_ft: `5'-11"` })
    expect(await screen.findAllByText('#5')).not.toHaveLength(0)
    expect(screen.queryAllByText('#6')).toHaveLength(0)

    // Case B: change ONLY Total Height
    const before = { ...lastGenerateInputs() }
    await setTotal(input, `8'-1"`)
    // the old #5 barlist is dropped the moment the input changes (never shown stale)
    await waitFor(() => expect(screen.queryAllByText('#5')).toHaveLength(0))
    api.generateBarlist.mockClear()
    await generate()
    const after = lastGenerateInputs()!
    expect(after.total_height_ft).toBe(`8'-1"`)
    expect({ ...after, total_height_ft: before.total_height_ft }).toEqual(before)  // nothing else moved
    expect(await screen.findAllByText('#6')).not.toHaveLength(0)
    expect(screen.queryAllByText('#5')).toHaveLength(0)
    expect(screen.getAllByText(/@4\.5oc/).length).toBeGreaterThan(0)
  })
})
