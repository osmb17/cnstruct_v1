// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import EngineReviewPanel from './EngineReviewPanel'
import { loadProRowsWithReview, ProApiError } from '../proApi'
import type { ProEngineReview } from '../proApi'

// Shape served by VistaProgram's /engine-review and /rows (engine_review) for the
// recorded G06 Sonnet 4.5 read (tests/test_cage_cross_pass_and_review.py).
const G06: ProEngineReview = {
  page_number: 1,
  structure_ref: 'DRILLED PIER FOOTING-RBP',
  structure_label: 'Drilled Pier Footing - RBP (Non-Constrained Cables)',
  plan_code: 'CAGE_DRILLED_PIER',
  status: 'INPUT_BLOCKED',
  reason: 'Cage inputs failed validation; Classic was not run.',
  problems: ["main bar size '#8#4' is not a bar size", "cage_depth '1'-12\"' has inches >= 12"],
  extracted_values: [
    { field: 'cage_depth', verbatim: "1'-12\"", authority: 'DESIGN', source_ref: 'Section view, left side dimension' },
    { field: 'main_bars', bar_size: '#8#4', spacing: null, authority: null, source_ref: null },
  ],
  withheld_rows: 3,
  cross_pass_conflict: true,
  fabrication_rows: 0,
  approval_ready: false,
}

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('EngineReviewPanel', () => {
  it('renders nothing when no cage was withheld (valid barlists unchanged)', () => {
    const { container } = render(<EngineReviewPanel items={[]} hasBars />)
    expect(container.innerHTML).toBe('')
  })

  it('shows the withheld cage, exact reason, problems, evidence and authority', () => {
    render(<EngineReviewPanel items={[G06]} hasBars={false} />)
    expect(screen.getByText('1 cage withheld from fabrication')).toBeTruthy()
    expect(screen.getByText(/No fabrication rows were produced for this job/)).toBeTruthy()
    expect(screen.getByText('Drilled Pier Footing - RBP (Non-Constrained Cables)')).toBeTruthy()
    expect(screen.getByTestId('engine-review-status').textContent).toBe('Input blocked')
    // the reason is laid out one step per line, and kept word for word under "Full engine text"
    expect(screen.getByText('Cage inputs failed validation')).toBeTruthy()
    expect(screen.getByText('Classic was not run')).toBeTruthy()
    expect(screen.getByText(G06.reason!)).toBeTruthy()
    for (const p of G06.problems) expect(screen.getByText(p)).toBeTruthy()
    // evidence row: value as read, its authority and where it was read
    expect(screen.getByText("1'-12\"")).toBeTruthy()
    expect(screen.getByText('design value')).toBeTruthy()
    expect(screen.getByText('Section view, left side dimension')).toBeTruthy()
    // a value with no stated authority is shown as unconfirmed, never upgraded
    expect(screen.getByText('unconfirmed')).toBeTruthy()
    expect(screen.getAllByText('design value')).toHaveLength(1)
    expect(screen.getByText(/Fabrication rows: 0 · Withheld rows: 3/)).toBeTruthy()
    expect(screen.getByText(/Another extraction pass produced rows/)).toBeTruthy()
  })

  it('never presents a withheld cage as approved and offers no approve action', () => {
    render(<EngineReviewPanel items={[G06, { ...G06, status: 'ENGINE_REFUSED', structure_ref: 'P2',
      structure_label: 'Pier P2', cross_pass_conflict: false }]} hasBars />)
    expect(screen.getAllByTestId('engine-review-item')).toHaveLength(2)
    for (const a of screen.getAllByTestId('engine-review-approval')) {
      expect(a.textContent).toMatch(/not approval-ready/i)
    }
    expect(screen.queryByRole('button')).toBeNull()
    expect(document.body.textContent).not.toMatch(/\bapproved\b|ready for fabrication|cleared/i)
    expect(screen.getByText(/The barlist below excludes these cages/)).toBeTruthy()
  })
})

