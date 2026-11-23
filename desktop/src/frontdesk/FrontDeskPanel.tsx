// AI Front Desk (admin only): a customer email or pasted order becomes an
// order DRAFT; missing or doubtful details are flagged; an admin reviews and
// corrects it. This screen never replies to a customer and never submits an
// order to Pinnacle (the server has no such route for it to call).
import { Fragment, useCallback, useEffect, useRef, useState } from 'react'
import HomeIcon from '../components/HomeIcon'
import type { Draft, Item, Order, OrderSummary, SourceKind } from './frontdeskApi'
import { editOrder, getOrder, intakeEml, intakeText, listOrders, markupEnabled } from './frontdeskApi'
import SourcesPane from './SourcesPane'
import AiReadPanel from './AiReadPanel'
import PdfViewer from './PdfViewer'
import MarkupView from './markup/MarkupView'
import { MARKUP_BUNDLE_URL, markupBundleUsable } from './markup/config'
import { guardLeave } from './markup/leaveGuard'
import type { DocRef } from './docRef'
import './frontdesk.css'

const KINDS: { key: SourceKind; label: string }[] = [
  { key: 'email', label: 'Email text' },
  { key: 'message', label: 'Text message' },
  { key: 'phone_transcript', label: 'Phone call notes' },
]
const STATUS_LABEL: Record<string, string> = {
  received: 'Received', extracted: 'Extracted', needs_review: 'Needs review',
  approved: 'Approved', ready_for_entry: 'Ready for entry', rejected: 'Rejected',
}

