// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ClearanceApprovalPanel from './ClearanceApprovalPanel'
import type { ProClearanceDimension, ProClearanceItem, ProClearanceState } from '../proApi'

// Held spiral and rack-brace rows, as served by VistaProgram /clearance-approvals
// (tests/test_held_value_release.py). Synthetic cage, no customer data.

const turns = (over: Partial<ProClearanceDimension> = {}): ProClearanceDimension => ({
  field: 'spiral_end_turns', value: 2, class: 'COMPANY_STANDARD', source: 'company_default',
  label: 'Finishing turns each end', kind: 'choose', unit: 'turns', rule_id: 'VISTA-SPIRAL-TURNS-001',
  options: [
    { value: 1.5, source: 'drawing', label: 'Drawing: 1.5 turns each end' },
    { value: 2, source: 'shop_convention', rule_id: 'VISTA-SPIRAL-TURNS-001', label: 'Vista standard (VISTA-SPIRAL-TURNS-001): 2 turns each end' },
  ],
  printed: { value: 1.5, class: 'OBSERVED' },
  needs_approval: true, state: 'missing', head_id: null, approved_value_in: null, decided_by: null, decided_at: null, ...over,
})
const leg = (over: Partial<ProClearanceDimension> = {}): ProClearanceDimension => ({
  field: 'brace_leg_in', value: 24, class: 'COMPANY_STANDARD', source: 'company_default', label: 'Brace leg',
  kind: 'enter', unit: 'in', min: 6, max: 48, value_origin: 'spiral_estimate', why: 'spiral cage: legs estimated at 2\'-0"',
  needs_approval: true, state: 'missing', head_id: null, ...over,
})
const count = (over: Partial<ProClearanceDimension> = {}): ProClearanceDimension => ({
  field: 'brace_count', value: 2, class: 'COMPANY_STANDARD', source: 'company_default', label: 'Brace count',
  kind: 'confirm', unit: 'bars', options: [{ value: 2, source: 'shop_default', label: '2 braces (shown)' }],
  needs_approval: true, state: 'missing', head_id: null, ...over,
})

function spiral(over: Partial<ProClearanceItem> = {}): ProClearanceItem {
  return {
    structure_key: '1|P1|Drilled pier cage P1', structure_ref: 'P1', structure_label: 'Drilled pier cage P1',
    page_number: 1, family: 'rule_cage_hoops_standard', family_label: 'Circular cage spiral', row_idx: 0,
    bar: { mark: '400', size: '#4', quantity: 1, shape: 'spiral' }, estimated_length: '270-11', extent: null,
    clearances: [turns()], evidence: { text: '1 1/2 TURNS TOP AND BOTTOM OF SPIRAL', bbox: null, page: 1, review_reasons: [] },
    other_restrictions: [], calc_fingerprint: 'fp-S', drawing_revision: 'rev-A',
    outcome: { released: false, cut_length: null, cut_length_in: null, blockers: ['finishing turns each end has no approval in force'] },
    ...over,
  }
}
function braces(over: Partial<ProClearanceItem> = {}): ProClearanceItem {
  return {
    ...spiral(), family: 'rule_cage_rack_braces', family_label: 'Rack braces', row_idx: 1,
    bar: { mark: '401', size: '#4', quantity: 2, shape: 'u_bar' }, estimated_length: '5-11',
    clearances: [leg(), count()], calc_fingerprint: 'fp-B', evidence: { text: null, bbox: null, page: 1, review_reasons: [] },
    outcome: { released: false, cut_length: null, cut_length_in: null,
      blockers: ['brace leg has no approval in force', 'brace count has no approval in force'] },
    ...over,
  }
}
const payload = (items: ProClearanceItem[]): ProClearanceState => ({
  job_id: 'J1', items, history: [], can_approve: true, reviewer: { id: 'user_dane', kind: 'user' },
  limits: { min_in: 0, max_in: 12, engine_default_in: 3 },
})

