// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import AiReadPanel from './AiReadPanel'
import type { AiReadJob, AiReadStatus, Order, PageReading } from './frontdeskApi'
import * as api from './frontdeskApi'

vi.mock('./frontdeskApi', () => ({ getAiRead: vi.fn(), startAiRead: vi.fn() }))

// Synthetic only.
const PDF = { index: 0, filename: 'cage sheet.pdf', content_type: 'application/pdf', size_bytes: 900,
  sha256: 'a'.repeat(64), read_status: 'read' as const, read_note: null, text_chars: 40 }
const reading: PageReading = {
  attachment: 'cage sheet.pdf', attachment_index: 0, page: 1, pages: 12, kind: 'shop_detail', method: 'vision+text',
  model: 'fake-model', summary: 'Shop detail for one pedestal cage.',
  parties: [{ role: 'contractor', name: 'Synth Bridge Co', phone: null, evidence: 'Synth Bridge Co' }],
  project: { name: 'Synth Bridge', number: null, site: null, evidence: null }, request: { type: 'rfq', evidence: null },
  assemblies: [{ name: 'pedestal cage', count: 12, count_evidence: '12 cages total',
    reinforcement: [{ text: '16 #5 mat bars', qty: 16, per: 'assembly', bar_size: '#5', note: null },
      { text: '7 #4 ties', qty: 7, per: 'unclear', bar_size: '#4', note: null }],
    dimensions: [{ label: 'height', value: '3-6' }] }],
  printed_totals: [{ text: '192=' }], delivery: { method: null, address: null, date: null, evidence: null },
  unreadable: [{ what: 'tie spacing', where: 'right margin' }], conflicts: [],
  reduced_resolution: true, sheet_in: [42, 30],
}
const base: Order = {
  order_id: 'fd_syn', status: 'needs_review', version: 3, created_at: '', updated_at: '', created_by: 'u',
  approved_by: null, approved_at: null, issues: [],
  draft: {
    source: { kind: 'email', source_ref: null, received_at: null, subject: 'SYNTHETIC RFQ', raw_text: '', attachments: [PDF] },
    customer: { name: null, account_number: null }, contact: { name: null, phone: null, email: null },
    project: { job_name: null, job_number: null, po_number: null },
    fulfillment: { method: null, requested_date: null, requested_date_text: null, time_window: null, address: null, site_contact: null },
    items: [], special_instructions: null, provenance: {}, request_type: 'rfq',
  },
}
const read: Order = { ...base, draft: { ...base.draft, attachment_readings: [reading], ai_read: {
  status: 'needs_review', pages_read: [{ attachment_index: 0, filename: 'cage sheet.pdf', page: 1 }], max_pages: 8,
  pages_not_read: [{ attachment_index: 0, filename: 'cage sheet.pdf', pages: [9, 10], reason: 'over the 8-page limit' }],
  failed_pages: [], cost_usd: 0.08 } } }
const job = (status: AiReadJob['status'], note: string | null = null): AiReadJob => ({
  job_id: 'rj_1', order_id: 'fd_syn', status, trigger: 'auto', force: false, pages_new: 1, pages_cached: 0,
  pages_failed: 0, cost_usd: 0.08, note, created_at: '', started_at: null, finished_at: null })
const status = (j: AiReadJob | null, enabled = true, toRead = 2): AiReadStatus => ({ enabled, job: j, estimate: {
  pages: [], pages_stored: 0, pages_to_read: toRead, pages_not_read: [], estimated_cost_usd: toRead * 0.1, max_pages: 8,
  budget: { daily_usd: 3, spent_today_usd: 0.5, remaining_usd: 2.5, pages_affordable: 25 } } })

beforeEach(() => { vi.mocked(api.getAiRead).mockReset(); vi.mocked(api.startAiRead).mockReset() })
afterEach(cleanup)

