// Send to PRO Takeoff: hand one original PDF drawing to PRO as a new job.
// PRO only renders the sheets (extract=false): no AI extraction and no cost
// until the estimator starts extraction inside PRO. Front Desk shows the
// linked job and its status; it never copies bars or quantities back.
import { useState } from 'react'
import { sendToProTakeoff } from './frontdeskApi'
import type { ProLink } from './frontdeskApi'
import { isPdf, proJobHref } from './proTakeoffLinks'

function errText(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

export function ProLinkStatus({ link }: { link: ProLink }) {
  const href = link.pro_job_id ? proJobHref(link.pro_job_id) : null
  const st = link.pro?.status ?? ''
  return (
    <div className="fd-pro-link" data-testid="fd-pro-link">
      <span className={`fd-pro-badge fd-pro-${st || 'none'}`}>Takeoff: {link.pro?.label ?? 'status unavailable'}</span>
      {link.pro?.page_count ? <span className="fd-pro-meta"> · {link.pro.page_count} sheet(s)</span> : null}
      <span className="fd-pro-meta"> · job {link.pro_job_id} · sent by {link.requested_by_label ?? 'Staff user'}{' '}
        {link.requested_at.slice(0, 16).replace('T', ' ')} · SHA-256 verified</span>
      {href && (
        <a className="fd-primary fd-pro-open" href={href} target="_blank" rel="noopener noreferrer">Open in Takeoff</a>
      )}
    </div>
  )
}

/** The action for one attachment: a send button, or the linked job. */
export function ProTakeoffAction({ orderId, att, links, onChanged }: {
  orderId: string
  att: { index: number; filename: string | null; content_type: string | null }
  links: ProLink[]
  onChanged: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  if (!isPdf(att)) return null
  const mine = links.filter((l) => l.attachment_idx === att.index)
  const linked = mine.find((l) => l.status === 'linked')
  const pending = mine.find((l) => l.status === 'pending')
  const lastFailed = [...mine].reverse().find((l) => l.status === 'failed')
  if (linked) return <ProLinkStatus link={linked} />

  async function send() {
    if (busy) return
    setBusy(true); setError(null)
    try {
      await sendToProTakeoff(orderId, att.index)
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
      onChanged()
    }
  }

  return (
    <div className="fd-pro-send">
      <button type="button" className="fd-primary" disabled={busy || !!pending} onClick={send}
        title="Uploads this original PDF into a new Takeoff job. Sheets only: no AI extraction starts.">
        {busy || pending ? 'Sending to Takeoff…' : 'Send to Takeoff'}
      </button>
      <span className="fd-hint"> Sheets only. No AI extraction starts; the estimator starts it in Takeoff.</span>
      {lastFailed && !busy && !pending && (
        <p className="fd-error">Last attempt not linked: {lastFailed.failure}</p>
      )}
      {error && <p className="fd-error" role="alert">{error}</p>}
    </div>
  )
}
