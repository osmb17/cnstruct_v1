// The Takeoff job's frame in PDF Studio's own look (owner 2026-11-28:
// engineering software, Office-ribbon feel). One ribbon row like PDF Studio's
// (groups, icon-over-label buttons, small captions), sitting directly on top
// of PDF Studio so the two read as one app. Our buttons cannot go inside PDF
// Studio's ribbon (sandboxed frame), so this row carries them. The same row
// stays above the pages after the job is sent. Values: studioFrame.css.
import { useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import './studioFrame.css'
import { FRAME_ICONS } from './frameIcons'

export interface FrameAction {
  key: string
  label: string
  icon: ReactNode
  onClick: () => void
  title?: string
  disabled?: boolean
  /** The one main action of the moment (PDF Studio's "active" button look). */
  primary?: boolean
}
export interface FrameGroup { label: string; large?: FrameAction[]; small?: FrameAction[] }
export type FrameTone = 'ready' | 'busy' | 'done' | 'failed'

type FsDocument = Document & { webkitFullscreenElement?: Element | null; webkitExitFullscreen?: () => Promise<void> | void }
type FsElement = HTMLElement & { webkitRequestFullscreen?: () => Promise<void> | void }
const fsElement = () => document.fullscreenElement ?? (document as FsDocument).webkitFullscreenElement ?? null

export default function StudioFrame({ filename, sub, status, groups, note, alert, children }: {
  filename: string
  sub: string
  status: { text: string; tone: FrameTone }
  groups: FrameGroup[]
  /** Up to three short lines at the right end (where the job stands, what PDF Studio last said). */
  note?: (string | null | undefined)[]
  alert?: { text: string; onDismiss?: () => void } | null
  /** What the ribbon sits directly on: PDF Studio when it is open. */
  children?: ReactNode
}) {
  const button = (a: FrameAction, small = false) => (
    <button key={a.key} type="button" title={a.title} onClick={a.onClick} disabled={a.disabled}
      className={`sf-btn${small ? ' small' : ''}${a.primary ? ' is-primary' : ''}`}>
      <span className="sf-ico" aria-hidden="true">{a.icon}</span>
      <span className="sf-label">{a.label}</span>
    </button>
  )
  const lines = (note ?? []).filter(Boolean) as string[]

  // Full Screen (owner 2026-11-30): the frame and PDF Studio fill the screen.
  // The browser's own full screen when it allows it; otherwise the frame fills
  // the window. Esc leaves either one.
  const rootRef = useRef<HTMLElement | null>(null)
  const [full, setFull] = useState(false)
  const hasBody = !!children
  const exitFull = useCallback(() => {
    const d = document as FsDocument
    if (fsElement()) void (d.exitFullscreen ?? d.webkitExitFullscreen)?.call(d)
    setFull(false)
  }, [])
  const toggleFull = useCallback(() => {
    if (full) { exitFull(); return }
    setFull(true)
    const el = rootRef.current as FsElement | null
    const req = el?.requestFullscreen ?? el?.webkitRequestFullscreen
    try { void Promise.resolve(req?.call(el)).catch(() => {}) } catch { /* the window-filling fallback stays */ }
  }, [full, exitFull])
  useEffect(() => {
    if (!full) return
    const onChange = () => { if (!fsElement()) setFull(false) }      // left with Esc or the browser's own control
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape' && !fsElement()) setFull(false) }
    document.addEventListener('fullscreenchange', onChange)
    document.addEventListener('webkitfullscreenchange', onChange)
    window.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('fullscreenchange', onChange)
      document.removeEventListener('webkitfullscreenchange', onChange)
      window.removeEventListener('keydown', onKey)
    }
  }, [full])
  // PDF Studio closed (job sent, another view): never stay full screen over the pages.
  useEffect(() => { if (!hasBody && full) exitFull() }, [hasBody, full, exitFull])
  const fullAction: FrameAction = {
    key: 'fullscreen', label: full ? 'Exit Full Screen' : 'Full Screen',
    icon: full ? FRAME_ICONS.exitFull : FRAME_ICONS.full, onClick: toggleFull,
    title: full ? 'Back to the normal view (Esc)' : 'Fill the screen with the drawing',
  }
  const shown = !hasBody ? groups
    : groups.some((g) => g.label === 'View')
      ? groups.map((g) => (g.label === 'View' ? { ...g, large: [...(g.large ?? []), fullAction] } : g))
      : [...groups, { label: 'View', large: [fullAction] }]
  return (
    <section ref={rootRef} className={`studio-frame${hasBody ? ' has-body' : ''}${full && hasBody ? ' is-full' : ''}`} aria-label="Takeoff job">
      <div className="sf-ribbon" role="toolbar" aria-label="Job">
        <div className="sf-group sf-job">
          <div className="sf-job-content">
            <span className="sf-ico" aria-hidden="true">{FRAME_ICONS.sheet}</span>
            <div className="sf-job-text">
              <div className="sf-job-name" title={filename}>{filename}</div>
              <div className="sf-job-sub">{sub}</div>
              <span className={`sf-tag is-${status.tone}`}>{status.text}</span>
            </div>
          </div>
          <div className="sf-group-label">Job</div>
        </div>
        {shown.filter((g) => g.large?.length || g.small?.length).map((g) => (
          <div key={g.label} className="sf-group">
            <div className="sf-group-content">
              {g.large?.map((a) => button(a))}
              {g.small?.length ? <div className="sf-stack">{g.small.map((a) => button(a, true))}</div> : null}
            </div>
            <div className="sf-group-label">{g.label}</div>
          </div>
        ))}
        <div className="sf-status" role="status">
          {lines.map((l, i) => (i === 0 && lines.length > 1 ? <strong key={i}>{l}</strong> : <span key={i}>{l}</span>))}
        </div>
      </div>
      {alert && (
        <div className="sf-notif" role="alert">
          <span>{alert.text}</span>
          {alert.onDismiss && (
            <button type="button" className="sf-btn small" onClick={alert.onDismiss}><span className="sf-label">Dismiss</span></button>
          )}
        </div>
      )}
      {children && <div className="sf-body">{children}</div>}
    </section>
  )
}
