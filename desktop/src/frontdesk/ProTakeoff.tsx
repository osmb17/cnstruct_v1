// Send to PRO Takeoff: hand one PDF drawing to PRO as a new job. By default
// that is the contractor's original; when the attachment has a marked copy,
// the estimator may choose its latest version instead (owner, 2026-11-22:
// "Original" stays preselected, the marked copy is an explicit choice with a
// warning). PRO only renders the sheets (extract=false): no AI extraction and
// no cost until the estimator starts extraction inside PRO. Front Desk shows
// the linked job and its status; it never copies bars or quantities back.
import { useId, useState } from 'react'
import { sendToProTakeoff } from './frontdeskApi'
import type { MarkedCopies, ProLink } from './frontdeskApi'
import { toBridgeVersion } from './markup/bridge'
import { isPdf, proJobHref } from './proTakeoffLinks'

/** Exactly the owner's line (Global Constraints), shown while the marked copy is chosen. */
const MARKED_COPY_WARNING =
  "Takeoff will read Vista's markups as part of the drawing, and text notes as revision requests."

/** What a send uses: the original (null) or one stored version of a marked copy (storage numbers). */
type Source = { copy: number; version: number } | null

/** The stored version a marked-copy send uses: copy 1's latest, or null when it has none. */
function latestMarkedVersion(marked: MarkedCopies | null | undefined): number | null {
  const main = marked?.copies.find((c) => c.copy === 1)
  if (!main || main.versions.length === 0) return null
  return Math.max(...main.versions.map((v) => v.version))
}

/** Whether `link` was a send of `src`. Today's backend omits the source fields:
 *  a link without them is the original's. */
function sentFrom(link: ProLink, src: Source): boolean {
  const copy = link.source_copy ?? null
  const version = link.source_version ?? null
  return src === null ? copy === null : copy === src.copy && version === src.version
}

/** "marked copy, version 3" in the app's numbering (version 1 = the original; R29). */
function markedName(copy: number, storageVersion: number): string {
  return `marked copy${copy === 1 ? '' : ` ${copy}`}, version ${toBridgeVersion(storageVersion)}`
}

function errText(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

export function ProLinkStatus({ link }: { link: ProLink }) {
  const href = link.pro_job_id ? proJobHref(link.pro_job_id) : null
  const st = link.pro?.status ?? ''
  const copy = link.source_copy ?? null
  const version = link.source_version ?? null
  return (
    <div className="fd-pro-link" data-testid="fd-pro-link">
      <span className={`fd-pro-badge fd-pro-${st || 'none'}`}>Takeoff: {link.pro?.label ?? 'status unavailable'}</span>
      {copy !== null && version !== null && <span className="fd-pro-meta"> · sent the {markedName(copy, version)}</span>}
      {link.pro?.page_count ? <span className="fd-pro-meta"> · {link.pro.page_count} sheet(s)</span> : null}
      <span className="fd-pro-meta"> · job {link.pro_job_id} · sent by {link.requested_by_label ?? 'Staff user'}{' '}
        {link.requested_at.slice(0, 16).replace('T', ' ')} · SHA-256 verified</span>
      {href && (
        <a className="fd-primary fd-pro-open" href={href} target="_blank" rel="noopener noreferrer">Open in Takeoff</a>
      )}
    </div>
  )
}

/** The action for one attachment: a send button, or the linked job. With a
 *  marked copy it first offers which file to send ("Original" preselected). */
export function ProTakeoffAction({ orderId, att, links, marked, onChanged }: {
  orderId: string
  att: { index: number; filename: string | null; content_type: string | null }
  links: ProLink[]
  /** The attachment's marked copies (Markup on); null or absent offers the original only. */
  marked?: MarkedCopies | null
  onChanged: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [markedChosen, setMarkedChosen] = useState(false)
  const group = useId()
  if (!isPdf(att)) return null
  const latest = latestMarkedVersion(marked)
  const src: Source = markedChosen && latest !== null ? { copy: 1, version: latest } : null
  const mine = links.filter((l) => l.attachment_idx === att.index && sentFrom(l, src))
  const linked = mine.find((l) => l.status === 'linked')
  const pending = mine.find((l) => l.status === 'pending')
  const lastFailed = [...mine].reverse().find((l) => l.status === 'failed')

  async function send() {
    if (busy) return
    setBusy(true); setError(null)
    try {
      if (src === null) await sendToProTakeoff(orderId, att.index)
      else await sendToProTakeoff(orderId, att.index, src)
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
      onChanged()
    }
  }

  function choose(useMarked: boolean) {
    setMarkedChosen(useMarked)
    setError(null)
  }

  const action = linked ? <ProLinkStatus link={linked} /> : (
    <div className="fd-pro-send">
      <button type="button" className="fd-primary" disabled={busy || !!pending} onClick={send}
        title={src === null
          ? 'Uploads this original PDF into a new Takeoff job. Sheets only: no AI extraction starts.'
          : `Uploads this ${markedName(src.copy, src.version)} into a new Takeoff job. Sheets only: no AI extraction starts.`}>
        {busy || pending ? 'Sending to Takeoff…' : 'Send to Takeoff'}
      </button>
      <span className="fd-hint"> Sheets only. No AI extraction starts; the estimator starts it in Takeoff.</span>
      {lastFailed && !busy && !pending && (
        <p className="fd-error">Last attempt not linked: {lastFailed.failure}</p>
      )}
      {error && <p className="fd-error" role="alert">{error}</p>}
    </div>
  )
  if (latest === null) return action

  return (
    <div className="fd-pro-pick">
      <fieldset className="fd-pro-choice" disabled={busy}>
        <legend>File for Takeoff</legend>
        <label><input type="radio" name={group} checked={src === null} onChange={() => choose(false)} /> Original</label>
        <label><input type="radio" name={group} checked={src !== null} onChange={() => choose(true)} />
          {' '}Marked copy (version {toBridgeVersion(latest)})</label>
      </fieldset>
      {src !== null && <p className="fd-pro-warn">{MARKED_COPY_WARNING}</p>}
      {action}
    </div>
  )
}
