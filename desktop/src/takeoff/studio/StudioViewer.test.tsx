// @vitest-environment jsdom
// PDF Studio in Takeoff: the sandboxed frame, answered through the real
// bridge. The app's messages are real MessageEvents from the frame's window
// and the bundle origin; what the page sends is read off the frame window's
// postMessage. The marked-copy routes are faked.
import { createRef } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { ProApiError } from '../../proApi'
import { guardLeave } from './leaveGuard'
import * as api from './studioApi'
import type { MarkedCopies } from './studioApi'
import StudioViewer, { NO_ANSWER_PROMPT, UNSAVED_PROMPT } from './StudioViewer'
import type { StudioHandle, StudioStatus } from './StudioViewer'
import { saveText, sentText } from './studioText'

// The bundle address and version are build settings; each test sets its own.
const cfg = vi.hoisted(() => ({ url: '', version: '' }))
vi.mock('./config', async (importOriginal) => {
  const real = await importOriginal<typeof import('./config')>()
  return {
    ...real,
    get MARKUP_BUNDLE_URL() { return cfg.url },
    get MARKUP_OPS_VERSION() { return cfg.version },
  }
})
vi.mock('./studioApi', async (importOriginal) => {
  const real = await importOriginal<typeof import('./studioApi')>()
  return { ...real, getMarkedCopies: vi.fn(), fetchSourcePdf: vi.fn(), fetchMarkedPdf: vi.fn(), saveMarkedVersion: vi.fn() }
})

const BUNDLE = 'https://bundle.example/ops/2026.48.2/'
const APP = 'https://bundle.example'
const JOB = 'J_1'
const REF = `job:${JOB}:1`
// Copied into this realm: under jsdom, TextEncoder's own buffer fails `instanceof ArrayBuffer`.
const pdf = (s: string): ArrayBuffer => Uint8Array.from(new TextEncoder().encode(`%PDF-1.7 ${s}`)).buffer
const text = (b: unknown) => new TextDecoder().decode(b as ArrayBuffer)
const NO_SAVES: MarkedCopies = { copies: [], latest: null, sent: null }
/** `copy` with `n` stored versions, as the newest save on the job. */
const saved = (n: number, copy = 1, label = 'plans.pdf'): MarkedCopies => ({
  copies: [{ copy, label, forked_from_copy: null, forked_from_version: null, created_at: '2030-01-01T09:00:00-08:00',
    versions: Array.from({ length: n }, (_, i) => ({ version: i + 1, base_version: i, sha256: 'b'.repeat(64),
      size_bytes: 9, saved_by_label: 'Estimator', saved_at: '2030-01-01T09:00:00-08:00' })) }],
  latest: { copy, version: n }, sent: null,
})
/** pdf_list_tabs / pdf_stand as the app answers them. */
const tabs = (modified: boolean, currentPage = 1) => ({ ok: true, activeIndex: 0, tabs: [
  { index: 0, fileName: 'plans.pdf', modified, active: true, pageCount: 9, currentPage, annotationCount: modified ? 1 : 0 }] })

type Msg = Record<string, unknown>
type Post = (msg: Msg, target: string, transfer?: Transferable[]) => void

function frame(): HTMLIFrameElement {
  const f = document.querySelector<HTMLIFrameElement>('iframe.sf-studio-frame')
  if (!f) throw new Error('no PDF Studio frame')
  return f
}
function capture(f = frame()) {
  return vi.spyOn(f.contentWindow as unknown as { postMessage: Post }, 'postMessage').mockImplementation(() => {})
}
type Capture = ReturnType<typeof capture>
const replyTo = (post: Capture, id: number) => post.mock.calls.find(([m]) => m.antwoord === id)
/** The page's app.run asks for one tool, oldest first. */
const asks = (post: Capture, naam: string) =>
  post.mock.calls.map(([m]) => m).filter((m) => m.soort === 'app.run' && m.naam === naam)

async function settle() {
  if (vi.isFakeTimers()) { for (let i = 0; i < 50; i++) await Promise.resolve() }
  else await new Promise((r) => setTimeout(r, 0))
}
/** A message as the app sends it: from the frame's window and the bundle origin. */
async function fromApp(data: Msg) {
  await act(async () => {
    window.dispatchEvent(new MessageEvent('message', { data: { werkplek: 1, ...data }, origin: APP, source: frame().contentWindow }))
    await settle()
  })
}

