import { useState } from 'react'
import { downloadOrderFile } from '../api'
import type { OrderFileMeta, OrderLink, OrderSummary } from '../api'

interface Props {
  entries: OrderSummary[]
  links: OrderLink[]
  businessName: string        // used in the emailed link's subject/body
  proAvailable: boolean       // CnstructPRO backend reachable → show "→ PRO"
  onCreateLink: (label: string) => void
  onDeleteLink: (link: OrderLink) => void
  onOpen: (id: number) => void
  onMarkQuoted: (id: number) => void
  onMarkDone: (id: number) => void
  onDelete: (id: number) => void
  onSendToPro: (orderId: number, file: OrderFileMeta) => void
  onClose: () => void
}

function linkUrl(l: OrderLink): string {
  return `${window.location.origin}/order/${l.token}`
}

// Prefilled mailto draft: opens the user's mail app with the order link and
// a short how-to; they add the recipient and hit send.
function emailHref(link: OrderLink, businessName: string): string {
  const who = businessName || 'us'
  const subject = businessName ? `Rebar order form for ${businessName}` : 'Rebar order form'
  const body =
    `Here is the link to send ${who} your rebar order:\n\n` +
    `${linkUrl(link)}\n\n` +
    `Pick the structure, enter the dimensions from your plans, attach the ` +
    `plan sheet PDFs, and hit Send. It lands straight in our detailing queue.`
  return `mailto:?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`
}

// One shareable link row: label, URL, email, copy, delete.
function LinkRow({ link, single, businessName, onDelete }: {
  link: OrderLink
  single: boolean
  businessName: string
  onDelete: (l: OrderLink) => void
}) {
  const [copied, setCopied] = useState(false)

  async function copy() {
    try {
      await navigator.clipboard.writeText(linkUrl(link))
      setCopied(true)
      setTimeout(() => setCopied(false), 1600)
    } catch {
      // Clipboard can be unavailable; the URL is selectable by hand.
    }
  }

  function remove() {
    const who = link.label || 'the default link'
    if (window.confirm(`Delete ${who}? Anyone holding that URL can no longer order. Past orders stay.`)) {
      onDelete(link)
    }
  }

  return (
    <div className="order-link-row">
      <span className={'order-link-tag' + (link.label ? '' : ' is-default')}>
        {link.label || 'Default'}
      </span>
      <input className="field-input order-link-input" readOnly value={linkUrl(link)}
        onFocus={(e) => e.target.select()} />
      <a className="btn-open order-link-email" href={emailHref(link, businessName)}
        title="Open a ready-to-send email containing this link">
        Email
      </a>
      <button className="btn-open" onClick={copy}>{copied ? 'Copied' : 'Copy'}</button>
      {!single && (
        <button className="btn-del" onClick={remove} title="Delete this link">Delete</button>
      )}
    </div>
  )
}

// The owner's order inbox: contractor submissions from the shareable links,
// newest first. "Open" loads the order's inputs straight into the generator.
export default function OrdersPanel({
  entries, links, businessName, proAvailable, onCreateLink, onDeleteLink,
  onOpen, onMarkQuoted, onMarkDone, onDelete, onSendToPro, onClose,
}: Props) {
  const [newLabel, setNewLabel] = useState('')

  function addLink() {
    const label = newLabel.trim()
    if (!label) return
    onCreateLink(label)
    setNewLabel('')
  }

  return (
    <div className="history-overlay" onClick={onClose}>
      <div className="history-modal" onClick={(e) => e.stopPropagation()}>
        <div className="history-head">
          <h2>Orders</h2>
          <button className="history-close" onClick={onClose} aria-label="Close">×</button>
        </div>

        <div className="order-links-box">
          <span className="order-link-label">
            Share with contractors: a named link per GC or project shows you where
            each order came from.
          </span>
          {links.map((l) => (
            <LinkRow key={l.id} link={l} single={links.length === 1}
              businessName={businessName} onDelete={onDeleteLink} />
          ))}
          <div className="order-link-row order-link-new">
            <input className="field-input order-link-input" placeholder="New link name, e.g. Rios Concrete"
              value={newLabel} maxLength={60}
              onChange={(e) => setNewLabel(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter') addLink() }} />
            <button className="btn-open" onClick={addLink} disabled={!newLabel.trim()}>
              Add link
            </button>
          </div>
        </div>

        {entries.length === 0 ? (
          <p className="empty-hint">
            No orders yet. Anyone with a link can fill out a structure&#39;s
            questionnaire and it lands here, ready to open in the generator.
          </p>
        ) : (
          <table className="history-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Structure</th>
                <th>From</th>
                <th>Project</th>
                <th>Steel</th>
                <th>Status</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {entries.map((o) => (
                <tr key={o.id} className={o.status === 'new' ? 'order-row-new' : undefined}>
                  <td className="dim">
                    {o.created_at}
                    {o.needed_by && (
                      <div className="order-needed-by">need {o.needed_by}</div>
                    )}
                  </td>
                  <td>
                    {o.template}
                    {o.caltrans_year && (
                      <div className="order-contact-sub">Caltrans {o.caltrans_year}</div>
                    )}
                  </td>
                  <td>
                    {o.contact_name}{o.company ? ` · ${o.company}` : ''}
                    {(o.email || o.phone) && (
                      <div className="order-contact-sub">{o.email || o.phone}</div>
                    )}
                    {o.link_label && (
                      <div className="order-contact-sub">via {o.link_label}</div>
                    )}
                    {(o.files ?? []).length > 0 && (
                      <div className="order-row-files">
                        {o.files.map((f: OrderFileMeta) => (
                          <span key={f.id} className="order-file-group">
                            <button className="order-file-chip order-file-dl"
                              title={`Download ${f.filename}`}
                              onClick={() => downloadOrderFile(o.id, f).catch(() => {})}>
                              ▤ {f.filename}
                            </button>
                            {proAvailable && (
                              <button className="order-file-chip order-file-pro"
                                title="Extract this PDF with CnstructPRO"
                                onClick={() => onSendToPro(o.id, f)}>
                                → PRO
                              </button>
                            )}
                          </span>
                        ))}
                      </div>
                    )}
                  </td>
                  <td>{o.project || '—'}</td>
                  <td className="mono">
                    {o.total_bars > 0
                      ? `${Math.round(o.total_weight_lb).toLocaleString()} lb · ${o.total_bars} bars`
                      : '—'}
                  </td>
                  <td><span className={`order-status order-status-${o.status}`}>{o.status}</span></td>
                  <td className="history-actions">
                    <button className="btn-open" onClick={() => onOpen(o.id)}
                      title="Load this order into the generator">Open</button>
                    {(o.status === 'new' || o.status === 'opened') && (
                      <button className="btn-open" onClick={() => onMarkQuoted(o.id)}
                        title="Mark as quoted">Quoted</button>
                    )}
                    {o.status !== 'done' && (
                      <button className="btn-open" onClick={() => onMarkDone(o.id)}>Done</button>
                    )}
                    <button className="btn-del" onClick={() => onDelete(o.id)} title="Delete">Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
