// @vitest-environment jsdom
// Markup: Open PDF Studio in a sandboxed frame over the Front Desk workspace,
// answered through the bridge. The app's messages are real MessageEvents from
// the frame's window and the bundle origin; what the page sends is read off
// the frame window's postMessage.
import { StrictMode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { MarkedCopies, Order, SourceRecord } from '../frontdeskApi'
import * as api from '../frontdeskApi'
import FrontDeskPanel from '../FrontDeskPanel'
import { MarkupBridge } from './bridge'
import { MARKUP_BUNDLE_URL, frameSrc, markupBundleUsable } from './config'
import { guardLeave } from './leaveGuard'
import MarkupView from './MarkupView'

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
vi.mock('../frontdeskApi', () => ({
  listOrders: vi.fn(), getOrder: vi.fn(), intakeText: vi.fn(), intakeEml: vi.fn(), editOrder: vi.fn(),
  downloadAttachment: vi.fn(), fetchAttachmentPdf: vi.fn(),
  listSources: vi.fn(), getAudit: vi.fn(), addSourceText: vi.fn(), addSourceFile: vi.fn(),
  listProTakeoffs: vi.fn(), sendToProTakeoff: vi.fn(), getAiRead: vi.fn(), startAiRead: vi.fn(),
  markupEnabled: vi.fn(), getMarkedCopies: vi.fn(), fetchMarkedBytes: vi.fn(), saveMarkedVersion: vi.fn(),
}))

const BUNDLE = 'https://cnstruct-markup.vercel.app/ops/2026.48.2/'
const APP = 'https://cnstruct-markup.vercel.app'
const REF = 'fd:o:0:1'
const UNSAVED = 'You have unsaved markups. Close anyway?'
const NO_ANSWER = 'Markup did not answer, so it could not check for unsaved markups. Close anyway?'
// Copied into this realm: under jsdom, TextEncoder's own buffer fails `instanceof ArrayBuffer`.
const pdf = (s: string): ArrayBuffer => Uint8Array.from(new TextEncoder().encode(`%PDF-1.7 ${s}`)).buffer
const original = { filename: 'sheet.pdf', size_bytes: 9, sha256: 'a'.repeat(64) }
const NO_COPIES: MarkedCopies = { original, copies: [] }
/** Copy 1 with `n` stored versions. */
const savedTimes = (n: number): MarkedCopies => ({ original, copies: [{
  copy: 1, label: 'sheet.pdf', forked_from_copy: null, forked_from_version: null, created_at: '2030-01-01T09:00:00-08:00',
  versions: Array.from({ length: n }, (_, i) => ({ version: i + 1, base_version: i, sha256: 'b'.repeat(64),
    size_bytes: 9, saved_by_label: 'Estimator', saved_at: '2030-01-01T09:00:00-08:00' })),
}] })
/** pdf_list_tabs as the app answers it. */
const tabs = (modified: boolean) => ({ ok: true, activeIndex: 0, tabs: [
  { index: 0, fileName: 'sheet.pdf', filePath: REF, modified, active: true, pageCount: 1, isUntitled: false,
    currentPage: 1, annotationCount: modified ? 1 : 0 }] })

type Msg = Record<string, unknown>
type Post = (msg: Msg, target: string, transfer?: Transferable[]) => void

function markupFrame(): HTMLIFrameElement {
  const f = document.querySelector<HTMLIFrameElement>('iframe.fd-markup-frame')
  if (!f) throw new Error('no Markup frame')
  return f
}

/** Records what the page posts to the frame: [message, target origin, transfer list]. */
function capture(f = markupFrame()) {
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

/** A message as the app sends it: from the frame's window and the bundle origin, unless told otherwise. */
async function fromApp(data: Msg, from: { origin?: string; source?: Window | null } = {}) {
  const source = from.source === undefined ? markupFrame().contentWindow : from.source
  await act(async () => {
    window.dispatchEvent(new MessageEvent('message', { data: { werkplek: 1, ...data }, origin: from.origin ?? APP, source }))
    await settle()
  })
}

/** The Markup view's own header (order, attachment, "Original kept", last save, notices, Close). */
function header() {
  const head = screen.getByRole('dialog', { name: 'Markup' }).querySelector('header')
  if (!head) throw new Error('no Markup header')
  return within(head)
}

function view(onClose = vi.fn()) {
  render(<MarkupView orderId="o" index={0} filename="sheet.pdf" onClose={onClose} />)
  return { onClose, post: capture() }
}

// Synthetic order with one PDF attachment, for the entry points.
const SHEET = { index: 0, filename: 'sheet.pdf', content_type: 'application/pdf', size_bytes: 9,
  sha256: 'a'.repeat(64), read_status: 'not_read' as const, read_note: null, text_chars: 0 }
const order: Order = {
  order_id: 'o', status: 'needs_review', version: 1, created_at: '2030-01-01T08:00:00+00:00',
  updated_at: '2030-01-01T08:00:00+00:00', created_by: 'u', approved_by: null, approved_at: null, issues: [],
  draft: {
    source: { kind: 'email', source_ref: null, received_at: null, subject: 'SYNTHETIC RFQ',
      raw_text: 'Please quote the attached sheet.', attachments: [SHEET] },
    customer: { name: 'SYNTHETIC BUILDERS', account_number: null },
    contact: { name: null, phone: null, email: null },
    project: { job_name: null, job_number: null, po_number: null },
    fulfillment: { method: null, requested_date: null, requested_date_text: null, time_window: null,
      address: null, site_contact: null },
    items: [], special_instructions: null, provenance: {},
  },
}
const FIRST: SourceRecord = {
  source_id: 'first', first: true, channel: 'email', content_kind: 'verbatim', summary_by: null,
  occurred_at: null, participants: null, subject: 'SYNTHETIC RFQ', body: 'Please quote the attached sheet.',
  added_at: '2030-01-01T08:00:00+00:00', added_by: 'u', attachments: [],
}

/** Paste an order into the panel; resolves with the attachment's View button. */
async function openOrder(text = 'x') {
  fireEvent.change(screen.getByLabelText('Order text'), { target: { value: text } })
  fireEvent.click(screen.getByText('Create draft'))
  return screen.findByRole('button', { name: 'View sheet.pdf' })
}

beforeEach(() => {
  cfg.url = BUNDLE
  cfg.version = '2026.48.2'
  URL.revokeObjectURL = vi.fn()                 // jsdom has none; the document viewer revokes its blob
  vi.mocked(api.getMarkedCopies).mockResolvedValue(NO_COPIES)
  vi.mocked(api.fetchMarkedBytes).mockImplementation(async (_id, _index, copy, version) =>
    pdf(copy === undefined ? 'original' : `copy ${copy} v${version}`))
  vi.mocked(api.saveMarkedVersion).mockResolvedValue({ copy: 1, version: 1, conflict: false, label: 'sheet.pdf' })
  vi.mocked(api.markupEnabled).mockResolvedValue(true)
  vi.mocked(api.listOrders).mockResolvedValue([])
  vi.mocked(api.intakeText).mockResolvedValue(order)
  vi.mocked(api.listSources).mockResolvedValue([FIRST])
  vi.mocked(api.getAudit).mockResolvedValue([])
  vi.mocked(api.listProTakeoffs).mockResolvedValue([])
  vi.mocked(api.fetchAttachmentPdf).mockResolvedValue('blob:test/sheet')
  vi.mocked(api.getAiRead).mockResolvedValue({ enabled: false, job: null, estimate: {
    pages: [], pages_stored: 0, pages_to_read: 0, pages_not_read: [], estimated_cost_usd: 0, max_pages: 8,
    budget: { daily_usd: 3, spent_today_usd: 0, remaining_usd: 3, pages_affordable: 30 } } })
})
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.clearAllMocks() })

