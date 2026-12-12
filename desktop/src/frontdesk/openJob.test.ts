// @vitest-environment jsdom
import { describe, expect, it, vi } from 'vitest'
import type { JobRoster, JobUnitBoard, RosterSource } from '../api'
import type { JobLink, Order } from './frontdeskApi'
import { jobFieldsFromOrder, openJob, withOrder } from './openJob'
import { recallCustomer, rememberCustomer, seedCustomer } from '../lib/jobCustomer'

// Every name here is synthetic.
const EMPTY_SRC: RosterSource = { frontdesk_order_id: '', subject: '', received: '', attachments: [], note: '' }

function order(id: string, over: Partial<Order['draft']> = {}): Order {
  return {
    order_id: id, status: 'needs_review', version: 1, issues: [], created_at: '', updated_at: '',
    created_by: 'u', approved_by: null, approved_at: null,
    draft: {
      source: { kind: 'email', source_ref: null, received_at: '2026-12-01', raw_text: null,
        subject: `RFQ ${id}`, attachments: [
          { index: 0, filename: 'S-1.pdf', content_type: 'application/pdf', size_bytes: 1, sha256: 'a'.repeat(64),
            read_status: null, read_note: null, text_chars: null }] },
      customer: { name: 'Sample Builders Inc.', account_number: null },
      contact: { name: null, phone: null, email: null },
      project: { job_name: 'Sample Rd', job_number: 'T-1001', po_number: null },
      fulfillment: { method: null, requested_date: null, requested_date_text: null, time_window: null, address: null, site_contact: null },
      items: [], special_instructions: null, provenance: {},
      ...over,
    },
  }
}

const FIELDS = { customer: 'Sample Builders Inc.', project: 'Sample Rd', job_number: 'T-1001' }

function link(status: JobLink['status']): JobLink {
  return { link_id: 'jl_1', order_id: 'fd_1', ...FIELDS, status, requested_at: '', finished_at: null, failure: null }
}

function board(src: RosterSource = EMPTY_SRC, revision = 0): JobUnitBoard {
  const roster: JobRoster = { version: 1, units: [{ label: 'U1' } as never], sections: [], source: src }
  return { project: 'Sample Rd', job_number: 'T-1001', revision, roster } as unknown as JobUnitBoard
}

function deps(over: Record<string, unknown> = {}) {
  return {
    claimJob: vi.fn(async () => ({ link: link('pending'), existing: false, job_existed: false })),
    finishJob: vi.fn(async () => link('linked')),
    getJobUnits: vi.fn(async () => board()),
    saveJobRoster: vi.fn(async () => board()),
    isStale: (e: unknown) => (e as { status?: number }).status === 409,
    ...over,
  }
}

describe('opening a job from an order', () => {
  it('starts the fields from the draft', () => {
    expect(jobFieldsFromOrder(order('fd_1'))).toEqual(FIELDS)
  })

  it('claims, writes only the roster source, then confirms', async () => {
    const d = deps()
    const res = await openJob(d, order('fd_1'), FIELDS)
    expect(res.link.status).toBe('linked')
    const [project, jobNo, roster, revision] = d.saveJobRoster.mock.calls[0] as unknown as [string, string, JobRoster, number]
    expect([project, jobNo, revision]).toEqual(['Sample Rd', 'T-1001', 0])
    expect(roster.units).toEqual([{ label: 'U1' }])            // units untouched
    expect(roster.source.frontdesk_order_id).toBe('fd_1')
    expect(roster.source.customer).toBe('Sample Builders Inc.')
    expect(roster.source.customer_key).toBe('sample builders inc')
    expect(d.finishJob).toHaveBeenCalledWith('fd_1', true)
  })

  it('a linked order does nothing more', async () => {
    const d = deps({ claimJob: vi.fn(async () => ({ link: link('linked'), existing: true, job_existed: true })) })
    await openJob(d, order('fd_1'), FIELDS)
    expect(d.saveJobRoster).not.toHaveBeenCalled()
    expect(d.finishJob).not.toHaveBeenCalled()
  })

  it('finishes a pending link for the job it first claimed, not what is typed now', async () => {
    const d = deps({ claimJob: vi.fn(async () => ({ link: link('pending'), existing: true, job_existed: false })) })
    await openJob(d, order('fd_1'), { ...FIELDS, job_number: 'T-9999' })
    expect(d.getJobUnits).toHaveBeenCalledWith('Sample Rd', 'T-1001')
  })

  it('reloads once on a stale roster, then gives up without confirming', async () => {
    const stale = Object.assign(new Error('changed elsewhere'), { status: 409 })
    const ok = deps({ saveJobRoster: vi.fn().mockRejectedValueOnce(stale).mockResolvedValueOnce(board()) })
    await openJob(ok, order('fd_1'), FIELDS)
    expect(ok.getJobUnits).toHaveBeenCalledTimes(2)

    const bad = deps({ saveJobRoster: vi.fn().mockRejectedValue(stale) })
    await expect(openJob(bad, order('fd_1'), FIELDS)).rejects.toThrow('changed elsewhere')
    expect(bad.finishJob).not.toHaveBeenCalled()             // the link stays pending
  })

  it('a near match is passed up before anything is written', async () => {
    const near = Object.assign(new Error('similar'), { name: 'NearMatchError' })
    const d = deps({ claimJob: vi.fn().mockRejectedValue(near) })
    await expect(openJob(d, order('fd_1'), FIELDS)).rejects.toBe(near)
    expect(d.getJobUnits).not.toHaveBeenCalled()
  })
})

describe('a second request joins the job', () => {
  it('keeps the first order, lists both, and never repeats an attachment', () => {
    const first = withOrder(EMPTY_SRC, order('fd_1'), FIELDS)
    const second = withOrder(first, order('fd_2'), { ...FIELDS, customer: 'Someone Else' })
    expect(second.frontdesk_order_id).toBe('fd_1')
    expect(second.subject).toBe('RFQ fd_1')
    expect(second.orders?.map(o => o.frontdesk_order_id)).toEqual(['fd_1', 'fd_2'])
    expect(second.attachments).toHaveLength(1)               // same sha256
    expect(second.customer).toBe('Sample Builders Inc.')     // the job's customer is kept
    expect(withOrder(second, order('fd_2'), FIELDS).orders).toHaveLength(2)
  })

  it('a job linked by hand before keeps that order first', () => {
    const typed = { ...EMPTY_SRC, frontdesk_order_id: 'fd_0', subject: 'typed' }
    const s = withOrder(typed, order('fd_1'), FIELDS)
    expect(s.orders?.map(o => o.frontdesk_order_id)).toEqual(['fd_0', 'fd_1'])
  })
})

describe('the remembered customer', () => {
  it('is filled from the job once and never over a typed name', () => {
    localStorage.clear()
    seedCustomer('Sample Rd', 'T-1001', 'Sample Builders Inc.')
    expect(recallCustomer('Sample Rd', 'T-1001').customer).toBe('Sample Builders Inc.')
    rememberCustomer('Sample Rd', 'T-1001', { customer: 'Typed Name', shipTo: 'Yard 2' })
    seedCustomer('Sample Rd', 'T-1001', 'Sample Builders Inc.')
    expect(recallCustomer('Sample Rd', 'T-1001')).toEqual({ customer: 'Typed Name', shipTo: 'Yard 2' })
  })
})