interface Call { method: string; body: Record<string, unknown> | null }
function backend(get: () => ProClearanceState, post: (c: Call) => Record<string, unknown>) {
  const calls: Call[] = []
  vi.stubGlobal('fetch', vi.fn(async (_url: string, init?: RequestInit) => {
    const call = { method: init?.method ?? 'GET', body: init?.body ? JSON.parse(String(init.body)) : null }
    calls.push(call)
    return new Response(JSON.stringify(call.method === 'GET' ? get() : post(call)), { status: 200 })
  }))
  return calls
}
const show = () => render(<ClearanceApprovalPanel jobId="J1" rowsVersion={1} onRowsChanged={vi.fn(async () => undefined)} />)

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('Held spiral: pick the drawing value or the Vista standard', () => {
  it('shows both choices with their source and no typed value box', async () => {
    backend(() => payload([spiral()]), () => ({}))
    show()
    const form = await screen.findByTestId('clearance-form-spiral_end_turns')
    expect(within(form).getAllByRole('radio')).toHaveLength(2)
    expect(within(form).getByTestId('held-option-spiral_end_turns-drawing').textContent).toContain('On the drawing')
    expect(within(form).getByTestId('held-option-spiral_end_turns-shop_convention').textContent).toContain('Vista standard')
    expect(within(form).queryByRole('spinbutton')).toBeNull()
    expect(screen.getByTestId('clearance-dim-spiral_end_turns').textContent).toContain('2 turns')
    expect(screen.queryByTestId('clearance-dim-cage_depth_ft')).toBeNull()        // no extent for a spiral
    expect(screen.getByText('Drawing evidence: 1 1/2 TURNS TOP AND BOTTOM OF SPIRAL')).toBeTruthy()
  })

  it('sends nothing until a choice is picked', async () => {
    const calls = backend(() => payload([spiral()]), () => ({}))
    show()
    const u = userEvent.setup()
    await u.click(await screen.findByRole('button', { name: 'Use this finishing turns each end' }))
    expect(screen.getByTestId('clearance-msg-spiral_end_turns').textContent).toBe('Pick the finishing turns each end for this job.')
    expect(calls.filter((c) => c.method === 'POST')).toHaveLength(0)
  })

  it('sends the picked value and shows the backend recalculated cut', async () => {
    let server = payload([spiral()])
    const calls = backend(() => server, () => {
      server = payload([spiral({ clearances: [turns({ state: 'approved', head_id: 7, approved_value_in: 1.5, decided_by: 'user_dane', decided_at: 't' })],
        outcome: { released: true, cut_length: '264-7.75', cut_length_in: 3175.7, blockers: [] } })])
      return { ...server, decision: {}, created: true }
    })
    show()
    const u = userEvent.setup()
    const form = await screen.findByTestId('clearance-form-spiral_end_turns')
    await u.click(within(form).getByTestId('held-option-spiral_end_turns-drawing').querySelector('input')!)
    await u.type(within(form).getByLabelText('Reason for the finishing turns each end of P1'), 'Engineer wants the printed turns')
    await u.click(within(form).getByRole('checkbox'))
    await u.click(within(form).getByRole('button', { name: 'Use this finishing turns each end' }))
    expect((await screen.findByTestId('clearance-msg-spiral_end_turns')).textContent).toBe(
      "Approval recorded. The backend released the cut: 264'-7 3/4\".")
    const post = calls.find((c) => c.method === 'POST')!
    expect(post.body).toMatchObject({ family: 'rule_cage_hoops_standard', field: 'spiral_end_turns',
      value_in: 1.5, confirm_value_in: 1.5, calc_fingerprint: 'fp-S', confirm_structure_ref: 'P1' })
    expect(screen.getByTestId('clearance-status').textContent).toBe("Cut released by the backend: 264'-7 3/4\"")
  })
})

describe('Held rack braces: confirm or correct the leg, confirm the count', () => {
  it('enters a corrected leg twice and keeps the braces held while the count is open', async () => {
    let server = payload([braces()])
    const calls = backend(() => server, () => {
      server = payload([braces({ clearances: [leg({ state: 'approved', head_id: 3, approved_value_in: 18 }), count()],
        outcome: { released: false, cut_length: null, cut_length_in: null, blockers: ['brace count has no approval in force'] } })])
      return { ...server, decision: {}, created: true }
    })
    show()
    const u = userEvent.setup()
    const form = await screen.findByTestId('clearance-form-brace_leg_in')
    expect(form.textContent).toContain('Shown: 24". Confirm it or enter the corrected value.')
    await u.type(within(form).getByLabelText('Brace leg for P1, inches'), '18')
    await u.type(within(form).getByLabelText('Brace leg for P1, enter again'), '18')
    await u.type(within(form).getByLabelText('Reason for the brace leg of P1'), 'Shop sheet for this job')
    await u.click(within(form).getByRole('checkbox'))
    await u.click(within(form).getByRole('button', { name: 'Approve brace leg' }))
    expect((await screen.findByTestId('clearance-msg-brace_leg_in')).textContent).toBe(
      'Approval recorded. The cut is still withheld: brace count has no approval in force.')
    expect(calls.find((c) => c.method === 'POST')!.body).toMatchObject({ field: 'brace_leg_in', value_in: 18, confirm_value_in: 18 })
  })

  it('confirms the shown count with a tick, never a typed number', async () => {
    const calls = backend(() => payload([braces()]), () => ({ ...payload([braces()]), decision: {}, created: true }))
    show()
    const u = userEvent.setup()
    const form = await screen.findByTestId('clearance-form-brace_count')
    expect(within(form).queryByRole('spinbutton')).toBeNull()
    expect(form.textContent).toContain('A different count needs a re-run.')
    await u.click(within(form).getByTestId('held-option-brace_count-shop_default').querySelector('input')!)
    await u.type(within(form).getByLabelText('Reason for the brace count of P1'), 'Two braces, as always')
    const boxes = within(form).getAllByRole('checkbox')
    await u.click(boxes[boxes.length - 1])
    await u.click(within(form).getByRole('button', { name: 'Approve brace count' }))
    expect(calls.find((c) => c.method === 'POST')!.body).toMatchObject({ field: 'brace_count', value_in: 2, confirm_value_in: 2 })
  })
})
