import { useEffect, useMemo, useState } from 'react'
import { listBugs, setBugStatus } from '../proApi'
import type { BugItem, BugStatus } from '../proApi'
import { listClassicBugs, setClassicBugStatus } from '../api'
import ProUnavailable from './ProUnavailable'

// Bugs come from BOTH backends: classic Review & correct edits triaged 'Bug'
// (main API, always available) and CnstructPRO extraction edits (only when
// that backend is running). Resolve/reopen routes to the item's origin.
type Origin = 'classic' | 'pro'
type MergedBug = BugItem & { origin: Origin }

// Bug list — edits triaged 'bug' in the weekly review, i.e. engine/product
// issues to fix. The customer's note is the problem description. The team
// works them down open → resolved (with an optional fix note). An item
// re-triaged away from 'bug' leaves the list on the server side.

const FIELD_LABELS: Record<string, string> = {
  BarMark: 'Mark', BarSize: 'Size', Quantity: 'Qty', BendChartType: 'Type',
  DimA: 'A', DimB: 'B', DimC: 'C', DimG: 'G', CutLengthFinal: 'Length',
  Location: 'Location',
}

type Filter = BugStatus | 'all'

function keyOf(b: MergedBug): string {
  return `${b.origin}:${b.job_id}:${b.row_idx}:${b.field}`
}

function cellOr(v: string | null, fallback = '(blank)'): string {
  const s = String(v ?? '').trim()
  return s === '' || s.toLowerCase() === 'nan' ? fallback : s
}

interface Props {
  onClose: () => void
}

