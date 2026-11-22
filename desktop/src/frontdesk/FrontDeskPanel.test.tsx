// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import FrontDeskPanel, { parseBendDims } from './FrontDeskPanel'
import type { Order } from './frontdeskApi'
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

// Shape mirrors the server's order out (synthetic data).
const order: Order = {
  order_id: 'fd_abc', status: 'needs_review', version: 2,
  created_at: '2030-01-01T08:00:00+00:00', updated_at: '2030-01-01T08:00:00+00:00', created_by: 'u',
  approved_by: null, approved_at: null,
  issues: [
    { code: 'items_missing', severity: 'error', field: 'items', message: 'Order has no rebar items.' },
    { code: 'attachment_not_read', severity: 'review', field: 'source.attachments[0]',
      message: 'barlist-scan.pdf was not read automatically (PDF has no text layer (scanned or image only)). Open it and check for order details.' },
  ],
  draft: {
    source: {
      kind: 'email', source_ref: '<x@test>', received_at: null, subject: 'Rebar order (SYNTHETIC)',
      raw_text: 'From: Dana <dana@example.test>\nCustomer: Example Builders Inc',
      attachments: [{ index: 0, filename: 'barlist-scan.pdf', content_type: 'application/pdf', size_bytes: 1000,
        sha256: 'x', read_status: 'not_read', read_note: 'PDF has no text layer (scanned or image only)', text_chars: 0 }],
    },
    customer: { name: 'Example Builders Inc', account_number: null },
    contact: { name: 'Dana', phone: null, email: 'dana@example.test' },
    project: { job_name: 'Maple St', job_number: null, po_number: null },
    fulfillment: { method: 'delivery', requested_date: '2030-11-12', requested_date_text: '2030-11-12',
      time_window: null, address: '123 Example Rd', site_contact: null },
    items: [], special_instructions: null, provenance: {},
  },
}

// GET /orders/{id}/sources for `order`: its first message only
const firstSource = {
  source_id: 'first', first: true, channel: 'email' as const, content_kind: 'verbatim' as const,
  summary_by: null, occurred_at: null, participants: null, subject: order.draft.source.subject,
  body: order.draft.source.raw_text as string, added_at: '2030-01-01T08:00:00+00:00', added_by: 'u',
  attachments: [],
}

beforeEach(() => {
  vi.mocked(api.listProTakeoffs).mockResolvedValue([])
  vi.mocked(api.listOrders).mockResolvedValue([])
  vi.mocked(api.intakeText).mockResolvedValue(order)
  vi.mocked(api.listSources).mockResolvedValue([firstSource])
  vi.mocked(api.getAudit).mockResolvedValue([])
})
afterEach(() => { cleanup(); vi.clearAllMocks() })

