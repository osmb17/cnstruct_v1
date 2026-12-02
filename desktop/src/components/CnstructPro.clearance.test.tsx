// @vitest-environment jsdom
// PRO clearance approval inside the real review workspace (osmb17/VistaProgram#49).
// Drives CnstructPro against a fake PRO API: the panel mounts with the job, and the
// shop export is built from the backend's current rows, never from this screen's copy.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import fixture from '../__fixtures__/proEvidenceContract.pr4.json'

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { 'Content-Type': 'application/json' } })

const OWN = 'J_CLR1'
const completed = { job_id: OWN, status: 'completed', filename: 'pier.pdf', page_count: 1 }

/** One withheld vertical family, as /clearance-approvals serves it. */
const approvals = {
  job_id: OWN,
  items: [{
    structure_key: '1|P1|Drilled pier cage P1', structure_ref: 'P1', structure_label: 'Drilled pier cage P1',
    page_number: 1, family: 'rule_cage_verticals', family_label: 'Circular cage vertical bars', row_idx: 0,
    bar: { mark: '500', size: '#5', quantity: 7, shape: 'straight' }, estimated_length: '9-6',
    extent: { field: 'cage_depth_ft', value: 10, class: 'OBSERVED', source: 'drawing', verbatim: "10'-0\"" },
    clearances: [
      { field: 'top_clear_in', value: 3, class: 'COMPANY_STANDARD', source: 'company_default', needs_approval: true,
        state: 'missing', engine_default_in: 3, head_id: null, approved_value_in: null, decided_by: null, decided_at: null },
      { field: 'bot_clear_in', value: 3, class: 'OBSERVED', source: 'drawing', verbatim: '3" CLR', needs_approval: false, state: 'stated' },
    ],
    evidence: { text: 'VERTICAL REBAR 7#5', bbox: null, page: 1, review_reasons: [] },
    other_restrictions: [], calc_fingerprint: 'fp-A', drawing_revision: 'rev-A',
    outcome: { released: false, cut_length: null, cut_length_in: null, blockers: ['top clearance has no approval in force'] },
  }],
  history: [], can_approve: true, reviewer: { id: 'user_a', kind: 'user' },
  limits: { min_in: 0, max_in: 12, engine_default_in: 3 },
}

let calls: { path: string; method: string; body: unknown }[] = []
/** What the backend's /rows would currently serve for row 0's cut length. */
let backendCut = ''

function rowsNow() {
  // Row 0 is the cage under review; the other rows carry a released cut so only row 0 decides the export.
  const rows = fixture.rows.rows.map((r, i) => (i === 0 ? { ...r, CutLength: backendCut, CutLengthFinal: backendCut }
    : { ...r, CutLength: '5-0', CutLengthFinal: '5-0' }))
  return { ...fixture.rows, job_id: OWN, rows }
}

function fakeApi() {
  calls = []
  vi.stubGlobal('fetch', vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
    const url = new URL(String(input instanceof Request ? input.url : input), 'http://127.0.0.1:8081')
    const path = url.pathname
    const method = (init?.method ?? 'GET').toUpperCase()
    calls.push({ path, method, body: init?.body ? JSON.parse(String(init.body)) : null })
    if (path === `/api/v1/jobs/${OWN}`) return json(completed)
    if (path === `/api/v1/jobs/${OWN}/rows`) return json(rowsNow())
    if (path === `/api/v1/jobs/${OWN}/clearance-approvals`) return json(approvals)
    if (path.startsWith('/api/export_bars/')) return new Response('xlsx', { status: 200 })
    if (path.endsWith('/artifacts')) return json({ artifacts: [] })
    if (path.endsWith('/markups') || path.endsWith('/calibration')) return json([])
    if (path.endsWith('/sheets')) return json({ sheets: [] })
    if (path.endsWith('/feedback')) return json({ low_confidence: false, comment: '' })
    if (/\/pages\/\d+\/info$/.test(path)) return json({ width: 1000, height: 800 })
    return json({})
  }))
}

async function mount() {
  window.history.replaceState(null, '', `/?cnMode=pro&job=${OWN}`)
  vi.resetModules()
  const { default: CnstructPro } = await import('./CnstructPro')
  return render(<CnstructPro seedJobId={OWN} />)
}

beforeEach(() => {
  Element.prototype.scrollIntoView = () => {}
  ;(window as unknown as { Clerk: unknown }).Clerk = { session: { getToken: async () => 't' }, user: { id: 'user_a' } }
  URL.createObjectURL = () => 'blob:x'
  URL.revokeObjectURL = () => {}
  backendCut = ''
})
afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.history.replaceState(null, '', '/') })

describe('PRO workspace: clearance approval integration', () => {
  it('mounts the approval panel for the open job, read-only until the reviewer acts', async () => {
    fakeApi()
    await mount()
    const panel = await screen.findByRole('region', { name: 'Held rows to release' })
    expect(within(panel).getByText(/1 held row waiting on a reviewer/)).toBeTruthy()
    expect(within(panel).getByRole('button', { name: 'Approve top clearance' })).toBeTruthy()
    expect(calls.filter((c) => c.method !== 'GET')).toEqual([])
  })

  it('the shop export re-reads the rows and carries the backend cut, not the screen copy', async () => {
    fakeApi()
    await mount()
    await screen.findByRole('region', { name: 'Held rows to release' })
    const rowsReadsBefore = calls.filter((c) => c.path === `/api/v1/jobs/${OWN}/rows`).length
    // A reviewer approved the clearance elsewhere: the backend now serves the released cut.
    backendCut = '9-6'
    fireEvent.click(screen.getByRole('button', { name: /^Export/ }))
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Excel' }))
    await waitFor(() => expect(calls.some((c) => c.path === '/api/export_bars/xlsx')).toBe(true))
    const rowsReads = calls.filter((c) => c.path === `/api/v1/jobs/${OWN}/rows`).length
    expect(rowsReads).toBeGreaterThan(rowsReadsBefore)
    const exp = calls.find((c) => c.path === '/api/export_bars/xlsx')!.body as { bars: { mark: string; length: string }[] }
    expect(exp.bars[0].length).toBe('9-6')
  })

  it('a withdrawal elsewhere stops the shop export and names the held mark, never the stale length', async () => {
    backendCut = '9-6'
    fakeApi()
    await mount()
    await screen.findByRole('region', { name: 'Held rows to release' })
    backendCut = ''
    fireEvent.click(screen.getByRole('button', { name: /^Export/ }))
    fireEvent.click(await screen.findByRole('menuitem', { name: 'CSV' }))
    expect(await screen.findByText(/^Not exported: mark 500 has no released cut length/)).toBeTruthy()
    expect(calls.some((c) => c.path.startsWith('/api/export_bars/'))).toBe(false)
  })
})