export default function BugList({ onClose }: Props) {
  const [bugs, setBugs] = useState<MergedBug[] | null>(null)
  const [filter, setFilter] = useState<Filter>('open')
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [resolution, setResolution] = useState('')
  const [busy, setBusy] = useState(false)
  // Classic (main API) failures are real errors; the PRO backend being down is
  // normal (optional local service) and only hides extraction bugs.
  const [error, setError] = useState<string | null>(null)
  const [proOffline, setProOffline] = useState(false)

  async function refresh() {
    const [classic, pro] = await Promise.allSettled([listClassicBugs(), listBugs()])
    const merged: MergedBug[] = []
    if (classic.status === 'fulfilled') {
      merged.push(...classic.value.bugs.map((b) => ({ ...b, origin: 'classic' as const })))
    }
    if (pro.status === 'fulfilled') {
      merged.push(...pro.value.bugs.map((b) => ({ ...b, origin: 'pro' as const })))
    }
    setError(classic.status === 'rejected'
      ? `Caltrans Structures bugs failed to load: ${(classic.reason as Error).message}`
      : null)
    setProOffline(pro.status === 'rejected')
    setBugs(merged)
  }

  useEffect(() => { void refresh() }, [])  // eslint-disable-line react-hooks/exhaustive-deps

  const counts = useMemo(() => {
    const n = { open: 0, resolved: 0 }
    for (const b of bugs ?? []) n[b.status] = (n[b.status] ?? 0) + 1
    return n
  }, [bugs])

  const visible = useMemo(
    () => (bugs ?? []).filter((b) => filter === 'all' || b.status === filter),
    [bugs, filter],
  )

  const byJob = useMemo(() => {
    const groups = new Map<string, MergedBug[]>()
    for (const b of visible) {
      const list = groups.get(b.job_id)
      if (list) list.push(b)
      else groups.set(b.job_id, [b])
    }
    return Array.from(groups.entries())
  }, [visible])

  const visibleKeys = useMemo(() => visible.map(keyOf), [visible])
  const allVisibleSelected = visibleKeys.length > 0 && visibleKeys.every((k) => selected.has(k))
  const selectedVisible = useMemo(
    () => visible.filter((b) => selected.has(keyOf(b))),
    [visible, selected],
  )

  function toggle(key: string) {
    setSelected((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  function toggleAllVisible() {
    setSelected((prev) => {
      const next = new Set(prev)
      if (allVisibleSelected) visibleKeys.forEach((k) => next.delete(k))
      else visibleKeys.forEach((k) => next.add(k))
      return next
    })
  }

  async function mark(status: BugStatus) {
    if (selectedVisible.length === 0) return
    setBusy(true)
    setError(null)
    try {
      // Route each selection to the backend it came from.
      const key = (b: MergedBug) => ({ job_id: b.job_id, row_idx: b.row_idx, field: b.field })
      const note = status === 'resolved' ? resolution.trim() : ''
      const classic = selectedVisible.filter((b) => b.origin === 'classic')
      const pro = selectedVisible.filter((b) => b.origin === 'pro')
      await Promise.all([
        classic.length ? setClassicBugStatus(classic.map(key), status, note) : Promise.resolve(0),
        pro.length ? setBugStatus(pro.map(key), status, note) : Promise.resolve(0),
      ])
      setSelected(new Set())
      setResolution('')
      await refresh()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const FILTERS: { key: Filter; label: string; count?: number }[] = [
    { key: 'open', label: 'Open', count: counts.open },
    { key: 'resolved', label: 'Resolved', count: counts.resolved },
    { key: 'all', label: 'All' },
  ]

  return (
    <div className="history-overlay" onClick={onClose}>
      <div className="history-modal gc-modal" onClick={(e) => e.stopPropagation()}>
        <div className="history-head">
          <h2>Bug List</h2>
          <button className="history-close" onClick={onClose} aria-label="Close">×</button>
        </div>
        <p className="gc-intro dim">
          Engine issues from edits triaged <b>Bug</b> in the weekly review. The customer's
          note describes what the extractor got wrong. Resolve each as it's fixed.
        </p>

        {error && <div className="alert error">{error}</div>}

        {error && proOffline ? (
          // Neither backend answered — explain the optional PRO side too.
          <ProUnavailable title="Bug list" />
        ) : (
        <>
        {proOffline && (
          <p className="dim gc-pro-offline">
            CnstructPRO backend offline, so extraction (PRO) bugs aren't shown.
            Classic bugs below are live.
          </p>
        )}

        <div className="gc-toolbar">
          <div className="gc-filters">
            {FILTERS.map((f) => (
              <button key={f.key} className={`gc-filter${filter === f.key ? ' is-active' : ''}`}
                onClick={() => setFilter(f.key)}>
                {f.label}{f.count != null ? ` (${f.count})` : ''}
              </button>
            ))}
          </div>
          <div className="gc-actions">
            <label className="gc-select-all">
              <input type="checkbox" checked={allVisibleSelected} onChange={toggleAllVisible}
                disabled={visibleKeys.length === 0} />
              Select all
            </label>
            <input
              type="text"
              className="bug-resolution"
              placeholder="Resolution note (optional)"
              value={resolution}
              onChange={(e) => setResolution(e.target.value)}
            />
            <button className="gc-btn gc-btn-resolve" onClick={() => mark('resolved')}
              disabled={busy || selectedVisible.length === 0}>
              Resolve{selectedVisible.length ? ` (${selectedVisible.length})` : ''}
            </button>
            <button className="gc-btn" onClick={() => mark('open')}
              disabled={busy || selectedVisible.length === 0} title="Reopen">
              Reopen
            </button>
          </div>
        </div>

        {bugs === null ? (
          <p className="dim">Loading…</p>
        ) : visible.length === 0 ? (
          <p className="empty-hint">
            {filter === 'open'
              ? 'No open bugs. Edits triaged “Bug” in the weekly review land here.'
              : 'No bugs in this view.'}
          </p>
        ) : (
          <div className="gc-list">
            {byJob.map(([jobId, items]) => (
              <div key={jobId} className="gc-job">
                <div className="gc-job-head">
                  <span className="gc-job-name">{items[0].filename || jobId}</span>
                  <span
                    className="gc-chip"
                    title={items[0].origin === 'pro'
                      ? 'From a CnstructPRO extraction'
                      : 'From Review & correct (classic)'}
                  >
                    {items[0].origin === 'pro' ? 'PRO' : 'CLASSIC'}
                  </span>
                  <span className="gc-job-meta mono dim">{jobId}</span>
                </div>
                {items.map((b) => {
                  const k = keyOf(b)
                  return (
                    <label key={k} className={`gc-row${selected.has(k) ? ' is-selected' : ''}`}>
                      <input type="checkbox" checked={selected.has(k)} onChange={() => toggle(k)} />
                      <span className="gc-field mono">
                        row {b.row_idx} · {FIELD_LABELS[b.field] ?? b.field}
                      </span>
                      <span className="gc-diff mono">
                        {cellOr(b.old_value)} → {cellOr(b.new_value)}
                      </span>
                      <span className="gc-note-cell">
                        {b.note ? <span className="rv-note">“{b.note}”</span> : <span className="dim">no note</span>}
                        {b.status === 'resolved' && b.resolution && (
                          <span className="bug-fix"> · fix: {b.resolution}</span>
                        )}
                      </span>
                      <span className={`gc-chip bug-chip-${b.status}`}>{b.status}</span>
                      <span className="gc-date dim">{(b.created_at || '').slice(0, 16)}</span>
                    </label>
                  )
                })}
              </div>
            ))}
          </div>
        )}

        <div className="gc-footer">
          <span className="dim">
            Bugs come from the weekly review: triage an edit “Bug” to add it here.
          </span>
        </div>
        </>
        )}
      </div>
    </div>
  )
}
