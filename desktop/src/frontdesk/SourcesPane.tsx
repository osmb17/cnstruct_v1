// Source & Communication History for one order: every original customer
// communication (read-only, exactly as supplied) and the review history.
// Adding a source never changes the draft: the reviewer reads it and saves
// corrections (with a reason) if the order changed.
import { useEffect, useState } from 'react'
import { addSourceFile, addSourceText, downloadAttachment, getAudit, getMarkedCopies, listProTakeoffs, listSources } from './frontdeskApi'
import type { AuditEvent, MarkedCopies, NewSource, Order, ProLink, SourceRecord } from './frontdeskApi'
import { ProTakeoffAction } from './ProTakeoff'
import { PRO_BUSY } from './proTakeoffLinks'
import { isPdf, type DocRef } from './docRef'

const CHANNEL_LABEL: Record<string, string> = {
  email: 'Email', phone: 'Phone call', text: 'Text message', document: 'Document / drawing',
  other: 'Other', form: 'CNSTRUCT form',
}
const READ_LABEL: Record<string, string> = { read: 'read', not_read: 'NOT READ: open it', unsupported: 'not readable: open it' }
const ACTION_LABEL: Record<string, string> = {
  received: 'Received', extracted: 'Fields read automatically', validated: 'Checked',
  edited: 'Corrected', approved: 'Approved', rejected: 'Rejected', ready_for_entry: 'Marked ready for entry',
  source_added: 'Source added',
  pro_takeoff_requested: 'Sent to Takeoff', pro_takeoff_linked: 'Linked to Takeoff job (SHA-256 verified)',
  pro_takeoff_failed: 'Takeoff not linked',
}

/** Choices in the add form: text channels paste, file channels upload. */
const ADD_KINDS = [
  { key: 'phone', label: 'Phone call transcript or notes', channel: 'phone', file: false },
  { key: 'text', label: 'Text message', channel: 'text', file: false },
  { key: 'email-text', label: 'Email (paste the text)', channel: 'email', file: false },
  { key: 'email-file', label: 'Email file (.eml)', channel: 'email', file: true },
  { key: 'document', label: 'RFQ document or drawing (file)', channel: 'document', file: true },
  { key: 'other', label: 'Other', channel: 'other', file: false },
] as const

function errText(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

/** "2026-11-13T08:05:00-08:00" -> "2026-11-13 08:05 (-08:00)"; free text as typed. */
function fmtWhen(v: string): string {
  const m = /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})(?::\d{2}(?:\.\d+)?)?([+-]\d{2}:\d{2}|Z)?$/.exec(v)
  return m ? `${m[1]} ${m[2]}${m[3] ? ` (${m[3] === 'Z' ? 'UTC' : m[3]})` : ''}` : v
}

function when(s: SourceRecord): string {
  if (s.occurred_at) return (s.first && s.channel === 'email' ? 'sent ' : '') + fmtWhen(s.occurred_at)
  return `added ${s.added_at.slice(0, 16).replace('T', ' ')}`
}

export function KindBadge({ s }: { s: Pick<SourceRecord, 'content_kind' | 'summary_by'> }) {
  if (s.content_kind === 'verbatim') return <span className="fd-kind fd-kind-verbatim">Verbatim</span>
  if (s.content_kind === 'summary') {
    return <span className="fd-kind fd-kind-summary" title="Not the customer's exact words">
      Summary by {s.summary_by}
    </span>
  }
  return <span className="fd-kind fd-kind-unknown" title="Pasted at intake without saying whether it is word for word">
    Not stated if verbatim
  </span>
}

