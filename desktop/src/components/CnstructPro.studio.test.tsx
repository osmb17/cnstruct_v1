// @vitest-environment jsdom
// PDF Studio as Takeoff's drawing viewer. On only when the PRO backend answers
// the job's marked-copies route; off, the screen is what it was. Drives the
// real component, viewer, bridge and leave guard against a fake PRO API; the
// app in the frame is played by MessageEvents from the frame's window.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import fixture from '../__fixtures__/proEvidenceContract.pr4.json'

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { 'Content-Type': 'application/json' } })

const JOB = 'J_STUDIO1'
const BUNDLE = 'https://bundle.example/ops/2026.48.2/'
const APP = 'https://bundle.example'
const REF = `job:${JOB}:1`
const UNSAVED = 'You have unsaved markups. Continue without saving them?'
let jobState: Record<string, unknown>
/** What the marked-copies route answers: a body, or null for 404 (the feature is off). */
let marked: Record<string, unknown> | null
let calls: { path: string; method: string }[] = []

function fakeApi() {
  calls = []
  vi.stubGlobal('fetch', vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
    const url = new URL(String(input instanceof Request ? input.url : input), 'http://127.0.0.1:8081')
    const path = url.pathname
    const method = (init?.method ?? 'GET').toUpperCase()
    calls.push({ path, method })
    if (path === '/api/v1/health') return json({ ok: true })
    if (path === `/api/v1/jobs/${JOB}/marked-copies`) return marked ? json(marked) : json({ detail: 'Not Found' }, 404)
    if (path === `/api/v1/jobs/${JOB}/source`) return new Response('%PDF-1.7 original')
    if (path === `/api/v1/jobs/${JOB}/marked-copies/1/file`) return new Response(`%PDF-1.7 marked v${url.searchParams.get('version')}`)
    if (path === `/api/v1/jobs/${JOB}/extract` && method === 'POST') {
      jobState = { ...jobState, status: 'completed' }
      return json(jobState)
    }
    if (path === `/api/v1/jobs/${JOB}`) return json(jobState)
    if (path === `/api/v1/jobs/${JOB}/rows`) return json({ ...fixture.rows, job_id: JOB })
    if (path.endsWith('/artifacts')) return json({ artifacts: [] })
    if (path.endsWith('/markups') || path.endsWith('/calibration')) return json([])
    if (path.endsWith('/sheets')) return json({ sheets: [] })
    if (path.endsWith('/feedback')) return json({ low_confidence: false, comment: '' })
    if (/\/pages\/\d+\/info$/.test(path)) return json({ width: 1000, height: 800 })
    return json({})
  }))
}
const hits = (suffix: string, method = 'GET') => calls.filter((c) => c.path.endsWith(suffix) && c.method === method)

async function mount(opts: { search?: string; bundle?: string; active?: boolean } = {}) {
  vi.stubEnv('VITE_MARKUP_BUNDLE_URL', opts.bundle ?? BUNDLE)
  vi.stubEnv('VITE_MARKUP_OPS_VERSION', '2026.48.2')
  window.history.replaceState(null, '', `/${opts.search ?? `?cnMode=pro&job=${JOB}`}`)
  vi.resetModules()
  const { default: CnstructPro } = await import('./CnstructPro')
  const { guardLeave } = await import('../takeoff/studio/leaveGuard')
  const utils = render(<CnstructPro seedJobId={JOB} active={opts.active ?? true} />)
  return { ...utils, guardLeave }
}
const params = () => new URL(window.location.href).searchParams
const frame = () => document.querySelector<HTMLIFrameElement>('iframe.sf-studio-frame')
const ribbon = () => within(document.querySelector<HTMLElement>('.studio-frame .sf-ribbon')!)

