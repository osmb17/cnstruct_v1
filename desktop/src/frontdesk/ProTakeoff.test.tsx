// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import SourcesPane from './SourcesPane'
import { ProTakeoffAction } from './ProTakeoff'
import { proJobHref } from './proTakeoffLinks'
import type { MarkedCopies, Order, ProLink, SourceRecord } from './frontdeskApi'
import * as api from './frontdeskApi'

vi.mock('./frontdeskApi', () => ({
  downloadAttachment: vi.fn(), listSources: vi.fn(), getAudit: vi.fn(),
  addSourceText: vi.fn(), addSourceFile: vi.fn(), listProTakeoffs: vi.fn(), sendToProTakeoff: vi.fn(),
  markupEnabled: vi.fn().mockResolvedValue(false), getMarkedCopies: vi.fn(), fetchMarkedBytes: vi.fn(),
  saveMarkedVersion: vi.fn(),
}))

// Synthetic RFQ with one PDF drawing and one text file.
const PDF = { index: 0, filename: 'S-1 cages.pdf', content_type: 'application/pdf', size_bytes: 900,
  sha256: 'a'.repeat(64), read_status: 'not_read' as const, read_note: null, text_chars: 0 }
const TXT = { index: 1, filename: 'notes.txt', content_type: 'text/plain', size_bytes: 7,
  sha256: 'b'.repeat(64), read_status: 'read' as const, read_note: null, text_chars: 7 }
const order: Order = {
  order_id: 'fd_syn', status: 'needs_review', version: 3, created_at: '2030-01-01T08:00:00+00:00',
  updated_at: '2030-01-01T08:00:00+00:00', created_by: 'u', approved_by: null, approved_at: null, issues: [],
  draft: {
    source: { kind: 'email', source_ref: null, received_at: '2030-01-01T08:00:00+00:00', subject: 'SYNTHETIC RFQ',
      raw_text: 'Please quote the attached drawings.', attachments: [PDF, TXT] },
    customer: { name: 'SYNTHETIC BUILDERS', account_number: null },
    contact: { name: null, phone: null, email: null },
    project: { job_name: null, job_number: null, po_number: null },
    fulfillment: { method: null, requested_date: null, requested_date_text: null, time_window: null,
      address: null, site_contact: null },
    items: [], special_instructions: null, provenance: {}, request_type: 'rfq',
  },
}
const FIRST: SourceRecord = {
  source_id: 'first', first: true, channel: 'email', content_kind: 'verbatim', summary_by: null,
  occurred_at: null, participants: null, subject: 'SYNTHETIC RFQ', body: 'Please quote the attached drawings.',
  added_at: '2030-01-01T08:00:00+00:00', added_by: 'u', attachments: [],
}
const link = (o: Partial<ProLink>): ProLink => ({
  link_id: 'pl_1', order_id: 'fd_syn', attachment_idx: 0, attachment_sha256: 'a'.repeat(64),
  filename: 'S-1 cages.pdf', status: 'linked', pro_job_id: '20301101_080000_S-1_cages_ab12',
  source_copy: null, source_version: null,
  pro_input_sha256: 'a'.repeat(64), requested_by: 'user_RAWID', requested_by_label: 'Owner',
  requested_at: '2030-01-01T09:00:00-08:00', finished_at: '2030-01-01T09:00:01-08:00', failure: null,
  pro: { status: 'rendered', label: 'Sheets ready - start extraction in PRO', message: null,
    page_count: 4, updated_at: null }, ...o })

beforeEach(() => {
  vi.mocked(api.listSources).mockResolvedValue([FIRST])
  vi.mocked(api.getAudit).mockResolvedValue([])
})
afterEach(() => { cleanup(); vi.clearAllMocks() })