async function view() {
  const onStatus = vi.fn<(s: StudioStatus | null) => void>()
  const onSaved = vi.fn()
  const handle = createRef<StudioHandle>()
  render(<StudioViewer ref={handle} jobId={JOB} filename="plans.pdf" onStatus={onStatus} onSaved={onSaved} />)
  await waitFor(() => frame())
  return { onStatus, onSaved, handle, post: capture() }
}
/** The app opens the drawing and reports it. */
async function open() {
  const v = await view()
  await fromApp({ id: 1, soort: 'open', bestand: frame().src.includes('%3A2') ? `job:${JOB}:2` : REF })
  await fromApp({ id: 2, soort: 'geopend', bestand: frame().src.includes('%3A2') ? `job:${JOB}:2` : REF })
  return v
}
/** Answer the page's newest ask for `naam`. */
async function answerAsk(post: Capture, naam: string, waarde: unknown) {
  await waitFor(() => expect(asks(post, naam).length).toBeGreaterThan(0))
  const ask = asks(post, naam).at(-1)!
  await fromApp({ antwoord: ask.id as number, ok: true, waarde })
}
const lastStatus = (onStatus: ReturnType<typeof vi.fn>) => onStatus.mock.calls.at(-1)?.[0] as StudioStatus | null

beforeEach(() => {
  cfg.url = BUNDLE
  cfg.version = '2026.48.2'
  vi.mocked(api.getMarkedCopies).mockResolvedValue(NO_SAVES)
  vi.mocked(api.fetchSourcePdf).mockImplementation(async () => pdf('original'))
  vi.mocked(api.fetchMarkedPdf).mockImplementation(async (_job, copy, version) => pdf(`copy ${copy} v${version}`))
  vi.mocked(api.saveMarkedVersion).mockResolvedValue({ copy: 1, version: 1, conflict: false, label: 'plans.pdf' })
})
afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); vi.clearAllMocks() })