describe('MarkupView', () => {
  it('renders the frame with the exact sandbox and no credentialless', () => {
    view()
    const f = markupFrame()
    expect(f.getAttribute('sandbox')).toBe('allow-scripts allow-same-origin allow-downloads allow-modals')
    expect(f.hasAttribute('credentialless')).toBe(false)
    expect(f.hasAttribute('allow')).toBe(false)
    expect(f.getAttribute('src')).toBe(frameSrc(MARKUP_BUNDLE_URL, location.origin, 'fd:o:0:1'))
    expect(f.getAttribute('src')).toBe(
      `${BUNDLE}index.html#ouder=${encodeURIComponent(location.origin)}&app=pdf&bestand=fd%3Ao%3A0%3A1&taal=en`)
    const head = header()
    expect(head.getByText('sheet.pdf')).toBeTruthy()
    expect(head.getByText('Order o')).toBeTruthy()
    expect(head.getByText('Original kept')).toBeTruthy()
    expect(head.getByRole('button', { name: 'Close Markup' })).toBeTruthy()
  })

  it("answers the app with the marked-copy routes and never reuses a transferred buffer", async () => {
    const { post } = view()
    // Not the frame's window, or not the bundle origin: ignored.
    await fromApp({ id: 1, soort: 'open', bestand: REF }, { origin: 'https://evil.test' })
    await fromApp({ id: 2, soort: 'open', bestand: REF }, { source: window })
    expect(post).not.toHaveBeenCalled()
    expect(api.getMarkedCopies).toHaveBeenCalledTimes(1)                    // only the header's own read (Send to Takeoff)

    await fromApp({ id: 3, soort: 'open', bestand: REF })
    expect(api.getMarkedCopies).toHaveBeenCalledWith('o', 0)
    expect(api.fetchMarkedBytes).toHaveBeenLastCalledWith('o', 0)            // no copy yet: the original
    const [msg, target, transfer] = replyTo(post, 3) ?? []
    expect(msg).toMatchObject({ ok: true, waarde: { bestand: REF, naam: 'sheet.pdf', versie: 1, alleen_lezen: false } })
    expect(target).toBe(APP)
    const first = (msg?.waarde as { bytes: ArrayBuffer }).bytes
    expect(transfer?.[0]).toBe(first)

    // Each open fetches fresh bytes: a buffer handed to the frame is detached.
    await fromApp({ id: 4, soort: 'open', bestand: REF })
    expect(api.fetchMarkedBytes).toHaveBeenCalledTimes(2)
    expect((replyTo(post, 4)?.[0].waarde as { bytes: ArrayBuffer }).bytes).not.toBe(first)

    await fromApp({ id: 5, soort: 'opslaan', bestand: REF, bytes: pdf('markup') })
    expect(api.saveMarkedVersion).toHaveBeenCalledWith('o', 0, 1, 0, expect.any(ArrayBuffer))
    expect(replyTo(post, 5)?.[0]).toMatchObject({ ok: true,
      waarde: { bestand: REF, versie: 2, conflict: false, vergrendeld: false } })

    // A stored copy opens at its latest version.
    vi.mocked(api.getMarkedCopies).mockResolvedValue(savedTimes(2))
    await fromApp({ id: 6, soort: 'open', bestand: REF })
    expect(api.fetchMarkedBytes).toHaveBeenLastCalledWith('o', 0, 1, 2)
    expect(replyTo(post, 6)?.[0]).toMatchObject({ ok: true, waarde: { versie: 3, alleen_lezen: false } })
  })

  it('after geopend asks for continuous view', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const { post } = view()
    expect(asks(post, 'pdf_set_view_mode')).toEqual([])                     // not before a document is open
    await fromApp({ id: 7, soort: 'geopend', bestand: REF })
    expect(replyTo(post, 7)?.[0]).toEqual({ werkplek: 1, antwoord: 7, ok: true, waarde: true })
    const sent = asks(post, 'pdf_set_view_mode')
    expect(sent).toEqual([{ naam: 'pdf_set_view_mode', argumenten: { mode: 'continuous' }, werkplek: 1,
      id: expect.any(Number), soort: 'app.run' }])
    expect(post.mock.calls.find(([m]) => m === sent[0])?.[1]).toBe(APP)

    // Once: a later geopend (another copy, a re-open) does not ask again.
    await fromApp({ id: 8, soort: 'geopend', bestand: REF })
    expect(asks(post, 'pdf_set_view_mode')).toHaveLength(1)

    // The answer is waited for; a refusal is handled (logged), never left unhandled.
    await fromApp({ antwoord: sent[0].id, ok: false, fout: 'no active document', code: 'geweigerd' })
    expect(warn).toHaveBeenCalledWith(expect.stringMatching(/continuous view/), expect.objectContaining({
      message: 'no active document' }))
  })

  it('close with unsaved changes asks first', async () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    const { onClose, post } = view()
    await fromApp({ id: 1, soort: 'geopend', bestand: REF })

    fireEvent.click(screen.getByRole('button', { name: 'Close Markup' }))
    const [check] = asks(post, 'pdf_list_tabs')
    expect(check).toEqual({ naam: 'pdf_list_tabs', argumenten: {}, werkplek: 1, id: expect.any(Number), soort: 'app.run' })
    expect((screen.getByRole('button', { name: 'Close Markup' }) as HTMLButtonElement).disabled).toBe(true)
    fireEvent.keyDown(window, { key: 'Escape' })                              // one check at a time
    expect(asks(post, 'pdf_list_tabs')).toHaveLength(1)
    expect(onClose).not.toHaveBeenCalled()                                    // nothing closes before the app answers
    await fromApp({ antwoord: check.id, ok: true, waarde: tabs(true) })
    expect(confirm).toHaveBeenCalledWith(UNSAVED)
    expect(onClose).not.toHaveBeenCalled()
    expect(markupFrame()).toBeTruthy()
    expect((screen.getByRole('button', { name: 'Close Markup' }) as HTMLButtonElement).disabled).toBe(false)

    // Esc takes the same path; this time the answer is yes.
    confirm.mockReturnValue(true)
    fireEvent.keyDown(window, { key: 'Escape' })
    const again = asks(post, 'pdf_list_tabs')
    expect(again).toHaveLength(2)
    await fromApp({ antwoord: again[1].id, ok: true, waarde: tabs(true) })
    expect(confirm).toHaveBeenCalledTimes(2)
    expect(confirm).toHaveBeenLastCalledWith(UNSAVED)
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('closes at once when nothing can be unsaved', async () => {
    const confirm = vi.spyOn(window, 'confirm')
    // Before the app has opened anything there is nothing to lose.
    const before = view()
    fireEvent.click(screen.getByRole('button', { name: 'Close Markup' }))
    expect(before.onClose).toHaveBeenCalledTimes(1)
    expect(asks(before.post, 'pdf_list_tabs')).toEqual([])
    cleanup()

    // Open and every tab saved: closes without a question.
    const saved = view()
    await fromApp({ id: 1, soort: 'geopend', bestand: REF })
    fireEvent.keyDown(window, { key: 'Escape' })
    const [check] = asks(saved.post, 'pdf_list_tabs')
    await fromApp({ antwoord: check.id, ok: true, waarde: tabs(false) })
    expect(saved.onClose).toHaveBeenCalledTimes(1)
    expect(confirm).not.toHaveBeenCalled()
  })

  it('asks before closing when the app does not answer or refuses the check', async () => {
    vi.useFakeTimers()
    try {
      const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
      const { onClose, post } = view()
      await fromApp({ id: 1, soort: 'geopend', bestand: REF })
      fireEvent.click(screen.getByRole('button', { name: 'Close Markup' }))
      await act(async () => { await vi.advanceTimersByTimeAsync(4_999) })
      expect(confirm).not.toHaveBeenCalled()
      await act(async () => { await vi.advanceTimersByTimeAsync(1) })
      expect(confirm).toHaveBeenCalledWith(NO_ANSWER)
      expect(onClose).not.toHaveBeenCalled()

      confirm.mockReturnValue(true)
      fireEvent.click(screen.getByRole('button', { name: 'Close Markup' }))
      const refused = asks(post, 'pdf_list_tabs')[1]
      await fromApp({ antwoord: refused.id, ok: false, fout: 'the app could not do this', code: 'geweigerd' })
      expect(confirm).toHaveBeenLastCalledWith(NO_ANSWER)
      expect(onClose).toHaveBeenCalledTimes(1)
    } finally {
      vi.useRealTimers()
    }
  })

  it('shows save results and app notices in the header', async () => {
    const { post } = view()
    const head = header()
    await fromApp({ id: 1, soort: 'open', bestand: REF })
    await fromApp({ id: 2, soort: 'opslaan', bestand: REF, bytes: pdf('markup') })
    expect(replyTo(post, 2)?.[0]).toMatchObject({ ok: true })
    expect(head.getByText(/^Saved \d{2}:\d{2} · marked copy, version 2$/)).toBeTruthy()

    // Someone else saved first: the save is kept as a separate copy, and the header says so.
    vi.mocked(api.saveMarkedVersion).mockResolvedValueOnce({ copy: 2, version: 1, conflict: true,
      label: 'sheet.pdf (conflict 2030-01-05)' })
    await fromApp({ id: 3, soort: 'opslaan', bestand: REF, bytes: pdf('markup 2') })
    expect(head.getByText(/^Saved \d{2}:\d{2} as a separate copy \(someone else saved first\): sheet\.pdf \(conflict 2030-01-05\), version 2$/))
      .toBeTruthy()
    expect(head.queryByText(/marked copy, version 2/)).toBeNull()             // only the last save

    // Later saves go to that copy.
    vi.mocked(api.saveMarkedVersion).mockResolvedValueOnce({ copy: 2, version: 2, conflict: false,
      label: 'sheet.pdf (conflict 2030-01-05)' })
    await fromApp({ id: 4, soort: 'opslaan', bestand: REF, bytes: pdf('markup 3') })
    expect(head.getByText(/^Saved \d{2}:\d{2} · sheet\.pdf \(conflict 2030-01-05\), version 3$/)).toBeTruthy()

    // The app's notices: errors as an alert, the rest as status.
    await fromApp({ id: 5, soort: 'melding', tekst: 'Could not open sheet.pdf', toon: 'fout' })
    expect(head.getByRole('alert').textContent).toBe('Could not open sheet.pdf')
    await fromApp({ id: 6, soort: 'melding', tekst: 'Ready', toon: 'info' })
    expect(head.queryByRole('alert')).toBeNull()
    expect(head.getByText('Ready').getAttribute('role')).toBe('status')
    // A document that opens clears an old notice.
    await fromApp({ id: 7, soort: 'geopend', bestand: REF })
    expect(head.queryByText('Ready')).toBeNull()
  })

  it('has Send to Takeoff in its header, re-read after each save and not on every render', async () => {
    const WARNING = "Takeoff will read Vista's markups as part of the drawing, and text notes as revision requests."
    vi.mocked(api.sendToProTakeoff).mockResolvedValue({ link: {} as never, existing: false })
    view()
    const head = header()
    await act(async () => { await settle() })
    expect(api.listProTakeoffs).toHaveBeenCalledWith('o')
    expect(head.getByRole('button', { name: 'Send to Takeoff' })).toBeTruthy()
    expect(head.queryByRole('radio')).toBeNull()                             // nothing saved yet: the original only
    // A re-render (a notice) reads nothing again.
    const reads = vi.mocked(api.getMarkedCopies).mock.calls.length
    const linkReads = vi.mocked(api.listProTakeoffs).mock.calls.length
    await fromApp({ id: 1, soort: 'melding', tekst: 'Ready', toon: 'info' })
    expect(api.getMarkedCopies).toHaveBeenCalledTimes(reads)
    expect(api.listProTakeoffs).toHaveBeenCalledTimes(linkReads)
    // The app opens the file (the bridge reads the copies for itself), then saves: the header reads them again.
    await fromApp({ id: 2, soort: 'open', bestand: REF })
    expect(head.queryByRole('radio')).toBeNull()
    vi.mocked(api.getMarkedCopies).mockResolvedValue(savedTimes(1))
    await fromApp({ id: 3, soort: 'opslaan', bestand: REF, bytes: pdf('markup') })
    const marked = await head.findByRole('radio', { name: 'Marked copy (version 2)' })
    expect((head.getByRole('radio', { name: 'Original' }) as HTMLInputElement).checked).toBe(true)
    expect(head.queryByText(WARNING)).toBeNull()
    fireEvent.click(marked)
    expect(head.getByText(WARNING)).toBeTruthy()
    fireEvent.click(head.getByRole('button', { name: 'Send to Takeoff' }))
    await waitFor(() => expect(api.sendToProTakeoff).toHaveBeenCalledWith('o', 0, { copy: 1, version: 1 }))
    await waitFor(() => expect(api.listProTakeoffs).toHaveBeenCalledTimes(linkReads + 1))   // re-read after the send
  })

  it('shows "Markup is Open PDF Studio 2026.48.2 (LGPL-3.0-or-later)" with source and notices links', () => {
    const check = (line: string, source: string) => {
      const { unmount } = render(<MarkupView orderId="o" index={0} filename="sheet.pdf" onClose={() => {}} />)
      expect(screen.getByText(line)).toBeTruthy()
      expect(screen.getByRole('link', { name: 'Source' }).getAttribute('href')).toBe(source)
      expect(screen.getByRole('link', { name: 'Notices' }).getAttribute('href')).toBe(`${cfg.url}THIRD-PARTY-NOTICES.txt`)
      expect(screen.getByRole('link', { name: 'Modifications' }).getAttribute('href')).toBe(`${cfg.url}MODIFICATIONS.txt`)
      for (const a of screen.getAllByRole('link')) {
        expect(a.getAttribute('href')).not.toMatch(/\/tree\/v$/)
        expect(a.getAttribute('target')).toBe('_blank')
        expect(a.getAttribute('rel')).toBe('noopener noreferrer')
      }
      unmount()
    }
    check('Markup is Open PDF Studio 2026.48.2 (LGPL-3.0-or-later)',
      'https://github.com/OpenAEC-Foundation/open-pdf-studio/tree/v2026.48.2')
    // No version configured: it comes from the bundle path's /ops/<version>/.
    cfg.version = ''
    check('Markup is Open PDF Studio 2026.48.2 (LGPL-3.0-or-later)',
      'https://github.com/OpenAEC-Foundation/open-pdf-studio/tree/v2026.48.2')
    // Nowhere to read one: no version, and the source link is the repository, never ".../tree/v".
    cfg.url = 'https://markup.test/bundle/'
    check('Markup is Open PDF Studio (LGPL-3.0-or-later)', 'https://github.com/OpenAEC-Foundation/open-pdf-studio')
  })

  it('never frames an address that is not safe', () => {
    const unsafe = ['', '/ops/2026.48.2/', 'http://markup.test/ops/2026.48.2/', 'javascript:alert(1)//',
      'https://user:pw@markup.test/ops/2026.48.2/', `${location.origin}/ops/2026.48.2/`]
    for (const url of unsafe) {
      cfg.url = url
      const { unmount } = render(<MarkupView orderId="o" index={0} filename="sheet.pdf" onClose={() => {}} />)
      expect(document.querySelector('iframe')).toBeNull()
      expect(screen.getByText('Markup is not set up on this site.')).toBeTruthy()
      unmount()
    }
    for (const url of ['http://localhost:4173/ops/2026.48.2/', 'http://127.0.0.1:4173/ops/2026.48.2/']) {
      cfg.url = url
      const { unmount } = render(<MarkupView orderId="o" index={0} filename="sheet.pdf" onClose={() => {}} />)
      expect(markupFrame().getAttribute('src')).toBe(frameSrc(url, location.origin, REF))
      unmount()
    }
  })

  it('removes its message listener when it closes', () => {
    const add = vi.spyOn(window, 'addEventListener')
    const remove = vi.spyOn(window, 'removeEventListener')
    const { unmount } = render(<MarkupView orderId="o" index={0} filename="sheet.pdf" onClose={() => {}} />)
    const added = add.mock.calls.filter(([type]) => type === 'message').map(([, fn]) => fn)
    expect(added).toHaveLength(1)
    expect(remove.mock.calls.filter(([type]) => type === 'message')).toEqual([])
    unmount()
    expect(remove.mock.calls.filter(([type]) => type === 'message').map(([, fn]) => fn)).toEqual(added)
  })

  it('catches and logs a page failure after the app had its answer', async () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.spyOn(MarkupBridge.prototype, 'handleMessage').mockRejectedValueOnce(new Error('page handler failed'))
    view()
    await fromApp({ id: 1, soort: 'geopend', bestand: REF })
    expect(error).toHaveBeenCalledWith(expect.stringMatching(/Markup/), expect.objectContaining({
      message: 'page handler failed' }))
  })

  it('logs a Close that fails instead of leaving it unhandled', async () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    view(vi.fn(() => { throw new Error('parent failed') }))
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Close Markup' }))
      await settle()
    })
    expect(error).toHaveBeenCalledWith('Markup: Close failed', expect.objectContaining({ message: 'parent failed' }))
  })
})

