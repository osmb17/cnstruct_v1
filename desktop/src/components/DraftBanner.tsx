import { useLayoutEffect, useRef, useState } from 'react'
import type { StoredDraft } from '../lib/drafts'
import { draftName } from '../lib/drafts'
import { relativeTime } from '../lib/recentJobs'

export interface DraftCheck {
  state: 'checking' | 'valid' | 'invalid' | 'unverified'
  message: string
}

interface Props {
  drafts: StoredDraft[]
  /** storageKey of the draft belonging to the saved job now on screen, if any. */
  currentJobDraft?: string | null
  /** Drafts still being edited in another open tab (not offered here). */
  otherTabCount: number
  warning: string | null
  onDismissWarning: () => void
  check: DraftCheck | null
  onRetryCheck: () => void
  onRestore: (d: StoredDraft) => void
  onDownload: (d: StoredDraft) => void
  onDiscard: (d: StoredDraft) => void
  /** 'notices' (above the workspace): warnings and the restore check only.
   *  'drafts' (inside Saved Jobs): the unfinished work itself. Nothing is asked
   *  on open any more; unfinished work waits in Saved Jobs (Dane, 2026-11-19). */
  part?: 'notices' | 'drafts'
}

// Compact recovery strip above the Classic workspace (Phase 1E). Lists
// unfinished work kept in this browser; never restores anything by itself.
export default function DraftBanner({ drafts, currentJobDraft, otherTabCount, warning, onDismissWarning,
  check, onRetryCheck, onRestore, onDownload, onDiscard, part = 'notices' }: Props) {
  const inHistory = part === 'drafts'
  if (inHistory) { warning = null; check = null } else { drafts = []; otherTabCount = 0 }
  const [expandedState, setExpanded] = useState(false)
  const expanded = inHistory || expandedState
  const root = useRef<HTMLDivElement>(null)
  // Publish where the strip ends so full-screen pickers (the Caltrans table
  // picker, saved jobs) open below it instead of covering the recovery actions.
  useLayoutEffect(() => {
    const el = root.current
    const doc = document.documentElement
    if (inHistory) return
    if (!el) { doc.style.removeProperty('--cn-draft-banner-bottom'); return }
    const publish = () => doc.style.setProperty('--cn-draft-banner-bottom', `${Math.round(el.getBoundingClientRect().bottom)}px`)
    publish()
    const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(publish) : null
    ro?.observe(el)
    window.addEventListener('resize', publish)
    return () => {
      ro?.disconnect()
      window.removeEventListener('resize', publish)
      doc.style.removeProperty('--cn-draft-banner-bottom')
    }
  })
  const ordered = currentJobDraft
    ? [...drafts.filter(d => d.storageKey === currentJobDraft), ...drafts.filter(d => d.storageKey !== currentJobDraft)]
    : drafts
  const shown = expanded ? ordered : ordered.slice(0, 1)
  if (!ordered.length && !warning && !check && !otherTabCount) return null

  return (
    <div ref={root} className={'draft-banner' + (inHistory ? ' in-history' : '')} role="region"
      aria-label={inHistory ? 'Unsaved drafts' : 'Draft notices'}>
      {inHistory && <p className="draft-heading">Not finished</p>}
      {warning && (
        <div className="draft-line is-warning" role="alert">
          <span className="draft-text">{warning}</span>
          <button type="button" className="draft-btn" onClick={onDismissWarning}>Dismiss</button>
        </div>
      )}
      {check && check.state !== 'valid' && (
        <div className={'draft-line' + (check.state === 'checking' ? '' : ' is-warning')} role="status">
          <span className="draft-text">{check.message}</span>
          {check.state === 'unverified' && (
            <button type="button" className="draft-btn" onClick={onRetryCheck}>Check again</button>
          )}
        </div>
      )}
      {shown.map((s) => {
        const d = s.draft
        const isJob = s.storageKey === currentJobDraft
        const meta = d ? [d.job.project ? d.template : null, d.job.jobNo ? `Job ${d.job.jobNo}` : null,
          `edited ${relativeTime(d.updatedAt)}`].filter(Boolean).join(' · ') : ''
        const corrections = d?.review?.changeCount ? ` · ${d.review.changeCount} review change${d.review.changeCount === 1 ? '' : 's'}` : ''
        return (
          <div key={s.storageKey} className="draft-line">
            <span className="draft-text">
              {d ? <>
                <strong>{isJob ? 'Unsaved changes to this job' : 'Unsaved draft'}</strong>
                {' · '}{draftName(d)}{meta ? ` · ${meta}` : ''}{corrections}
              </> : <>
                <strong>Draft can’t be opened.</strong> {s.reason}
              </>}
            </span>
            {d && <button type="button" className="draft-btn is-primary" onClick={() => onRestore(s)}>Restore</button>}
            <button type="button" className="draft-btn" onClick={() => onDownload(s)}
              title="Download this draft as a file">Download</button>
            <button type="button" className="draft-btn" onClick={() => {
              if (window.confirm('Discard this unsaved draft? This cannot be undone.')) onDiscard(s)
            }}>Discard</button>
          </div>
        )
      })}
      {((ordered.length > 1 && !inHistory) || otherTabCount > 0) && (
        <div className="draft-line is-meta">
          {ordered.length > 1 && !inHistory && (
            <button type="button" className="draft-btn is-link" onClick={() => setExpanded(e => !e)}
              aria-expanded={expanded}>
              {expanded ? 'Show fewer' : `${ordered.length - 1} more draft${ordered.length - 1 === 1 ? '' : 's'}`}
            </button>
          )}
          {otherTabCount > 0 && (
            <span className="draft-text">
              {otherTabCount} draft{otherTabCount === 1 ? ' is' : 's are'} open in another tab.
            </span>
          )}
        </div>
      )}
    </div>
  )
}
