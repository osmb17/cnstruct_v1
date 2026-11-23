// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import SourcesPane from './SourcesPane'
import FrontDeskPanel from './FrontDeskPanel'
import type { Order, SourceRecord } from './frontdeskApi'
import * as api from './frontdeskApi'

vi.mock('./frontdeskApi', () => ({
  listOrders: vi.fn(), getOrder: vi.fn(), intakeText: vi.fn(), intakeEml: vi.fn(),
  editOrder: vi.fn(), downloadAttachment: vi.fn(),
  listSources: vi.fn(), getAudit: vi.fn(), addSourceText: vi.fn(), addSourceFile: vi.fn(),
  listProTakeoffs: vi.fn().mockResolvedValue([]), sendToProTakeoff: vi.fn(),
  getAiRead: vi.fn().mockResolvedValue({ enabled: false, job: null, estimate: {
    pages: [], pages_stored: 0, pages_to_read: 0, pages_not_read: [], estimated_cost_usd: 0, max_pages: 8,
    budget: { daily_usd: 3, spent_today_usd: 0, remaining_usd: 3, pages_affordable: 30 } } }),
  startAiRead: vi.fn(),
  markupEnabled: vi.fn().mockResolvedValue(false), getMarkedCopies: vi.fn(), fetchMarkedBytes: vi.fn(),
  saveMarkedVersion: vi.fn(),
}))

// Synthetic order + sources (shapes mirror the server).
const order: Order = {
  order_id: 'fd_src', status: 'needs_review', version: 2,
  created_at: '2030-01-01T08:00:00+00:00', updated_at: '2030-01-01T08:00:00+00:00', created_by: 'u',
  approved_by: null, approved_at: null, issues: [],
  draft: {
    source: { kind: 'email', source_ref: null, received_at: '2030-01-01T08:00:00+00:00', subject: 'SYNTHETIC RFQ',
      raw_text: 'Can you quote 10 #4 20ft straight?', attachments: [] },
    customer: { name: 'DRILL TEST CO', account_number: null },
    contact: { name: 'Jo', phone: null, email: 'jo@example.invalid' },
    project: { job_name: null, job_number: null, po_number: null },
    fulfillment: { method: null, requested_date: null, requested_date_text: null, time_window: null,
      address: null, site_contact: null },
    items: [], special_instructions: null, provenance: {}, request_type: 'rfq',
  },
}
const src = (o: Partial<SourceRecord>): SourceRecord => ({
  source_id: 'first', first: true, channel: 'email', content_kind: 'verbatim', summary_by: null,
  occurred_at: null, participants: null, subject: null, body: '', added_at: '2030-01-01T08:00:00+00:00',
  added_by: 'u', attachments: [], ...o })
const FIRST = src({ body: 'Can you quote 10 #4 20ft straight?', subject: 'SYNTHETIC RFQ' })
const CALL = src({ source_id: 'src_call', first: false, channel: 'phone', content_kind: 'verbatim',
  occurred_at: '2030-01-02 10:15', participants: 'Jo (customer); Dane', body: 'Jo: make it 12 pieces' })
const NOTES = src({ source_id: 'src_notes', first: false, channel: 'phone', content_kind: 'summary',
  summary_by: "Dane's call notes", body: 'Jo wants 12' })
const DRAWING = src({ source_id: 'src_dwg', first: false, channel: 'document', body: '',
  attachments: [{ index: 3, filename: 'RFQ-drawing.pdf', content_type: 'application/pdf', size_bytes: 10, sha256: 'x' }] })

beforeEach(() => {
  vi.mocked(api.listProTakeoffs).mockResolvedValue([])
  vi.mocked(api.getMarkedCopies).mockResolvedValue({ original: { filename: 'sheet.pdf', size_bytes: 9, sha256: 'a'.repeat(64) },
    copies: [] })                                     // read only while Markup is on (Send to Takeoff's choice)
  vi.mocked(api.downloadAttachment).mockResolvedValue()
  vi.mocked(api.listSources).mockResolvedValue([FIRST, CALL, NOTES, DRAWING])
  vi.mocked(api.getAudit).mockResolvedValue([
    { seq: 1, at: '2030-01-01T08:00:00+00:00', actor: 'user_RAWID123', actor_label: 'Owner', action: 'received', from_status: null, to_status: 'received', details: {} },
    { seq: 4, at: '2030-01-02T10:20:00+00:00', actor: 'u', action: 'source_added', from_status: 'needs_review',
      to_status: 'needs_review', details: { channel: 'phone', content_kind: 'verbatim' } },
    { seq: 5, at: '2030-01-02T10:25:00+00:00', actor: 'u', action: 'edited', from_status: 'needs_review',
      to_status: 'needs_review', details: { reason: 'per call', changes: [{ field: 'items[0].quantity' }] } },
  ])
})
afterEach(() => { cleanup(); vi.clearAllMocks() })

