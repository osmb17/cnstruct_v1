import { useEffect, useRef, useState } from 'react'
import { API_BASE } from './api'
import {
  applyConcreteMode, type ConcreteMode, type MVElement,
} from './lib/modelViewer'
import './App.css'

// Phone AR handoff page (/ar/<token>) — no sign-in, like the contractor order
// form: the unguessable share token is the gate, checked server-side. The
// desktop viewer shows a QR pointing here; this page's whole job is to get
// the structure onto the site at true 1:1 scale so the crew can judge fit.
//
// Android (and any WebXR browser): model-viewer's built-in AR button, model
// streamed straight from the public share URL (Scene Viewer needs a plain
// GET URL, which is exactly what /api/model/<token>.glb is).
// iOS: Safari has no WebXR — AR goes through Quick Look, which wants USDZ.
// We convert the GLB to USDZ right here in the browser (three.js exporter)
// so the server never needs a USD toolchain.

const IS_IOS =
  /iPad|iPhone|iPod/.test(navigator.userAgent) ||
  (navigator.userAgent.includes('Mac') && navigator.maxTouchPoints > 1)

const CONCRETE_MODES: { key: ConcreteMode; label: string }[] = [
  { key: 'ghost', label: 'Ghost' },
  { key: 'solid', label: 'Solid' },
  { key: 'off', label: 'Off' },
]

type PageState = 'loading' | 'ready' | 'expired' | 'error'

export default function ARPage({ token }: { token: string }) {
  const glbUrl = `${API_BASE}/api/model/${token}.glb`
  const [state, setState] = useState<PageState>('loading')
  const [concrete, setConcrete] = useState<ConcreteMode>('ghost')
  const [quickLookBusy, setQuickLookBusy] = useState(false)
  const [quickLookError, setQuickLookError] = useState<string | null>(null)
  const mvRef = useRef<MVElement | null>(null)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        await import('@google/model-viewer')
        // Cheap expiry probe so a dead link gets words, not a broken canvas.
        const head = await fetch(glbUrl, { method: 'HEAD' })
        if (cancelled) return
        setState(head.ok ? 'ready' : 'expired')
      } catch {
        if (!cancelled) setState('error')
      }
    })()
    return () => {
      cancelled = true
    }
  }, [glbUrl])

  function pickConcrete(mode: ConcreteMode) {
    setConcrete(mode)
    applyConcreteMode(mvRef.current, mode)
  }

  // iOS: GLB -> USDZ in the browser, then hand the blob to Quick Look via a
  // rel="ar" anchor (the three.js-documented launch path).
  async function launchQuickLook() {
    setQuickLookBusy(true)
    setQuickLookError(null)
    try {
      const [{ GLTFLoader }, { USDZExporter }] = await Promise.all([
        import('three/examples/jsm/loaders/GLTFLoader.js'),
        import('three/examples/jsm/exporters/USDZExporter.js'),
      ])
      const buf = await (await fetch(glbUrl)).arrayBuffer()
      const gltf = await new GLTFLoader().parseAsync(buf, '')

      // Quick Look can't retoggle materials live, so bake the chosen concrete
      // mode into the USDZ before export.
      const doomed: { removeFromParent(): void }[] = []
      gltf.scene.traverse((obj) => {
        const mesh = obj as unknown as {
          isMesh?: boolean
          removeFromParent(): void
          material?: { name?: string; transparent?: boolean; opacity?: number }
        }
        if (!mesh.isMesh || mesh.material?.name !== 'CONCRETE') return
        if (concrete === 'off') doomed.push(mesh)
        else if (concrete === 'solid') {
          mesh.material.transparent = false
          mesh.material.opacity = 1
        }
      })
      doomed.forEach((m) => m.removeFromParent())

      const usdz = await new USDZExporter().parseAsync(gltf.scene)
      const url = URL.createObjectURL(
        new Blob([usdz as BlobPart], { type: 'model/vnd.usdz+zip' }),
      )
      const a = document.createElement('a')
      a.rel = 'ar'
      a.href = url
      a.appendChild(document.createElement('img'))
      document.body.appendChild(a)
      a.click()
      a.remove()
      // Quick Look reads the blob on open; give it a minute before revoking.
      setTimeout(() => URL.revokeObjectURL(url), 60_000)
    } catch (e) {
      setQuickLookError((e as Error).message)
    } finally {
      setQuickLookBusy(false)
    }
  }

  return (
    <div className="arpage">
      <header className="arpage-head">
        <span className="arpage-badge">CNSTRUCT</span>
        <span className="arpage-title">Place on site — true size</span>
      </header>

      {state === 'ready' ? (
        <>
          <div className="arpage-stage">
            <model-viewer
              ref={mvRef}
              src={glbUrl}
              alt="3D model of the structure"
              camera-controls
              touch-action="pan-y"
              shadow-intensity="0.6"
              ar
              ar-modes="webxr scene-viewer"
              ar-scale="fixed"
            />
          </div>
          <div className="arpage-bar">
            <span className="viewer3d-seg" role="group" aria-label="Concrete display">
              <span className="viewer3d-seg-label">Concrete</span>
              {CONCRETE_MODES.map((m) => (
                <button
                  key={m.key}
                  className={`viewer3d-seg-btn${concrete === m.key ? ' is-active' : ''}`}
                  onClick={() => pickConcrete(m.key)}
                >
                  {m.label}
                </button>
              ))}
            </span>
            {IS_IOS ? (
              <button
                className="arpage-ar-btn"
                onClick={launchQuickLook}
                disabled={quickLookBusy}
              >
                {quickLookBusy ? 'Preparing…' : 'View in AR'}
              </button>
            ) : (
              <span className="arpage-hint">
                Use the AR button in the corner of the model to place it.
              </span>
            )}
          </div>
          {quickLookError && <div className="alert warn">{quickLookError}</div>}
          <p className="arpage-note">
            Stand where the structure goes, then place the model on the
            ground. It appears at its real dimensions. Switch concrete to
            Solid to judge fit against the full envelope.
          </p>
        </>
      ) : (
        <div className="arpage-empty">
          {state === 'loading' && 'Loading model…'}
          {state === 'expired' &&
            'This link has expired. Ask for a fresh QR code from the app — links live for 1 hour.'}
          {state === 'error' &&
            'Could not reach the model server. Check the connection and reload.'}
        </div>
      )}
    </div>
  )
}
