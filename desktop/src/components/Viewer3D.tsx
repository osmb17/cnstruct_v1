import { useEffect, useRef, useState } from 'react'
import type { FormState } from '../types'
import { fetchGlbModel, shareModel } from '../api'
import {
  applyConcreteMode, parseGlbJson,
  type ConcreteMode, type MVElement,
} from '../lib/modelViewer'

interface LegendRow {
  label: string // group slug, e.g. "A-inv"
  size: string
  qty: number
  color: string // css rgb()
}

// The GLB's material extras carry {mark, size, qty} per bar group, so the
// legend comes straight out of the file — no second API call.
function parseLegend(buf: ArrayBuffer): LegendRow[] {
  const doc = parseGlbJson(buf) as {
    materials?: {
      name?: string
      pbrMetallicRoughness?: { baseColorFactor?: number[] }
      extras?: { mark?: string; size?: string; qty?: number }
    }[]
  } | null
  const rows: LegendRow[] = []
  for (const m of doc?.materials ?? []) {
    if (!m.extras || !m.name?.startsWith('REBAR-')) continue
    const [r, g, b] = m.pbrMetallicRoughness?.baseColorFactor ?? [0.4, 0.4, 0.4]
    rows.push({
      label: m.name.slice('REBAR-'.length),
      size: m.extras.size ?? '',
      qty: m.extras.qty ?? 0,
      color: `rgb(${Math.round(r * 255)}, ${Math.round(g * 255)}, ${Math.round(b * 255)})`,
    })
  }
  return rows
}

const CONCRETE_MODES: { key: ConcreteMode; label: string; hint: string }[] = [
  { key: 'ghost', label: 'Ghost', hint: 'See the cage through the concrete' },
  { key: 'solid', label: 'Solid', hint: 'Opaque envelope — the fit-check view' },
  { key: 'off', label: 'Off', hint: 'Bare cage' },
]

interface Share {
  qr: string // data URL
  url: string
}

interface Props {
  template: string
  inputs: FormState
  onClose: () => void
}

export default function Viewer3D({ template, inputs, onClose }: Props) {
  const [url, setUrl] = useState<string | null>(null)
  const [legend, setLegend] = useState<LegendRow[]>([])
  const [error, setError] = useState<string | null>(null)
  const [concrete, setConcrete] = useState<ConcreteMode>('ghost')
  const [share, setShare] = useState<Share | null>(null)
  const [sharing, setSharing] = useState(false)
  const [shareError, setShareError] = useState<string | null>(null)
  const mvRef = useRef<MVElement | null>(null)

  useEffect(() => {
    let objUrl: string | null = null
    let cancelled = false
    ;(async () => {
      try {
        // Lazy-load the web component so its bundle (three.js et al) is only
        // fetched the first time someone opens the viewer.
        await import('@google/model-viewer')
        const buf = await fetchGlbModel(template, inputs)
        if (cancelled) return
        setLegend(parseLegend(buf))
        objUrl = URL.createObjectURL(
          new Blob([buf], { type: 'model/gltf-binary' }),
        )
        setUrl(objUrl)
      } catch (e) {
        if (!cancelled) setError((e as Error).message)
      }
    })()
    return () => {
      cancelled = true
      if (objUrl) URL.revokeObjectURL(objUrl)
    }
  }, [template, inputs])

  function pickConcrete(mode: ConcreteMode) {
    setConcrete(mode)
    applyConcreteMode(mvRef.current, mode)
  }

  // Mint the share link + QR for the on-site AR flow (phase 3 of the plan).
  async function onShare() {
    setSharing(true)
    setShareError(null)
    try {
      const info = await shareModel(template, inputs)
      const arUrl = `${window.location.origin}/ar/${info.token}`
      const QRCode = await import('qrcode')
      const qr = await QRCode.toDataURL(arUrl, { width: 220, margin: 1 })
      setShare({ qr, url: arUrl })
    } catch (e) {
      setShareError((e as Error).message)
    } finally {
      setSharing(false)
    }
  }

  return (
    <div className="history-overlay" onClick={onClose}>
      <div
        className="history-modal viewer3d-modal"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="history-head">
          <h2>{template} — 3D</h2>
          <div className="viewer3d-tools">
            <span className="viewer3d-seg" role="group" aria-label="Concrete display">
              <span className="viewer3d-seg-label">Concrete</span>
              {CONCRETE_MODES.map((m) => (
                <button
                  key={m.key}
                  className={`viewer3d-seg-btn${concrete === m.key ? ' is-active' : ''}`}
                  title={m.hint}
                  disabled={!url}
                  onClick={() => pickConcrete(m.key)}
                >
                  {m.label}
                </button>
              ))}
            </span>
            <button
              className="viewer3d-share-btn"
              onClick={onShare}
              disabled={sharing || !url}
              title="QR code that opens this model in AR on a phone, on site, at true size"
            >
              {sharing ? 'Making link…' : 'Open on phone'}
            </button>
            <button className="history-close" onClick={onClose} aria-label="Close">
              ×
            </button>
          </div>
        </div>

        {error ? (
          <div className="alert warn">{error}</div>
        ) : (
          <div className="viewer3d-stage">
            {url ? (
              <model-viewer
                ref={mvRef}
                src={url}
                alt={`3D model of ${template}`}
                camera-controls
                auto-rotate
                touch-action="pan-y"
                shadow-intensity="0.6"
              />
            ) : (
              <div className="viewer3d-loading">Building 3D model…</div>
            )}
            {share && (
              <div className="viewer3d-qr">
                <img src={share.qr} alt="QR code opening this model in AR" />
                <div className="viewer3d-qr-note">
                  Scan with the phone that's on site.
                  <br />
                  Link lives for 1 hour.
                </div>
                <a
                  className="viewer3d-qr-here"
                  href={share.url}
                  target="_blank"
                  rel="noreferrer"
                >
                  Already on your phone? Open it here
                </a>
                <button className="viewer3d-qr-close" onClick={() => setShare(null)}>
                  Done
                </button>
              </div>
            )}
          </div>
        )}
        {shareError && <div className="alert warn">{shareError}</div>}

        {legend.length > 0 && (
          <div className="viewer3d-legend">
            {legend.map((row, i) => (
              // Index key: labels can repeat across sizes (e.g. G2's AB-SLAB
              // in #5 and #4) and the list is static once loaded.
              <span key={i} className="viewer3d-chip">
                <span
                  className="viewer3d-swatch"
                  style={{ background: row.color }}
                />
                {row.label} · {row.size} × {row.qty}
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
