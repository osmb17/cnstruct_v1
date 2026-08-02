import { useState } from 'react'
import { downloadOrderFile } from '../api'
import type { OrderFileMeta, OrderSummary } from '../api'

interface Props {
  entries: OrderSummary[]
  link: string          // the full shareable URL ('' while the token loads)
  onRotate: () => void
  onOpen: (id: number) => void
  onMarkDone: (id: number) => void
  onDelete: (id: number) => void
  onClose: () => void
}

// The owner's order inbox: contractor submissions from the public order link,
// newest first. "Open" loads the order's inputs straight into the generator.
export default function OrdersPanel({ entries, link, onRotate, onOpen, onMarkDone, onDelete, onClose }: Props) {
  const [copied, setCopied] = useState(false)

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(link)
      setCopied(true)
      setTimeout(() => setCopied(false), 1600)
    } catch {
      // Clipboard can be unavailable (http, permissions); the link is visible
      // in the box either way, so selecting it by hand still works.
    }
  }

  function rotate() {
    if (window.confirm('Get a new order link? The current link stops working immediately.')) {
      onRotate()
    }
  }

  return (
    <div className="history-overlay" onClick={onClose}>
      <div className="history-modal" onClick={(e) => e.stopPropagation()}>
        <div className="history-head">
          <h2>Orders</h2>
          <button className="history-close" onClick={onClose} aria-label="Close">×</button>
        </div>

        <div className="order-link-row">
          <span className="order-link-label">Share this link with contractors:</span>
          <input className="field-input order-link-input" readOnly value={link}
            onFocus={(e) => e.target.select()} />
          <button className="btn-open" onClick={copyLink} disabled={!link}>
            {copied ? 'Copied' : 'Copy'}
          </button>
          <button className="btn-del" onClick={rotate} disabled={!link}
            title="Replace the link; the old one stops working">
            New link
          </button>
        </div>

        {entries.length === 0 ? (
          <p className="empty-hint">
            No orders yet. Anyone with your link can fill out a structure&#39;s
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
                <th>Status</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {entries.map((o) => (
                <tr key={o.id} className={o.status === 'new' ? 'order-row-new' : undefined}>
                  <td className="dim">{o.created_at}</td>
                  <td>{o.template}</td>
                  <td>
                    {o.contact_name}{o.company ? ` · ${o.company}` : ''}
                    {(o.email || o.phone) && (
                      <div className="order-contact-sub">{o.email || o.phone}</div>
                    )}
                    {(o.files ?? []).length > 0 && (
                      <div className="order-row-files">
                        {o.files.map((f: OrderFileMeta) => (
                          <button key={f.id} className="order-file-chip order-file-dl"
                            title={`Download ${f.filename}`}
                            onClick={() => downloadOrderFile(o.id, f).catch(() => {})}>
                            ▤ {f.filename}
                          </button>
                        ))}
                      </div>
                    )}
                  </td>
                  <td>{o.project || '—'}</td>
                  <td><span className={`order-status order-status-${o.status}`}>{o.status}</span></td>
                  <td className="history-actions">
                    <button className="btn-open" onClick={() => onOpen(o.id)}
                      title="Load this order into the generator">Open</button>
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
