// What the job frame says about saves and sends, in plain words.
import { toBridgeVersion } from './bridge'
import type { MarkedCopies, MarkedSave } from './studioApi'

/** Which marked version was current when the job went to AI takeoff, in plain
 *  words. Versions are numbered as PDF Studio lists them (the original is 1). */
export function sentText(m: MarkedCopies | null): string | null {
  const sent = m?.sent
  if (!sent) return null
  const at = new Date(sent.sent_at)
  const when = Number.isNaN(at.getTime()) ? ''
    : ` ${at.toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}`
  if (sent.copy == null || sent.version == null) return `Sent to AI takeoff${when}. No markups had been saved.`
  const label = sent.copy === 1 ? 'Your marked copy' : (m?.copies.find((c) => c.copy === sent.copy)?.label ?? `Marked copy ${sent.copy}`)
  return `Sent to AI takeoff${when}. ${label} was at version ${toBridgeVersion(sent.version)} then.`
}

const two = (n: number) => String(n).padStart(2, '0')

/** Where a save went, in plain words. Versions are numbered as the app's own
 *  version list shows them: the original is 1, so stored version k is k+1. */
export function saveText(r: MarkedSave, at: Date): string {
  const time = `${two(at.getHours())}:${two(at.getMinutes())}`
  const v = toBridgeVersion(r.version)
  if (r.conflict) {
    return `Saved ${time} as a separate copy, because a newer save was already there: ${r.label}, version ${v}. Later saves go to that copy.`
  }
  return r.copy === 1 ? `Saved ${time} · marked copy, version ${v}` : `Saved ${time} · ${r.label}, version ${v}`
}