describe('Mark up entry points', () => {
  it('no Mark up button when off', async () => {
    const expectNoButton = async () => {
      await openOrder()
      await act(async () => { await settle() })
      expect(screen.queryByRole('button', { name: /Mark up/ })).toBeNull()
      expect(screen.queryByRole('alert')).toBeNull()                           // and no error text
    }
    // The server says Markup is off.
    vi.mocked(api.markupEnabled).mockResolvedValue(false)
    render(<FrontDeskPanel onClose={() => {}} />)
    await expectNoButton()
    expect(api.markupEnabled).toHaveBeenCalledTimes(1)
    cleanup()

    // The check fails: hidden the same way.
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.mocked(api.markupEnabled).mockReset().mockRejectedValue(new Error('server error'))
    render(<FrontDeskPanel onClose={() => {}} />)
    await expectNoButton()
    expect(api.markupEnabled).toHaveBeenCalledTimes(1)
    expect(warn).toHaveBeenCalled()
    cleanup()

    // No bundle address, or one that is not safe to frame: hidden, and the server is not even asked.
    for (const url of ['', 'http://markup.test/ops/2026.48.2/']) {
      cfg.url = url
      vi.mocked(api.markupEnabled).mockReset().mockResolvedValue(true)
      render(<FrontDeskPanel onClose={() => {}} />)
      await expectNoButton()
      expect(api.markupEnabled).not.toHaveBeenCalled()
      cleanup()
    }
  })

  it('Mark up opens Markup over the workspace and Close returns to the order', async () => {
    render(<FrontDeskPanel onClose={() => {}} />)
    await openOrder()
    fireEvent.click(await screen.findByRole('button', { name: 'Mark up sheet.pdf' }))
    const markup = screen.getByRole('dialog', { name: 'Markup' })
    expect(markup.classList.contains('fd-markup')).toBe(true)
    expect(screen.getByRole('dialog', { name: 'Front Desk' }).contains(markup)).toBe(true)
    expect(markupFrame().getAttribute('src')).toBe(frameSrc(BUNDLE, location.origin, 'fd:o:0:1'))
    fireEvent.click(within(markup).getByRole('button', { name: 'Close Markup' }))
    expect(screen.queryByRole('dialog', { name: 'Markup' })).toBeNull()
    expect(document.querySelector('iframe')).toBeNull()
    expect(screen.getByTestId('fd-review')).toBeTruthy()
  })

  it('Mark up from the document viewer: the viewer steps aside and comes back', async () => {
    render(<FrontDeskPanel onClose={() => {}} />)
    fireEvent.click(await openOrder())
    const viewer = await screen.findByRole('dialog', { name: 'Document viewer' })
    fireEvent.click(await within(viewer).findByRole('button', { name: 'Mark up' }))
    expect(screen.getByRole('dialog', { name: 'Markup' })).toBeTruthy()
    expect(screen.queryByRole('dialog', { name: 'Document viewer' })).toBeNull()   // one PDF on screen, one Esc
    fireEvent.click(screen.getByRole('button', { name: 'Close Markup' }))
    expect(await screen.findByRole('dialog', { name: 'Document viewer' })).toBeTruthy()
    expect(screen.queryByRole('dialog', { name: 'Markup' })).toBeNull()
  })

  it('closing Markup re-reads the marked copies for Send to Takeoff', async () => {
    render(<FrontDeskPanel onClose={() => {}} />)
    await openOrder()
    const pane = screen.getByRole('complementary', { name: 'Sources and history' })
    await waitFor(() => expect(api.getMarkedCopies).toHaveBeenCalledWith('o', 0))
    expect(within(pane).queryByRole('radio')).toBeNull()
    fireEvent.click(await screen.findByRole('button', { name: 'Mark up sheet.pdf' }))
    await act(async () => { await settle() })
    // Saved (and perhaps sent from the header) while open: on close the pane reads copies and links again.
    vi.mocked(api.getMarkedCopies).mockResolvedValue(savedTimes(2))
    const linkReads = vi.mocked(api.listProTakeoffs).mock.calls.length
    fireEvent.click(screen.getByRole('button', { name: 'Close Markup' }))
    expect(await within(pane).findByRole('radio', { name: 'Marked copy (version 3)' })).toBeTruthy()
    expect((within(pane).getByRole('radio', { name: 'Original' }) as HTMLInputElement).checked).toBe(true)
    await waitFor(() => expect(api.listProTakeoffs).toHaveBeenCalledTimes(linkReads + 1))
  })

  it('probes markupEnabled once per panel', async () => {
    render(<StrictMode><FrontDeskPanel onClose={() => {}} /></StrictMode>)
    await openOrder()
    await screen.findByRole('button', { name: 'Mark up sheet.pdf' })
    // Another draft in the same panel: the answer is reused.
    vi.mocked(api.intakeText).mockResolvedValue({ ...order, order_id: 'o2' })
    await openOrder('y')
    await waitFor(() => expect(api.listSources).toHaveBeenCalledWith('o2'))
    await screen.findByRole('button', { name: 'Mark up sheet.pdf' })
    expect(api.markupEnabled).toHaveBeenCalledTimes(1)
  })
})

