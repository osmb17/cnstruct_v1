import { useState } from 'react'

/**
 * The drawing page a refused cage was read from, shown beside the Classic
 * form it was opened into, so the detailer can read the blanks off the
 * drawing. View only: nothing here fills or generates.
 */
export default function TakeoffDrawingPanel({ src, name, page, onClose }: {
  src: string
  name: string
  page: number
  onClose: () => void
}) {
  const [zoom, setZoom] = useState(1)
  const [open, setOpen] = useState(true)
  const [failed, setFailed] = useState(false)
  return (
    <aside className="takeoff-drawing-panel" aria-label="Takeoff drawing" data-testid="takeoff-drawing">
      <header>
        <strong title={name}>Drawing: {name} (page {page})</strong>
        <span className="takeoff-drawing-tools">
          {open && [1, 2, 3].map(z => (
            <button key={z} type="button" aria-pressed={zoom === z} onClick={() => setZoom(z)}>
              {z === 1 ? 'Fit' : `${z}x`}
            </button>
          ))}
          <a href={src} target="_blank" rel="noreferrer">Full size</a>
          <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open}>
            {open ? 'Hide' : 'Show'}
          </button>
          <button type="button" onClick={onClose} aria-label="Close drawing">×</button>
        </span>
      </header>
      {open && (
        <div className="takeoff-drawing-view">
          {failed
            ? <p>The drawing page could not be loaded. Open it from the Takeoff job.</p>
            : <img src={src} alt={`Drawing page ${page} for ${name}`}
                style={{ width: `${zoom * 100}%` }} onError={() => setFailed(true)} />}
        </div>
      )}
    </aside>
  )
}
