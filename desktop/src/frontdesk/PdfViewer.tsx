// Read an attached PDF beside the draft, without leaving Front Desk.
// The file is fetched with the admin's token and shown from a local blob that
// is always typed application/pdf, and only after its first bytes say it is a
// PDF. A file that is anything else is never rendered here: download it.
import { useEffect, useState } from 'react'
import { downloadAttachment, fetchAttachmentPdf } from './frontdeskApi'
import type { DocRef } from './docRef'

export default function PdfViewer({ orderId, doc, onClose, onMarkup }: {
  orderId: string
  doc: DocRef
  onClose: () => void
  /** Given only while Markup is on: "Mark up" next to Download. */
  onMarkup?: (d: DocRef) => void
}) {
  const [url, setUrl] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const name = doc.filename ?? `attachment ${doc.index}`

  useEffect(() => {
    let live = true
    let made: string | null = null
    fetchAttachmentPdf(orderId, doc.index)
      .then((u) => { made = u; if (live) setUrl(u); else URL.revokeObjectURL(u) })
      .catch((e) => { if (live) setError(e instanceof Error ? e.message : String(e)) })
    return () => { live = false; if (made) URL.revokeObjectURL(made) }
  }, [orderId, doc.index])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <aside className="fd-pdf" role="dialog" aria-label="Document viewer">
      <header className="fd-pdf-head">
        <span className="fd-pdf-name" title={name}>{name}{doc.page ? ` · page ${doc.page}` : ''}</span>
        <button type="button" className="fd-link"
          onClick={() => { downloadAttachment(orderId, doc).catch((e) => setError(e instanceof Error ? e.message : String(e))) }}>
          Download
        </button>
        {onMarkup && (
          <button type="button" className="fd-link" onClick={() => onMarkup({ index: doc.index, filename: doc.filename })}>
            Mark up
          </button>
        )}
        <button type="button" className="fd-close" onClick={onClose} aria-label="Close document">Close</button>
      </header>
      {error && <p className="fd-error" role="alert">{error}</p>}
      {!url && !error && <p className="fd-empty">Opening the document…</p>}
      {/* key: a new page number reloads the frame, since #page only applies on load */}
      {url && <iframe key={`${url}#${doc.page ?? 1}`} className="fd-pdf-frame" title={name}
        src={`${url}#page=${doc.page ?? 1}&view=FitH`} />}
    </aside>
  )
}