describe('Markup: leaving, reload and modal (fix round 1)', () => {
  const unloadPrevented = () => {
    const e = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(e)
    return e.defaultPrevented
  }

  it('warns on reload or tab close only while markups may be unsaved', async () => {
    vi.useFakeTimers()
    try {
      const { post } = view()
      expect(unloadPrevented()).toBe(false)                                  // nothing open yet
      await fromApp({ id: 1, soort: 'geopend', bestand: REF })
      expect(unloadPrevented()).toBe(true)                                   // not asked yet: unknown
      await act(async () => { await vi.advanceTimersByTimeAsync(10_000) })
      const [first] = asks(post, 'pdf_list_tabs')
      await fromApp({ antwoord: first.id, ok: true, waarde: tabs(false) })
      expect(unloadPrevented()).toBe(false)                                  // all saved
      await act(async () => { await vi.advanceTimersByTimeAsync(10_000) })
      const second = asks(post, 'pdf_list_tabs')[1]
      await fromApp({ antwoord: second.id, ok: true, waarde: tabs(true) })
      expect(unloadPrevented()).toBe(true)                                   // modified tabs
      cleanup()
      expect(unloadPrevented()).toBe(false)                                  // the listener left with the view
    } finally {
      vi.useRealTimers()
    }
  })

  it('a refused save replaces the "Saved" line with the reason', async () => {
    view()
    const head = header()
    await fromApp({ id: 1, soort: 'open', bestand: REF })
    await fromApp({ id: 2, soort: 'opslaan', bestand: REF, bytes: pdf('markup') })
    expect(head.getByText(/^Saved \d{2}:\d{2} · marked copy, version 2$/)).toBeTruthy()
    vi.mocked(api.saveMarkedVersion).mockRejectedValueOnce(new Error('Storage is nearly full; nothing was saved'))
    await fromApp({ id: 3, soort: 'opslaan', bestand: REF, bytes: pdf('markup 2') })
    expect(head.queryByText(/^Saved /)).toBeNull()
    expect(head.getByRole('alert').textContent).toBe('Not saved: Storage is nearly full; nothing was saved')
  })

  it('refuses cnstruct.io hosts, and http on this computer when the page is https', () => {
    for (const url of ['https://cnstruct.io/ops/1/', 'https://markup.cnstruct.io/ops/1/', 'https://APP.CNSTRUCT.IO/ops/1/']) {
      expect(markupBundleUsable(url)).toBe(false)
    }
    const prod = { origin: 'https://app.cnstruct.io', protocol: 'https:' }
    expect(markupBundleUsable('http://localhost:4173/ops/1/', prod)).toBe(false)
    expect(markupBundleUsable('http://127.0.0.1:4173/ops/1/', prod)).toBe(false)
    expect(markupBundleUsable(BUNDLE, prod)).toBe(true)
    expect(markupBundleUsable('http://localhost:4173/ops/1/')).toBe(true)          // a dev page on http
  })

  it('makes everything under the overlay inert while open', async () => {
    render(<FrontDeskPanel onClose={() => {}} />)
    await openOrder()
    fireEvent.click(await screen.findByRole('button', { name: 'Mark up sheet.pdf' }))
    const covered = ['.fd-head', '.fd-side', '.fd-draft', '.fd-original'].map((q) => document.querySelector(q) as Element)
    for (const el of covered) expect(el.hasAttribute('inert')).toBe(true)
    const markup = screen.getByRole('dialog', { name: 'Markup' })
    expect(markup.hasAttribute('inert')).toBe(false)
    expect(markup.closest('[inert]')).toBeNull()
    fireEvent.click(within(markup).getByRole('button', { name: 'Close Markup' }))
    for (const el of covered) expect(el.hasAttribute('inert')).toBe(false)
  })

  it('swapping to another document asks the open one first', async () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    render(<FrontDeskPanel onClose={() => {}} />)
    await openOrder()
    fireEvent.click(await screen.findByRole('button', { name: 'Mark up sheet.pdf' }))
    const post = capture()
    await fromApp({ id: 1, soort: 'geopend', bestand: REF })
    // Any remaining swap (an order in the list, another attachment) runs through the guard.
    const swap = vi.fn()
    act(() => guardLeave(swap))
    const [check] = asks(post, 'pdf_list_tabs')
    await fromApp({ antwoord: check.id, ok: true, waarde: tabs(true) })
    expect(confirm).toHaveBeenCalledWith(UNSAVED)
    expect(swap).not.toHaveBeenCalled()
    expect(screen.getByRole('dialog', { name: 'Markup' })).toBeTruthy()
  })

  it('opening Markup again gets a fresh bridge (R30)', async () => {
    render(<FrontDeskPanel onClose={() => {}} />)
    await openOrder()
    fireEvent.click(await screen.findByRole('button', { name: 'Mark up sheet.pdf' }))
    const oldWin = markupFrame().contentWindow
    const oldPost = capture()
    await fromApp({ id: 1, soort: 'open', bestand: REF })                   // the first bridge tracks a base
    expect(replyTo(oldPost, 1)?.[0]).toMatchObject({ ok: true })
    fireEvent.click(screen.getByRole('button', { name: 'Close Markup' }))
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Markup' })).toBeNull())
    fireEvent.click(screen.getByRole('button', { name: 'Mark up sheet.pdf' }))
    const post = capture()
    expect(markupFrame().contentWindow === oldWin).toBe(false)               // a new frame
    // The new bridge knows nothing of the old one: a save before its own open is refused.
    await fromApp({ id: 2, soort: 'opslaan', bestand: REF, bytes: pdf('markup') })
    expect(replyTo(post, 2)?.[0]).toMatchObject({ ok: false, fout: 'Open this file before saving it.' })
    expect(api.saveMarkedVersion).not.toHaveBeenCalled()
  })
})