describe('PDF Studio in Takeoff: opening', () => {
  it('frames the bundle in the sandbox, pointed at the job\'s main copy', async () => {
    await view()
    const f = frame()
    expect(f.getAttribute('sandbox')).toBe('allow-scripts allow-same-origin allow-downloads allow-modals')
    expect(f.src).toBe(`${BUNDLE}index.html#ouder=${encodeURIComponent(window.location.origin)}&app=pdf&bestand=job%3AJ_1%3A1&taal=en`)
    expect(f.title).toBe('PDF Studio: plans.pdf')
  })

  it('before any save it opens the original, editable, and says so', async () => {
    const { post, onStatus } = await open()
    expect(api.fetchSourcePdf).toHaveBeenCalledWith(JOB)
    expect(api.fetchMarkedPdf).not.toHaveBeenCalled()
    const [msg, target, transfer] = replyTo(post, 1)!
    expect(target).toBe(APP)
    expect(msg).toMatchObject({ ok: true, waarde: { bestand: REF, naam: 'plans.pdf', versie: 1, alleen_lezen: false } })
    expect(text((msg.waarde as { bytes: ArrayBuffer }).bytes)).toBe('%PDF-1.7 original')
    expect(transfer).toHaveLength(1)
    expect(lastStatus(onStatus)).toEqual({ text: 'Original drawing. Saves go to a marked copy.', tone: 'info' })
    // Once opened, the page asks for the continuous view.
    expect(asks(post, 'pdf_set_view_mode')).toEqual([expect.objectContaining({ argumenten: { mode: 'continuous' } })])
  })

  it('a job with saves opens the latest marked copy', async () => {
    vi.mocked(api.getMarkedCopies).mockResolvedValue(saved(3))
    const { post, onStatus } = await open()
    expect(api.fetchMarkedPdf).toHaveBeenCalledWith(JOB, 1, 3)
    expect(api.fetchSourcePdf).not.toHaveBeenCalled()
    expect(replyTo(post, 1)![0]).toMatchObject({ ok: true, waarde: { bestand: REF, versie: 4, alleen_lezen: false } })
    expect(lastStatus(onStatus)).toEqual({ text: 'Marked copy, version 4', tone: 'info' })
  })

  it('when the newest save is on a separate copy, that copy opens', async () => {
    vi.mocked(api.getMarkedCopies).mockResolvedValue(saved(2, 2, 'plans.pdf (conflict 2030-01-05)'))
    const { post } = await open()
    expect(frame().src).toContain('bestand=job%3AJ_1%3A2')
    expect(api.fetchMarkedPdf).toHaveBeenCalledWith(JOB, 2, 2)
    expect(replyTo(post, 1)![0]).toMatchObject({ ok: true,
      waarde: { bestand: 'job:J_1:2', naam: 'plans.pdf (conflict 2030-01-05)', versie: 3 } })
  })

  it('draws nothing from the AI: the only thing it asks the app after opening is the view mode', async () => {
    const { post } = await open()
    const names = post.mock.calls.map(([m]) => m).filter((m) => m.soort === 'app.run').map((m) => m.naam)
    expect(names).toEqual(['pdf_set_view_mode'])
    expect(window).not.toHaveProperty('__studioSpike')
  })

  it('shows the licence line with source, notices and modifications', async () => {
    await view()
    expect(screen.getByText(/PDF Studio is Open PDF Studio 2026\.48\.2 \(LGPL-3\.0-or-later\)/)).toBeTruthy()
    expect((screen.getByText('Source') as HTMLAnchorElement).href)
      .toBe('https://github.com/OpenAEC-Foundation/open-pdf-studio/tree/v2026.48.2')
    expect((screen.getByText('Notices') as HTMLAnchorElement).href).toBe(`${BUNDLE}THIRD-PARTY-NOTICES.txt`)
    expect((screen.getByText('Modifications') as HTMLAnchorElement).href).toBe(`${BUNDLE}MODIFICATIONS.txt`)
  })

  it('without a usable bundle address there is no frame and nothing is asked', () => {
    for (const url of ['', '/ops/', 'https://app.cnstruct.io/ops/']) {
      cfg.url = url
      render(<StudioViewer jobId={JOB} filename="plans.pdf" />)
      expect(screen.getByText('PDF Studio is not set up on this site.')).toBeTruthy()
      expect(document.querySelector('iframe')).toBeNull()
      cleanup()
    }
    expect(api.getMarkedCopies).not.toHaveBeenCalled()
  })

  it('says so when the job has no PDF Studio, and Try again reads it again', async () => {
    vi.mocked(api.getMarkedCopies).mockResolvedValueOnce(null)
    render(<StudioViewer jobId={JOB} filename="plans.pdf" />)
    expect((await screen.findByRole('alert')).textContent).toContain('PDF Studio is not available for this job.')
    expect(document.querySelector('iframe')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    await waitFor(() => frame())
  })

  it('says so when the copies cannot be read', async () => {
    vi.mocked(api.getMarkedCopies).mockRejectedValueOnce(new ProApiError(500, 'boom'))
    render(<StudioViewer jobId={JOB} filename="plans.pdf" />)
    expect((await screen.findByRole('alert')).textContent).toContain('The drawing could not be opened: boom')
  })
})

describe('PDF Studio in Takeoff: saving', () => {
  it('the first save goes to copy 1 on base 0; the next one builds on it', async () => {
    const { post, onStatus, onSaved } = await open()
    const first = pdf('markup 1')
    await fromApp({ id: 3, soort: 'opslaan', bestand: REF, bytes: first })
    expect(api.saveMarkedVersion).toHaveBeenLastCalledWith(JOB, 1, 0, first)
    expect(replyTo(post, 3)![0]).toMatchObject({ ok: true, waarde: { bestand: REF, versie: 2, conflict: false } })
    expect(lastStatus(onStatus)).toEqual({ text: expect.stringMatching(/^Saved \d\d:\d\d · marked copy, version 2$/), tone: 'info' })
    expect(onSaved).toHaveBeenCalledWith(expect.objectContaining({ copy: 1, version: 1, conflict: false }))

    vi.mocked(api.saveMarkedVersion).mockResolvedValueOnce({ copy: 1, version: 2, conflict: false, label: 'plans.pdf' })
    await fromApp({ id: 4, soort: 'opslaan', bestand: REF, bytes: pdf('markup 2') })
    expect(api.saveMarkedVersion).toHaveBeenLastCalledWith(JOB, 1, 1, expect.any(ArrayBuffer))
  })

  it('a save on an opened marked copy builds on the version that was opened', async () => {
    vi.mocked(api.getMarkedCopies).mockResolvedValue(saved(3))
    vi.mocked(api.saveMarkedVersion).mockResolvedValueOnce({ copy: 1, version: 4, conflict: false, label: 'plans.pdf' })
    await open()
    await fromApp({ id: 3, soort: 'opslaan', bestand: REF, bytes: pdf('markup') })
    expect(api.saveMarkedVersion).toHaveBeenLastCalledWith(JOB, 1, 3, expect.any(ArrayBuffer))
  })

  it('a conflict is said plainly: a separate copy was saved, and later saves go there', async () => {
    vi.mocked(api.saveMarkedVersion).mockResolvedValueOnce(
      { copy: 2, version: 1, conflict: true, label: 'plans.pdf (conflict 2030-01-05)' })
    const { post, onStatus, onSaved } = await open()
    await fromApp({ id: 3, soort: 'opslaan', bestand: REF, bytes: pdf('markup') })
    expect(replyTo(post, 3)![0]).toMatchObject({ ok: true, waarde: { bestand: 'job:J_1:2', versie: 2, conflict: true } })
    const s = lastStatus(onStatus)!
    expect(s.tone).toBe('info')
    expect(s.text).toMatch(/^Saved \d\d:\d\d as a separate copy, because a newer save was already there: plans\.pdf \(conflict 2030-01-05\), version 2\. Later saves go to that copy\.$/)
    expect(onSaved).toHaveBeenCalledWith(expect.objectContaining({ copy: 2, conflict: true }))
    // The next save of the same tab goes to the conflict copy, on the version just stored.
    vi.mocked(api.saveMarkedVersion).mockResolvedValueOnce({ copy: 2, version: 2, conflict: false, label: 'plans.pdf (conflict 2030-01-05)' })
    await fromApp({ id: 4, soort: 'opslaan', bestand: REF, bytes: pdf('markup 2') })
    expect(api.saveMarkedVersion).toHaveBeenLastCalledWith(JOB, 2, 1, expect.any(ArrayBuffer))
  })

  it('a refused save (storage full, too large, signed out) reaches the user and the app in plain words', async () => {
    const { post, onStatus, onSaved } = await open()
    const cases: [number, string][] = [
      [507, 'Not saved: storage is almost full. Nothing was changed.'],
      [413, 'Not saved: this drawing is too large to save here.'],
      [403, 'Not saved: you are signed out. Sign in again, then save.'],
    ]
    let id = 10
    for (const [status, message] of cases) {
      vi.mocked(api.saveMarkedVersion).mockRejectedValueOnce(new ProApiError(status, api.saveErrorText(status, 'detail')))
      await fromApp({ id: ++id, soort: 'opslaan', bestand: REF, bytes: pdf('markup') })
      expect(replyTo(post, id)![0]).toEqual({ werkplek: 1, antwoord: id, ok: false, fout: message })
      expect(lastStatus(onStatus)).toEqual({ text: message, tone: 'error' })
    }
    expect(onSaved).not.toHaveBeenCalled()
    // Nothing moved: the retry builds on the same base.
    await fromApp({ id: 20, soort: 'opslaan', bestand: REF, bytes: pdf('markup') })
    expect(api.saveMarkedVersion).toHaveBeenLastCalledWith(JOB, 1, 0, expect.any(ArrayBuffer))
    expect(replyTo(post, 20)![0]).toMatchObject({ ok: true })
  })

  it("the app's own notices show; an error notice is an error", async () => {
    const { onStatus } = await open()
    await fromApp({ id: 5, soort: 'melding', tekst: 'Exported', toon: 'succes' })
    expect(lastStatus(onStatus)).toEqual({ text: 'Exported', tone: 'info' })
    await fromApp({ id: 6, soort: 'melding', tekst: 'Could not read the file', toon: 'fout' })
    expect(lastStatus(onStatus)).toEqual({ text: 'Could not read the file', tone: 'error' })
  })
})

describe('PDF Studio in Takeoff: unsaved markups', () => {
  it('the parent asks through the handle, not a global', async () => {
    const { handle, post } = await open()
    const clean = handle.current!.unsaved()
    await answerAsk(post, 'pdf_list_tabs', tabs(false))
    await expect(clean).resolves.toBe('clean')
    const dirty = handle.current!.unsaved()
    await answerAsk(post, 'pdf_list_tabs', tabs(true))
    await expect(dirty).resolves.toBe('unsaved')
    const odd = handle.current!.unsaved()
    await answerAsk(post, 'pdf_list_tabs', { ok: true })
    await expect(odd).resolves.toBe('unknown')
  })

  it('nothing is unsaved before the app has opened the drawing', async () => {
    const { handle, post } = await view()
    await expect(handle.current!.unsaved()).resolves.toBe('clean')
    await expect(handle.current!.currentPage()).resolves.toBeNull()
    expect(asks(post, 'pdf_list_tabs')).toEqual([])
  })

  it('reports the sheet PDF Studio is showing', async () => {
    const { handle, post } = await open()
    const page = handle.current!.currentPage()
    await answerAsk(post, 'pdf_stand', tabs(false, 7))
    await expect(page).resolves.toBe(7)
    const none = handle.current!.currentPage()
    await answerAsk(post, 'pdf_stand', { ok: true, tabs: [{ active: true, currentPage: 'x' }] })
    await expect(none).resolves.toBeNull()
  })

  it('an exit goes at once when everything is saved', async () => {
    const { post } = await open()
    const confirm = vi.spyOn(window, 'confirm')
    const go = vi.fn()
    guardLeave(go)
    await answerAsk(post, 'pdf_list_tabs', tabs(false))
    await waitFor(() => expect(go).toHaveBeenCalledTimes(1))
    expect(confirm).not.toHaveBeenCalled()
  })

  it('an exit with unsaved markups asks first; "no" stays, "yes" goes', async () => {
    const { post } = await open()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    const go = vi.fn()
    guardLeave(go)
    await answerAsk(post, 'pdf_list_tabs', tabs(true))
    await waitFor(() => expect(confirm).toHaveBeenCalledWith(UNSAVED_PROMPT))
    expect(go).not.toHaveBeenCalled()
    guardLeave(go)
    await answerAsk(post, 'pdf_list_tabs', tabs(true))
    await waitFor(() => expect(go).toHaveBeenCalledTimes(1))
    expect(confirm).toHaveBeenCalledTimes(2)
  })

  it('when the app does not answer, the user is asked instead of losing work silently', async () => {
    const { post } = await open()
    vi.useFakeTimers()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    const go = vi.fn()
    guardLeave(go)
    expect(asks(post, 'pdf_list_tabs')).toHaveLength(1)
    await act(async () => { await vi.advanceTimersByTimeAsync(5_000) })
    expect(confirm).toHaveBeenCalledWith(NO_ANSWER_PROMPT)
    expect(go).not.toHaveBeenCalled()
  })

  it('once the view is gone, exits run at once', async () => {
    await open()
    cleanup()
    const go = vi.fn()
    guardLeave(go)
    expect(go).toHaveBeenCalledTimes(1)
  })

  it('reload or tab close warns while markups may be unsaved, and not before a drawing is open', async () => {
    const leave = () => {
      const e = new Event('beforeunload', { cancelable: true })
      window.dispatchEvent(e)
      return e.defaultPrevented
    }
    await view()
    expect(leave()).toBe(false)
    await fromApp({ id: 1, soort: 'open', bestand: REF })
    await fromApp({ id: 2, soort: 'geopend', bestand: REF })
    expect(leave()).toBe(true)
    cleanup()
    expect(leave()).toBe(false)
  })
})

describe('what the frame says', () => {
  it('names where a save went', () => {
    const at = new Date(2030, 0, 5, 9, 7)
    expect(saveText({ copy: 1, version: 1, conflict: false, label: 'plans.pdf' }, at)).toBe('Saved 09:07 · marked copy, version 2')
    expect(saveText({ copy: 2, version: 3, conflict: false, label: 'plans.pdf (conflict 2030-01-05)' }, at))
      .toBe('Saved 09:07 · plans.pdf (conflict 2030-01-05), version 4')
  })

  it('says which marked version was current when the job was sent', () => {
    expect(sentText(null)).toBeNull()
    expect(sentText(NO_SAVES)).toBeNull()
    expect(sentText({ ...saved(2), sent: { copy: null, version: null, sent_at: '2030-01-02T17:00:00Z' } }))
      .toMatch(/^Sent to AI takeoff .+\. No markups had been saved\.$/)
    expect(sentText({ ...saved(2), sent: { copy: 1, version: 2, sent_at: '2030-01-02T17:00:00Z' } }))
      .toMatch(/^Sent to AI takeoff .+\. Your marked copy was at version 3 then\.$/)
    expect(sentText({ ...saved(1, 2, 'plans.pdf (conflict 2030-01-05)'), sent: { copy: 2, version: 1, sent_at: 'not a date' } }))
      .toBe('Sent to AI takeoff. plans.pdf (conflict 2030-01-05) was at version 2 then.')
  })
})
