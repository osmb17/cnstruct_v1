// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import OpenJobCard from './OpenJobCard'
import type { JobLink, Order } from './frontdeskApi'
import * as fd from './frontdeskApi'
import * as api from '../api'

vi.mock('./frontdeskApi', async (orig) => {
  const real = await orig<typeof import('./frontdeskApi')>()
  return { NearMatchError: real.NearMatchError, getJobLink: vi.fn(), claimJob: vi.fn(), finishJob: vi.fn() }
})
vi.mock('../api', async (orig) => {
  const real = await orig<typeof import('../api')>()
  return { ApiError: real.ApiError, getJobUnits: vi.fn(), saveJobRoster: vi.fn() }
})

// Synthetic order.
const order = {
  order_id: 'fd_1', status: 'needs_review', version: 1, issues: [], created_at: '', updated_at: '',
  created_by: 'u', approved_by: null, approved_at: null,
  draft: {
    source: { kind: 'email', source_ref: null, received_at: null, raw_text: null, subject: 'SYNTHETIC RFQ', attachments: [] },
    customer: { name: 'DRILL TEST CO', account_number: null },
    contact: { name: null, phone: null, email: null },
    project: { job_name: 'Sample Rd', job_number: 'T-1001', po_number: null },
    fulfillment: { method: null, requested_date: null, requested_date_text: null, time_window: null, address: null, site_contact: null },
    items: [], special_instructions: null, provenance: {},
  },
} as unknown as Order

const link = (status: JobLink['status'], job_number = 'T-1001'): JobLink => ({
  link_id: 'jl_1', order_id: 'fd_1', customer: 'DRILL TEST CO', project: 'Sample Rd', job_number, status,
  requested_at: '', finished_at: null, failure: null,
})
const board = { project: 'Sample Rd', job_number: 'T-1001', revision: 0,
  roster: { version: 1, units: [], sections: [], source: { frontdesk_order_id: '', subject: '', received: '', attachments: [], note: '' } } }

afterEach(() => { cleanup(); vi.clearAllMocks() })

describe('Open job card', () => {
  it('is not shown when the server has no Open job', async () => {
    vi.mocked(fd.getJobLink).mockRejectedValue(new Error('Open job is not available on this server yet.'))
    const { container } = render(<OpenJobCard order={order} />)
    await waitFor(() => expect(fd.getJobLink).toHaveBeenCalled())
    expect(container.textContent).toBe('')
  })

  it('opens the job from the draft fields and offers to show it', async () => {
    vi.mocked(fd.getJobLink).mockResolvedValue(null)
    vi.mocked(fd.claimJob).mockResolvedValue({ link: link('pending'), existing: false, job_existed: false })
    vi.mocked(fd.finishJob).mockResolvedValue(link('linked'))
    vi.mocked(api.getJobUnits).mockResolvedValue(board as never)
    vi.mocked(api.saveJobRoster).mockResolvedValue(board as never)
    const onOpenJob = vi.fn()
    render(<OpenJobCard order={order} onOpenJob={onOpenJob} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Open job' }))
    expect((screen.getByLabelText('Job #') as HTMLInputElement).value).toBe('T-1001')
    fireEvent.click(screen.getByRole('button', { name: 'Open job' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Open in Caltrans Structures' }))
    expect(onOpenJob).toHaveBeenCalledWith('Sample Rd', 'T-1001')
    expect(fd.claimJob).toHaveBeenCalledWith('fd_1',
      { customer: 'DRILL TEST CO', project: 'Sample Rd', job_number: 'T-1001' }, false)
  })

  it('asks before opening a job close to one already open', async () => {
    vi.mocked(fd.getJobLink).mockResolvedValue(null)
    vi.mocked(fd.claimJob)
      .mockRejectedValueOnce(new fd.NearMatchError('similar', [{ customer: 'DRILL TEST CO', project: 'Sample Rd', job_number: 'T-1000' }]))
      .mockResolvedValueOnce({ link: link('linked'), existing: false, job_existed: false })
    render(<OpenJobCard order={order} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Open job' }))
    fireEvent.click(screen.getByRole('button', { name: 'Open job' }))
    expect(await screen.findByText(/a similar job is already open/i)).toBeTruthy()
    expect(screen.getByText(/Job # T-1000/)).toBeTruthy()
    expect(api.saveJobRoster).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Open as a new job' }))
    await waitFor(() => expect(fd.claimJob).toHaveBeenLastCalledWith('fd_1', expect.anything(), true))
  })

  it('offers to finish an open that did not complete', async () => {
    vi.mocked(fd.getJobLink).mockResolvedValue(link('pending'))
    render(<OpenJobCard order={order} />)
    expect(await screen.findByRole('button', { name: 'Finish opening job' })).toBeTruthy()
  })
})