describe('Send to Takeoff', () => {
  it('offers the action only on PDF attachments and sends once', async () => {
    vi.mocked(api.listProTakeoffs).mockResolvedValueOnce([]).mockResolvedValue([link({})])
    let resolve: (v: { link: ProLink; existing: boolean }) => void = () => {}
    vi.mocked(api.sendToProTakeoff).mockReturnValue(new Promise((r) => { resolve = r }))
    render(<SourcesPane order={order} />)
    const btns = await screen.findAllByRole('button', { name: 'Send to Takeoff' })
    expect(btns).toHaveLength(1)                                // the .txt has none
    expect(screen.getByText(/No AI extraction starts/)).toBeTruthy()
    fireEvent.click(btns[0])
    const sending = screen.getByRole('button', { name: /Sending to Takeoff/ }) as HTMLButtonElement
    expect(sending.disabled).toBe(true)
    fireEvent.click(sending)                                    // a double click does nothing more
    expect(api.sendToProTakeoff).toHaveBeenCalledTimes(1)
    expect(api.sendToProTakeoff).toHaveBeenCalledWith('fd_syn', 0)
    expect(api.getMarkedCopies).not.toHaveBeenCalled()         // Markup off: no marked copies are read
    resolve({ link: link({}), existing: false })
    const open = await screen.findByRole('link', { name: 'Open in Takeoff' }) as HTMLAnchorElement
    expect(open.getAttribute('href')).toBe('/?cnMode=pro&job=20301101_080000_S-1_cages_ab12')
    expect(open.target).toBe('_blank')
    expect(screen.getByTestId('fd-pro-link').textContent).toContain('Sheets ready')
    expect(screen.getByTestId('fd-pro-link').textContent).toContain('sent by Owner')
    expect(screen.getByTestId('fd-pro-link').textContent).not.toContain('user_RAWID')
  })

  it('shows a linked job instead of the button, and a refused attempt', async () => {
    vi.mocked(api.listProTakeoffs).mockResolvedValue([link({ pro: { status: 'queued',
      label: 'Waiting to render sheets', message: null, page_count: null, updated_at: null } })])
    render(<SourcesPane order={order} />)
    expect(await screen.findByText(/Waiting to render sheets/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Send to Takeoff' })).toBeNull()
    cleanup()
    vi.mocked(api.listProTakeoffs).mockResolvedValue([link({ status: 'failed', pro: null,
      failure: 'sha256_mismatch: the PRO job input does not match the attachment' })])
    render(<SourcesPane order={order} />)
    expect(await screen.findByText(/Last attempt not linked: sha256_mismatch/)).toBeTruthy()
    expect(screen.queryByRole('link', { name: 'Open in Takeoff' })).toBeNull()
  })

  it('reports a server refusal and keeps the button', async () => {
    vi.mocked(api.listProTakeoffs).mockResolvedValue([])
    vi.mocked(api.sendToProTakeoff).mockRejectedValue(new Error('Front Desk access is not enabled for this account.'))
    render(<SourcesPane order={order} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Send to Takeoff' }))
    expect((await screen.findByRole('alert')).textContent).toContain('not enabled')
    await waitFor(() => expect(screen.getByRole('button', { name: 'Send to Takeoff' })).toBeTruthy())
  })

  it('never builds a PRO link from an unsafe job id', () => {
    expect(proJobHref('abc_123-x')).toBe('/?cnMode=pro&job=abc_123-x')
    expect(proJobHref('../x')).toBeNull()
    expect(proJobHref('a b')).toBeNull()
  })
})

// Exactly the line from the owner's decision (spec 7.5, Global Constraints).
const WARNING = "Takeoff will read Vista's markups as part of the drawing, and text notes as revision requests."
const ORIGINAL = { filename: 'S-1 cages.pdf', size_bytes: 900, sha256: 'a'.repeat(64) }
const ver = (version: number) => ({ version, base_version: version - 1, sha256: 'c'.repeat(64), size_bytes: 950,
  saved_by_label: 'Estimator', saved_at: '2030-01-02T09:00:00-08:00' })
/** Copy 1 with `n` stored versions (storage numbers 1..n), plus a conflict copy with more saves. */
const markedTimes = (n: number): MarkedCopies => ({ original: ORIGINAL, copies: [
  { copy: 1, label: 'S-1 cages.pdf', forked_from_copy: null, forked_from_version: null,
    created_at: '2030-01-02T09:00:00-08:00', versions: Array.from({ length: n }, (_, i) => ver(i + 1)) },
  { copy: 2, label: 'S-1 cages.pdf (conflict 2030-01-03)', forked_from_copy: 1, forked_from_version: 1,
    created_at: '2030-01-03T09:00:00-08:00', versions: [1, 2, 3, 4, 5].map(ver) },
] })
const NO_COPIES: MarkedCopies = { original: ORIGINAL, copies: [] }
const markLink = (version: number, o: Partial<ProLink> = {}) =>
  link({ link_id: `pl_m${version}`, source_copy: 1, source_version: version, pro_job_id: `job_marked_v${version}`, ...o })

/** The Sources pane with Markup on, so it reads the attachment's marked copies. */
function paneWithMarkup() {
  return render(<SourcesPane order={order} onMarkup={() => {}} />)
}
const radio = (name: string | RegExp) => screen.getByRole('radio', { name }) as HTMLInputElement
const sendButton = () => screen.getByRole('button', { name: 'Send to Takeoff' }) as HTMLButtonElement

describe('Send to Takeoff: original or marked copy', () => {
  it('without marked copies the control is unchanged', async () => {
    vi.mocked(api.listProTakeoffs).mockResolvedValue([])
    vi.mocked(api.getMarkedCopies).mockResolvedValue(NO_COPIES)
    vi.mocked(api.sendToProTakeoff).mockResolvedValue({ link: link({}), existing: false })
    paneWithMarkup()
    const btn = await screen.findByRole('button', { name: 'Send to Takeoff' })
    await waitFor(() => expect(api.getMarkedCopies).toHaveBeenCalledWith('fd_syn', 0))
    expect(api.getMarkedCopies).toHaveBeenCalledTimes(1)                    // the PDF only, not the .txt
    await act(async () => { await vi.mocked(api.getMarkedCopies).mock.results[0].value })   // the read has landed
    expect(screen.queryByRole('radio')).toBeNull()
    expect(screen.queryByText(WARNING)).toBeNull()
    expect(btn.title).toContain('original PDF')
    fireEvent.click(btn)
    await waitFor(() => expect(api.sendToProTakeoff).toHaveBeenCalledTimes(1))
    expect(vi.mocked(api.sendToProTakeoff).mock.calls[0]).toEqual(['fd_syn', 0])   // no source: the original
  })

  it('preselects Original and offers the marked copy in the app numbering (R29)', async () => {
    vi.mocked(api.listProTakeoffs).mockResolvedValue([])
    vi.mocked(api.getMarkedCopies).mockResolvedValue(markedTimes(2))        // copy 1: stored versions 1 and 2
    vi.mocked(api.sendToProTakeoff).mockResolvedValue({ link: link({}), existing: false })
    paneWithMarkup()
    const original = await screen.findByRole('radio', { name: 'Original' }) as HTMLInputElement
    expect(original.checked).toBe(true)
    // Stored version 2 is the app's version 3 (version 1 = the original); the conflict copy is not offered.
    const marked = radio('Marked copy (version 3)')
    expect(marked.checked).toBe(false)
    expect(screen.queryByRole('radio', { name: /version [^3]/ })).toBeNull()
    expect(screen.getAllByRole('radio')).toHaveLength(2)
    expect(screen.queryByText(WARNING)).toBeNull()
    expect(sendButton().title).toContain('original PDF')
    fireEvent.click(sendButton())
    await waitFor(() => expect(api.sendToProTakeoff).toHaveBeenCalledTimes(1))
    expect(vi.mocked(api.sendToProTakeoff).mock.calls[0]).toEqual(['fd_syn', 0])
  })

  it('choosing the marked copy warns, and sends storage numbers', async () => {
    vi.mocked(api.listProTakeoffs).mockResolvedValue([])
    vi.mocked(api.getMarkedCopies).mockResolvedValue(markedTimes(2))
    vi.mocked(api.sendToProTakeoff).mockResolvedValue({ link: markLink(2), existing: false })
    const { container } = paneWithMarkup()
    fireEvent.click(await screen.findByRole('radio', { name: 'Marked copy (version 3)' }))
    expect(radio('Marked copy (version 3)').checked).toBe(true)
    expect(radio('Original').checked).toBe(false)
    expect(screen.getByText(WARNING).textContent).toBe(WARNING)
    expect(container.innerHTML).not.toContain('original PDF')                // that wording is the original's
    expect(sendButton().title).toContain('marked copy')
    // Back to the original: the warning goes, the original's wording returns.
    fireEvent.click(radio('Original'))
    expect(screen.queryByText(WARNING)).toBeNull()
    expect(sendButton().title).toContain('original PDF')
    fireEvent.click(radio('Marked copy (version 3)'))
    fireEvent.click(sendButton())
    await waitFor(() => expect(api.sendToProTakeoff).toHaveBeenCalledTimes(1))
    expect(api.sendToProTakeoff).toHaveBeenCalledWith('fd_syn', 0, { copy: 1, version: 2 })
  })

  it('matches links by attachment and source', async () => {
    vi.mocked(api.getMarkedCopies).mockResolvedValue(markedTimes(2))
    // The original is linked: the marked copy still offers its own send.
    vi.mocked(api.listProTakeoffs).mockResolvedValue([link({})])
    paneWithMarkup()
    await screen.findByRole('radio', { name: 'Marked copy (version 3)' })     // copies read
    expect((await screen.findByRole('link', { name: 'Open in Takeoff' })).getAttribute('href'))   // links read
      .toBe('/?cnMode=pro&job=20301101_080000_S-1_cages_ab12')
    expect(screen.queryByRole('button', { name: 'Send to Takeoff' })).toBeNull()
    fireEvent.click(radio('Marked copy (version 3)'))
    expect(screen.queryByRole('link', { name: 'Open in Takeoff' })).toBeNull()
    expect(sendButton().disabled).toBe(false)
    cleanup()

    // Only the marked copy's latest version is linked (and an older one failed): the original is not sent.
    vi.mocked(api.listProTakeoffs).mockResolvedValue([
      markLink(1, { status: 'failed', pro: null, pro_job_id: null, failure: 'older version refused' }),
      markLink(2),
      link({ link_id: 'pl_other', attachment_idx: 1, pro_job_id: 'job_other_attachment' }),
    ])
    paneWithMarkup()
    fireEvent.click(await screen.findByRole('radio', { name: 'Marked copy (version 3)' }))
    const status = await screen.findByTestId('fd-pro-link')                  // links read
    expect(status.textContent).toContain('job job_marked_v2')
    expect(status.textContent).toContain('sent the marked copy, version 3')
    expect(screen.queryByRole('button', { name: 'Send to Takeoff' })).toBeNull()
    fireEvent.click(radio('Original'))
    expect(radio('Original').checked).toBe(true)
    expect(screen.queryByTestId('fd-pro-link')).toBeNull()
    expect(sendButton().disabled).toBe(false)
    expect(screen.queryByText(/older version refused/)).toBeNull()          // another source's failure
    cleanup()

    // A newer save than the linked version: the latest one is offered for sending again.
    const att = { index: 0, filename: 'S-1 cages.pdf', content_type: 'application/pdf' }
    render(<ProTakeoffAction orderId="fd_syn" att={att} links={[markLink(2)]} marked={markedTimes(3)} onChanged={() => {}} />)
    fireEvent.click(radio('Marked copy (version 4)'))
    expect(sendButton().disabled).toBe(false)
    expect(screen.queryByTestId('fd-pro-link')).toBeNull()
  })

  it("treats a link without source fields (today's backend) as the original's", () => {
    const old: ProLink = link({})
    delete old.source_copy
    delete old.source_version
    expect('source_copy' in old || 'source_version' in old).toBe(false)
    const att = { index: 0, filename: 'sheet.pdf', content_type: 'application/pdf' }
    render(<ProTakeoffAction orderId="o" att={att} links={[old]} marked={markedTimes(1)} onChanged={() => {}} />)
    expect(radio('Original').checked).toBe(true)
    const status = screen.getByTestId('fd-pro-link')
    expect(within(status).getByRole('link', { name: 'Open in Takeoff' })).toBeTruthy()
    expect(status.textContent).not.toContain('marked copy')
    fireEvent.click(radio('Marked copy (version 2)'))
    expect(screen.queryByTestId('fd-pro-link')).toBeNull()
    expect(sendButton()).toBeTruthy()
    cleanup()
    // Without marked copies it is the linked original, as before.
    render(<ProTakeoffAction orderId="o" att={att} links={[old]} marked={null} onChanged={() => {}} />)
    expect(screen.getByTestId('fd-pro-link')).toBeTruthy()
    expect(screen.queryByRole('radio')).toBeNull()
  })
})
