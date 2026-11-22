// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import SourcesPane from './SourcesPane'
import { proJobHref } from './proTakeoffLinks'
import type { Order, ProLink, SourceRecord } from './frontdeskApi'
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
