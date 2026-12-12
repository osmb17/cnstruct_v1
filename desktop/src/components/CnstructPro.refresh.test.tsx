// @vitest-environment jsdom
// D9: a PRO job vanished on browser refresh because its id lived only in
// React state. These tests drive the real component against a fake PRO API.
import { StrictMode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import fixture from '../__fixtures__/proEvidenceContract.pr4.json'

type Handler = (path: string, init?: RequestInit) => Response | undefined
const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { 'Content-Type': 'application/json' } })

const OWN = 'J_OWN1'
const completed = { job_id: OWN, status: 'completed', filename: 'plans.pdf', page_count: 3 }
let calls: { path: string; method: string }[] = []

function fakeApi(extra: Handler = () => undefined) {
  calls = []
  vi.stubGlobal('fetch', vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
    const url = new URL(String(input instanceof Request ? input.url : input), 'http://127.0.0.1:8081')
    const path = url.pathname
    calls.push({ path, method: (init?.method ?? 'GET').toUpperCase() })
    const hit = extra(path, init)
    if (hit) return hit
    if (path === '/api/v1/health') return json({ ok: true })
    if (path === `/api/v1/jobs/${OWN}`) return json(completed)
    if (path === `/api/v1/jobs/${OWN}/rows`) return json({ ...fixture.rows, job_id: OWN })
    if (path.endsWith('/artifacts')) return json({ artifacts: [] })
    if (path.endsWith('/markups') || path.endsWith('/calibration')) return json([])
    if (path.endsWith('/sheets')) return json({ sheets: [] })
    if (path.endsWith('/feedback')) return json({ low_confidence: false, comment: '' })
    if (/\/pages\/\d+\/info$/.test(path)) return json({ width: 1000, height: 800 })
    if (/^\/api\/v1\/jobs\/[^/]+$/.test(path)) return json({ detail: 'Job not found' }, 404)
    return json({})
  }))
}

async function mount(search: string) {
  window.history.replaceState(null, '', `/${search}`)
  vi.resetModules()
  const { default: CnstructPro } = await import('./CnstructPro')
  const { readProJobRoute } = await import('../lib/proJobRoute')
  const seed = readProJobRoute(new URL(window.location.href))?.job ?? null   // as App.tsx does
  // StrictMode as in main.tsx: dev double-mounts effects (found in the browser).
  return render(<StrictMode><CnstructPro seedJobId={seed} /></StrictMode>)
}
const params = () => new URL(window.location.href).searchParams
const writes = () => calls.filter((c) => c.method !== 'GET')

beforeEach(() => {
  // jsdom has no layout; the barlist scrolls the selected row into view.
  Element.prototype.scrollIntoView = () => {}
  ;(window as unknown as { Clerk: unknown }).Clerk = {
    session: { getToken: async () => 't' }, user: { id: 'user_a' },
  }
})
afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.history.replaceState(null, '', '/') })

