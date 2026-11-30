// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ClearanceApprovalPanel from './ClearanceApprovalPanel'
import type {
  ProClearanceDecision, ProClearanceDimension, ProClearanceItem, ProClearanceState,
} from '../proApi'

// Shapes served by VistaProgram /api/v1/jobs/{id}/clearance-approvals
// (docs/CLEARANCE_APPROVAL.md; tests/test_clearance_approval.py).

const stated = (field: string, value: number): ProClearanceDimension => ({
  field, value, class: 'OBSERVED', source: 'drawing', verbatim: `${value}" CLR`, needs_approval: false, state: 'stated',
})
const missing = (field: string, over: Partial<ProClearanceDimension> = {}): ProClearanceDimension => ({
  field, value: 3, class: 'COMPANY_STANDARD', source: 'company_default', needs_approval: true, state: 'missing',
  engine_default_in: 3, head_id: null, approved_value_in: null, decided_by: null, decided_at: null, ...over,
})

function item(over: Partial<ProClearanceItem> = {}): ProClearanceItem {
  return {
    structure_key: '1|P1|Drilled pier cage P1', structure_ref: 'P1', structure_label: 'Drilled pier cage P1',
    page_number: 1, family: 'rule_cage_verticals', family_label: 'Circular cage vertical bars', row_idx: 2,
    bar: { mark: 'S600', size: '#6', quantity: 6, shape: 'straight' }, estimated_length: '9-6',
    extent: { field: 'cage_depth_ft', value: 10, class: 'OBSERVED', source: 'drawing', verbatim: "10'-0\"" },
    clearances: [missing('top_clear_in'), stated('bot_clear_in', 3)],
    evidence: { text: 'VERTICAL REBAR 6#6', bbox: null, page: 1, review_reasons: [] },
    other_restrictions: [], calc_fingerprint: 'fp-A', drawing_revision: 'rev-A',
    outcome: { released: false, cut_length: null, cut_length_in: null, blockers: ['top clearance has no approval in force'] },
    ...over,
  }
}

function payload(items: ProClearanceItem[], over: Partial<ProClearanceState> = {}): ProClearanceState {
  return {
    job_id: 'J1', items, history: [], can_approve: true, reviewer: { id: 'user_dane', kind: 'user' },
    limits: { min_in: 0, max_in: 12, engine_default_in: 3 }, ...over,
  }
}

const decision = (over: Partial<ProClearanceDecision> = {}): ProClearanceDecision => ({
  id: 1, job_id: 'J1', structure_key: '1|P1|Drilled pier cage P1', family: 'rule_cage_verticals',
  field: 'top_clear_in', action: 'approve', value_in: 3, reason: 'Shop standard', reviewer_id: 'user_dane',
  reviewer_kind: 'user', decided_at: '2026-11-12T20:00:00Z', calc_fingerprint: 'fp-A', drawing_revision: 'rev-A', ...over,
})

const approvedTop = (id = 1) => missing('top_clear_in', {
  state: 'approved', head_id: id, approved_value_in: 3, decided_by: 'user_dane', decided_at: '2026-11-12T20:00:00Z',
})
const releasedItem = () => item({
  clearances: [approvedTop(), stated('bot_clear_in', 3)],
  outcome: { released: true, cut_length: '9-6', cut_length_in: 114, blockers: [] },
})

interface Call { method: string; url: string; body: Record<string, unknown> | null }

/** A scripted backend: GET answers `get()`, POST answers `post(call)`. */
function backend(get: () => ProClearanceState | Response,
                 post?: (c: Call) => Record<string, unknown> | Response | Promise<never>) {
  const calls: Call[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const call: Call = { method: init?.method ?? 'GET', url: String(url),
      body: init?.body ? JSON.parse(String(init.body)) : null }
    calls.push(call)
    const out = call.method === 'GET' ? get() : await post!(call)
    return out instanceof Response ? out : new Response(JSON.stringify(out), { status: 200 })
  }))
  return calls
}

const refuse = (status: number, detail: string) => new Response(JSON.stringify({ detail }), { status })

async function show(rowsVersion: unknown = 1) {
  const onRowsChanged = vi.fn(async () => undefined)
  const view = render(<ClearanceApprovalPanel jobId="J1" rowsVersion={rowsVersion} onRowsChanged={onRowsChanged} />)
  return { onRowsChanged, ...view }
}