describe('AI reading panel', () => {
  it('shows what the page says, per assembly, with its uncertainty', async () => {
    vi.mocked(api.getAiRead).mockResolvedValue(status(job('needs_review', 'some pages were not read')))
    render(<AiReadPanel order={read} onChanged={() => {}} />)
    await waitFor(() => expect(screen.getByTestId('fd-ai-state').textContent).toBe('Needs review'))
    const card = screen.getByTestId('fd-ai-page').textContent ?? ''
    expect(card).toContain('cage sheet.pdf · page 1 of 12')
    expect(card).toContain('AI reading, unverified')
    expect(card).toContain('12 × pedestal cage')
    expect(card).toContain('Per one pedestal cage (not multiplied)')
    expect(card).toContain('per assembly or whole job: unclear')
    expect(card).toContain('Totals printed on the page (not checked)')
    expect(card).toContain('Could not read: tie spacing (right margin)')
    expect(card).toContain('Large sheet 42 x 30 in')
    expect(card).not.toContain('192 ')                       // 12 x 16 is never worked out here
    expect(screen.getByTestId('fd-ai-count').textContent).toContain('some pages were NOT read')
    expect(screen.getByText(/Why it needs review/).closest('p')?.textContent).toContain('some pages were not read')
  })

  it('lists unread pages and reads only the ones picked, after the cost is confirmed', async () => {
    vi.mocked(api.getAiRead).mockResolvedValue(status(job('needs_review')))
    vi.mocked(api.startAiRead).mockResolvedValue({ job: job('queued'), existing: false })
    render(<AiReadPanel order={read} onChanged={() => {}} />)
    await waitFor(() => screen.getByTestId('fd-ai-unread'))
    const btn = screen.getByText(/Read selected pages/) as HTMLButtonElement
    expect(btn.disabled).toBe(true)
    fireEvent.click(screen.getByLabelText('page 10'))
    fireEvent.click(screen.getByText('Read selected pages (1)'))
    await waitFor(() => screen.getByRole('dialog'))
    expect(screen.getByRole('dialog').textContent).toContain('This sends 1 page(s) to the AI. Estimated cost $0.10')
    expect(screen.getByRole('dialog').textContent).toContain('$0.50 of $3.00 used')
    expect(api.startAiRead).not.toHaveBeenCalled()             // nothing starts before confirmation
    fireEvent.click(screen.getByText('Confirm and read'))
    await waitFor(() => expect(api.startAiRead).toHaveBeenCalledWith('fd_syn', { force: false, pages: { 0: [10] } }))
  })

  it('Read again asks for a fresh read with the estimate shown first', async () => {
    vi.mocked(api.getAiRead).mockResolvedValue(status(job('completed'), true, 1))
    vi.mocked(api.startAiRead).mockResolvedValue({ job: job('queued'), existing: false })
    render(<AiReadPanel order={read} onChanged={() => {}} />)
    await waitFor(() => screen.getByText('Read again'))
    fireEvent.click(screen.getByText('Read again'))
    await waitFor(() => screen.getByRole('dialog'))
    expect(api.getAiRead).toHaveBeenLastCalledWith('fd_syn', true)
    fireEvent.click(screen.getByText('Cancel'))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(api.startAiRead).not.toHaveBeenCalled()
  })

  it('shows queued and reading, hides the buttons meanwhile, and reloads the draft when done', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const onChanged = vi.fn()
    vi.mocked(api.getAiRead).mockResolvedValueOnce(status(job('queued')))
      .mockResolvedValueOnce(status(job('reading'))).mockResolvedValue(status(job('completed')))
    render(<AiReadPanel order={base} onChanged={onChanged} />)
    await waitFor(() => expect(screen.getByTestId('fd-ai-state').textContent).toBe('Queued'))
    expect(screen.queryByText('Read attachments')).toBeNull()
    await vi.advanceTimersByTimeAsync(4100)
    await waitFor(() => expect(screen.getByTestId('fd-ai-state').textContent).toBe('Reading'))
    await vi.advanceTimersByTimeAsync(4100)
    await waitFor(() => expect(screen.getByTestId('fd-ai-state').textContent).toBe('Completed'))
    expect(onChanged).toHaveBeenCalledTimes(1)
    vi.useRealTimers()
  })

  it('says so when it failed, when it is off, and shows nothing for a draft without PDFs', async () => {
    vi.mocked(api.getAiRead).mockResolvedValue(status(job('failed', 'RuntimeError; read again to retry')))
    const { unmount } = render(<AiReadPanel order={base} onChanged={() => {}} />)
    await waitFor(() => expect(screen.getByTestId('fd-ai-state').textContent).toBe('Failed'))
    expect(screen.getByText(/Why it failed/).closest('p')?.textContent).toContain('read again to retry')
    unmount()
    vi.mocked(api.getAiRead).mockResolvedValue(status(null, false))
    const off = render(<AiReadPanel order={base} onChanged={() => {}} />)
    await waitFor(() => expect(screen.getByTestId('fd-ai-state').textContent).toBe('AI reading is off'))
    expect(screen.queryByText('Read attachments')).toBeNull()
    off.unmount()
    const noPdf = { ...base, draft: { ...base.draft, source: { ...base.draft.source, attachments: [] } } }
    const { container } = render(<AiReadPanel order={noPdf} onChanged={() => {}} />)
    expect(container.textContent).toBe('')
  })
})
