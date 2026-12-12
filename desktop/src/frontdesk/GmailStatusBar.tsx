// Is the Gmail inbox still being read? A quiet chip while it works; a red
// banner, in plain words, the moment it stops or keeps failing.
import { useEffect, useState } from 'react'
import type { GmailStatus } from './frontdeskApi'
import { getGmailStatus } from './frontdeskApi'

const RECHECK_MS = 60_000

/** "5 min ago", "3 h ago", "Nov 28" (local). */
export function ago(iso: string | null, now: number = Date.now()): string {
  if (!iso) return 'never'
  const t = Date.parse(iso)
  if (Number.isNaN(t)) return 'unknown'
  const min = Math.max(0, Math.round((now - t) / 60_000))
  if (min < 1) return 'just now'
  if (min < 60) return `${min} min ago`
  if (min < 24 * 60) return `${Math.round(min / 60)} h ago`
  return new Date(t).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

export function GmailBanner({ status, now }: { status: GmailStatus; now?: number }) {
  if (status.state !== 'stopped' && status.state !== 'failing') return null
  const head = status.state === 'stopped' ? 'Gmail stopped' : 'Gmail is having trouble'
  return (
    <div className="fd-gmail-alert" role="alert">
      <strong>{head}.</strong>{' '}
      {status.reason ?? 'New emails are not coming in.'}{' '}
      <span className="fd-gmail-when">Last good check: {ago(status.last_ok_at, now)}.</span>
    </div>
  )
}

export function GmailChip({ status, now }: { status: GmailStatus; now?: number }) {
  if (status.state === 'off') return null
  const bad = status.state === 'stopped' || status.state === 'failing'
  const label = status.state === 'starting' ? 'Gmail: starting'
    : bad ? 'Gmail: not reading' : `Gmail: checked ${ago(status.last_poll_at, now)}`
  return <span className={'fd-gmail-chip' + (bad ? ' is-bad' : '')}>{label}</span>
}

/** True when the inbox is not being read (the app menu says so). */
export function gmailDown(s: GmailStatus | null): boolean {
  return !!s && (s.state === 'stopped' || s.state === 'failing')
}

/** Polls the server while enabled: once a minute in Front Desk, slower elsewhere. */
export function useGmailStatus(enabled = true, everyMs = RECHECK_MS): GmailStatus | null {
  const [status, setStatus] = useState<GmailStatus | null>(null)
  useEffect(() => {
    if (!enabled) { setStatus(null); return }
    let live = true
    const load = () => getGmailStatus().then((s) => { if (live) setStatus(s) }).catch(() => { /* keep last */ })
    void load()
    const id = window.setInterval(load, everyMs)
    return () => { live = false; window.clearInterval(id) }
  }, [enabled, everyMs])
  return status
}