type Msg = Record<string, unknown>
type Post = (msg: Msg, target: string, transfer?: Transferable[]) => void
function capture() {
  return vi.spyOn(frame()!.contentWindow as unknown as { postMessage: Post }, 'postMessage').mockImplementation(() => {})
}
type Capture = ReturnType<typeof capture>
async function fromApp(data: Msg) {
  await act(async () => {
    window.dispatchEvent(new MessageEvent('message', { data: { werkplek: 1, ...data }, origin: APP, source: frame()!.contentWindow }))
    await new Promise((r) => setTimeout(r, 0))
  })
}
/** The app opens the drawing; from then on it can be asked about unsaved markups. */
async function appOpens(): Promise<Capture> {
  await waitFor(() => expect(frame()).not.toBeNull())
  const post = capture()
  await fromApp({ id: 1, soort: 'open', bestand: REF })
  await fromApp({ id: 2, soort: 'geopend', bestand: REF })
  return post
}
/** Answer the page's newest app.run ask for `naam` (pdf_list_tabs, pdf_stand). */
async function answerAsk(post: Capture, naam: string, tab: { modified?: boolean; currentPage?: number }) {
  const mine = () => post.mock.calls.map(([m]) => m).filter((m) => m.soort === 'app.run' && m.naam === naam)
  const before = answered.get(naam) ?? 0
  await waitFor(() => expect(mine().length).toBeGreaterThan(before))
  answered.set(naam, mine().length)
  await fromApp({ antwoord: mine().at(-1)!.id as number, ok: true,
    waarde: { ok: true, tabs: [{ active: true, modified: false, currentPage: 1, ...tab }] } })
}
let answered = new Map<string, number>()

beforeEach(() => {
  Element.prototype.scrollIntoView = () => {}
  ;(window as unknown as { Clerk: unknown }).Clerk = { session: { getToken: async () => 't' }, user: { id: 'user_a' } }
  jobState = { job_id: JOB, status: 'rendered', filename: 'plans.pdf', page_count: 3 }
  marked = { enabled: true, copies: [], latest: null, sent: null }
  answered = new Map()
  fakeApi()
})
afterEach(() => {
  cleanup(); vi.unstubAllGlobals(); vi.unstubAllEnvs(); vi.restoreAllMocks()
  window.history.replaceState(null, '', '/')
})

describe('feature off: Takeoff is what it was', () => {
  it('sheets ready: the old source bar, sheet viewer with its tools and sheet arrows; no frame, no history step', async () => {
    marked = null
    const steps = window.history.length
    await mount()
    await screen.findByRole('button', { name: 'Generate Barlist' })
    await waitFor(() => expect(hits('/marked-copies')).not.toHaveLength(0))
    expect(document.querySelector('.pro-source-bar')).not.toBeNull()
    expect(document.querySelector('.studio-frame')).toBeNull()
    expect(frame()).toBeNull()
    expect(document.querySelector('.plan-viewer')).not.toBeNull()
    for (const tool of ['Pan', 'Select', 'Rect', 'Note', 'Count']) expect(screen.getByRole('button', { name: tool })).toBeTruthy()
    expect(screen.getByRole('button', { name: '‹ Prev sheet' })).toBeTruthy()
    expect(screen.getByText(/3 sheets ready/)).toBeTruthy()
    expect(params().get('proView')).toBeNull()
    expect(window.history.length).toBe(steps)
  })

  it('barlist ready: the pages keep every tool, Backspace does nothing, and no history step is added', async () => {
    marked = null
    jobState = { ...jobState, status: 'completed' }
    const steps = window.history.length
    await mount()
    await waitFor(() => expect(document.querySelector('.plan-viewer')).not.toBeNull())
    await waitFor(() => expect(hits('/marked-copies')).not.toHaveLength(0))
    expect(document.querySelector('.pro-source-bar')).not.toBeNull()
    expect(document.querySelector('.studio-frame')).toBeNull()
    for (const tool of ['Pan', 'Select', 'Rect', 'Note', 'Count']) expect(screen.getByRole('button', { name: tool })).toBeTruthy()
    expect(document.querySelector('.plan-scale-state')).not.toBeNull()
    expect(screen.queryByRole('button', { name: 'Back to PDF Studio' })).toBeNull()
    fireEvent.keyDown(document.body, { key: 'Backspace' })
    expect(params().get('proView')).toBeNull()
    expect(window.history.length).toBe(steps)
    expect((window.history.state as Record<string, unknown> | null)?.studioBehind).toBeUndefined()
  })

  it('an answer that is not the route\'s own keeps it off', async () => {
    marked = {}
    await mount()
    await screen.findByRole('button', { name: 'Generate Barlist' })
    await waitFor(() => expect(hits('/marked-copies')).not.toHaveLength(0))
    expect(document.querySelector('.pro-source-bar')).not.toBeNull()
    expect(frame()).toBeNull()
  })

  it('a site without a PDF Studio bundle never asks the backend and stays as it was', async () => {
    await mount({ bundle: '' })
    await screen.findByRole('button', { name: 'Generate Barlist' })
    expect(document.querySelector('.plan-viewer')).not.toBeNull()
    expect(document.querySelector('.studio-frame')).toBeNull()
    expect(hits('/marked-copies')).toEqual([])
  })
})