// ── loader: fully withheld vs mixed vs ordinary failures ──────────────────────
function stubFetch(routes: Record<string, { status: number; json: unknown }>) {
  const fetchMock = vi.fn(async (url: string) => {
    const key = Object.keys(routes).find((k) => String(url).endsWith(k))
    const r = key ? routes[key] : { status: 404, json: { detail: 'Not found' } }
    return {
      ok: r.status < 400, status: r.status, statusText: '',
      json: async () => r.json,
    } as Response
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

describe('loadProRowsWithReview', () => {
  it('fully withheld job (409) resolves to zero rows plus the review items', async () => {
    stubFetch({
      '/jobs/J1/rows': { status: 409, json: { detail: 'No fabrication rows were produced…' } },
      '/jobs/J1/engine-review': { status: 200, json: { job_id: 'J1', engine_review: [G06] } },
    })
    const r = await loadProRowsWithReview('J1')
    expect(r.rows).toEqual([])
    expect(r.engineReview).toHaveLength(1)
    expect(r.engineReview[0].approval_ready).toBe(false)
  })

  it('mixed job keeps the valid rows and carries the review items from /rows', async () => {
    const fetchMock = stubFetch({
      '/jobs/J2/rows': { status: 200, json: { total: 1, rows: [{ _row_idx: 0, StructureRef: 'W1' }],
        engine_review: [G06] } },
    })
    const r = await loadProRowsWithReview('J2')
    expect(r.rows).toEqual([{ _row_idx: 0, StructureRef: 'W1' }])
    expect(r.engineReview[0].structure_ref).toBe('DRILLED PIER FOOTING-RBP')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('ordinary job: rows unchanged, no review items', async () => {
    stubFetch({ '/jobs/J3/rows': { status: 200, json: { total: 1, rows: [{ _row_idx: 0 }] } } })
    expect(await loadProRowsWithReview('J3')).toEqual({ rows: [{ _row_idx: 0 }], engineReview: [] })
  })

  it('a 409 with nothing to show, or any other error, still throws', async () => {
    stubFetch({
      '/jobs/J4/rows': { status: 409, json: { detail: 'conflict' } },
      '/jobs/J4/engine-review': { status: 404, json: { detail: 'Not Found' } },
      '/jobs/J5/rows': { status: 404, json: { detail: 'Barlist not yet generated' } },
    })
    await expect(loadProRowsWithReview('J4')).rejects.toBeInstanceOf(ProApiError)
    await expect(loadProRowsWithReview('J5')).rejects.toThrow('Barlist not yet generated')
  })
})

describe('EngineReviewPanel template card', () => {
  const CARD = {
    template: 'Circular Cage',
    fields: {
      hole_diameter_ft: { value: 2.5, class: 'OBSERVED' as const, evidence: null },
      vert_bar_size: { value: '#6', class: 'OBSERVED' as const, evidence: null },
      vert_count: { value: 8, class: 'OBSERVED' as const, evidence: null },
      ring_bar_size: { value: '#4', class: 'OBSERVED' as const, evidence: null },
    },
    missing_required: ['cage_depth_ft'],
    conflicts: [],
    fabrication_rows: 0 as const,
    approval_ready: false as const,
  }

  it('offers no action without a card', () => {
    render(<EngineReviewPanel items={[G06]} hasBars={false} onOpenCard={() => {}} />)
    expect(screen.queryByTestId('engine-review-open-card')).toBeNull()
  })

  it('opens the card and names the blank required field', () => {
    const onOpen = vi.fn()
    render(<EngineReviewPanel items={[{ ...G06, template_card: CARD }]} hasBars={false} onOpenCard={onOpen} />)
    expect(screen.getByText('Fill in: hole depth')).toBeTruthy()
    screen.getByTestId('engine-review-open-card').click()
    expect(onOpen).toHaveBeenCalledWith(CARD, G06.structure_label, 1,
      { structureRef: G06.structure_ref, status: G06.status })
    // still a review item: the card never claims approval
    expect(screen.getByTestId('engine-review-approval').textContent).toMatch(/not approval-ready/i)
  })

  it('hands the withheld cage identity to the opener so the typed values can be banked', () => {
    const onOpen = vi.fn()
    render(<EngineReviewPanel items={[{ ...G06, template_card: CARD }]} hasBars={false} onOpenCard={onOpen} />)
    screen.getByTestId('engine-review-open-card').click()
    expect(onOpen).toHaveBeenCalledWith(CARD, G06.structure_label, G06.page_number, {
      structureRef: G06.structure_ref, status: G06.status,
    })
  })
})
