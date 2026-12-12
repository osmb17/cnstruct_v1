// @vitest-environment jsdom
// Background extraction: Generate Barlist must not hold the Takeoff screen.
// The server extracts on its worker queue; the user can leave the job and the
// jobs tray brings them back. Drives the real components against a fake PRO API.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { 'Content-Type': 'application/json' } })

const JOB = 'J_BG1'
let jobState: Record<string, unknown>
let holdNextJobGet: { release: () => void } | null = null
let calls: { path: string; method: string }[] = []
let listed: Record<string, unknown>[] = []

function fakeApi() {
  calls = []
  vi.stubGlobal('fetch', vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
    const url = new URL(String(input instanceof Request ? input.url : input), 'http://127.0.0.1:8081')
    const path = url.pathname
    const method = (init?.method ?? 'GET').toUpperCase()
    calls.push({ path, method })
    if (path === '/api/v1/health') return json({ ok: true })
    if (path === `/api/v1/jobs/${JOB}/extract` && method === 'POST') {
      jobState = { ...jobState, status: 'processing' }
      return json(jobState)
    }
    if (path === `/api/v1/jobs/${JOB}`) {
      if (holdNextJobGet === null && jobState.status === 'processing' && pendingHold) {
        // Park this poll until the test releases it (after the user leaves).
        await new Promise<void>((resolve) => { holdNextJobGet = { release: resolve } })
      }
      return json(jobState)
    }
    if (path === '/api/v1/jobs') return json(listed)
    if (path.endsWith('/progress')) return json({ latest_event: { stage: 'extracting', message: 'Extracting page 1 of 1…', pct: 40, page_current: 1, page_total: 1 } })
    if (path.endsWith('/rows')) return json({ job_id: JOB, rows: rowsBody })
    if (path.endsWith('/artifacts')) return json({ artifacts: [] })
    if (path.endsWith('/markups') || path.endsWith('/calibration')) return json([])
    if (path.endsWith('/sheets')) return json({ sheets: [] })
    if (path.endsWith('/feedback')) return json({ low_confidence: false, comment: '' })
    if (/\/pages\/\d+\/info$/.test(path)) return json({ width: 1000, height: 800 })
    return json({})
  }))
}
let pendingHold = false
let rowsBody: Record<string, unknown>[] = []

beforeEach(() => {
  Element.prototype.scrollIntoView = () => {}
  ;(window as unknown as { Clerk: unknown }).Clerk = {
    session: { getToken: async () => 't' }, user: { id: 'user_a' },
  }
  jobState = { job_id: JOB, status: 'rendered', filename: 'synthetic-cage.pdf', page_count: 1 }
  holdNextJobGet = null
  pendingHold = false
  listed = []
  rowsBody = []
})
afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.history.replaceState(null, '', '/') })

