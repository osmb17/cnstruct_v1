// Bid Search (Vista Bids): discovered construction projects that may need
// reinforcing steel. Discover -> Rank -> Review -> Mark status. Opens from the
// top bar like Saved Jobs and uses the same overlay. Not a CRM or estimator;
// kept apart from Job History (different API, different records).
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import type { Opportunity, OpportunityList, RelevanceFilter, ReviewFilter, ReviewStatus, SortKey } from './bidsApi'
import { listOpportunities, setReview } from './bidsApi'
import './bids.css'

const FILTERS: { key: ReviewFilter; label: string }[] = [
  { key: 'new', label: 'New' }, { key: 'reviewed', label: 'Reviewed' },
  { key: 'interested', label: 'Interested' }, { key: 'not_interested', label: 'Not Interested' },
  { key: 'all', label: 'All' },
]
const STATUSES: { key: ReviewStatus; label: string }[] = [
  { key: 'new', label: 'New' }, { key: 'reviewed', label: 'Reviewed' },
  { key: 'interested', label: 'Interested' }, { key: 'not_interested', label: 'Not interested' },
]
const TIER_LABEL = {
  confirmed: 'Rebar confirmed', likely: 'Rebar likely', unknown: 'Rebar unknown',
  low: 'Rebar unlikely', excluded: 'Not construction work',
}
const CHANGE_LABEL: Record<string, string> = {
  status: 'stage changed', due_date: 'date moved', quantity: 'quantity changed',
  addendum: 'new documents', changed: 'details changed',
}

function keyDate(o: Opportunity): string {
  const d = o.key_date
  if (d.kind === 'bids_open') return `Bids open ${d.date ?? d.text ?? '?'}`
  if (d.kind === 'expected_advertise') return `Expected to advertise ~${d.date}`
  return d.text ? `Deadline ${d.text}` : 'No date published'
}

// Where the job is, and how far, in the estimator's words. Never claims a
// distance for a lead whose location no source published.
function locationText(o: Opportunity): string {
  if (!o.location) return 'Location not published'
  const miles = o.distance_miles === null ? '' : ` · ${o.distance_miles} mi`
  const caveat = o.location.is_project_site ? '' : ' (agency location)'
  return `${o.location.label}${caveat}${miles}`
}

function contractorSummary(o: Opportunity): string {
  if (!o.contractors.length) return o.contractor_note
  return o.contractors.map((c) => `${c.name}: ${c.role_label}${c.is_customer ? ' (existing customer)' : ''}`).join('; ')
}

function Row({ o, onReview, busy }: { o: Opportunity; onReview: (o: Opportunity, s: ReviewStatus) => void; busy: boolean }) {
  const [open, setOpen] = useState(false)
  return (
    <li className={`vb-row vb-p-${o.priority.label.toLowerCase()}`} data-testid={`opp-${o.id}`}>
      <div className="vb-row-head">
        <span className={`vb-badge vb-pri-${o.priority.label.toLowerCase()}`}>{o.priority.label}</span>
        <h3 className="vb-title">{o.title}</h3>
        {o.updated_since_review && (
          <span className="vb-badge vb-updated" title="Changed since you last set its status">
            Updated: {o.changes_since_review.map((k) => CHANGE_LABEL[k] ?? k).join(', ')}
          </span>
        )}
      </div>
      <div className="vb-meta">
        {o.agency} · {o.county ?? 'County not published'}{o.cross_county ? ' (multi-county)' : ''} · {o.display_id}
        {o.route ? ` · Route ${o.route}` : ''}
      </div>
      <dl className="vb-facts">
        <div><dt>{o.ad_state === 'advertised' ? 'Advertised' : o.ad_state === 'planned' ? 'Planned' : 'Status'}</dt><dd>{keyDate(o)}</dd></div>
        <div><dt>Rebar</dt><dd className={o.rebar.established ? '' : 'vb-unknown'}>{o.rebar.label}</dd></div>
        <div><dt>Confidence</dt><dd>{TIER_LABEL[o.confidence.tier]}</dd></div>
        <div><dt>Location</dt><dd className={o.location ? '' : 'vb-unknown'}>{locationText(o)}</dd></div>
        <div><dt>Contractors</dt><dd className={o.contractors.length ? '' : 'vb-unknown'}>{contractorSummary(o)}</dd></div>
      </dl>
      <p className="vb-why">{o.priority.reasons.join(' · ')}</p>
      <div className="vb-actions">
        <div className="vb-seg" role="group" aria-label={`Review status for ${o.display_id}`}>
          {STATUSES.map((s) => (
            <button key={s.key} type="button" disabled={busy}
              aria-pressed={o.review.status === s.key}
              className={o.review.status === s.key ? 'vb-on' : ''}
              onClick={() => o.review.status !== s.key && onReview(o, s.key)}>{s.label}</button>
          ))}
        </div>
        {o.links.official ? (
          <a className="vb-link" href={o.links.official.url} target="_blank" rel="noreferrer"
            title={o.links.official.is_project_page
              ? `Opens the agency's own page for ${o.display_id}`
              : "The source publishes no per-project page; this opens its list"}>
            Original {o.links.official.label} ↗
          </a>
        ) : (
          <span className="vb-muted vb-nolink">
            {o.links.official_missing_reason || 'No official link published'}
          </span>
        )}
        <button type="button" className="vb-more" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? 'Hide details' : 'Details'}
        </button>
      </div>
      {open && (
        <div className="vb-detail">
          <p><strong>Rebar:</strong> {o.rebar.label} ({o.rebar.basis}).
            {o.structural_concrete_cy ? ` Structural concrete ${o.structural_concrete_cy.toLocaleString()} CY (not a rebar quantity).` : ''}</p>
          {o.estimate_text && <p><strong>Estimate:</strong> {o.estimate_text}</p>}
          <p><strong>Why this confidence:</strong> {o.confidence.reasons.join('; ') || '-'}</p>
          {o.contractors.length > 0 && (
            <ul className="vb-contractors">
              {o.contractors.map((c) => (
                <li key={`${c.name}-${c.role}`}>
                  {c.name}: {c.role_label} · {c.relationship}
                  {c.observed_at ? ` · ${c.observed_at}` : ''} · <a href={c.evidence_url} target="_blank" rel="noreferrer">evidence</a>
                  {c.role === 'plan_holder' && <span className="vb-muted"> (a plan holder is not necessarily a bidder)</span>}
                </li>
              ))}
            </ul>
          )}
          {o.location && (
            <p><strong>Location:</strong> {o.location.label} — {o.location.evidence}.
              <span className="vb-muted"> {o.location.precision_note}.</span></p>
          )}
          {o.links.documents.length > 0 && (
            <p><strong>Documents:</strong> {o.links.documents.map((l, i) => (
              <span key={l.url}>{i > 0 ? ', ' : ''}
                <a href={l.url} target="_blank" rel="noreferrer">{l.url.split('/').pop() || 'document'}</a>
              </span>
            ))}</p>
          )}
          <p className="vb-muted">Sources: {o.sources.map((s) =>
            `${s.platform}${s.last_verified_at ? ` (verified ${s.last_verified_at.slice(0, 10)})` : ''}`).join(', ')}</p>
        </div>
      )}
    </li>
  )
}