describe('FrontDeskPanel', () => {
  it('turns a pasted order into a draft and shows what is missing first', async () => {
    render(<FrontDeskPanel onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Order text'), { target: { value: 'Customer: Example Builders Inc' } })
    fireEvent.click(screen.getByText('Create draft'))
    await waitFor(() => expect(screen.getByTestId('fd-review')).toBeTruthy())
    expect(api.intakeText).toHaveBeenCalledWith('email', 'Customer: Example Builders Inc')
    const review = screen.getByTestId('fd-review')
    expect(within(review).getByText('Order has no rebar items.')).toBeTruthy()
    expect(within(review).getByText(/barlist-scan\.pdf was not read automatically/)).toBeTruthy()
    // the unread attachment is listed and marked, and stays downloadable
    expect(await within(review).findByText('barlist-scan.pdf')).toBeTruthy()
    expect(within(review).getByText(/NOT READ/)).toBeTruthy()
  })

  it('saves only the corrected sections, with the reason, against the version shown', async () => {
    const saved = { ...order, version: 3, issues: order.issues.slice(1) }
    vi.mocked(api.editOrder).mockResolvedValue(saved)
    render(<FrontDeskPanel onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Order text'), { target: { value: 'x' } })
    fireEvent.click(screen.getByText('Create draft'))
    await waitFor(() => screen.getByTestId('fd-review'))
    const save = screen.getByText('Save corrections') as HTMLButtonElement
    expect(save.disabled).toBe(true)                          // nothing changed yet
    fireEvent.click(screen.getByText('+ Add line'))
    fireEvent.change(screen.getByLabelText('Qty line 1'), { target: { value: '12' } })
    fireEvent.change(screen.getByLabelText('Size line 1'), { target: { value: '#6' } })
    fireEvent.change(screen.getByPlaceholderText('Why (goes in the audit log)'), { target: { value: 'from the scan' } })
    fireEvent.click(save)
    await waitFor(() => expect(api.editOrder).toHaveBeenCalled())
    const [id, version, changes, reason] = vi.mocked(api.editOrder).mock.calls[0]
    expect([id, version, reason]).toEqual(['fd_abc', 2, 'from the scan'])
    expect(Object.keys(changes)).toEqual(['items'])            // only what changed
    expect((changes.items as { quantity: number; bar_size: string }[])[0]).toMatchObject({ quantity: 12, bar_size: '#6' })
  })

  it('lists drafts from the server summary rows and opens one', async () => {
    // GET /orders returns summaries (no draft, no issues): the shape that
    // crashed the first live run
    vi.mocked(api.listOrders).mockResolvedValue([{ order_id: 'fd_abc', status: 'needs_review', version: 2,
      customer: 'Example Builders Inc', job: 'Maple St', items: 0, errors: 1, reviews: 1,
      updated_at: '2030-01-01T08:00:00+00:00' }])
    vi.mocked(api.getOrder).mockResolvedValue(order)
    render(<FrontDeskPanel onClose={() => {}} />)
    const row = await screen.findByText('Example Builders Inc')
    expect(screen.getByText(/1 missing · 1 to check · 0 lines/)).toBeTruthy()
    fireEvent.click(row)
    await waitFor(() => expect(screen.getByTestId('fd-review')).toBeTruthy())
    expect(api.getOrder).toHaveBeenCalledWith('fd_abc')
  })

  it('reads bend dimensions as inches and refuses anything it cannot read', () => {
    expect(parseBendDims('A=12, B=48')).toEqual({ A: 12, B: 48 })
    expect(parseBendDims('a = 6.5; g=4')).toEqual({ A: 6.5, G: 4 })
    expect(parseBendDims('')).toEqual({})
    expect(parseBendDims('A=12, B')).toBeNull()
    expect(parseBendDims('A=4\'-0"')).toBeNull()     // feet-inches is not guessed
    expect(parseBendDims('A=12, a=14')).toBeNull()    // a repeated letter is not silently replaced
  })

  it('lets the reviewer mark a line bent with its shape and dims, and blocks a bad dims entry', async () => {
    vi.mocked(api.editOrder).mockResolvedValue(order)
    render(<FrontDeskPanel onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Order text'), { target: { value: 'x' } })
    fireEvent.click(screen.getByText('Create draft'))
    await waitFor(() => screen.getByTestId('fd-review'))
    fireEvent.click(screen.getByText('+ Add line'))
    fireEvent.change(screen.getByLabelText('Qty line 1'), { target: { value: '24' } })
    fireEvent.change(screen.getByLabelText('Bend line 1'), { target: { value: 'bent' } })
    fireEvent.change(screen.getByLabelText('Shape line 1'), { target: { value: '17' } })
    const save = screen.getByText('Save corrections') as HTMLButtonElement
    fireEvent.change(screen.getByLabelText('Bend dims line 1'), { target: { value: 'A=12, B' } })
    expect(save.disabled).toBe(true)                          // unreadable dims: no save
    expect(screen.getByLabelText('Bend dims line 1').getAttribute('aria-invalid')).toBe('true')
    fireEvent.change(screen.getByLabelText('Bend dims line 1'), { target: { value: 'A=12, B=48' } })
    expect(save.disabled).toBe(false)
    fireEvent.click(save)
    await waitFor(() => expect(api.editOrder).toHaveBeenCalled())
    const item = (vi.mocked(api.editOrder).mock.calls[0][2].items as Record<string, unknown>[])[0]
    expect(item).toMatchObject({ quantity: 24, straight: false, shape_code: '17', bend_dims_in: { A: 12, B: 48 } })
  })

  it('shows no bend example for straight bars and keeps (and marks) dims a straight bar already has', async () => {
    const item = (n: number, straight: boolean | null, dims: Record<string, number>) => ({
      line_no: n, quantity: 10, bar_size: '#4', grade: '60', length_in: 240, length_text: `20'-0"`,
      straight, shape_code: null, bend_dims_in: dims, mark: null, notes: null, raw_text: 'synthetic' })
    const withItems: Order = { ...order, draft: { ...order.draft,
      items: [item(1, true, {}), item(2, true, { A: 12 }), item(3, false, {})] } }
    vi.mocked(api.intakeText).mockResolvedValue(withItems)
    vi.mocked(api.editOrder).mockResolvedValue(withItems)
    render(<FrontDeskPanel onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Order text'), { target: { value: 'x' } })
    fireEvent.click(screen.getByText('Create draft'))
    await waitFor(() => screen.getByTestId('fd-review'))
    const d1 = screen.getByLabelText('Bend dims line 1') as HTMLInputElement
    expect(d1.value).toBe('')
    expect(d1.placeholder).toBe('n/a (straight)')               // no misleading example
    expect(d1.disabled).toBe(true)
    const d2 = screen.getByLabelText('Bend dims line 2') as HTMLInputElement
    expect(d2.value).toBe('A=12')                               // kept, not dropped
    expect(d2.disabled).toBe(false)
    expect(d2.getAttribute('aria-invalid')).toBe('true')
    const d3 = screen.getByLabelText('Bend dims line 3') as HTMLInputElement
    expect(d3.placeholder).toBe('e.g. A=12, B=48')
    expect(d3.disabled).toBe(false)
    // marking a straight bar bent never clears its dims
    fireEvent.change(screen.getByLabelText('Bend line 2'), { target: { value: 'bent' } })
    expect((screen.getByLabelText('Bend dims line 2') as HTMLInputElement).value).toBe('A=12')
    expect(screen.getByLabelText('Bend dims line 2').getAttribute('aria-invalid')).toBe('false')
    // and switching to straight keeps them visible
    fireEvent.change(screen.getByLabelText('Bend line 3'), { target: { value: 'straight' } })
    expect((screen.getByLabelText('Bend dims line 3') as HTMLInputElement).disabled).toBe(true)
  })

  it('says so plainly when Front Desk is not enabled on the server', async () => {
    vi.mocked(api.listOrders).mockRejectedValue(new Error('Front Desk is not enabled on this server.'))
    render(<FrontDeskPanel onClose={() => {}} />)
    await waitFor(() => expect(screen.getByRole('alert').textContent).toMatch(/not enabled/))
  })

  it('shows the received email read-only: no field holds the source text or attachments', async () => {
    render(<FrontDeskPanel onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Order text'), { target: { value: 'x' } })
    fireEvent.click(screen.getByText('Create draft'))
    const review = await screen.findByTestId('fd-review')
    const raw = order.draft.source.raw_text as string
    await waitFor(() => expect(review.querySelector('pre.fd-raw-text')?.textContent).toBe(raw))
    const editable = Array.from(review.querySelectorAll('input, textarea, select')) as HTMLInputElement[]
    expect(editable.some((el) => el.value === raw || el.value.includes('From: Dana'))).toBe(false)
    expect(editable.some((el) => el.value === 'barlist-scan.pdf' || el.value === order.draft.source.subject)).toBe(false)
  })

  it('has no send, reply or submit action anywhere', async () => {
    render(<FrontDeskPanel onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Order text'), { target: { value: 'x' } })
    fireEvent.click(screen.getByText('Create draft'))
    await waitFor(() => screen.getByTestId('fd-review'))
    const buttons = screen.getAllByRole('button').map((b) => b.textContent ?? '')
    // "Send to Takeoff" is the one internal hand-off (a PDF into a new PRO
    // job, sheets only); nothing reaches a customer or Pinnacle.
    const outward = buttons.filter((t) => t !== 'Send to Takeoff')
    expect(outward.some((t) => /send|reply|submit|pinnacle|approve/i.test(t))).toBe(false)
  })

  it('embedded under the app bar, leaves the mark and the way out to that bar', () => {
    const { unmount } = render(<FrontDeskPanel onClose={() => {}} />)
    expect(screen.getByRole('button', { name: 'Close' })).toBeTruthy()
    expect(screen.getByRole('dialog', { name: 'Front Desk' })).toBeTruthy()
    unmount()
    render(<FrontDeskPanel embedded onClose={() => {}} />)
    expect(screen.queryByRole('button', { name: 'Close' })).toBeNull()
    expect(screen.queryByRole('button', { name: /back to Standards/ })).toBeNull()
    expect(screen.getByRole('region', { name: 'Front Desk' }).className).toContain('is-embedded')
  })
})