describe('before sending: PDF Studio replaces the sheet viewer', () => {
  it('shows the frame around PDF Studio, full width, without Takeoff\'s sheet viewer or arrows', async () => {
    await mount()
    await waitFor(() => expect(frame()).not.toBeNull())
    expect(frame()!.src).toContain(`${BUNDLE}index.html#`)
    expect(frame()!.src).toContain('bestand=job%3AJ_STUDIO1%3A1')
    expect(document.querySelector('.pro-source-bar')).toBeNull()
    expect(document.querySelector('.plan-viewer')).toBeNull()
    expect(screen.queryByRole('button', { name: '‹ Prev sheet' })).toBeNull()
    expect(screen.queryByText(/sheets ready\./)).toBeNull()
    // The ribbon: Job (file, id, status in plain words), Takeoff, View, File.
    const r = ribbon()
    expect(r.getByText('plans.pdf')).toBeTruthy()
    expect(r.getByText(new RegExp(`^Job ${JOB}`))).toBeTruthy()
    expect(r.getByText('Sheets ready')).toBeTruthy()
    expect(r.getByRole('button', { name: 'Generate Barlist' })).toBeTruthy()
    expect(r.getByRole('button', { name: 'Zoom Check' })).toBeTruthy()
    expect(r.getByRole('button', { name: 'New Upload' })).toBeTruthy()
    expect(r.queryByRole('button', { name: 'Back to PDF Studio' })).toBeNull()
    expect(r.queryByRole('button', { name: 'Takeoff Results' })).toBeNull()
    // Not a history step of its own before sending.
    expect(params().get('proView')).toBeNull()
  })

  it('Generate Barlist goes straight through when nothing is unsaved', async () => {
    await mount()
    const post = await appOpens()
    const confirm = vi.spyOn(window, 'confirm')
    fireEvent.click(ribbon().getByRole('button', { name: 'Generate Barlist' }))
    await answerAsk(post, 'pdf_list_tabs', { modified: false })
    await waitFor(() => expect(hits('/extract', 'POST')).toHaveLength(1))
    expect(confirm).not.toHaveBeenCalled()
  })

  it('Generate Barlist asks about unsaved markups first: "no" sends nothing, "yes" sends', async () => {
    await mount()
    const post = await appOpens()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    fireEvent.click(ribbon().getByRole('button', { name: 'Generate Barlist' }))
    await answerAsk(post, 'pdf_list_tabs', { modified: true })
    await waitFor(() => expect(confirm).toHaveBeenCalledWith(UNSAVED))
    expect(hits('/extract', 'POST')).toEqual([])
    expect(frame()).not.toBeNull()

    fireEvent.click(ribbon().getByRole('button', { name: 'Generate Barlist' }))
    await answerAsk(post, 'pdf_list_tabs', { modified: true })
    await waitFor(() => expect(hits('/extract', 'POST')).toHaveLength(1))
    // Sent: PDF Studio closes and the pages show.
    await waitFor(() => expect(document.querySelector('.plan-viewer')).not.toBeNull())
    expect(frame()).toBeNull()
  })

  it('New Upload asks the same question', async () => {
    await mount()
    const post = await appOpens()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false)
    fireEvent.click(ribbon().getByRole('button', { name: 'New Upload' }))
    await answerAsk(post, 'pdf_list_tabs', { modified: true })
    await waitFor(() => expect(confirm).toHaveBeenCalledWith(UNSAVED))
    expect(frame()).not.toBeNull()
    expect(params().get('job')).toBe(JOB)
  })

  it('a refused save shows as a bar inside the frame', async () => {
    await mount()
    await appOpens()
    vi.mocked(fetch).mockImplementationOnce(async () => json({ detail: 'full' }, 507))
    await fromApp({ id: 3, soort: 'opslaan', bestand: REF, bytes: Uint8Array.from(new TextEncoder().encode('%PDF-1.7 m')).buffer })
    const bar = await screen.findByRole('alert')
    expect(bar.className).toBe('sf-notif')
    expect(bar.textContent).toContain('Not saved: storage is almost full. Nothing was changed.')
  })

  it('Zoom Check opens the sheet PDF Studio is on as a view-only close-up of the page picture', async () => {
    await mount()
    const post = await appOpens()
    fireEvent.click(ribbon().getByRole('button', { name: 'Zoom Check' }))
    await answerAsk(post, 'pdf_stand', { currentPage: 2 })
    const dialog = within(await screen.findByRole('dialog', { name: 'Zoom check' }))
    expect(dialog.getByText(/Sheet 2 of 3 · sheet picture, view only/)).toBeTruthy()
    expect(dialog.getByRole('img').getAttribute('src')).toContain(`/jobs/${JOB}/pages/2`)
    // Read only: pan, select and zoom; nothing that draws, measures or sets a scale.
    expect(dialog.getByRole('button', { name: 'Pan' })).toBeTruthy()
    expect(dialog.getByRole('button', { name: 'Fit page' })).toBeTruthy()
    for (const tool of ['Rect', 'Note', 'Count', 'Draw']) expect(dialog.queryByRole('button', { name: tool })).toBeNull()
    fireEvent.click(dialog.getByRole('button', { name: 'Next sheet ›' }))
    expect(dialog.getByRole('img').getAttribute('src')).toContain(`/jobs/${JOB}/pages/3`)
    // PDF Studio stays open underneath; closing returns to it.
    expect(frame()).not.toBeNull()
    fireEvent.click(dialog.getByRole('button', { name: 'Back to PDF Studio' }))
    expect(screen.queryByRole('dialog', { name: 'Zoom check' })).toBeNull()
    expect(frame()).not.toBeNull()
  })
})