// Header button, next to Jobs. Vista staff only: the server also refuses
// /api/bids to anyone else, so this is a visibility rule, not the gate.
export function BidSearchButton({ isAdmin, compact, onOpen }: { isAdmin: boolean; compact: boolean; onOpen: () => void }) {
  if (!isAdmin) return null
  return (
    <button type="button" className="recent-jobs-btn vb-nav-btn" onClick={onOpen}
      aria-label="Bid Search" title="Bid Search: public construction projects that may need rebar">
      <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor"
        strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="7" cy="7" r="4.6" />
        <path d="m10.4 10.4 3.4 3.4" />
      </svg>
      {!compact && 'Bid Search'}
    </button>
  )
}

export default function BidSearchPanel({ onClose }: { onClose: () => void }) {
  const [filter, setFilter] = useState<ReviewFilter>('all')
  const [county, setCounty] = useState('')
  const [sort, setSort] = useState<SortKey>('value')
  const [reload, setReload] = useState(0)
  const [data, setData] = useState<OpportunityList | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<number | null>(null)
  // Location search. `zipDraft` is what is being typed; `zip` is what has been
  // submitted, so a half-typed ZIP never fires a request (or a 422).
  const [zipDraft, setZipDraft] = useState('')
  const [zip, setZip] = useState('')
  const [radius, setRadius] = useState(60)
  const [includeUnknown, setIncludeUnknown] = useState(true)
  const [relevance, setRelevance] = useState<RelevanceFilter>('exclude_unrelated')

  useEffect(() => {
    let live = true
    listOpportunities({ review: filter, county, sort, zip,
      radiusMiles: zip ? radius : null, includeUnknownLocation: includeUnknown, relevance })
      .then((d) => { if (live) { setData(d); setError(null) } })
      .catch((e: Error) => { if (live) setError(e.message) })
    return () => { live = false }
  }, [filter, county, sort, zip, radius, includeUnknown, relevance, reload])

  const submitZip = (e: FormEvent) => {
    e.preventDefault()
    const next = zipDraft.trim()
    setZip(next)
    if (!next && sort === 'distance') setSort('value')
  }

  const review = async (o: Opportunity, status: ReviewStatus) => {
    setBusy(o.id)
    try {
      await setReview(o.id, status)
      setReload((n) => n + 1)
    } catch (e) {
      setError(`Could not save status for ${o.display_id}: ${(e as Error).message}`)
    } finally {
      setBusy(null)
    }
  }

  const groups: { key: Opportunity['ad_state']; title: string; hint: string }[] = [
    { key: 'advertised', title: 'Advertised now', hint: 'Bidding is open: contractors are pricing these now.' },
    { key: 'planned', title: 'Planned', hint: 'Caltrans 24-month look-ahead: not advertised yet; dates and quantities can change.' },
    { key: 'other', title: 'Other', hint: '' },
  ]
  const opps = data?.opportunities ?? []
  return (
    <div className="history-overlay" onClick={onClose}>
    <div className="history-modal vb-modal" role="dialog" aria-label="Bid Search" onClick={(e) => e.stopPropagation()}>
      <div className="history-head">
        <h2>Bid Search</h2>
        <button className="history-close" onClick={onClose} aria-label="Close">×</button>
      </div>
      <p className="vb-muted vb-intro">Public construction projects in Vista's territory that may need reinforcing steel.
        Quantities are agency planning estimates, not takeoffs.</p>
      <div className="vb-toolbar">
        <div className="vb-seg" role="tablist" aria-label="Review filter">
          {FILTERS.map((f) => (
            <button key={f.key} type="button" role="tab" aria-selected={filter === f.key}
              className={filter === f.key ? 'vb-on' : ''} onClick={() => setFilter(f.key)}>
              {f.label}{data ? ` (${data.counts[f.key] ?? 0})` : ''}
            </button>
          ))}
        </div>
        <label>County{' '}
          <select value={county} onChange={(e) => setCounty(e.target.value)}>
            <option value="">All counties</option>
            {(data?.counties ?? []).map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <label>Sort{' '}
          <select value={sort} onChange={(e) => setSort(e.target.value as SortKey)}>
            <option value="value">Biggest rebar job</option>
            <option value="relevance">Priority</option>
            <option value="deadline">Date</option>
            <option value="distance" disabled={!zip}>Distance{zip ? '' : ' (enter a ZIP)'}</option>
          </select>
        </label>
        <label>Scope{' '}
          <select value={relevance} onChange={(e) => setRelevance(e.target.value as RelevanceFilter)}>
            <option value="exclude_unrelated">Construction only</option>
            <option value="all">Everything found</option>
            <option value="confirmed">Rebar confirmed</option>
            <option value="likely">Rebar likely</option>
          </select>
        </label>
      </div>
      <form className="vb-toolbar vb-geo" onSubmit={submitZip}>
        <label>Within{' '}
          <select value={radius} onChange={(e) => setRadius(Number(e.target.value))}>
            {[25, 50, 60, 100, 150].map((r) => <option key={r} value={r}>{r} mi</option>)}
          </select>
        </label>
        <label>of ZIP{' '}
          <input type="text" inputMode="numeric" pattern="[0-9]{5}" maxLength={10}
            placeholder={data?.default_origin_zip || '93101'} value={zipDraft}
            onChange={(e) => setZipDraft(e.target.value)} aria-label="Search from ZIP code" />
        </label>
        <button type="submit" className="vb-apply">Apply</button>
        {zip && (
          <button type="button" className="vb-apply" onClick={() => { setZipDraft(''); setZip('')
            if (sort === 'distance') setSort('value') }}>Clear</button>
        )}
        <label className="vb-check">
          <input type="checkbox" checked={includeUnknown}
            onChange={(e) => setIncludeUnknown(e.target.checked)} />
          Include leads with no published location
          {data ? ` (${data.counts.location_unknown ?? 0})` : ''}
        </label>
      </form>
      {data?.origin && (
        <p className="vb-muted">Measured from {data.origin.label}. Distances are to a city or ZIP
          centroid, not a job site, and a lead with no published location has no distance.</p>
      )}
      {data && relevance === 'exclude_unrelated' && (data.counts.excluded ?? 0) > 0 && (
        <p className="vb-muted">{data.counts.excluded} listing{data.counts.excluded === 1 ? '' : 's'} hidden
          as not construction work — switch Scope to "Everything found" to see them.</p>
      )}
      {data && (
        <p className="vb-muted vb-collected" data-testid="vb-collected">
          {data.last_collected_at
            ? `Last collected ${data.last_collected_at.slice(0, 10)}. Refreshes about once a day: Caltrans lists and PlanetBids alert emails.`
            : 'Never collected.'}
          {sort === 'value' && ' Ranked by published rebar tonnage, then structural concrete: a size ranking, not a profit figure.'}
        </p>
      )}
      {error && <p className="vb-error" role="alert">{error}</p>}
      {!data && !error && <p className="vb-muted">Loading…</p>}
      {data && opps.length === 0 && <p className="vb-muted">No opportunities in this view.</p>}
      {groups.map((g) => {
        const rows = opps.filter((o) => o.ad_state === g.key)
        if (!rows.length) return null
        return (
          <section key={g.key} className="vb-group" aria-label={g.title}>
            <h2>{g.title} <span className="vb-muted">({rows.length})</span></h2>
            {g.hint && <p className="vb-muted">{g.hint}</p>}
            <ul className="vb-list">{rows.map((o) => <Row key={o.id} o={o} onReview={review} busy={busy === o.id} />)}</ul>
          </section>
        )
      })}
    </div>
    </div>
  )
}