function errText(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

/** Whether to offer Mark up: false when the server says Markup is off or the check fails (no error text). */
async function probeMarkup(): Promise<boolean> {
  try {
    return (await markupEnabled()) === true
  } catch (e) {
    console.warn('Front Desk: the Markup check failed, so Mark up stays hidden.', e)
    return false
  }
}

function orderTitle(o: Order): string {
  const d = o.draft
  return d.customer.name || d.source.subject || d.contact.email || o.order_id
}

// ── field editing ─────────────────────────────────────────────────────────────
type Section = 'customer' | 'contact' | 'project' | 'fulfillment'
const FIELDS: { section: Section; key: string; label: string }[] = [
  { section: 'customer', key: 'name', label: 'Customer' },
  { section: 'customer', key: 'account_number', label: 'Account #' },
  { section: 'contact', key: 'name', label: 'Contact' },
  { section: 'contact', key: 'phone', label: 'Phone' },
  { section: 'contact', key: 'email', label: 'Email' },
  { section: 'project', key: 'job_name', label: 'Job' },
  { section: 'project', key: 'job_number', label: 'Job #' },
  { section: 'project', key: 'po_number', label: 'PO #' },
  { section: 'fulfillment', key: 'requested_date', label: 'Date (YYYY-MM-DD)' },
  { section: 'fulfillment', key: 'time_window', label: 'Time window' },
  { section: 'fulfillment', key: 'address', label: 'Delivery address' },
  { section: 'fulfillment', key: 'site_contact', label: 'Site contact' },
]
const ITEM_COLS: { key: keyof Item; label: string; num?: boolean }[] = [
  { key: 'quantity', label: 'Qty', num: true }, { key: 'bar_size', label: 'Size' },
  { key: 'grade', label: 'Grade' }, { key: 'length_in', label: 'Length (in)', num: true },
  { key: 'shape_code', label: 'Shape' }, { key: 'mark', label: 'Mark' },
  { key: 'notes', label: 'Notes' },
]

/** "A=12, B=48" (inches) -> {A: 12, B: 48}; null if any part does not read
 *  or a letter repeats (the second value would silently replace the first). */
export function parseBendDims(text: string): Record<string, number> | null {
  const out: Record<string, number> = {}
  const parts = text.split(/[,;]+/).map((p) => p.trim()).filter(Boolean)
  for (const p of parts) {
    const m = /^([A-Za-z])\s*=\s*(\d+(?:\.\d+)?)$/.exec(p)
    if (!m) return null
    const k = m[1].toUpperCase()
    if (k in out) return null
    out[k] = Number(m[2])
  }
  return out
}

function dimsText(d: Record<string, number>): string {
  return Object.entries(d).map(([k, v]) => `${k}=${v}`).join(', ')
}

function blankItem(n: number): Item {
  return { line_no: n, quantity: null, bar_size: null, grade: null, length_in: null,
    length_text: null, straight: null, shape_code: null, bend_dims_in: {}, mark: null,
    notes: null, raw_text: null }
}

function ReviewPane({ order, onSaved, markup }: { order: Order; onSaved: (o: Order) => void; markup: boolean }) {
  // The open document remembers its draft, so picking another draft closes it.
  const [docFor, setDocFor] = useState<{ oid: string; doc: DocRef } | null>(null)
  const doc = docFor && docFor.oid === order.order_id ? docFor.doc : null
  const setDoc = (d: DocRef | null) => setDocFor(d ? { oid: order.order_id, doc: d } : null)
  // The attachment open in Markup, over the whole workspace; it remembers its draft the same way.
  const [markupFor, setMarkupFor] = useState<{ oid: string; doc: DocRef } | null>(null)
  const marking = markupFor && markupFor.oid === order.order_id ? markupFor.doc : null
  // Swapping one open Markup for another goes through the same unsaved check as leaving.
  const onMarkup = markup
    ? (d: DocRef) => guardLeave(() => setMarkupFor({ oid: order.order_id, doc: d }))
    : undefined
  const [draft, setDraft] = useState<Draft>(order.draft)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // bend dims are typed as text; a row whose text does not read blocks saving
  const [dimsDraft, setDimsDraft] = useState<Record<number, string>>({})
  const badDims = Object.entries(dimsDraft).filter(([, t]) => parseBendDims(t) === null).map(([i]) => Number(i))
  // Start over when a DIFFERENT order object arrives (another draft, a save, a
  // reload). Not on mount: the state above already starts from this order, and
  // a reset landing a moment after mount would wipe an edit made in between.
  const shown = useRef(order)
  useEffect(() => {
    if (shown.current === order) return
    shown.current = order
    setDraft(order.draft); setReason(''); setError(null); setDimsDraft({})
  }, [order])

  const errors = order.issues.filter((i) => i.severity === 'error')
  // Page readings are shown in full in the AI reading panel, not repeated as flags.
  const reviews = order.issues.filter((i) => i.severity === 'review' && i.code !== 'attachment_reading')
  const changed = JSON.stringify(draft) !== JSON.stringify(order.draft)

  function setField(section: Section, key: string, value: string) {
    setDraft((d) => ({ ...d, [section]: { ...d[section], [key]: value === '' ? null : value } }))
  }
  function setMethod(value: string) {
    setDraft((d) => ({ ...d, fulfillment: { ...d.fulfillment,
      method: value === '' ? null : (value as 'delivery' | 'pickup') } }))
  }
  function setType(v: '' | 'rfq' | 'order') {
    setDraft((d) => {
      const n = { ...d }
      // "not clear" on an older draft that never had the field: leave it absent (no change)
      if (v === '' && order.draft.request_type === undefined) delete n.request_type
      else n.request_type = v === '' ? null : v
      return n
    })
  }
  function setStraight(idx: number, value: string) {
    setDraft((d) => ({ ...d, items: d.items.map((it, i) => i !== idx ? it
      : { ...it, straight: value === '' ? null : value === 'straight' }) }))
  }
  function setDims(idx: number, text: string) {
    setDimsDraft((m) => ({ ...m, [idx]: text }))
    const parsed = parseBendDims(text)
    if (parsed !== null) {
      setDraft((d) => ({ ...d, items: d.items.map((it, i) => i !== idx ? it : { ...it, bend_dims_in: parsed }) }))
    }
  }
  function setItem(idx: number, key: keyof Item, raw: string, num?: boolean) {
    setDraft((d) => {
      const items = d.items.map((it, i) => {
        if (i !== idx) return it
        let v: string | number | null = raw === '' ? null : raw
        if (num && v !== null) {
          const n = Number(v)
          v = Number.isFinite(n) ? (key === 'quantity' ? Math.round(n) : n) : it[key] as number | null
        }
        return { ...it, [key]: v }
      })
      return { ...d, items }
    })
  }

  async function save() {
    setBusy(true); setError(null)
    try {
      const changes: Record<string, unknown> = {}
      for (const s of ['customer', 'contact', 'project', 'fulfillment'] as const) {
        if (JSON.stringify(draft[s]) !== JSON.stringify(order.draft[s])) changes[s] = draft[s]
      }
      if (JSON.stringify(draft.items) !== JSON.stringify(order.draft.items)) changes.items = draft.items
      if (draft.special_instructions !== order.draft.special_instructions) {
        changes.special_instructions = draft.special_instructions
      }
      if ((draft.request_type ?? null) !== (order.draft.request_type ?? null)) {
        changes.request_type = draft.request_type ?? null
      }
      onSaved(await editOrder(order.order_id, order.version, changes, reason))
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }

  const group = (sections: Section[], title: string) => (
    <fieldset className="fd-card fd-fields">
      <legend>{title}</legend>
      {FIELDS.filter((f) => sections.includes(f.section)).map((f) => (
        <label key={`${f.section}.${f.key}`}>
          <span>{f.label}</span>
          <input value={((draft[f.section] as unknown as Record<string, string | null>)[f.key]) ?? ''}
            onChange={(e) => setField(f.section, f.key, e.target.value)} />
        </label>
      ))}
      {sections.includes('fulfillment') && (
        <label>
          <span>Delivery / pickup</span>
          <select value={draft.fulfillment.method ?? ''} onChange={(e) => setMethod(e.target.value)}>
            <option value="">Not stated</option>
            <option value="delivery">Delivery</option>
            <option value="pickup">Pickup</option>
          </select>
        </label>
      )}
    </fieldset>
  )

  // Two grid columns of the workspace: the draft being reviewed, and the
  // email exactly as received (read-only). display: contents keeps both
  // inside one testable element.
  return (
    <div className="fd-review" data-testid="fd-review">
      <section className="fd-draft" aria-label="Order draft">
        <header className="fd-review-head">
          <div className="fd-review-title">
            <h3>{orderTitle(order)}</h3>
            <span className={`fd-status fd-st-${order.status}`}>{STATUS_LABEL[order.status] ?? order.status}</span>
            <label className="fd-type">
              <span>Type</span>
              <select aria-label="Request type" value={draft.request_type ?? ''}
                onChange={(e) => setType(e.target.value as '' | 'rfq' | 'order')}>
                <option value="">Not clear yet</option>
                <option value="rfq">RFQ (quote request)</option>
                <option value="order">Order</option>
              </select>
            </label>
          </div>
          <div className="fd-save">
            <input placeholder="Why (goes in the audit log)" value={reason} onChange={(e) => setReason(e.target.value)} />
            <button type="button" className="fd-primary" disabled={!changed || busy || badDims.length > 0} onClick={save}>
              {busy ? 'Saving…' : 'Save corrections'}
            </button>
          </div>
          {error && <p className="fd-error" role="alert">{error}</p>}
        </header>

        <AiReadPanel key={order.order_id} order={order} onView={setDoc}
          onChanged={() => { getOrder(order.order_id).then(onSaved).catch((e) => setError(errText(e))) }} />

        <section className="fd-card fd-flags" aria-label="Flags">
          <h4>{errors.length + reviews.length === 0 ? 'Nothing flagged'
            : `${errors.length} missing · ${reviews.length} to check`}</h4>
          {errors.length === 0 && reviews.length === 0 && <p className="fd-ok">No missing information flagged.</p>}
          {errors.map((i) => (
            <p key={`${i.code}-${i.field}`} className="fd-flag fd-flag-error"><b>Missing / wrong:</b> {i.message}</p>
          ))}
          {reviews.map((i, n) => (
            <p key={`${i.code}-${i.field}-${n}`} className="fd-flag fd-flag-review"><b>Check:</b> {i.message}</p>
          ))}
        </section>

        <div className="fd-field-groups">
          {group(['customer', 'contact'], 'Customer & contact')}
          {group(['project'], 'Job')}
          {group(['fulfillment'], 'Delivery')}
        </div>

        <section className="fd-card fd-items-card">
          <h4>Items <span className="fd-count">{draft.items.length}</span></h4>
          <div className="fd-items-scroll">
            <table className="fd-items">
              <thead><tr><th>#</th>{ITEM_COLS.slice(0, 4).map((c) => <th key={c.key}>{c.label}</th>)}
                <th>Bend</th>{ITEM_COLS.slice(4).map((c) => <th key={c.key}>{c.label}</th>)}
                <th>Bend dims (in)</th><th>As written</th></tr></thead>
              <tbody>
                {draft.items.length === 0 && (
                  <tr><td colSpan={ITEM_COLS.length + 4} className="fd-empty">No items read. Add the lines from the order below.</td></tr>
                )}
                {draft.items.map((it, idx) => (
                  <tr key={idx}>
                    <td>{it.line_no}</td>
                    {ITEM_COLS.map((c, ci) => (
                      <Fragment key={c.key}>
                        {ci === 4 && (
                          <td className="fd-col-bend">
                            <select aria-label={`Bend line ${it.line_no}`}
                              value={it.straight === null ? '' : it.straight ? 'straight' : 'bent'}
                              onChange={(e) => setStraight(idx, e.target.value)}>
                              <option value="">Not stated</option>
                              <option value="straight">Straight</option>
                              <option value="bent">Bent</option>
                            </select>
                          </td>
                        )}
                        <td className={`fd-col-${c.key}`}>
                          <input aria-label={`${c.label} line ${it.line_no}`}
                            value={(it[c.key] as string | number | null) ?? ''}
                            onChange={(e) => setItem(idx, c.key, e.target.value, c.num)} />
                        </td>
                      </Fragment>
                    ))}
                    <td className="fd-col-dims">
                      {(() => {
                        // Straight bars have no bend geometry: no example text and
                        // nothing to type. Values a straight bar already carries stay
                        // visible and editable (never dropped) and are marked.
                        const text = dimsDraft[idx] ?? dimsText(it.bend_dims_in)
                        const straight = it.straight === true
                        const conflict = straight && text.trim() !== ''
                        return (
                          <input aria-label={`Bend dims line ${it.line_no}`}
                            placeholder={straight ? 'n/a (straight)' : 'e.g. A=12, B=48'}
                            disabled={straight && !conflict}
                            title={conflict ? 'Straight bars have no bend dimensions: clear these or mark the bar bent.' : undefined}
                            className={badDims.includes(idx) || conflict ? 'fd-invalid' : ''}
                            aria-invalid={badDims.includes(idx) || conflict}
                            value={text}
                            onChange={(e) => setDims(idx, e.target.value)} />
                        )
                      })()}
                    </td>
                    <td className="fd-raw">{it.raw_text ?? ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <button type="button" className="fd-link"
            onClick={() => setDraft((d) => ({ ...d, items: [...d.items, blankItem(d.items.length + 1)] }))}>
            + Add line
          </button>
        </section>

        <label className="fd-card fd-wide">
          <span>Special instructions</span>
          <textarea rows={2} value={draft.special_instructions ?? ''}
            onChange={(e) => setDraft((d) => ({ ...d, special_instructions: e.target.value || null }))} />
        </label>
      </section>

      <SourcesPane key={order.order_id} order={order} onView={setDoc} onMarkup={onMarkup} markupOpen={marking !== null} />
      {/* The viewer steps aside while Markup is open (one PDF view, one Esc) and comes back after. */}
      {doc && !marking && <PdfViewer orderId={order.order_id} doc={doc} onClose={() => setDoc(null)} onMarkup={onMarkup} />}
      {marking && (
        <MarkupView key={`${order.order_id}:${marking.index}`} orderId={order.order_id} index={marking.index}
          filename={marking.filename} onClose={() => setMarkupFor(null)} />
      )}
    </div>
  )
}

// ── intake + list ─────────────────────────────────────────────────────────────
export default function FrontDeskPanel({ onClose, onHome, embedded = false }: { onClose: () => void; onHome?: () => void; embedded?: boolean }) {
  const [adding, setAdding] = useState(false)
  const [orders, setOrders] = useState<OrderSummary[]>([])
  const [selected, setSelected] = useState<Order | null>(null)
  const [kind, setKind] = useState<SourceKind>('email')
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Mark up shows only when the bundle address is safe to frame and the server
  // has Markup on. One probe per panel (the promise is kept, so a StrictMode
  // re-run of the effect reuses it).
  const [markupOn, setMarkupOn] = useState(false)
  const markupProbe = useRef<Promise<boolean> | null>(null)
  useEffect(() => {
    if (!markupBundleUsable(MARKUP_BUNDLE_URL)) return
    let live = true
    markupProbe.current ??= probeMarkup()
    void markupProbe.current.then((on) => { if (live) setMarkupOn(on) })
    return () => { live = false }
  }, [])

  const refresh = useCallback(async () => {
    try { setOrders(await listOrders()); setError(null) } catch (e) { setError(errText(e)) }
  }, [])
  useEffect(() => { void refresh() }, [refresh])

  async function run(fn: () => Promise<Order>) {
    setBusy(true); setError(null)
    try {
      const o = await fn()
      setSelected(o); setText('')
      await refresh()
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={'fd-workspace' + (embedded ? ' is-embedded' : '')} role={embedded ? 'region' : 'dialog'} aria-label="Front Desk">
      {/* Embedded, the app's own top bar stays above: it already carries the
          mark, the Front Desk tab and the way to every other tool. */}
      <header className="fd-head">
        {!embedded && (
          <button type="button" className="logo fd-logo" onClick={onHome ?? onClose}
            aria-label="CNSTRUCT: back to Standards" title="Back to Standards"><HomeIcon />CNSTRUCT</button>
        )}
        {!embedded && <h2>Front Desk</h2>}
        <span className="fd-head-note">Admin · order drafts only · nothing is sent to customers or Pinnacle</span>
        {!embedded && <button type="button" className="fd-close" onClick={onClose} aria-label="Close">Close</button>}
      </header>
      <div className="fd-body">
        <aside className="fd-side" aria-label="Inbox">
          {orders.length > 0 && !adding && (
            <button type="button" className="fd-new" onClick={() => setAdding(true)}>+ New draft from pasted text or .eml</button>
          )}
          <div className="fd-intake" hidden={orders.length > 0 && !adding}>
            <h4>New order</h4>
            <select value={kind} onChange={(e) => setKind(e.target.value as SourceKind)} aria-label="Source">
              {KINDS.map((k) => <option key={k.key} value={k.key}>{k.label}</option>)}
            </select>
            <textarea rows={5} placeholder="Paste the customer's order here" value={text}
              onChange={(e) => setText(e.target.value)} aria-label="Order text" />
            <div className="fd-intake-actions">
              <button type="button" className="fd-primary" disabled={busy || !text.trim()}
                onClick={() => run(() => intakeText(kind, text))}>Create draft</button>
              <label className="fd-file">
                Upload .eml
                <input type="file" accept=".eml,message/rfc822" hidden disabled={busy}
                  onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void run(() => intakeEml(f)) }} />
              </label>
            </div>
            {error && <p className="fd-error" role="alert">{error}</p>}
          </div>
          <h4 className="fd-list-head">Drafts <span className="fd-count">{orders.length}</span></h4>
          <ul className="fd-list">
            {orders.length === 0 && <li className="fd-empty">No drafts yet.</li>}
            {orders.map((o) => (
              <li key={o.order_id}>
                <button type="button" className={selected?.order_id === o.order_id ? 'fd-on' : ''}
                  onClick={() => guardLeave(() => { getOrder(o.order_id).then(setSelected).catch((e) => setError(errText(e))) })}>
                  <span className={`fd-li-title${o.customer || o.job ? '' : ' fd-li-unnamed'}`}>
                    {o.customer || o.job || 'Customer not read yet'}
                  </span>
                  <span className="fd-li-meta">
                    {STATUS_LABEL[o.status] ?? o.status}
                    {o.errors > 0 ? ` · ${o.errors} missing` : ''}
                    {o.reviews > 0 ? ` · ${o.reviews} to check` : ''} · {o.items} line{o.items === 1 ? '' : 's'}
                    {' · '}{o.updated_at.slice(0, 10)}
                    {o.customer || o.job ? '' : ` · ${o.order_id.slice(-6)}`}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </aside>
        {selected
          ? <ReviewPane order={selected} markup={markupOn} onSaved={(o) => { setSelected(o); void refresh() }} />
          : <p className="fd-empty fd-placeholder">Paste an order or upload a saved email (.eml) to create a draft, or pick one from the list.</p>}
      </div>
    </div>
  )
}