describe('Takeoff extraction runs in the background', () => {
  it('leaves an extracting job for a new upload and is not pulled back when the poll answers', async () => {
    fakeApi()
    const { default: CnstructPro } = await import('./CnstructPro')
    render(<CnstructPro seedJobId={JOB} />)
    const gen = await screen.findByRole('button', { name: /generate barlist/i })
    pendingHold = true
    fireEvent.click(gen)
    await waitFor(() => expect(calls.some((c) => c.path.endsWith('/extract'))).toBe(true))
    await waitFor(() => expect(holdNextJobGet).not.toBeNull())

    // Extraction is running on the server: a quiet chip, the sheet still on
    // screen, no progress panel in front of it. New upload is available.
    await waitFor(() => expect(document.querySelector('.pro-bg-chip')?.textContent).toMatch(/^Barlist · /))
    expect(document.querySelector('.pro-progress')).toBeNull()
    expect(document.querySelector('.plan-canvas img')).not.toBeNull()
    const newUpload = screen.getByRole('button', { name: /new upload/i }) as HTMLButtonElement
    expect(newUpload.disabled).toBe(false)
    fireEvent.click(newUpload)
    expect(await screen.findByText(/upload bid plans/i)).toBeTruthy()

    // The in-flight poll answers after the user left: the screen stays put.
    jobState = { ...jobState, status: 'completed' }
    await act(async () => { holdNextJobGet?.release(); await new Promise((r) => setTimeout(r, 30)) })
    expect(screen.getByText(/upload bid plans/i)).toBeTruthy()
    expect(document.querySelector('.alert.error')).toBeNull()
    expect(calls.filter((c) => c.path.endsWith('/extract'))).toHaveLength(1)
  })

  it('keeps the same sheet viewer, page and on-screen sheet while the barlist generates and arrives', async () => {
    fakeApi()
    jobState = { ...jobState, page_count: 2 }
    rowsBody = [{ _row_idx: 0, BarMark: 'V1', BarSize: '#5', Quantity: 8, PageNumber: 1 }]
    const { default: CnstructPro } = await import('./CnstructPro')
    render(<CnstructPro seedJobId={JOB} />)
    const gen = await screen.findByRole('button', { name: /generate barlist/i })
    fireEvent.click(await screen.findByRole('button', { name: /next sheet/i }))
    await waitFor(() => expect(document.querySelector('.plan-canvas img')?.getAttribute('alt')).toBe('Sheet page 2'))
    const img = document.querySelector('.plan-canvas img')

    pendingHold = true
    fireEvent.click(gen)
    await waitFor(() => expect(holdNextJobGet).not.toBeNull())
    // Mid-extraction: same <img> node (viewer not remounted), still sheet 2,
    // and paging still works.
    expect(document.querySelector('.plan-canvas img')).toBe(img)
    expect(img?.getAttribute('alt')).toBe('Sheet page 2')
    expect(screen.getByRole('button', { name: /prev sheet/i })).toHaveProperty('disabled', false)
    expect(document.querySelector('.pro-bg-chip')).not.toBeNull()
    expect(document.querySelector('.pro-progress')).toBeNull()

    // Barlist arrives. Its only bars are on sheet 1; the user stays on 2.
    jobState = { ...jobState, status: 'completed' }
    await act(async () => { holdNextJobGet?.release(); await new Promise((r) => setTimeout(r, 30)) })
    await waitFor(() => expect(document.querySelector('.pro-list')).not.toBeNull())
    expect(document.querySelector('.plan-canvas img')).toBe(img)
    expect(img?.getAttribute('alt')).toBe('Sheet page 2')
    expect(document.querySelector('.pro-bg-chip')).toBeNull()
  })

  it('a job reopened mid-extraction from the URL keeps the sheet the user moved to when the barlist lands', async () => {
    fakeApi()
    window.history.replaceState(null, '', `/?cnMode=pro&job=${JOB}&proPage=1`)
    jobState = { ...jobState, status: 'processing', page_count: 2 }
    rowsBody = [{ _row_idx: 0, BarMark: 'V1', BarSize: '#5', Quantity: 8, PageNumber: 1 }]
    const { default: CnstructPro } = await import('./CnstructPro')
    render(<CnstructPro seedJobId={JOB} />)
    await waitFor(() => expect(document.querySelector('.pro-bg-chip')).not.toBeNull())
    fireEvent.click(await screen.findByRole('button', { name: /next sheet/i }))
    await waitFor(() => expect(document.querySelector('.plan-canvas img')?.getAttribute('alt')).toBe('Sheet page 2'))

    // The job's own poll (2 s) picks up completion.
    jobState = { ...jobState, status: 'completed' }
    await waitFor(() => expect(document.querySelector('.pro-list')).not.toBeNull(), { timeout: 6000 })
    expect(document.querySelector('.plan-canvas img')?.getAttribute('alt')).toBe('Sheet page 2')
  }, 15000)

  it('reopens the same job when the tray asks again (seed nonce)', async () => {
    fakeApi()
    jobState = { ...jobState, status: 'completed' }
    const { default: CnstructPro } = await import('./CnstructPro')
    const view = render(<CnstructPro seedJobId={JOB} seedNonce={0} />)
    await screen.findByText(/synthetic-cage\.pdf/)
    fireEvent.click(screen.getByRole('button', { name: /new upload/i }))
    expect(await screen.findByText(/upload bid plans/i)).toBeTruthy()
    view.rerender(<CnstructPro seedJobId={JOB} seedNonce={1} />)
    await screen.findByText(/synthetic-cage\.pdf/)
    expect(screen.queryByText(/upload bid plans/i)).toBeNull()
  })
})

describe('Takeoff jobs in the one job history', () => {
  async function mountHistory(onOpenJob: (id: string) => void) {
    const { useProJobs, ProJobToasts } = await import('./ProJobsTray')
    const { default: RecentJobsMenu } = await import('./RecentJobsMenu')
    function Harness() {
      const state = useProJobs(true, false)
      return (<>
        <RecentJobsMenu jobs={[]} currentId={null} onOpenMenu={() => {}} onOpenJob={() => {}} onAllJobs={() => {}}
          takeoff={{ state, takeoffVisible: false, onOpen: onOpenJob }} />
        <ProJobToasts state={state} onOpen={onOpenJob} />
      </>)
    }
    render(<Harness />)
  }

  it('shows running jobs and announces one that finishes with a one-click open', async () => {
    fakeApi()
    listed = [{ job_id: JOB, status: 'processing', filename: 'synthetic-cage.pdf' }]
    const { announceProJobsChanged } = await import('../lib/proJobsWatch')
    const onOpenJob = vi.fn()
    await mountHistory(onOpenJob)
    const btn = await screen.findByRole('button', { name: /recent jobs/i })
    await waitFor(() => expect(btn.getAttribute('title')).toMatch(/1 Takeoff job running/))

    fireEvent.click(btn)
    expect(await screen.findByText(/extracting page 1 of 1/i)).toBeTruthy()
    fireEvent.click(btn)

    listed = [{ job_id: JOB, status: 'completed', filename: 'synthetic-cage.pdf' }]
    await act(async () => { announceProJobsChanged(); await new Promise((r) => setTimeout(r, 20)) })
    expect(await screen.findByText(/barlist ready/i)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /open barlist/i }))
    expect(onOpenJob).toHaveBeenCalledWith(JOB)
    // Read-only: the history never starts or extracts anything.
    expect(calls.filter((c) => c.method !== 'GET')).toEqual([])
  })

  it('does not announce jobs that were already finished on first load', async () => {
    fakeApi()
    listed = [{ job_id: JOB, status: 'completed', filename: 'synthetic-cage.pdf' }]
    const { announceProJobsChanged } = await import('../lib/proJobsWatch')
    await mountHistory(() => {})
    const btn = await screen.findByRole('button', { name: /recent jobs/i })
    await waitFor(() => expect(calls.some((c) => c.method === 'GET')).toBe(true))
    expect(btn.getAttribute('title')).toBe('Job history')
    await act(async () => { announceProJobsChanged(); await new Promise((r) => setTimeout(r, 20)) })
    expect(screen.queryByText(/barlist ready/i)).toBeNull()
  })
})
