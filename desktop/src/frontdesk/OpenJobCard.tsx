// Open job card on a Front Desk order (one job, one record). Customer, Project
// and Job # start from the draft and stay editable. Nothing here edits the
// order, approves it, or replies to anyone.
import { useEffect, useState } from 'react'
import { ApiError, getJobUnits, saveJobRoster } from '../api'
import type { JobFields, JobLink, NearJob, Order } from './frontdeskApi'
import { NearMatchError, claimJob, finishJob, getJobLink } from './frontdeskApi'
import { jobFieldsFromOrder, openJob } from './openJob'

// Built when used, not at import: screens that mock the Front Desk API
// without these calls still load.
const deps = () => ({
  claimJob, finishJob, getJobUnits, saveJobRoster,
  isStale: (e: unknown) => e instanceof ApiError && e.status === 409,
})

export default function OpenJobCard({ order, onOpenJob }: {
  order: Order
  /** Show the job in Caltrans Structures. Absent: the card says where it is. */
  onOpenJob?: (project: string, jobNumber: string) => void
}) {
  // undefined = loading, false = this server has no Open job, null = no job yet
  const [link, setLink] = useState<JobLink | null | false | undefined>(undefined)
  const [fields, setFields] = useState<JobFields>(() => jobFieldsFromOrder(order))
  const [editing, setEditing] = useState(false)
  const [near, setNear] = useState<NearJob[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [note, setNote] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    Promise.resolve().then(() => getJobLink(order.order_id))
      .then(l => { if (live) setLink(l) })
      // No Open job on this server (an older PRO, or Front Desk off): no card.
      .catch(() => { if (live) setLink(false) })
    return () => { live = false }
  }, [order.order_id])

  async function go(confirm = false) {
    setBusy(true); setError(null); setNote(null)
    try {
      const res = await openJob(deps(), order, fields, confirm)
      setLink(res.link); setEditing(false); setNear(null)
      setNote(res.jobExisted ? 'This request was added to the job already open.' : 'Job opened.')
    } catch (e) {
      if (e instanceof NearMatchError) { setNear(e.matches); return }
      setError(`The job was not opened: ${(e as Error).message}`)
      // A pending claim stays pending; show it so the person can finish it.
      Promise.resolve().then(() => getJobLink(order.order_id)).then(setLink).catch(() => {})
    } finally {
      setBusy(false)
    }
  }

  if (link === undefined || link === false) return null
  const missing = !fields.project.trim() || !fields.job_number.trim()

  return (
    <section className="fd-card fd-job" aria-label="Job" data-testid="fd-job">
      <h4>Job</h4>
      {link?.status === 'linked' ? (
        <p>
          <strong>{link.project}</strong> · Job # <strong>{link.job_number}</strong>
          {link.customer && <span className="dim"> · {link.customer}</span>}
          {onOpenJob && (
            <button type="button" className="fd-link" onClick={() => onOpenJob(link.project, link.job_number)}>
              Open in Caltrans Structures
            </button>
          )}
        </p>
      ) : link?.status === 'pending' ? (
        <p>
          Opening <strong>{link.project}</strong> · Job # <strong>{link.job_number}</strong> did not finish.
          <button type="button" className="fd-primary" disabled={busy} onClick={() => go()}>Finish opening job</button>
        </p>
      ) : !editing ? (
        <p>
          Not linked to a job yet.
          <button type="button" className="fd-primary" onClick={() => setEditing(true)}>Open job</button>
        </p>
      ) : (
        <div className="fd-job-form">
          <label>Customer
            <input value={fields.customer} maxLength={120}
              onChange={e => { setFields({ ...fields, customer: e.target.value }); setNear(null) }} />
          </label>
          <label>Project
            <input value={fields.project} maxLength={200} aria-required
              onChange={e => { setFields({ ...fields, project: e.target.value }); setNear(null) }} />
          </label>
          <label>Job #
            <input value={fields.job_number} maxLength={60} aria-required
              onChange={e => { setFields({ ...fields, job_number: e.target.value }); setNear(null) }} />
          </label>
          {near ? (
            <div className="fd-flag fd-flag-review" role="alert">
              <p><b>Check:</b> a similar job is already open. Is it the same job?</p>
              <ul>{near.map(m => (
                <li key={`${m.customer}|${m.project}|${m.job_number}`}>
                  {m.project} · Job # {m.job_number}{m.customer ? ` · ${m.customer}` : ''}
                </li>
              ))}</ul>
              <p className="dim">If it is, change the fields above to match it. If not, open this one as a new job.</p>
              <button type="button" disabled={busy || missing} onClick={() => go(true)}>Open as a new job</button>
            </div>
          ) : (
            <div className="fd-job-actions">
              <button type="button" className="fd-primary" disabled={busy || missing} onClick={() => go()}>Open job</button>
              <button type="button" disabled={busy} onClick={() => { setEditing(false); setFields(jobFieldsFromOrder(order)) }}>Cancel</button>
            </div>
          )}
          {missing && <p className="dim">A job needs a Project and a Job #.</p>}
        </div>
      )}
      {note && <p className="fd-ok">{note}</p>}
      {error && <p className="fd-error" role="alert">{error}</p>}
    </section>
  )
}