describe('PRO job survives a browser refresh (D9)', () => {
  it('reopens the job named in the URL and keeps it there', async () => {
    fakeApi()
    await mount(`?cnMode=pro&job=${OWN}`)
    expect(screen.getByRole('status').textContent).toMatch(/reopening your job/i)
    await waitFor(() => expect(calls.some((c) => c.path === `/api/v1/jobs/${OWN}/rows`)).toBe(true))
    await waitFor(() => expect(screen.queryByText(/upload bid plans/i)).toBeNull())
    expect(params().get('job')).toBe(OWN)
    expect(params().get('cnMode')).toBe('pro')
  })

  it('restores the selected row and moves to its sheet without confirming anything', async () => {
    fakeApi()
    // Row 2 is drawn on sheet 2; the URL still says sheet 1 (stale), so the
    // restored selection must move the sheet, proving the row really reopened.
    await mount(`?cnMode=pro&job=${OWN}&proPage=1&proRow=2`)
    await waitFor(() => expect(params().get('proPage')).toBe('2'))
    expect(params().get('proRow')).toBe('2')
    expect(document.querySelector('tr.is-selected, tr.row-selected')).not.toBeNull()
    // Reopening is read-only: no review, accept, override or extract call.
    expect(writes()).toEqual([])
  })

  it('the URL records the sheet on screen, not a requested sheet the job does not have', async () => {
    // Every row is on sheet 2, so sheet 1 is not in the job's sheet list and
    // the viewer shows sheet 2. Production 2026-11-06: the URL said proPage=1.
    const onlyPage2 = fixture.rows.rows.filter((r) => Number((r as { PageNumber: unknown }).PageNumber) === 2)
    fakeApi((path) => (path === `/api/v1/jobs/${OWN}/rows`
      ? json({ ...fixture.rows, job_id: OWN, rows: onlyPage2, total: onlyPage2.length }) : undefined))
    await mount(`?cnMode=pro&job=${OWN}`)
    await waitFor(() => expect(calls.some((c) => c.path === `/api/v1/jobs/${OWN}/rows`)).toBe(true))
    await waitFor(() => expect(params().get('proPage')).toBe('2'))
    expect(params().get('proRow')).toBeNull()
  })

  it('a row index the job does not have is ignored; the sheet is still restored', async () => {
    fakeApi()
    await mount(`?cnMode=pro&job=${OWN}&proPage=2&proRow=99`)
    await waitFor(() => expect(calls.some((c) => c.path === `/api/v1/jobs/${OWN}/rows`)).toBe(true))
    await waitFor(() => expect(params().get('proPage')).toBe('2'))
    expect(params().get('proRow')).toBeNull()
    expect(document.querySelector('tr.is-selected, tr.row-selected')).toBeNull()
  })

  it('"New upload" leaves the job: the URL no longer names it, so a refresh shows the upload page', async () => {
    fakeApi()
    await mount(`?cnMode=pro&job=${OWN}&proRow=1`)
    const btn = await screen.findByRole('button', { name: /new upload/i })
    await waitFor(() => expect((btn as HTMLButtonElement).disabled).toBe(false))
    fireEvent.click(btn)
    await waitFor(() => expect(params().get('job')).toBeNull())
    expect(params().get('proRow')).toBeNull()
    expect(params().get('cnMode')).toBe('pro')
    expect(screen.getByText(/upload bid plans/i)).toBeTruthy()
  })

  it('a job the API refuses (deleted or another account) shows a notice and leaves the URL', async () => {
    for (const status of [404, 403]) {
      fakeApi((path) => (path === '/api/v1/jobs/J_OTHER' ? json({ detail: 'Job not found' }, status) : undefined))
      await mount('?cnMode=pro&job=J_OTHER&proRow=0')
      await waitFor(() => expect(screen.getByRole('alert').textContent).toMatch(/couldn't be opened/i))
      expect(params().get('job')).toBeNull()
      expect(params().get('proRow')).toBeNull()
      expect(params().get('cnMode')).toBe('pro')
      // Nothing of that job is fetched beyond the refused lookup.
      expect(calls.filter((c) => c.path.startsWith('/api/v1/jobs/J_OTHER/'))).toEqual([])
      expect(screen.getByText(/upload bid plans/i)).toBeTruthy()
      cleanup()
    }
  })

  it('after sign-out and sign-in as another user, the old link opens nothing', async () => {
    // The App unmounts on sign-out (SignedIn gate); a new user mounts fresh
    // with the same URL. Authorization stays with the API: it answers 404.
    fakeApi((path) => (path === `/api/v1/jobs/${OWN}` ? json({ detail: 'Job not found' }, 404) : undefined))
    ;(window as unknown as { Clerk: { user: { id: string } } }).Clerk.user.id = 'user_b'
    await mount(`?cnMode=pro&job=${OWN}`)
    await waitFor(() => expect(screen.getByRole('alert').textContent).toMatch(/different account/i))
    expect(calls.some((c) => c.path === `/api/v1/jobs/${OWN}/rows`)).toBe(false)
    expect(params().get('job')).toBeNull()
  })

  it('a network failure keeps the URL so a refresh can retry', async () => {
    fakeApi((path) => (path === `/api/v1/jobs/${OWN}` ? json({ detail: 'upstream down' }, 503) : undefined))
    await mount(`?cnMode=pro&job=${OWN}`)
    await waitFor(() => expect(screen.getByRole('alert').textContent).toMatch(/refresh the page to try again/i))
    expect(params().get('job')).toBe(OWN)
  })

  it('a malformed job id is never requested', async () => {
    fakeApi()
    await mount('?cnMode=pro&job=..%2Fadmin')
    await new Promise((r) => setTimeout(r, 50))
    expect(calls.some((c) => c.path.includes('admin'))).toBe(false)
  })

  it('without a job in the URL the upload page is shown and the URL stays clean', async () => {
    fakeApi()
    await mount('?cnMode=pro')
    expect(screen.getByText(/upload bid plans/i)).toBeTruthy()
    await new Promise((r) => setTimeout(r, 50))
    expect(params().get('job')).toBeNull()
    expect(screen.queryByRole('status')).toBeNull()
  })
})