async function fill(field: 'Top clearance' | 'Bottom clearance', value: string, again = value,
                    opts: { reason?: string; confirm?: boolean } = {}) {
  const u = userEvent.setup()
  await u.type(await screen.findByLabelText(`${field} for P1, inches`), value)
  await u.type(screen.getByLabelText(`${field} for P1, enter again`), again)
  if (opts.reason !== '') {
    await u.type(screen.getByLabelText(`Reason for the ${field.toLowerCase()} of P1`), opts.reason ?? 'Shop standard, confirmed with EOR')
  }
  const form = screen.getByTestId(`clearance-form-${field === 'Top clearance' ? 'top_clear_in' : 'bot_clear_in'}`)
  if (opts.confirm !== false) await u.click(within(form).getByRole('checkbox'))
  await u.click(within(form).getByRole('button', { name: `Approve ${field.toLowerCase()}` }))
}

const posts = (calls: Call[]) => calls.filter((c) => c.method === 'POST')

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('ClearanceApprovalPanel: what it shows', () => {
  it('renders nothing when no family is waiting and nothing was ever decided', async () => {
    const calls = backend(() => payload([]))
    const { container } = await show()
    await waitFor(() => expect(calls.length).toBe(1))
    expect(container.innerHTML).toBe('')
  })

  it('stays hidden against a PRO backend that has no approval endpoint yet', async () => {
    const calls = backend(() => refuse(404, 'Not Found'))
    const { container } = await show()
    await waitFor(() => expect(calls.length).toBe(1))
    expect(container.innerHTML).toBe('')
  })

  it('shows the cage, the family, the estimate, the evidence and which clearance is assumed', async () => {
    backend(() => payload([item()]))
    await show()
    const it = await screen.findByTestId('clearance-item')
    expect(within(it).getAllByText('P1').length).toBeGreaterThan(0)
    expect(within(it).getByText(/Drilled pier cage P1/)).toBeTruthy()
    expect(within(it).getByText(/Circular cage vertical bars/)).toBeTruthy()
    expect(within(it).getByText(/6 × #6, mark S600/)).toBeTruthy()
    expect(screen.getByTestId('clearance-status').textContent).toBe(
      "Cut withheld. Estimate 9'-6\" (estimate only, not for fabrication)")
    expect(screen.getByTestId('clearance-dim-top_clear_in').textContent).toContain('Company default, not on the drawing')
    expect(screen.getByTestId('clearance-dim-top_clear_in').textContent).toContain('Engine assumed 3". Needs approval.')
    expect(screen.getByTestId('clearance-dim-bot_clear_in').textContent).toContain('On the drawing')
    expect(screen.getByTestId('clearance-dim-cage_depth_ft').textContent).toContain('On the drawing')
    expect(screen.getByText('Drawing evidence: VERTICAL REBAR 6#6')).toBeTruthy()
    expect(screen.getByText(/Accept flagged does not release a held row/)).toBeTruthy()
    // only the missing clearance can be approved
    expect(screen.queryByLabelText('Bottom clearance for P1, inches')).toBeNull()
  })

  it('ignores a 200 answer that is not the approval contract', async () => {
    const calls = backend(() => new Response(JSON.stringify({ ok: true, rows: [] }), { status: 200 }))
    const { container } = await show()
    await waitFor(() => expect(calls.length).toBe(1))
    expect(container.innerHTML).toBe('')
  })

  it('a reviewer who is not authorized sees the item and has no way to approve it', async () => {
    backend(() => payload([item()], { can_approve: false, reviewer: null }))
    await show()
    expect((await screen.findByTestId('clearance-reviewer')).textContent).toContain('not authorized to release held rows')
    expect(screen.queryByRole('button', { name: /Approve/ })).toBeNull()
    expect(screen.queryByRole('spinbutton')).toBeNull()
    expect(screen.getByTestId('clearance-status').textContent).toContain('Cut withheld')
  })

  it('shows an unknown state as unknown when the approvals cannot be loaded', async () => {
    backend(() => refuse(500, 'boom'))
    await show()
    expect(await screen.findByText('Held-row approvals could not be loaded.')).toBeTruthy()
    expect(screen.getByText(/stay withheld/)).toBeTruthy()
    expect(screen.queryByText(/released/i)).toBeNull()
  })
})

describe('ClearanceApprovalPanel: approving', () => {
  it('sends nothing without the cage confirmation', async () => {
    const calls = backend(() => payload([item()]))
    await show()
    await fill('Top clearance', '3', '3', { confirm: false })
    expect((await screen.findByTestId('clearance-msg-top_clear_in')).textContent).toBe('Confirm that this is for cage P1.')
    expect(posts(calls)).toHaveLength(0)
  })

  it('sends nothing when the two values differ, the value is missing or the reason is missing', async () => {
    const calls = backend(() => payload([item()]))
    await show()
    await fill('Top clearance', '3', '4')
    expect((await screen.findByTestId('clearance-msg-top_clear_in')).textContent).toBe('Enter the same value twice to confirm it.')
    cleanup()
    await show()
    const u = userEvent.setup()
    await u.click(await screen.findByRole('button', { name: 'Approve top clearance' }))
    expect(screen.getByTestId('clearance-msg-top_clear_in').textContent).toBe('Enter the top clearance in inches.')
    cleanup()
    await show()
    await fill('Top clearance', '3', '3', { reason: '' })
    expect(screen.getByTestId('clearance-msg-top_clear_in').textContent).toBe('Give the reason: where this value comes from.')
    expect(posts(calls)).toHaveLength(0)
  })

  it('a confirmed approval is sent as the contract defines it and shows the backend-confirmed release', async () => {
    let server = payload([item()])
    const calls = backend(() => server, () => {
      server = payload([releasedItem()], { history: [decision()] })
      return { ...server, decision: decision(), created: true }
    })
    const { onRowsChanged } = await show()
    await fill('Top clearance', '3')
    expect((await screen.findByTestId('clearance-msg-top_clear_in')).textContent).toBe(
      "Approval recorded. The backend released the cut: 9'-6\".")
    expect(screen.getByTestId('clearance-status').textContent).toBe("Cut released by the backend: 9'-6\"")
    const [post] = posts(calls)
    expect(post.url).toMatch(/\/api\/v1\/jobs\/J1\/clearance-approvals$/)
    expect(Object.keys(post.body!).sort()).toEqual([
      'calc_fingerprint', 'confirm_structure_ref', 'confirm_value_in', 'expected_head_id', 'family', 'field',
      'reason', 'request_id', 'structure_key', 'value_in'])      // no reviewer, name or time is ever sent
    expect(post.body).toMatchObject({
      structure_key: '1|P1|Drilled pier cage P1', family: 'rule_cage_verticals', field: 'top_clear_in',
      value_in: 3, confirm_value_in: 3, confirm_structure_ref: 'P1', calc_fingerprint: 'fp-A', expected_head_id: null,
      reason: 'Shop standard, confirmed with EOR' })
    expect(String(post.body!.request_id).length).toBeGreaterThanOrEqual(8)
    expect(onRowsChanged).toHaveBeenCalledTimes(1)                // the barlist is re-read from the backend
    expect(screen.getByTestId('clearance-html-note').textContent).toContain('barlist_interactive.html')
    expect(screen.getAllByTestId('clearance-history-row')).toHaveLength(1)
  })

  it('says so when the approval is recorded but the cut stays withheld for another reason', async () => {
    const held = item({
      other_restrictions: ['pdf_comment_pending'],
      clearances: [approvedTop(), stated('bot_clear_in', 3)],
      outcome: { released: false, cut_length: null, cut_length_in: null,
        blockers: ['pdf_comment_pending: this row is also restricted for another reason'] },
    })
    let server = payload([item({ other_restrictions: ['pdf_comment_pending'] })])
    backend(() => server, () => {
      server = payload([held], { history: [decision()] })
      return { ...server, decision: decision(), created: true }
    })
    const { onRowsChanged } = await show()
    expect((await screen.findByTestId('clearance-other-restrictions')).textContent).toContain(
      'A decision here does not resolve this')
    await fill('Top clearance', '3')
    expect((await screen.findByTestId('clearance-msg-top_clear_in')).textContent).toBe(
      'Approval recorded. The cut is still withheld: pdf_comment_pending: this row is also restricted for another reason.')
    expect(screen.getByTestId('clearance-status').textContent).toContain('Cut withheld')
    expect(screen.queryByText(/released by the backend/)).toBeNull()
    expect(screen.queryByTestId('clearance-html-note')).toBeNull()
    expect(onRowsChanged).toHaveBeenCalled()
  })

  it('two missing clearances: the cut is released only after both are approved', async () => {
    const both = () => item({
      clearances: [missing('top_clear_in'), missing('bot_clear_in')],
      outcome: { released: false, cut_length: null, cut_length_in: null,
        blockers: ['top clearance has no approval in force', 'bottom clearance has no approval in force'] } })
    const topOnly = item({
      clearances: [approvedTop(1), missing('bot_clear_in')],
      outcome: { released: false, cut_length: null, cut_length_in: null,
        blockers: ['bottom clearance has no approval in force'] } })
    const done = item({
      clearances: [approvedTop(1), missing('bot_clear_in', { state: 'approved', head_id: 2, approved_value_in: 4,
        decided_by: 'user_dane', decided_at: '2026-11-12T20:01:00Z' })],
      outcome: { released: true, cut_length: '9-5', cut_length_in: 113, blockers: [] } })
    let server = payload([both()])
    const calls = backend(() => server, (c) => {
      server = c.body!.field === 'top_clear_in' ? payload([topOnly]) : payload([done])
      return { ...server, decision: decision(), created: true }
    })
    await show()
    expect(await screen.findByLabelText('Bottom clearance for P1, inches')).toBeTruthy()
    await fill('Top clearance', '3')
    expect((await screen.findByTestId('clearance-msg-top_clear_in')).textContent).toBe(
      'Approval recorded. The cut is still withheld: bottom clearance has no approval in force.')
    expect(screen.getByTestId('clearance-status').textContent).toContain('Cut withheld')
    await fill('Bottom clearance', '4')
    await waitFor(() => expect(screen.getByTestId('clearance-status').textContent).toBe("Cut released by the backend: 9'-5\""))
    // the earlier "still withheld" message is gone once the state it described is gone
    expect(screen.queryByTestId('clearance-msg-top_clear_in')).toBeNull()
    expect(screen.getByTestId('clearance-msg-bot_clear_in').textContent).toBe(
      "Approval recorded. The backend released the cut: 9'-5\".")
    expect(posts(calls).map((c) => [c.body!.field, c.body!.value_in])).toEqual([['top_clear_in', 3], ['bot_clear_in', 4]])
  })
})

describe('ClearanceApprovalPanel: refusals and failures', () => {
  it('a stale revision is refused, nothing is shown as approved and the latest state is loaded', async () => {
    let server = payload([item()])
    const calls = backend(() => server, () => {
      server = payload([item({ calc_fingerprint: 'fp-B', estimated_length: '11-6' })])
      return refuse(409, "This cage's engineering inputs changed since you loaded it. Reload and review it again.")
    })
    const { onRowsChanged } = await show()
    await fill('Top clearance', '3')
    const msg = await screen.findByTestId('clearance-msg-top_clear_in')
    expect(msg.getAttribute('role')).toBe('alert')
    expect(msg.textContent).toContain('engineering inputs changed')
    expect(msg.textContent).toContain('Nothing was recorded')
    await waitFor(() => expect(screen.getByTestId('clearance-status').textContent).toContain("Estimate 11'-6\""))
    expect(screen.queryByText(/released by the backend/)).toBeNull()
    expect(onRowsChanged).toHaveBeenCalled()
    // what was typed is kept, but the cage must be confirmed again on the new calculation
    const form = screen.getByTestId('clearance-form-top_clear_in')
    expect((within(form).getByRole('checkbox') as HTMLInputElement).checked).toBe(false)
    expect((screen.getByLabelText('Top clearance for P1, inches') as HTMLInputElement).value).toBe('3')
    const u = userEvent.setup()
    await u.click(within(form).getByRole('checkbox'))
    await u.click(within(form).getByRole('button', { name: 'Approve top clearance' }))
    // the next attempt quotes the calculation now on screen
    await waitFor(() => expect(posts(calls)).toHaveLength(2))
    expect(posts(calls)[1].body!.calc_fingerprint).toBe('fp-B')
    expect(posts(calls)[1].body!.request_id).not.toBe(posts(calls)[0].body!.request_id)
  })

  it('a reviewer the backend does not authorize is told so and nothing changes', async () => {
    backend(() => payload([item()]), () => refuse(403, 'You are not authorized to approve engineering clearances.'))
    await show()
    await fill('Top clearance', '3')
    expect((await screen.findByTestId('clearance-msg-top_clear_in')).textContent).toBe(
      'You are not authorized to release held rows. Nothing was recorded.')
    expect(screen.getByTestId('clearance-status').textContent).toContain('Cut withheld')
  })

  it('a value the backend rejects is reported and nothing is shown as approved', async () => {
    backend(() => payload([item()]), () => refuse(422, 'Clearance must be between 0 and 12 inches (the range the cage engine accepts).'))
    await show()
    await fill('Top clearance', '40')
    expect((await screen.findByTestId('clearance-msg-top_clear_in')).textContent).toContain('between 0 and 12 inches')
    expect(screen.getByTestId('clearance-status').textContent).toContain('Cut withheld')
  })

  it('a dropped connection claims nothing, and the retry reuses the same request id', async () => {
    let fail = true
    let server = payload([item()])
    const calls = backend(() => server, () => {
      if (fail) { fail = false; return Promise.reject(new TypeError('Load failed')) }
      server = payload([releasedItem()], { history: [decision()] })
      return { ...server, decision: decision(), created: false }
    })
    await show()
    await fill('Top clearance', '3')
    expect((await screen.findByTestId('clearance-msg-top_clear_in')).textContent).toContain('it is not known whether this was recorded')
    expect(screen.getByTestId('clearance-status').textContent).toContain('Cut withheld')
    const form = screen.getByTestId('clearance-form-top_clear_in')
    await userEvent.setup().click(within(form).getByRole('button', { name: 'Approve top clearance' }))
    await waitFor(() => expect(screen.getByTestId('clearance-status').textContent).toBe("Cut released by the backend: 9'-6\""))
    const [a, b] = posts(calls)
    expect(a.body!.request_id).toBe(b.body!.request_id)
  })
})

describe('ClearanceApprovalPanel: history, withdrawal and refresh', () => {
  it('lists every decision with what it means now, including withdrawals and superseded approvals', async () => {
    const p2 = item({
      structure_key: '1|P2|Pier P2', structure_ref: 'P2', structure_label: 'Pier P2', calc_fingerprint: 'fp-new',
      clearances: [missing('top_clear_in', { state: 'superseded', head_id: 4, decided_by: 'user_dane',
        decided_at: '2026-11-12T19:00:00Z' }), stated('bot_clear_in', 3)],
    })
    backend(() => payload([releasedItem(), p2], { history: [
      decision({ id: 1, value_in: 4 }),
      decision({ id: 2, action: 'revoke', value_in: null, reason: 'EOR asked for 3' }),
      decision({ id: 3 }),
      decision({ id: 4, structure_key: '1|P2|Pier P2', calc_fingerprint: 'fp-old' }),
    ] }))
    // releasedItem's head is #1 in the fixture; point it at #3 for this history
    const state = payload([{ ...releasedItem(), clearances: [approvedTop(3), stated('bot_clear_in', 3)] }, p2])
    vi.unstubAllGlobals()
    backend(() => ({ ...state, history: [
      decision({ id: 1, value_in: 4 }),
      decision({ id: 2, action: 'revoke', value_in: null, reason: 'EOR asked for 3' }),
      decision({ id: 3 }),
      decision({ id: 4, structure_key: '1|P2|Pier P2', calc_fingerprint: 'fp-old' }),
    ] }))
    await show()
    const rows = await screen.findAllByTestId('clearance-history-row')
    expect(rows.map((r) => r.lastElementChild!.textContent)).toEqual([
      'Replaced by a later decision', 'Withdrawal', 'In force', 'Superseded: the engineering inputs changed'])
    expect(rows[0].textContent).toContain('Approve top clearance 4"')
    expect(rows[1].textContent).toContain('Withdraw top clearance')
    expect(rows[1].textContent).toContain('EOR asked for 3')
    expect(rows[3].textContent).toContain('P2')
    expect(screen.getAllByTestId('clearance-dim-top_clear_in')[1].textContent).toContain(
      'An earlier approval no longer applies: the engineering inputs changed')
    expect(screen.getAllByTestId('clearance-status')[1].textContent).toContain('Cut withheld')
  })

  it('withdrawing an approval is sent to the backend and the cut is shown withheld again', async () => {
    let server = payload([releasedItem()], { history: [decision()] })
    const calls = backend(() => server, () => {
      const revoked = decision({ id: 2, action: 'revoke', value_in: null, reason: 'EOR asked for 4 inches' })
      server = payload([item({ clearances: [missing('top_clear_in', { state: 'revoked', head_id: 2,
        decided_by: 'user_dane', decided_at: '2026-11-12T20:05:00Z' }), stated('bot_clear_in', 3)] })],
        { history: [decision(), revoked] })
      return { ...server, decision: revoked, created: true }
    })
    const { onRowsChanged } = await show()
    const u = userEvent.setup()
    await u.click(await screen.findByRole('button', { name: 'Withdraw approval' }))
    expect(screen.getByTestId('clearance-msg-top_clear_in').textContent).toBe('Give the reason for withdrawing.')
    expect(posts(calls)).toHaveLength(0)
    await u.type(screen.getByLabelText('Reason for withdrawing the top clearance approval for P1'), 'EOR asked for 4 inches')
    await u.click(screen.getByRole('button', { name: 'Withdraw approval' }))
    await waitFor(() => expect(screen.getByTestId('clearance-status').textContent).toContain('Cut withheld'))
    const [post] = posts(calls)
    expect(post.url).toMatch(/\/clearance-approvals\/revoke$/)
    expect(post.body).toMatchObject({ field: 'top_clear_in', reason: 'EOR asked for 4 inches', expected_head_id: 1 })
    expect(Object.keys(post.body!).sort()).toEqual(
      ['expected_head_id', 'family', 'field', 'reason', 'request_id', 'structure_key'])
    expect(screen.getAllByTestId('clearance-history-row')).toHaveLength(2)
    expect(screen.queryByTestId('clearance-html-note')).toBeNull()
    expect(onRowsChanged).toHaveBeenCalled()
  })

  it('reloads from the backend whenever the barlist is reloaded, so a cached state is never kept', async () => {
    let server = payload([releasedItem()], { history: [decision()] })
    const calls = backend(() => server)
    const { rerender } = await show(1)
    expect((await screen.findByTestId('clearance-status')).textContent).toBe("Cut released by the backend: 9'-6\"")
    // the job was re-run: the approval no longer applies
    server = payload([item({ calc_fingerprint: 'fp-B', clearances: [missing('top_clear_in', { state: 'superseded', head_id: 1 }),
      stated('bot_clear_in', 3)] })], { history: [decision()] })
    rerender(<ClearanceApprovalPanel jobId="J1" rowsVersion={2} onRowsChanged={async () => undefined} />)
    await waitFor(() => expect(screen.getByTestId('clearance-status').textContent).toContain('Cut withheld'))
    expect(calls.filter((c) => c.method === 'GET')).toHaveLength(2)
    expect(screen.getByTestId('clearance-history-row').lastElementChild!.textContent).toBe(
      'Superseded: the engineering inputs changed')
  })

  it('a cage confirmation does not carry over to a recalculated cage', async () => {
    let server = payload([item()])
    const calls = backend(() => server)
    const { rerender } = await show(1)
    const u = userEvent.setup()
    await u.type(await screen.findByLabelText('Top clearance for P1, inches'), '3')
    await u.type(screen.getByLabelText('Top clearance for P1, enter again'), '3')
    await u.type(screen.getByLabelText('Reason for the top clearance of P1'), 'Shop standard')
    const form = screen.getByTestId('clearance-form-top_clear_in')
    await u.click(within(form).getByRole('checkbox'))
    expect((within(form).getByRole('checkbox') as HTMLInputElement).checked).toBe(true)
    // the barlist is reloaded after a recalculation elsewhere: the cage now has another fingerprint
    server = payload([item({ calc_fingerprint: 'fp-B', extent: { ...item().extent!, value: 12 } })])
    rerender(<ClearanceApprovalPanel jobId="J1" rowsVersion={2} onRowsChanged={async () => undefined} />)
    await waitFor(() => expect(screen.getByTestId('clearance-dim-cage_depth_ft').textContent).toContain('12 ft'))
    const box = within(screen.getByTestId('clearance-form-top_clear_in')).getByRole('checkbox') as HTMLInputElement
    expect(box.checked).toBe(false)
    await u.click(within(screen.getByTestId('clearance-form-top_clear_in')).getByRole('button', { name: 'Approve top clearance' }))
    expect(screen.getByTestId('clearance-msg-top_clear_in').textContent).toBe(
      'Cage P1 was recalculated since you confirmed it. Check the values above and confirm again.')
    expect(posts(calls)).toHaveLength(0)
    // confirming the new calculation sends the new fingerprint
    await u.click(box)
    expect(box.checked).toBe(true)
  })
})
