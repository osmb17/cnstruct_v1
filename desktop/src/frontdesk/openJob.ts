// Open job: an order -> its job in Caltrans Structures (one job, one record).
//
// Front Desk (PRO server, SQLite) and the job roster (Classic server, Postgres)
// are two stores on two hosts, so the browser runs the steps in order. Each is
// safe to repeat, so a failure part way is finished by running it again:
//   1. claim   Front Desk reserves the order's job (a near match stops here);
//   2. roster  the job's roster gets this order in its source, nothing else:
//              units, sections and structures are never touched or invented;
//   3. finish  Front Desk marks the link linked (or failed, with the reason).
// If step 2 fails the link stays pending and the card offers to finish it.
import type { JobRoster, JobUnitBoard, RosterSource } from '../api'
import { jobKey } from './jobKey'
import type { JobFields, JobLink, Order } from './frontdeskApi'

export interface OpenJobDeps {
  claimJob: (id: string, f: JobFields, confirm: boolean) => Promise<{ link: JobLink; existing: boolean; job_existed: boolean }>
  finishJob: (id: string, ok: boolean, failure?: string) => Promise<JobLink>
  getJobUnits: (project: string, jobNumber: string) => Promise<JobUnitBoard>
  saveJobRoster: (project: string, jobNumber: string, roster: JobRoster, revision: number) => Promise<JobUnitBoard>
  isStale: (e: unknown) => boolean
}

/** What the order's draft says, as the dialog starts it. Every field stays editable. */
export function jobFieldsFromOrder(o: Order): JobFields {
  const d = o.draft
  return {
    customer: d.customer.name ?? '',
    project: d.project.job_name ?? '',
    job_number: d.project.job_number ?? '',
  }
}

/** The roster source with this order added. The first order stays the one
 *  the job was opened from; a request already listed is not added twice;
 *  a customer already on the job is kept (a person may have corrected it). */
export function withOrder(src: RosterSource, order: Order, fields: JobFields): RosterSource {
  const id = order.order_id
  const subject = order.draft.source.subject ?? ''
  const received = order.draft.source.received_at ?? ''
  const orders = [...(src.orders ?? [])]
  if (src.frontdesk_order_id && !orders.some(o => o.frontdesk_order_id === src.frontdesk_order_id)) {
    orders.unshift({ frontdesk_order_id: src.frontdesk_order_id, subject: src.subject, received: src.received })
  }
  if (!orders.some(o => o.frontdesk_order_id === id)) orders.push({ frontdesk_order_id: id, subject, received })
  const first = !src.frontdesk_order_id
  const seen = new Set(src.attachments.map(a => a.sha256).filter(Boolean))
  const attachments = [...src.attachments]
  for (const a of order.draft.source.attachments) {
    if (a.sha256 && !seen.has(a.sha256) && attachments.length < 50) {
      seen.add(a.sha256)
      attachments.push({ filename: a.filename ?? '', sha256: a.sha256, rev_label: '' })
    }
  }
  const customer = (src.customer ?? '').trim() || fields.customer.trim()
  return {
    ...src,
    frontdesk_order_id: first ? id : src.frontdesk_order_id,
    subject: first ? subject : src.subject,
    received: first ? received : src.received,
    attachments,
    customer,
    customer_key: jobKey(customer, '', '').customer_key,
    orders: orders.slice(0, 20),
  }
}

/** Write this order into the job's roster; one reload-and-retry on a stale copy. */
async function writeRoster(deps: OpenJobDeps, order: Order, f: JobFields): Promise<void> {
  for (let attempt = 0; ; attempt++) {
    const board = await deps.getJobUnits(f.project, f.job_number)
    const roster = { ...board.roster, source: withOrder(board.roster.source, order, f) }
    try {
      await deps.saveJobRoster(f.project, f.job_number, roster, board.revision)
      return
    } catch (e) {
      if (attempt === 0 && deps.isStale(e)) continue
      throw e
    }
  }
}

export interface OpenJobResult { link: JobLink; jobExisted: boolean }

/** Run (or finish) opening this order's job. Throws NearMatchError from step 1
 *  untouched, so the card can ask; any later error leaves the link pending
 *  (step 2) or reports it failed (step 3 is only reached on success). */
export async function openJob(deps: OpenJobDeps, order: Order, fields: JobFields,
  confirmNearMatch = false): Promise<OpenJobResult> {
  const claimed = await deps.claimJob(order.order_id, fields, confirmNearMatch)
  if (claimed.link.status === 'linked') return { link: claimed.link, jobExisted: claimed.job_existed }
  // An existing pending link keeps what was claimed first: finish THAT job.
  const f: JobFields = { customer: claimed.link.customer, project: claimed.link.project,
    job_number: claimed.link.job_number }
  await writeRoster(deps, order, f)
  const link = await deps.finishJob(order.order_id, true)
  return { link, jobExisted: claimed.job_existed }
}