describe('SourcesPane', () => {
  it('lists every source and switches between them, read-only', async () => {
    render(<SourcesPane order={order} />)
    expect(await screen.findByRole('tab', { name: /1\. Email/ })).toBeTruthy()
    expect(screen.getByTestId('fd-source').textContent).toContain('Can you quote')
    fireEvent.click(screen.getByRole('tab', { name: /2\. Phone call/ }))
    const s = screen.getByTestId('fd-source')
    expect(s.textContent).toContain('Jo: make it 12 pieces')
    expect(s.textContent).toContain('Jo (customer); Dane')
    expect(s.textContent).toContain('Verbatim')
    expect(s.querySelectorAll('input, textarea').length).toBe(0)       // originals are not editable
  })

  it('marks a summary as not the customer’s words and names its author', async () => {
    render(<SourcesPane order={order} />)
    fireEvent.click(await screen.findByRole('tab', { name: /^3\..*summary/ }))
    const s = screen.getByTestId('fd-source')
    expect(s.textContent).toContain("Summary by Dane's call notes")
    expect(s.textContent).toMatch(/not the customer's exact words/)
  })

  it('offers a drawing as a download', async () => {
    render(<SourcesPane order={order} />)
    fireEvent.click(await screen.findByRole('tab', { name: /4\. Document/ }))
    fireEvent.click(screen.getByText('RFQ-drawing.pdf'))
    expect(api.downloadAttachment).toHaveBeenCalledWith('fd_src', expect.objectContaining({ index: 3 }))
  })

  it('shows the review history with reasons and changed fields', async () => {
    render(<SourcesPane order={order} />)
    fireEvent.click(await screen.findByRole('tab', { name: 'History' }))
    const h = screen.getByLabelText('Review history')
    expect(h.textContent).toContain('Source added')
    expect(h.textContent).toContain('Changed: items[0].quantity')
    expect(h.textContent).toContain('per call')
  })

  it('will not add a source until verbatim-or-summary is chosen, and a summary needs its author', async () => {
    vi.mocked(api.addSourceText).mockResolvedValue(CALL)
    render(<SourcesPane order={order} />)
    fireEvent.click(await screen.findByText('+ Add source'))
    const add = screen.getByText('Add to this order') as HTMLButtonElement
    fireEvent.change(screen.getByLabelText('Source text'), { target: { value: 'Jo: make it 12 pieces' } })
    expect(add.disabled).toBe(true)                                     // no default: must be chosen
    fireEvent.click(screen.getByLabelText(/No, a summary or notes/))
    expect(add.disabled).toBe(true)                                     // summary without author
    fireEvent.change(screen.getByLabelText('Summary written by'), { target: { value: 'Dane' } })
    expect(add.disabled).toBe(false)
    fireEvent.click(screen.getByLabelText(/Yes, verbatim/))
    fireEvent.change(screen.getByLabelText('When'), { target: { value: '2030-01-02 10:15' } })
    fireEvent.click(add)
    await waitFor(() => expect(api.addSourceText).toHaveBeenCalled())
    expect(vi.mocked(api.addSourceText).mock.calls[0]).toEqual(['fd_src', expect.objectContaining({
      channel: 'phone', content_kind: 'verbatim', summary_by: null, body: 'Jo: make it 12 pieces',
      occurred_at: '2030-01-02 10:15' })])
  })

  it('uploads an .eml as a verbatim email without asking', async () => {
    vi.mocked(api.addSourceFile).mockResolvedValue(CALL)
    render(<SourcesPane order={order} />)
    fireEvent.click(await screen.findByText('+ Add source'))
    fireEvent.change(screen.getByLabelText('Source type'), { target: { value: 'email-file' } })
    const f = new File(['From: a'], 'reply.eml', { type: 'message/rfc822' })
    fireEvent.change(screen.getByLabelText('Source file'), { target: { files: [f] } })
    fireEvent.click(screen.getByText('Add to this order'))
    await waitFor(() => expect(api.addSourceFile).toHaveBeenCalled())
    expect(vi.mocked(api.addSourceFile).mock.calls[0][2]).toMatchObject({ channel: 'email', content_kind: 'verbatim' })
  })
})

describe('Mark up on attachments', () => {
  const SHEET = { index: 0, filename: 'sheet.pdf', content_type: 'application/pdf', size_bytes: 9,
    sha256: 'a'.repeat(64), read_status: 'not_read' as const, read_note: null, text_chars: 0 }
  const NOTE = { ...SHEET, index: 1, filename: 'notes.txt', content_type: 'text/plain' }
  const withAtts: Order = { ...order, draft: { ...order.draft,
    source: { ...order.draft.source, attachments: [SHEET, NOTE] } } }

  it('offers Mark up next to View on PDF rows, only when the panel passes onMarkup', async () => {
    const onMarkup = vi.fn()
    const { unmount } = render(<SourcesPane order={withAtts} onView={() => {}} onMarkup={onMarkup} />)
    const btn = await screen.findByRole('button', { name: 'Mark up sheet.pdf' })
    expect(btn.textContent).toBe('Mark up')
    expect(btn.previousElementSibling?.textContent).toBe('View')
    expect(screen.queryByRole('button', { name: 'Mark up notes.txt' })).toBeNull()   // PDFs only
    fireEvent.click(btn)
    expect(onMarkup).toHaveBeenCalledWith({ index: 0, filename: 'sheet.pdf' })
    // A drawing added later as its own source has it too.
    fireEvent.click(screen.getByRole('tab', { name: /4\. Document/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Mark up RFQ-drawing.pdf' }))
    expect(onMarkup).toHaveBeenLastCalledWith({ index: 3, filename: 'RFQ-drawing.pdf' })
    unmount()

    render(<SourcesPane order={withAtts} onView={() => {}} />)
    await screen.findByRole('button', { name: 'View sheet.pdf' })
    expect(screen.queryByRole('button', { name: /Mark up/ })).toBeNull()
  })
})

describe('Request type in the review header', () => {
  it('shows the classification and saves a change with the reason', async () => {
    vi.mocked(api.listOrders).mockResolvedValue([])
    vi.mocked(api.intakeText).mockResolvedValue(order)
    vi.mocked(api.editOrder).mockResolvedValue({ ...order, version: 3 })
    render(<FrontDeskPanel onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Order text'), { target: { value: 'x' } })
    fireEvent.click(screen.getByText('Create draft'))
    const sel = await screen.findByLabelText('Request type') as HTMLSelectElement
    expect(sel.value).toBe('rfq')
    fireEvent.change(sel, { target: { value: 'order' } })
    fireEvent.change(screen.getByPlaceholderText('Why (goes in the audit log)'), { target: { value: 'PO received' } })
    fireEvent.click(screen.getByText('Save corrections'))
    await waitFor(() => expect(api.editOrder).toHaveBeenCalled())
    expect(vi.mocked(api.editOrder).mock.calls[0][2]).toEqual({ request_type: 'order' })
  })

  it('leaves an older draft without a type unchanged unless the reviewer picks one', async () => {
    const old = { ...order, draft: { ...order.draft } }
    delete old.draft.request_type
    vi.mocked(api.listOrders).mockResolvedValue([])
    vi.mocked(api.intakeText).mockResolvedValue(old)
    render(<FrontDeskPanel onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Order text'), { target: { value: 'x' } })
    fireEvent.click(screen.getByText('Create draft'))
    const sel = await screen.findByLabelText('Request type') as HTMLSelectElement
    expect(sel.value).toBe('')
    fireEvent.change(sel, { target: { value: 'order' } })
    fireEvent.change(sel, { target: { value: '' } })
    expect((screen.getByText('Save corrections') as HTMLButtonElement).disabled).toBe(true)
  })
})

describe('people and times on the timeline', () => {
  afterEach(() => { cleanup(); vi.clearAllMocks() })
  it('shows the friendly actor label, never the raw id', async () => {
    vi.mocked(api.listSources).mockResolvedValue([FIRST])
    vi.mocked(api.getAudit).mockResolvedValue([
      { seq: 1, at: '2030-01-01T08:00:00+00:00', actor: 'user_RAWID123', actor_label: 'Owner', action: 'received',
        from_status: null, to_status: 'received', details: {} },
      { seq: 2, at: '2030-01-01T08:01:00+00:00', actor: 'user_OTHER9', action: 'edited',
        from_status: null, to_status: null, details: {} },
    ])
    render(<SourcesPane order={order} />)
    fireEvent.click(await screen.findByRole('tab', { name: 'History' }))
    const h = screen.getByLabelText('Review history').textContent ?? ''
    expect(h).toContain('by Owner')
    expect(h).toContain('by Staff user')                         // no label from the server: still no id
    expect(h).not.toMatch(/user_/)
  })

  it('shows the email\u2019s own sent time when the server has it', async () => {
    vi.mocked(api.listSources).mockResolvedValue([{ ...FIRST, occurred_at: '2026-11-13T08:05:00-08:00' }])
    vi.mocked(api.getAudit).mockResolvedValue([])
    render(<SourcesPane order={order} />)
    await screen.findByRole('tab', { name: /1\. Email/ })
    expect(screen.getByTestId('fd-source').textContent).toContain('sent 2026-11-13 08:05 (-08:00)')
  })
})
