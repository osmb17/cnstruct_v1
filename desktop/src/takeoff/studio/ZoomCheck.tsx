// Zoom check: a read-only close-up of one sheet's page picture (the 300 DPI
// picture the pages view uses), opened from the ribbon while marking up.
// Why: in the browser PDF Studio blurs, and stops drawing markups, above about
// 150-200% on big sheets; the picture stays sharp to about 400%. Nothing here
// can be changed, and markups are not shown. Retire it once PDF Studio zooms
// sharp in the browser (re-check on each bundle upgrade).
import { useEffect, useRef } from 'react'
import PlanViewer from '../../components/PlanViewer'

export default function ZoomCheck({ src, page, pages, onPage, onClose, onRetryLoad }: {
  /** The sheet's page picture. */
  src: string
  page: number
  /** The job's sheets, in order (1-based page numbers). */
  pages: number[]
  onPage: (page: number) => void
  onClose: () => void
  onRetryLoad?: () => Promise<void> | void
}) {
  const ref = useRef<HTMLElement>(null)
  useEffect(() => { ref.current?.focus() }, [])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  const at = pages.indexOf(page)
  const step = (d: number) => { const next = pages[at + d]; if (next !== undefined) onPage(next) }
  return (
    <section ref={ref} className="sf-zoom" role="dialog" aria-modal="true" aria-label="Zoom check" tabIndex={-1}>
      <div className="sf-zoom-bar">
        <span className="sf-zoom-title">Zoom check</span>
        <span className="sf-zoom-note">
          Sheet {at >= 0 ? at + 1 : page} of {pages.length || 1} · sheet picture, view only. Markups are not shown here.
        </span>
        {pages.length > 1 && (
          <>
            <button type="button" className="sf-btn small" onClick={() => step(-1)} disabled={at <= 0}>
              <span className="sf-label">‹ Prev sheet</span>
            </button>
            <button type="button" className="sf-btn small" onClick={() => step(1)} disabled={at < 0 || at >= pages.length - 1}>
              <span className="sf-label">Next sheet ›</span>
            </button>
          </>
        )}
        <button type="button" className="sf-btn small is-primary" onClick={onClose}>
          <span className="sf-label">Back to PDF Studio</span>
        </button>
      </div>
      <div className="sf-zoom-body">
        <PlanViewer src={src} page={page} readOnly calibration={null} onCalibrationChange={() => {}}
          loadingLabel={`Loading sheet ${at >= 0 ? at + 1 : page}…`} onRetryLoad={onRetryLoad} />
      </div>
    </section>
  )
}
