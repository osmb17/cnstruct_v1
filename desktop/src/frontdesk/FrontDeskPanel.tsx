// AI Front Desk (admin only): a customer email or pasted order becomes an
// order DRAFT; missing or doubtful details are flagged; an admin reviews and
// corrects it. This screen never replies to a customer and never submits an
// order to Pinnacle (the server has no such route for it to call).
import { useCallback, useEffect, useState } from 'react'
import type { Draft, Item, Order, OrderSummary, SourceKind } from './frontdeskApi'
import { downloadAttachment, editOrder, getOrder, intakeEml, intakeText, listOrders } from './frontdeskApi'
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
const READ_LABEL = { read: 'read', not_read: 'NOT READ', unsupported: 'NOT READ' }

function errText(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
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

function blankItem(n: number): Item {
  return { line_no: n, quantity: null, bar_size: null, grade: null, length_in: null,
    length_text: null, straight: null, shape_code: null, bend_dims_in: {}, mark: null,
    notes: null, raw_text: null }
}

function ReviewPane({ order, onSaved }: { order: Order; onSaved: (o: Order) => void }) {
  const [draft, setDraft] = useState<Draft>(order.draft)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { setDraft(order.draft); setReason(''); setError(null) }, [order])

  const errors = order.issues.filter((i) => i.severity === 'error')
  const reviews = order.issues.filter((i) => i.severity === 'review')
  const changed = JSON.stringify(draft) !== JSON.stringify(order.draft)

  function setField(section: Section, key: string, value: string) {
    setDraft((d) => ({ ...d, [section]: { ...d[section], [key]: value === '' ? null : value } }))
  }
  function setMethod(value: string) {
    setDraft((d) => ({ ...d, fulfillment: { ...d.fulfillment,
      method: value === '' ? null : (value as 'delivery' | 'pickup') } }))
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
      onSaved(await editOrder(order.order_id, order.version, changes, reason))
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }

  const src = draft.source
  return (
    <div className="fd-review" data-testid="fd-review">
      <header className="fd-review-head">
        <h3>{orderTitle(order)}</h3>
        <span className={`fd-status fd-st-${order.status}`}>{STATUS_LABEL[order.status] ?? order.status}</span>
      </header>

      <section className="fd-flags" aria-label="Flags">
        {errors.length === 0 && reviews.length === 0 && <p className="fd-ok">No missing information flagged.</p>}
        {errors.map((i) => (
          <p key={`${i.code}-${i.field}`} className="fd-flag fd-flag-error"><b>Missing / wrong:</b> {i.message}</p>
        ))}
        {reviews.map((i) => (
          <p key={`${i.code}-${i.field}`} className="fd-flag fd-flag-review"><b>Check:</b> {i.message}</p>
        ))}
      </section>

      <section className="fd-grid">
        {FIELDS.map((f) => (
          <label key={`${f.section}.${f.key}`}>
            <span>{f.label}</span>
            <input value={((draft[f.section] as unknown as Record<string, string | null>)[f.key]) ?? ''}
              onChange={(e) => setField(f.section, f.key, e.target.value)} />
          </label>
        ))}
        <label>
          <span>Delivery / pickup</span>
          <select value={draft.fulfillment.method ?? ''} onChange={(e) => setMethod(e.target.value)}>
            <option value="">Not stated</option>
            <option value="delivery">Delivery</option>
            <option value="pickup">Pickup</option>
          </select>
        </label>
      </section>

      <section>
        <h4>Items</h4>
        <table className="fd-items">
          <thead><tr><th>#</th>{ITEM_COLS.map((c) => <th key={c.key}>{c.label}</th>)}<th>As written</th></tr></thead>
          <tbody>
            {draft.items.map((it, idx) => (
              <tr key={idx}>
                <td>{it.line_no}</td>
                {ITEM_COLS.map((c) => (
                  <td key={c.key}>
                    <input aria-label={`${c.label} line ${it.line_no}`}
                      value={(it[c.key] as string | number | null) ?? ''}
                      onChange={(e) => setItem(idx, c.key, e.target.value, c.num)} />
                  </td>
                ))}
                <td className="fd-raw">{it.raw_text ?? ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <button type="button" className="fd-link"
          onClick={() => setDraft((d) => ({ ...d, items: [...d.items, blankItem(d.items.length + 1)] }))}>
          + Add line
        </button>
      </section>

      <label className="fd-wide">
        <span>Special instructions</span>
        <textarea rows={2} value={draft.special_instructions ?? ''}
          onChange={(e) => setDraft((d) => ({ ...d, special_instructions: e.target.value || null }))} />
      </label>

      <div className="fd-save">
        <input placeholder="Why (goes in the audit log)" value={reason} onChange={(e) => setReason(e.target.value)} />
        <button type="button" disabled={!changed || busy} onClick={save}>{busy ? 'Saving…' : 'Save corrections'}</button>
        {error && <span className="fd-error" role="alert">{error}</span>}
      </div>

      <section className="fd-source">
        <h4>As received{src.subject ? `: ${src.subject}` : ''}</h4>
        {src.attachments.length > 0 && (
          <ul className="fd-atts">
            {src.attachments.map((a) => (
              <li key={a.index}>
                <button type="button" className="fd-link" onClick={() => { downloadAttachment(order.order_id, a).catch((e) => setError(errText(e))) }}>
                  {a.filename ?? `attachment ${a.index}`}
                </button>
                <span className={a.read_status === 'read' ? 'fd-read' : 'fd-unread'}>
                  {' '}{a.read_status ? READ_LABEL[a.read_status] : ''}{a.read_note ? ` (${a.read_note})` : ''}
                </span>
              </li>
            ))}
          </ul>
        )}
        <pre className="fd-raw-text">{src.raw_text ?? ''}</pre>
      </section>
    </div>
  )
}

// ── intake + list ─────────────────────────────────────────────────────────────
export default function FrontDeskPanel({ onClose }: { onClose: () => void }) {
  const [orders, setOrders] = useState<OrderSummary[]>([])
  const [selected, setSelected] = useState<Order | null>(null)
  const [kind, setKind] = useState<SourceKind>('email')
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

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
    <div className="fd-overlay" role="dialog" aria-label="Front Desk">
      <div className="fd-panel">
        <header className="fd-head">
          <h2>Front Desk <small>admin: drafts only, nothing is sent</small></h2>
          <button type="button" onClick={onClose} aria-label="Close">×</button>
        </header>
        <div className="fd-body">
          <aside className="fd-side">
            <div className="fd-intake">
              <select value={kind} onChange={(e) => setKind(e.target.value as SourceKind)} aria-label="Source">
                {KINDS.map((k) => <option key={k.key} value={k.key}>{k.label}</option>)}
              </select>
              <textarea rows={6} placeholder="Paste the customer's order here" value={text}
                onChange={(e) => setText(e.target.value)} aria-label="Order text" />
              <div className="fd-intake-actions">
                <button type="button" disabled={busy || !text.trim()}
                  onClick={() => run(() => intakeText(kind, text))}>Create draft</button>
                <label className="fd-file">
                  Upload .eml
                  <input type="file" accept=".eml,message/rfc822" hidden disabled={busy}
                    onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void run(() => intakeEml(f)) }} />
                </label>
              </div>
              {error && <p className="fd-error" role="alert">{error}</p>}
            </div>
            <ul className="fd-list">
              {orders.length === 0 && <li className="fd-empty">No drafts yet.</li>}
              {orders.map((o) => (
                <li key={o.order_id}>
                  <button type="button" className={selected?.order_id === o.order_id ? 'fd-on' : ''}
                    onClick={() => { getOrder(o.order_id).then(setSelected).catch((e) => setError(errText(e))) }}>
                    <span className="fd-li-title">{o.customer || o.job || o.order_id}</span>
                    <span className="fd-li-meta">
                      {STATUS_LABEL[o.status] ?? o.status}
                      {o.errors > 0 ? ` · ${o.errors} missing` : ''}
                      {o.reviews > 0 ? ` · ${o.reviews} to check` : ''} · {o.items} line{o.items === 1 ? '' : 's'}
                      {' · '}{o.updated_at.slice(0, 10)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </aside>
          <main className="fd-main">
            {selected
              ? <ReviewPane order={selected} onSaved={(o) => { setSelected(o); void refresh() }} />
              : <p className="fd-empty">Paste an order or upload a saved email (.eml) to create a draft, or pick one from the list.</p>}
          </main>
        </div>
      </div>
    </div>
  )
}
