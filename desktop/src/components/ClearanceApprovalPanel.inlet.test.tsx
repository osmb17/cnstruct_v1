// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ClearanceApprovalPanel from './ClearanceApprovalPanel'
import type { ProClearanceDimension, ProClearanceItem, ProClearanceState } from '../proApi'

// Held inlet height and inlet count, as served by VistaProgram /clearance-approvals
// (tests/test_inlet_release.py). One decision covers every bar of the inlet, so the item
// has no single bar. Synthetic inlet, no customer data.

const height = (over: Partial<ProClearanceDimension> = {}): ProClearanceDimension => ({
  field: 'inlet_height_in', value: 54, class: 'DERIVED', source: 'inferred', label: 'Inlet height',
  kind: 'enter', unit: 'in', min: 24, max: 78, options: [], why: 'top elev 102.50 - flowline 98.00',
  needs_approval: true, state: 'missing', head_id: null, approved_value_in: null, decided_by: null, decided_at: null,
  ...over,
})
const count = (over: Partial<ProClearanceDimension> = {}): ProClearanceDimension => ({
  field: 'inlet_count', value: 3, class: 'INFERRED', source: 'inferred', label: 'Inlet count',
  kind: 'enter', unit: 'inlets', min: 1, max: 500, options: [], why: '3 inlet(s) read: DI-1',
  needs_approval: true, state: 'missing', head_id: null, ...over,
})

function inlet(over: Partial<ProClearanceItem> = {}): ProClearanceItem {
  return {
    structure_key: '1|DI-1|Type G1 inlet', structure_ref: 'DI-1', structure_label: 'Type G1 inlet',
    page_number: 1, family: 'inlet', family_label: 'Inlet height (all bars of this inlet)', row_idx: null,
    bar: null, estimated_length: null, extent: null, clearances: [height()],
    evidence: { text: 'top elev 102.50 - flowline 98.00', bbox: null, page: 1, review_reasons: [] },
    other_restrictions: [], calc_fingerprint: 'fp-H', drawing_revision: 'rev-A',
    outcome: { released: false, cut_length: null, cut_length_in: null, rows: 7,
      blockers: ['inlet height has no approval in force'] },
    ...over,
  }
}
function inletCount(over: Partial<ProClearanceItem> = {}): ProClearanceItem {
  return {
    ...inlet(), family: 'structure', family_label: 'Inlet count', clearances: [count()], calc_fingerprint: 'fp-C',
    outcome: { released: false, cut_length: null, cut_length_in: null, inlet_count: null,
      blockers: ['inlet count has no approval in force'] },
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

describe('Held inlet height: confirm or correct, one decision for the whole inlet', () => {
  it('shows the inlet, its worked-out height in feet and inches, and that every bar waits on it', async () => {
    backend(() => payload([inlet()]), () => ({}))
    show()
    const item = await screen.findByTestId('clearance-item')
    expect(item.textContent).toContain('DI-1')
    expect(item.textContent).toContain('all 7 bars of this inlet')
    expect(within(item).getByTestId('clearance-status').textContent).toBe(
      'Cuts withheld for all 7 bars of this inlet (estimates only, not for fabrication)')
    expect(within(item).getByTestId('clearance-dim-inlet_height_in').textContent).toContain('4\'-6"')
    const form = within(item).getByTestId('clearance-form-inlet_height_in')
    expect(form.textContent).toContain('for inlet DI-1')
    expect(form.textContent).not.toContain('cage')
  })

  it('sends the corrected height and reports every bar released', async () => {
    const released = inlet({
      clearances: [height({ state: 'approved', head_id: 5, approved_value_in: 60, decided_by: 'user_dane', decided_at: 't' })],
      outcome: { released: true, cut_length: null, cut_length_in: null, rows: 7, blockers: [] },
    })
    let current = payload([inlet()])
    const calls = backend(() => current, () => { current = payload([released]); return current as unknown as Record<string, unknown> })
    show()
    const u = userEvent.setup()
    const form = await screen.findByTestId('clearance-form-inlet_height_in')
    await u.type(within(form).getByLabelText('Inlet height for DI-1, inches'), '60')
    await u.type(within(form).getByLabelText('Inlet height for DI-1, enter again'), '60')
    await u.type(within(form).getByLabelText('Reason for the inlet height of DI-1'), 'Rim and invert on the profile sheet')
    const box = within(form).getByRole('checkbox')
    expect(box.parentElement?.textContent).toContain('I confirm this inlet height is right for inlet DI-1: all 7 bars of this inlet.')
    await u.click(box)
    await u.click(within(form).getByRole('button', { name: 'Approve inlet height' }))
    const post = calls.find((c) => c.method === 'POST')!
    expect(post.body).toMatchObject({ field: 'inlet_height_in', family: 'inlet', value_in: 60, confirm_value_in: 60,
      confirm_structure_ref: 'DI-1' })
    expect((await screen.findByTestId('clearance-msg-inlet_height_in')).textContent).toBe(
      'Approval recorded. The backend released all 7 bars of this inlet.')
    expect(screen.getByTestId('clearance-status').textContent).toBe('Released by the backend: all 7 bars of this inlet')
    expect(screen.getByTestId('clearance-dim-inlet_height_in').textContent).toContain('5\'-0" (was 4\'-6")')
  })
})

describe('Held inlet count: changes no bar', () => {
  it('shows the count in inlets and, once approved, the confirmed count', async () => {
    backend(() => payload([inletCount({
      clearances: [count({ state: 'approved', head_id: 6, approved_value_in: 3, decided_by: 'user_dane', decided_at: 't' })],
      outcome: { released: true, cut_length: null, cut_length_in: null, inlet_count: 3, blockers: [] },
    })]), () => ({}))
    show()
    const item = await screen.findByTestId('clearance-item')
    expect(within(item).getByTestId('clearance-status').textContent).toBe('Count confirmed: 3 inlets')
    expect(within(item).getByTestId('clearance-dim-inlet_count').textContent).toContain('3 inlets')
  })

  it('a count not yet confirmed says no total uses it', async () => {
    backend(() => payload([inletCount()]), () => ({}))
    show()
    expect((await screen.findByTestId('clearance-status')).textContent).toBe(
      'Count not confirmed. No total uses it yet; no bar changes.')
  })
})
