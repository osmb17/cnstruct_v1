import { useEffect, useRef, useState } from 'react'
import type { FormState } from '../types'
import { fetchGlbModel } from '../api'

// <model-viewer> is a web component; declare the tag for React's JSX. Only
// the attributes we actually set are typed.
declare module 'react' {
  namespace JSX {
    interface IntrinsicElements {
      'model-viewer': React.DetailedHTMLProps<
        React.HTMLAttributes<HTMLElement>,
        HTMLElement
      > & {
        src?: string
        alt?: string
        ar?: boolean
        'ar-modes'?: string
        'camera-controls'?: boolean
        'auto-rotate'?: boolean
        'touch-action'?: string
        'shadow-intensity'?: number | string
        exposure?: number | string
      }
    }
  }
}

// Minimal slice of model-viewer's scene-graph API used by the concrete toggle.
interface MVMaterial {
  name: string
  pbrMetallicRoughness: {
    baseColorFactor: number[]
    setBaseColorFactor(rgba: [number, number, number, number]): void
  }
}
interface MVElement extends HTMLElement {
  model?: { materials: MVMaterial[] }
}

interface LegendRow {
  label: string // group slug, e.g. "A-inv"
  size: string
  qty: number
  color: string // css rgb()
}

// The GLB's material extras carry {mark, size, qty} per bar group, so the
// legend comes straight out of the file — no second API call.
function parseLegend(buf: ArrayBuffer): LegendRow[] {
  const dv = new DataView(buf)
  if (dv.byteLength < 20 || dv.getUint32(0, true) !== 0x46546c67) return []
  const jsonLen = dv.getUint32(12, true)
  const doc = JSON.parse(
    new TextDecoder().decode(new Uint8Array(buf, 20, jsonLen)),
  ) as {
    materials?: {
      name?: string
      pbrMetallicRoughness?: { baseColorFactor?: number[] }
      extras?: { mark?: string; size?: string; qty?: number }
    }[]
  }
  const rows: LegendRow[] = []
  for (const m of doc.materials ?? []) {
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

const CONCRETE_ALPHA = 0.3

interface Props {
  template: string
  inputs: FormState
  onClose: () => void
}

export default function Viewer3D({ template, inputs, onClose }: Props) {
  const [url, setUrl] = useState<string | null>(null)
  const [legend, setLegend] = useState<LegendRow[]>([])
  const [error, setError] = useState<string | null>(null)
  const [showConcrete, setShowConcrete] = useState(true)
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

  function toggleConcrete() {
    const show = !showConcrete
    setShowConcrete(show)
    for (const m of mvRef.current?.model?.materials ?? []) {
      if (m.name !== 'CONCRETE') continue
      const [r, g, b] = m.pbrMetallicRoughness.baseColorFactor
      m.pbrMetallicRoughness.setBaseColorFactor([
        r, g, b, show ? CONCRETE_ALPHA : 0,
      ])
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
            <label className="viewer3d-toggle">
              <input
                type="checkbox"
                checked={showConcrete}
                onChange={toggleConcrete}
                disabled={!url}
              />
              Concrete
            </label>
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
                ar
                ar-modes="webxr scene-viewer"
              />
            ) : (
              <div className="viewer3d-loading">Building 3D model…</div>
            )}
          </div>
        )}

        {legend.length > 0 && (
          <div className="viewer3d-legend">
            {legend.map((row) => (
              <span key={row.label} className="viewer3d-chip">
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
