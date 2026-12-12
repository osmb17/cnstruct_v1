// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import ClearanceApprovalPanel from './ClearanceApprovalPanel'
import type { ProClearanceDecision, ProClearanceDimension, ProClearanceItem, ProClearanceState } from '../proApi'

// What a reviewer reads after deciding a held spiral / brace row: the value in force (and the one it
// replaced), the drawing text of a row tied to no single place, lengths as the barlist writes them,
// and what each decision changed. Synthetic cage, no customer data.

const leg = (over: Partial<ProClearanceDimension> = {}): ProClearanceDimension => ({
  field: 'brace_leg_in', value: 24, class: 'COMPANY_STANDARD', source: 'company_default', label: 'Brace leg',
  kind: 'enter', unit: 'in', min: 6, max: 48, value_origin: 'spiral_estimate', needs_approval: true,
  state: 'approved', head_id: 6, approved_value_in: 20, decided_by: 'user_dane', decided_at: '2026-11-25T10:00:00Z', ...over,
})
const turns = (over: Partial<ProClearanceDimension> = {}): ProClearanceDimension => ({
  field: 'spiral_end_turns', value: 2, class: 'COMPANY_STANDARD', source: 'company_default', label: 'Finishing turns each end',
  kind: 'choose', unit: 'turns', options: [
    { value: 1, source: 'drawing', label: 'Drawing: 1 turn each end', evidence: '1 TURN TOP AND BOTTOM OF SPIRAL' },
    { value: 2, source: 'shop_convention', label: 'Vista standard: 2 turns each end' }],
  needs_approval: true, state: 'missing', head_id: null, approved_value_in: null, decided_by: null, decided_at: null, ...over,
})

function item(over: Partial<ProClearanceItem>): ProClearanceItem {
  return {
    structure_key: '1|P1|Drilled pier P1', structure_ref: 'P1', structure_label: 'Drilled pier P1', page_number: 1,
    family: 'rule_cage_hoops_standard', family_label: 'Circular cage spiral', row_idx: 0,
    bar: { mark: '400', size: '#4', quantity: 1, shape: 'spiral' }, estimated_length: '354-2.25', extent: null,
    clearances: [turns()], other_restrictions: [], calc_fingerprint: 'fp', drawing_revision: 'rev',
    evidence: { text: null, bbox: null, page: 1, review_reasons: [],
      approximate: ['SPIRAL #4 @ 4" SPACING; 1 TURN TOP AND BOTTOM OF SPIRAL', 'SPIRAL #4 @ 4" SPACING'] },
    outcome: { released: false, cut_length: null, cut_length_in: null, blockers: ['finishing turns each end has no approval in force'] },
    ...over,
  }
}
const decision = (over: Partial<ProClearanceDecision>): ProClearanceDecision => ({
  id: 6, job_id: 'J1', structure_key: '1|P1|Drilled pier P1', family: 'rule_cage_rack_braces', field: 'brace_leg_in',
  action: 'approve', value_in: 20, reason: 'Corrected leg', reviewer_id: 'user_dane', reviewer_kind: 'user',
  decided_at: '2026-11-25T10:00:00Z', calc_fingerprint: 'fp', drawing_revision: 'rev',
  original_evidence: JSON.stringify({ value: 24, value_origin: 'spiral_estimate' }), ...over,
} as ProClearanceDecision)

function serve(items: ProClearanceItem[], history: ProClearanceDecision[] = []) {
  const state: ProClearanceState = { job_id: 'J1', items, history, can_approve: true,
    reviewer: { id: 'user_dane', kind: 'user' }, limits: { min_in: 0, max_in: 12, engine_default_in: 3 } }
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(state), { status: 200 })))
  render(<ClearanceApprovalPanel jobId="J1" rowsVersion={1} onRowsChanged={vi.fn(async () => undefined)} />)
}

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

describe('Held row release: what the reviewer reads', () => {
  it('lengths read as the barlist writes them, never decimal inches', async () => {
    serve([item({})])
    expect((await screen.findByTestId('clearance-status')).textContent)
      .toBe('Cut withheld. Estimate 354\'-2 1/4" (estimate only, not for fabrication)')
    cleanup(); vi.unstubAllGlobals()
    serve([item({ clearances: [turns({ state: 'approved', head_id: 5, approved_value_in: 1, decided_by: 'user_dane', decided_at: 't' })],
      outcome: { released: true, cut_length: '338-5.75', cut_length_in: 4061.75, blockers: [] } })])
    expect((await screen.findByTestId('clearance-status')).textContent).toBe('Cut released by the backend: 338\'-5 3/4"')
  })

  it('the value column shows the value in force, and the one a correction replaced', async () => {
    serve([item({ family: 'rule_cage_rack_braces', family_label: 'Rack braces',
      bar: { mark: '401', size: '#4', quantity: 2, shape: 'u_bar' }, clearances: [leg()] })])
    expect((await screen.findByTestId('clearance-dim-brace_leg_in')).textContent).toContain('20" (was 24")')
    cleanup(); vi.unstubAllGlobals()
    serve([item({ clearances: [turns({ state: 'approved', head_id: 5, approved_value_in: 2, decided_by: 'u', decided_at: 't' })] })])
    const cell = (await screen.findByTestId('clearance-dim-spiral_end_turns')).textContent ?? ''
    expect(cell).toContain('2 turns')
    expect(cell).not.toContain('was')
  })

  it('a row tied to no single place shows its drawing text as approximate', async () => {
    serve([item({})])
    const ev = await screen.findByTestId('clearance-evidence')
    expect(ev.textContent).toBe('Drawing text (approximate, not tied to one place on the sheet): '
      + '“SPIRAL #4 @ 4" SPACING; 1 TURN TOP AND BOTTOM OF SPIRAL” · “SPIRAL #4 @ 4" SPACING”')
    expect(screen.getByTestId('held-option-spiral_end_turns-drawing').textContent).toContain('1 TURN TOP AND BOTTOM OF SPIRAL')
  })

  it('the history says what a correction replaced and nothing on a plain confirmation', async () => {
    serve([item({ family: 'rule_cage_rack_braces', family_label: 'Rack braces', clearances: [leg()] })], [
      decision({}),
      decision({ id: 7, field: 'brace_count', value_in: 2, original_evidence: JSON.stringify({ value: 2 }) }),
      decision({ id: 8, action: 'revoke', value_in: null, original_evidence: null }),
    ])
    const rows = await screen.findAllByTestId('clearance-history-row')
    expect(rows[0].textContent).toContain('Approve brace leg 20" (was 24")')
    expect(rows[1].textContent).toContain('Approve brace count 2')
    expect(rows[1].textContent).not.toContain('was')
    expect(rows[2].textContent).toContain('Withdraw brace leg')
  })
})