function AddSource({ orderId, onAdded }: { orderId: string; onAdded: (s: SourceRecord) => void }) {
  const [kindKey, setKindKey] = useState<string>('phone')
  const [content, setContent] = useState<'' | 'verbatim' | 'summary'>('')
  const [summaryBy, setSummaryBy] = useState('')
  const [occurred, setOccurred] = useState('')
  const [participants, setParticipants] = useState('')
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const kind = ADD_KINDS.find((k) => k.key === kindKey) ?? ADD_KINDS[0]
  const isEml = kind.key === 'email-file'
  // An .eml is the email itself: verbatim, with its own date and people.
  const effContent = isEml ? 'verbatim' : content
  const ready = !busy && effContent !== '' && (effContent !== 'summary' || summaryBy.trim() !== '')
    && (kind.file ? file !== null : body.trim() !== '')

  async function submit() {
    setBusy(true); setError(null)
    const meta: NewSource = {
      channel: kind.channel, content_kind: effContent as 'verbatim' | 'summary',
      summary_by: effContent === 'summary' ? summaryBy.trim() : null,
      occurred_at: occurred.trim() || null, participants: participants.trim() || null,
      subject: subject.trim() || null, body,
    }
    try {
      onAdded(kind.file && file ? await addSourceFile(orderId, file, meta) : await addSourceText(orderId, meta))
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fd-add-source" aria-label="Add a source">
      <label><span>What is it?</span>
        <select aria-label="Source type" value={kindKey} onChange={(e) => { setKindKey(e.target.value); setFile(null) }}>
          {ADD_KINDS.map((k) => <option key={k.key} value={k.key}>{k.label}</option>)}
        </select>
      </label>
      {!isEml && (
        <fieldset className="fd-kind-pick">
          <legend>Is this the customer's exact words?</legend>
          <label><input type="radio" name="fd-content" checked={content === 'verbatim'}
            onChange={() => setContent('verbatim')} /> Yes, verbatim (word for word)</label>
          <label><input type="radio" name="fd-content" checked={content === 'summary'}
            onChange={() => setContent('summary')} /> No, a summary or notes</label>
          {content === 'summary' && (
            <input aria-label="Summary written by" placeholder="Written by (e.g. Dane's notes, phone system AI)"
              value={summaryBy} onChange={(e) => setSummaryBy(e.target.value)} />
          )}
        </fieldset>
      )}
      {!isEml && (
        <div className="fd-add-meta">
          <input aria-label="When" placeholder="When (as stated, e.g. 2026-11-12 10:15)" value={occurred}
            onChange={(e) => setOccurred(e.target.value)} />
          <input aria-label="Participants" placeholder="Who (e.g. Jo at Example Builders; Dane)"
            value={participants} onChange={(e) => setParticipants(e.target.value)} />
          {kind.channel === 'email' && (
            <input aria-label="Subject" placeholder="Subject" value={subject} onChange={(e) => setSubject(e.target.value)} />
          )}
        </div>
      )}
      {kind.file ? (
        <input aria-label="Source file" type="file" accept={isEml ? '.eml,message/rfc822' : undefined}
          onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
      ) : (
        <textarea aria-label="Source text" rows={6} placeholder="Paste it exactly as you have it"
          value={body} onChange={(e) => setBody(e.target.value)} />
      )}
      {kind.file && !isEml && (
        <textarea aria-label="Source note" rows={2} placeholder="Optional note (what this file is)"
          value={body} onChange={(e) => setBody(e.target.value)} />
      )}
      <p className="fd-hint">Kept read-only as given. The order fields do not change: correct them yourself if needed.</p>
      <button type="button" className="fd-primary" disabled={!ready} onClick={submit}>
        {busy ? 'Adding…' : 'Add to this order'}
      </button>
      {error && <p className="fd-error" role="alert">{error}</p>}
    </div>
  )
}

function History({ events }: { events: AuditEvent[] }) {
  if (events.length === 0) return <p className="fd-empty">No history yet.</p>
  return (
    <ol className="fd-history" aria-label="Review history">
      {events.map((e) => {
        const d = e.details as { reason?: string; changes?: { field: string }[]; channel?: string;
          content_kind?: string; note?: string; pro_job_id?: string | null; failure?: string }
        return (
          <li key={e.seq}>
            <span className="fd-h-at">{e.at.slice(0, 16).replace('T', ' ')}</span>{' '}
            <b>{ACTION_LABEL[e.action] ?? e.action}</b>{' '}
            <span className="fd-h-actor">by {e.actor_label ?? 'Staff user'}</span>
            {e.action === 'source_added' && d.channel && (
              <span> · {CHANNEL_LABEL[d.channel] ?? d.channel} ({d.content_kind})</span>
            )}
            {d.changes && d.changes.length > 0 && (
              <div className="fd-h-fields">Changed: {d.changes.map((c) => c.field).join(', ')}</div>
            )}
            {e.action.startsWith('pro_takeoff') && d.pro_job_id && <span> · Takeoff job {d.pro_job_id}</span>}
            {e.action === 'pro_takeoff_failed' && d.failure && <div className="fd-h-reason">{d.failure}</div>}
            {d.reason && <div className="fd-h-reason">“{d.reason}”</div>}
            {d.note && <div className="fd-h-reason">“{d.note}”</div>}
          </li>
        )
      })}
    </ol>
  )
}

export default function SourcesPane({ order, onView, onMarkup, markupOpen = false }: {
  order: Order
  onView?: (d: DocRef) => void
  /** Given only while Markup is on: "Mark up" next to View on PDF rows. */
  onMarkup?: (d: DocRef) => void
  /** The Markup view is open over this order; when it closes the marked copies are read again. */
  markupOpen?: boolean
}) {
  const [sources, setSources] = useState<SourceRecord[]>([])
  const [events, setEvents] = useState<AuditEvent[]>([])
  const [selected, setSelected] = useState<string>('first')
  const [adding, setAdding] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [links, setLinks] = useState<ProLink[]>([])
  const [linkTick, setLinkTick] = useState(0)
  // Each shown PDF's marked copies (Markup on only), for Send to Takeoff's choice.
  const [marked, setMarked] = useState<Record<number, MarkedCopies>>({})
  const oid = order.order_id
  const markupOn = onMarkup !== undefined
  // Markup's header can send to Takeoff too: when it closes, read the links (and their audit) again.
  const [wasMarkupOpen, setWasMarkupOpen] = useState(markupOpen)
  if (wasMarkupOpen !== markupOpen) {
    setWasMarkupOpen(markupOpen)
    if (!markupOpen) setLinkTick((n) => n + 1)
  }

  async function reload(select?: string) {
    try {
      const [s, a] = await Promise.all([listSources(oid), getAudit(oid)])
      setSources(s); setEvents(a)
      if (select) setSelected(select)
    } catch (e) {
      setError(errText(e))
    }
  }
  // The parent keys this pane by order id, so a new order starts fresh at its
  // first message; a saved correction (new version) refreshes the history.
  useEffect(() => {
    let live = true
    Promise.all([listSources(oid), getAudit(oid)])
      .then(([s, a]) => { if (live) { setSources(s); setEvents(a) } })
      .catch((e) => { if (live) setError(errText(e)) })
    return () => { live = false }
  }, [oid, order.version])

  // Linked PRO jobs and their live status; re-read while a job is still
  // rendering, and after every send (and its audit entries).
  useEffect(() => {
    let live = true
    listProTakeoffs(oid)
      .then((l) => { if (live) setLinks(l) })
      .catch((e) => { if (live) setError(errText(e)) })
    if (linkTick > 0) getAudit(oid).then((a) => { if (live) setEvents(a) }).catch(() => {})
    return () => { live = false }
  }, [oid, linkTick])
  const moving = links.some((l) => l.status === 'pending' || (l.pro && PRO_BUSY.has(l.pro.status)))
  useEffect(() => {
    if (!moving) return
    const t = setTimeout(() => setLinkTick((n) => n + 1), 5000)
    return () => clearTimeout(t)
  }, [moving, links])
  const cur = sources.find((s) => s.source_id === selected)
  const firstAtts = order.draft.source.attachments
  const shownPdfs = (cur ? (cur.first ? firstAtts : cur.attachments) : []).filter(isPdf).map((a) => a.index).join(',')
  // Read when a source's PDFs are shown and again when Markup closes (its saves add versions).
  // A failed read keeps what was read before: versions are never removed, and the original stays the default.
  useEffect(() => {
    if (!markupOn || markupOpen || shownPdfs === '') return
    let live = true
    for (const index of shownPdfs.split(',').map(Number)) {
      getMarkedCopies(oid, index)
        .then((m) => { if (live) setMarked((prev) => ({ ...prev, [index]: m })) })
        .catch((e: unknown) => {
          if (live) console.warn('Front Desk: could not read the marked copies, so Send to Takeoff offers the original only.', e)
        })
    }
    return () => { live = false }
  }, [oid, markupOn, markupOpen, shownPdfs])
  const proAction = (a: { index: number; filename: string | null; content_type: string | null }) => (
    <ProTakeoffAction orderId={oid} att={a} links={links} marked={markupOn ? marked[a.index] ?? null : null}
      onChanged={() => setLinkTick((n) => n + 1)} />
  )
  const markupAction = (a: { index: number; filename: string | null; content_type: string | null }, name: string) =>
    onMarkup && isPdf(a) ? (
      <button type="button" className="fd-view" aria-label={`Mark up ${name}`}
        onClick={() => onMarkup({ index: a.index, filename: a.filename })}>Mark up</button>
    ) : null

  return (
    <aside className="fd-original" aria-label="Sources and history">
      <h4>Sources &amp; history <span className="fd-ro">originals are read-only</span></h4>
      <div className="fd-src-tabs" role="tablist" aria-label="Sources">
        {sources.map((s, i) => (
          <button key={s.source_id} type="button" role="tab" aria-selected={selected === s.source_id && !adding}
            className={selected === s.source_id && !adding ? 'fd-on' : ''}
            onClick={() => { setSelected(s.source_id); setAdding(false) }}>
            {i + 1}. {CHANNEL_LABEL[s.channel] ?? s.channel}
            {s.content_kind === 'summary' && <span className="fd-tab-sum"> · summary</span>}
          </button>
        ))}
        <button type="button" role="tab" aria-selected={selected === 'history' && !adding}
          className={selected === 'history' && !adding ? 'fd-on' : ''}
          onClick={() => { setSelected('history'); setAdding(false) }}>History</button>
        <button type="button" className="fd-link fd-add-btn" onClick={() => setAdding(true)}>+ Add source</button>
      </div>
      {error && <p className="fd-error" role="alert">{error}</p>}
      {adding ? (
        <AddSource orderId={oid} onAdded={(s) => { setAdding(false); void reload(s.source_id) }} />
      ) : selected === 'history' ? (
        <History events={events} />
      ) : cur ? (
        <div className="fd-src" data-testid="fd-source">
          <div className="fd-src-meta">
            <b>{CHANNEL_LABEL[cur.channel] ?? cur.channel}</b> · {when(cur)} <KindBadge s={cur} />
            {cur.participants && <div className="fd-src-who">{cur.participants}</div>}
          </div>
          {cur.content_kind === 'summary' && (
            <p className="fd-src-warn">This is a summary, not the customer's exact words. Check anything important with the customer.</p>
          )}
          {cur.subject && <p className="fd-subject">{cur.subject}</p>}
          {(cur.first ? firstAtts.length > 0 : cur.attachments.length > 0) && (
            <ul className="fd-atts">
              {cur.first
                ? firstAtts.map((a) => (
                  <li key={a.index} className={a.read_status === 'read' ? 'fd-att-read' : 'fd-att-unread'}>
                    <button type="button" className="fd-link" onClick={() => { downloadAttachment(oid, a).catch((e) => setError(errText(e))) }}>
                      {a.filename ?? `attachment ${a.index}`}
                    </button>
                    {onView && isPdf(a) && (
                      <button type="button" className="fd-view" aria-label={`View ${a.filename ?? `attachment ${a.index}`}`}
                        onClick={() => onView({ index: a.index, filename: a.filename })}>View</button>
                    )}
                    {markupAction(a, a.filename ?? `attachment ${a.index}`)}
                    <span className={a.read_status === 'read' ? 'fd-read' : 'fd-unread'}>
                      {' '}{a.read_status ? READ_LABEL[a.read_status] : ''}{a.read_note ? ` (${a.read_note})` : ''}
                    </span>
                    {proAction(a)}
                  </li>))
                : cur.attachments.map((a) => (
                  <li key={a.index} className="fd-att-unread">
                    <button type="button" className="fd-link" onClick={() => { downloadAttachment(oid, a).catch((e) => setError(errText(e))) }}>
                      {a.filename ?? `file ${a.index}`}
                    </button>
                    {onView && isPdf(a) && (
                      <button type="button" className="fd-view" aria-label={`View ${a.filename ?? `file ${a.index}`}`}
                        onClick={() => onView({ index: a.index, filename: a.filename })}>View</button>
                    )}
                    {markupAction(a, a.filename ?? `file ${a.index}`)}
                    <span className="fd-unread"> not read automatically: open it</span>
                    {proAction(a)}
                  </li>))}
            </ul>
          )}
          {cur.body && <pre className="fd-raw-text">{cur.body}</pre>}
        </div>
      ) : null}
    </aside>
  )
}