describe('after sending: the pages, view only, with a way back to PDF Studio', () => {
  beforeEach(() => {
    jobState = { ...jobState, status: 'completed' }
    marked = { enabled: true, latest: { copy: 1, version: 2 }, sent: { copy: 1, version: 2, sent_at: '2030-01-02T17:00:00Z' },
      copies: [{ copy: 1, label: 'plans.pdf', forked_from_copy: null, forked_from_version: null, created_at: '2030-01-01T09:00:00Z',
        versions: [1, 2].map((v) => ({ version: v, base_version: v - 1, sha256: 'b'.repeat(64), size_bytes: 9,
          saved_by_label: 'Estimator', saved_at: '2030-01-01T09:00:00Z' })) }] }
  })
  const pagesShown = () => waitFor(() => {
    expect(document.querySelector('.studio-frame')).not.toBeNull()
    expect(document.querySelector('.plan-viewer')).not.toBeNull()
  })

  it('the pages are view only and the ribbon stays above them', async () => {
    await mount()
    await pagesShown()
    expect(frame()).toBeNull()
    expect(document.querySelector('.pro-source-bar')).toBeNull()
    const viewer = within(document.querySelector<HTMLElement>('.plan-viewer')!)
    expect(viewer.getByRole('button', { name: 'Pan' })).toBeTruthy()
    expect(viewer.getByRole('button', { name: 'Select' })).toBeTruthy()
    expect(viewer.getByRole('button', { name: 'Fit page' })).toBeTruthy()
    for (const tool of ['Rect', 'Point', 'Note', 'Draw', 'Polyline', 'Area', 'Rect area', 'Count']) {
      expect(viewer.queryByRole('button', { name: tool })).toBeNull()
    }
    expect(document.querySelector('.plan-scale-state')).toBeNull()
    expect(viewer.queryByText(/clear page/i)).toBeNull()
    // The barlist and its row links are still there.
    expect(document.querySelector('.pro-tiles')).not.toBeNull()
    const r = ribbon()
    expect(r.getByText('Barlist ready')).toBeTruthy()
    expect(r.getByRole('button', { name: 'Back to PDF Studio' })).toBeTruthy()
    expect(r.getByRole('button', { name: 'Refresh' })).toBeTruthy()
    expect(r.queryByRole('button', { name: 'Generate Barlist' })).toBeNull()
    expect(r.queryByRole('button', { name: 'Zoom Check' })).toBeNull()
    // Which marked version was current when it was sent, in plain words.
    await waitFor(() => expect(r.getByText(/^Sent to AI takeoff .+\. Your marked copy was at version 3 then\.$/)).toBeTruthy())
  })

  it('the button opens the job\'s PDF Studio as its own history step, on the latest marked copy; Takeoff Results returns', async () => {
    await mount()
    await pagesShown()
    await waitFor(() => expect((window.history.state as Record<string, unknown>).studioBehind).toBe(JOB))
    fireEvent.click(ribbon().getByRole('button', { name: 'Back to PDF Studio' }))
    await waitFor(() => expect(frame()).not.toBeNull())
    expect(params().get('proView')).toBe('studio')
    expect(params().get('job')).toBe(JOB)
    expect(document.querySelector('.plan-viewer')).toBeNull()
    expect(document.querySelector('.pro-tiles')).toBeNull()
    const r = ribbon()
    expect(r.getByText('Sent to AI takeoff')).toBeTruthy()
    expect(r.getByText("Sent to AI takeoff. Changes here don't change the barlist.")).toBeTruthy()
    expect(r.getByRole('button', { name: 'Zoom Check' })).toBeTruthy()
    // Full access: the latest marked copy opens editable.
    const post = capture()
    await fromApp({ id: 1, soort: 'open', bestand: REF })
    expect(hits('/marked-copies/1/file')).toHaveLength(1)
    expect(hits('/source')).toEqual([])
    expect(post.mock.calls.find(([m]) => m.antwoord === 1)![0]).toMatchObject({ ok: true, waarde: { versie: 3, alleen_lezen: false } })

    fireEvent.click(r.getByRole('button', { name: 'Takeoff Results' }))
    await waitFor(() => expect(document.querySelector('.plan-viewer')).not.toBeNull())
    expect(frame()).toBeNull()
    expect(params().get('proView')).toBeNull()
  })

  it('Backspace opens PDF Studio, but not while typing in a box and not behind another tool', async () => {
    await mount()
    await pagesShown()
    await waitFor(() => expect((window.history.state as Record<string, unknown>).studioBehind).toBe(JOB))
    const box = document.querySelector<HTMLInputElement>('input.pro-sentiment-comment')!
    fireEvent.keyDown(box, { key: 'Backspace' })
    fireEvent.keyDown(document.body, { key: 'Backspace', ctrlKey: true })
    await new Promise((r) => setTimeout(r, 20))
    expect(params().get('proView')).toBeNull()
    expect(frame()).toBeNull()
    fireEvent.keyDown(document.body, { key: 'Backspace' })
    await waitFor(() => expect(frame()).not.toBeNull())
    expect(params().get('proView')).toBe('studio')
  })

  it('Backspace never steps back on a mark that was copied onto a later step: it opens PDF Studio as a new step', async () => {
    await mount()
    await pagesShown()
    await waitFor(() => expect((window.history.state as Record<string, unknown>).studioBehind).toBe(JOB))
    // Other navigation (a panel, a tool tab) copies the state onto a new step.
    // The step behind is now the pages, not PDF Studio.
    window.history.pushState(window.history.state, '', window.location.href)
    expect((window.history.state as Record<string, unknown>).studioBehind).toBe(JOB)
    const back = vi.spyOn(window.history, 'back')
    const steps = window.history.length
    fireEvent.keyDown(document.body, { key: 'Backspace' })
    await waitFor(() => expect(frame()).not.toBeNull())
    expect(back).not.toHaveBeenCalled()
    expect(window.history.length).toBe(steps + 1)
    expect(params().get('proView')).toBe('studio')
    expect(params().get('job')).toBe(JOB)
  })

  it('behind another tool Backspace does nothing and no history step is added', async () => {
    const steps = window.history.length
    await mount({ active: false })
    await pagesShown()
    fireEvent.keyDown(document.body, { key: 'Backspace' })
    await new Promise((r) => setTimeout(r, 20))
    expect(frame()).toBeNull()
    expect(params().get('proView')).toBeNull()
    expect(window.history.length).toBe(steps)
  })

  it("the browser's Back opens PDF Studio and Forward returns to the pages", async () => {
    await mount()
    await pagesShown()
    await waitFor(() => expect((window.history.state as Record<string, unknown>).studioBehind).toBe(JOB))
    act(() => { window.history.back() })
    await waitFor(() => expect(frame()).not.toBeNull())
    expect(params().get('proView')).toBe('studio')
    // Nothing opened yet in the frame, so nothing can be unsaved: Forward just goes.
    act(() => { window.history.forward() })
    await waitFor(() => expect(document.querySelector('.plan-viewer')).not.toBeNull())
    expect(frame()).toBeNull()
    expect(params().get('proView')).toBeNull()
  })

  it('Takeoff Results with unsaved markups asks first; "no" stays in PDF Studio', async () => {
    await mount({ search: `?cnMode=pro&job=${JOB}&proView=studio` })
    const post = await appOpens()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    fireEvent.click(ribbon().getByRole('button', { name: 'Takeoff Results' }))
    await answerAsk(post, 'pdf_list_tabs', { modified: true })
    await waitFor(() => expect(confirm).toHaveBeenCalledWith(UNSAVED))
    expect(frame()).not.toBeNull()
    expect(params().get('proView')).toBe('studio')

    fireEvent.click(ribbon().getByRole('button', { name: 'Takeoff Results' }))
    await answerAsk(post, 'pdf_list_tabs', { modified: true })
    await waitFor(() => expect(document.querySelector('.plan-viewer')).not.toBeNull())
    expect(params().get('proView')).toBeNull()
  })

  it('Back/Forward out of PDF Studio with unsaved markups asks first and stays on "no"', async () => {
    await mount()
    await pagesShown()
    await waitFor(() => expect((window.history.state as Record<string, unknown>).studioBehind).toBe(JOB))
    act(() => { window.history.back() })
    const post = await appOpens()
    // The app's own Back/Forward handling must not see a refused step.
    const appSaw = vi.fn()
    window.addEventListener('popstate', appSaw)
    try {
      const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
      act(() => { window.history.forward() })
      await answerAsk(post, 'pdf_list_tabs', { modified: true })
      await waitFor(() => expect(confirm).toHaveBeenCalledWith(UNSAVED))
      expect(frame()).not.toBeNull()
      expect(params().get('proView')).toBe('studio')
      expect(appSaw).not.toHaveBeenCalled()

      // "Yes" the second time: the step goes through, and the app sees it.
      act(() => { window.history.back() })
      await answerAsk(post, 'pdf_list_tabs', { modified: true })
      await waitFor(() => expect(frame()).toBeNull())
      expect(confirm).toHaveBeenCalledTimes(2)
      expect(appSaw).toHaveBeenCalledTimes(1)
    } finally {
      window.removeEventListener('popstate', appSaw)
    }
  })

  it('a reload on the PDF Studio step reopens PDF Studio; New Upload leaves the step behind', async () => {
    await mount({ search: `?cnMode=pro&job=${JOB}&proView=studio` })
    await waitFor(() => expect(frame()).not.toBeNull())
    expect(document.querySelector('.plan-viewer')).toBeNull()
    fireEvent.click(ribbon().getByRole('button', { name: 'New Upload' }))
    await waitFor(() => expect(params().get('job')).toBeNull())
    expect(params().get('proView')).toBeNull()
    expect(screen.getByText(/upload bid plans/i)).toBeTruthy()
  })

  it('a job sent before anything was saved says so', async () => {
    marked = { enabled: true, copies: [], latest: null, sent: { copy: null, version: null, sent_at: '2030-01-02T17:00:00Z' } }
    await mount()
    await pagesShown()
    await waitFor(() => expect(ribbon().getByText(/^Sent to AI takeoff .+\. No markups had been saved\.$/)).toBeTruthy())
  })
})
