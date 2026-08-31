import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import type { Calibration, PagePoint, ScreenPoint, Size, ViewTransform } from '../lib/planCoords'
import {
  clampToPage, fitPage, fitWidth, formatFeetInches, isInsidePage,
  makeCalibration, measureInches, pageDistance, parseFeetInches,
  screenToPage, zoomAt, zoomByAtCenter,
} from '../lib/planCoords'

export type PlanTool = 'pan' | 'calibrate' | 'measure'

interface Props {
  /** Rendered sheet image (the existing server-rendered page PNG). */
  src: string
  /** Page number — calibration is per page, so this keys the saved scale. */
  page: number
  alt?: string
  /** Saved scale for THIS page, or null when uncalibrated. */
  calibration: Calibration | null
  onCalibrationChange: (page: number, cal: Calibration | null) => void
  /** Overlays drawn in PAGE space (they scale/pan with the sheet). */
  children?: ReactNode
  /** Reported so callers can keep using natural page size (e.g. bbox math). */
  onPageSize?: (size: Size) => void
}

const ZOOM_STEP = 1.25
const WHEEL_SENSITIVITY = 0.0018

/**
 * Professional plan viewer: zoom / pan / fit, two-point scale calibration and
 * distance measurement, over the sheet image the pipeline already renders.
 *
 * Geometry is stored in canonical PAGE space (see lib/planCoords), never CSS
 * pixels, so annotations, takeoff objects, AI evidence boxes and bar-mark
 * highlights can all be added later against the same coordinates.
 */
export default function PlanViewer({
  src, page, alt, calibration, onCalibrationChange, children, onPageSize,
}: Props) {
  const canvasRef = useRef<HTMLDivElement>(null)
  const [pageSize, setPageSize] = useState<Size | null>(null)
  const [tf, setTf] = useState<ViewTransform>({ scale: 1, tx: 0, ty: 0 })
  const [tool, setTool] = useState<PlanTool>('pan')

  // Two-point interactions (calibrate / measure), in page space.
  const [ptA, setPtA] = useState<PagePoint | null>(null)
  const [ptB, setPtB] = useState<PagePoint | null>(null)
  const [cursor, setCursor] = useState<PagePoint | null>(null)
  const [pendingCal, setPendingCal] = useState<number | null>(null)  // page px awaiting a real length
  const [calInput, setCalInput] = useState('')
  const [calError, setCalError] = useState('')

  const panning = useRef<{ x: number; y: number } | null>(null)
  const [isPanning, setIsPanning] = useState(false)

  const rect = () => {
    const el = canvasRef.current
    if (!el) return { left: 0, top: 0, width: 1, height: 1 }
    const r = el.getBoundingClientRect()
    return { left: r.left, top: r.top, width: r.width, height: r.height }
  }

  const doFitPage = useCallback((size?: Size | null) => {
    const s = size ?? pageSize
    if (s) setTf(fitPage(s, rect()))
  }, [pageSize])

  const doFitWidth = useCallback(() => {
    if (pageSize) setTf(fitWidth(pageSize, rect()))
  }, [pageSize])

  // Fit when the sheet changes; clear any in-progress two-point interaction.
  useEffect(() => {
    setPtA(null); setPtB(null); setPendingCal(null); setCalError('')
  }, [page, src])

  // Refit on viewport resize so the sheet never ends up stranded off-screen.
  useLayoutEffect(() => {
    const el = canvasRef.current
    if (!el || !pageSize) return
    const ro = new ResizeObserver(() => setTf((prev) => {
      // Preserve the user's zoom; only re-centre if the sheet is fully visible.
      const r = rect()
      const fitted = fitPage(pageSize, r)
      return prev.scale <= fitted.scale ? fitted : prev
    }))
    ro.observe(el)
    return () => ro.disconnect()
  }, [pageSize])

  // Wheel zoom around the pointer. Registered non-passively so the page does
  // not scroll while zooming the sheet.
  useEffect(() => {
    const el = canvasRef.current
    if (!el) return
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      const anchor: ScreenPoint = { x: e.clientX, y: e.clientY }
      setTf((prev) => {
        // Trackpad pinch arrives as ctrlKey+wheel; both paths zoom.
        const factor = Math.exp(-e.deltaY * WHEEL_SENSITIVITY * (e.ctrlKey ? 3 : 1))
        return zoomAt(prev, anchor, prev.scale * factor, rect())
      })
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [])

  function onImgLoad(e: React.SyntheticEvent<HTMLImageElement>) {
    const size = { w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight }
    setPageSize(size)
    onPageSize?.(size)
    setTf(fitPage(size, rect()))
  }

  function toPage(e: React.PointerEvent | React.MouseEvent): PagePoint {
    return screenToPage({ x: e.clientX, y: e.clientY }, rect(), tf)
  }

  function onPointerDown(e: React.PointerEvent) {
    if (e.button !== 0) return
    if (tool === 'pan') {
      panning.current = { x: e.clientX, y: e.clientY }
      setIsPanning(true)
      ;(e.target as Element).setPointerCapture?.(e.pointerId)
      return
    }
    if (!pageSize) return
    // A calibration is waiting for its real-world length: the two points are
    // already set, so clicks on the sheet must not restart the pair and yank
    // the entry box away mid-typing. Set scale or Cancel are the only exits.
    if (pendingCal != null) return
    const p = clampToPage(toPage(e), pageSize)
    if (!isInsidePage(toPage(e), pageSize)) return
    if (!ptA || (ptA && ptB)) {           // start a fresh pair
      setPtA(p); setPtB(null); setPendingCal(null); setCalError('')
    } else {
      setPtB(p)
      if (tool === 'calibrate') {
        setPendingCal(pageDistance(ptA, p))
        setCalInput('')
      }
    }
  }

  function onPointerMove(e: React.PointerEvent) {
    if (panning.current) {
      const dx = e.clientX - panning.current.x
      const dy = e.clientY - panning.current.y
      panning.current = { x: e.clientX, y: e.clientY }
      setTf((prev) => ({ scale: prev.scale, tx: prev.tx + dx, ty: prev.ty + dy }))
      return
    }
    if (tool !== 'pan' && pageSize) setCursor(toPage(e))
  }

  function onPointerUp() { panning.current = null; setIsPanning(false) }

  function applyCalibration() {
    if (pendingCal == null) return
    const inches = parseFeetInches(calInput)
    if (inches == null || inches <= 0) {
      setCalError(`Could not read "${calInput}". Try 5'-2", 5' 2" or 62".`)
      return
    }
    const cal = makeCalibration(pendingCal, inches)
    if (!cal) { setCalError('That distance is too small to calibrate.'); return }
    onCalibrationChange(page, cal)
    setPendingCal(null); setPtA(null); setPtB(null); setCalError('')
    setTool('measure')
  }

  const liveB = ptB ?? (tool !== 'pan' ? cursor : null)
  const liveInches = ptA && liveB ? measureInches(ptA, liveB, calibration) : null
  const zoomPct = Math.round(tf.scale * 100)

  return (
    <div className="plan-viewer">
      <div className="plan-toolbar">
        <div className="plan-tools">
          {(['pan', 'calibrate', 'measure'] as PlanTool[]).map((t) => (
            <button
              key={t}
              className={`plan-tool${tool === t ? ' is-active' : ''}`}
              onClick={() => { setTool(t); setPtA(null); setPtB(null); setPendingCal(null) }}
              title={t === 'pan' ? 'Pan and zoom the sheet'
                : t === 'calibrate' ? 'Click two points of a known dimension to set this sheet\'s scale'
                : calibration ? 'Click two points to measure' : 'Calibrate this sheet first'}
              disabled={t === 'measure' && !calibration}
            >
              {t === 'pan' ? 'Pan' : t === 'calibrate' ? 'Calibrate' : 'Measure'}
            </button>
          ))}
        </div>
        <div className="plan-zoom">
          <button className="plan-tool" onClick={() => setTf((p) => zoomByAtCenter(p, 1 / ZOOM_STEP, rect()))} title="Zoom out">−</button>
          <span className="plan-zoom-pct mono">{zoomPct}%</span>
          <button className="plan-tool" onClick={() => setTf((p) => zoomByAtCenter(p, ZOOM_STEP, rect()))} title="Zoom in">+</button>
          <button className="plan-tool" onClick={doFitWidth} title="Fit width">Fit width</button>
          <button className="plan-tool" onClick={() => doFitPage()} title="Fit page">Fit page</button>
          <button className="plan-tool" onClick={() => doFitPage()} title="Reset view">Reset</button>
        </div>
        <div className="plan-scale-state">
          {calibration ? (
            <span className="plan-cal ok" title={`${formatFeetInches(calibration.refInches)} over ${Math.round(calibration.refPagePx)} page px`}>
              Scale set
              <button className="plan-recal" onClick={() => { onCalibrationChange(page, null); setTool('calibrate') }}>
                recalibrate
              </button>
            </span>
          ) : (
            <span className="plan-cal warn">Page {page} not calibrated</span>
          )}
        </div>
      </div>

      <div
        ref={canvasRef}
        className={`plan-canvas tool-${tool}${isPanning ? ' is-panning' : ''}`}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerLeave={() => { onPointerUp(); setCursor(null) }}
      >
        <div
          className="plan-surface"
          style={{
            transform: `translate(${tf.tx}px, ${tf.ty}px) scale(${tf.scale})`,
            transformOrigin: '0 0',
            width: pageSize?.w, height: pageSize?.h,
          }}
        >
          <img src={src} alt={alt ?? `Sheet page ${page}`} onLoad={onImgLoad} draggable={false} />
          {children}

          {/* Two-point geometry, drawn in page space. Stroke widths are divided
              by scale so they stay hairline-thin at any zoom. */}
          {ptA && liveB && pageSize && (
            <svg className="plan-geom" width={pageSize.w} height={pageSize.h}>
              <line
                x1={ptA.x} y1={ptA.y} x2={liveB.x} y2={liveB.y}
                stroke={tool === 'calibrate' ? '#2563eb' : '#b45309'}
                strokeWidth={2 / tf.scale}
              />
              {[ptA, liveB].map((p, i) => (
                <circle key={i} cx={p.x} cy={p.y} r={4 / tf.scale}
                  fill="#fff" stroke={tool === 'calibrate' ? '#2563eb' : '#b45309'}
                  strokeWidth={2 / tf.scale} />
              ))}
            </svg>
          )}
        </div>

        {/* Readout / calibration entry float above the sheet, in screen space. */}
        {tool === 'measure' && liveInches != null && (
          <div className="plan-readout mono">{formatFeetInches(liveInches)}</div>
        )}
        {tool === 'measure' && !calibration && (
          <div className="plan-readout warn">Calibrate this page first</div>
        )}
        {pendingCal != null && (
          <div
            className="plan-cal-entry"
            // The panel lives inside the canvas so it can sit over the sheet;
            // without this, clicking into the field bubbles to the canvas
            // handler and the panel dismisses itself as you reach for it.
            onPointerDown={(e) => e.stopPropagation()}
            onPointerMove={(e) => e.stopPropagation()}
          >
            <label htmlFor="plan-cal-input">Actual distance</label>
            <input
              id="plan-cal-input"
              autoFocus
              value={calInput}
              placeholder={`5'-2"`}
              onChange={(e) => { setCalInput(e.target.value); setCalError('') }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') applyCalibration()
                if (e.key === 'Escape') { setPendingCal(null); setPtA(null); setPtB(null) }
              }}
            />
            <button className="plan-tool is-active" onClick={applyCalibration}>Set scale</button>
            <button className="plan-tool" onClick={() => { setPendingCal(null); setPtA(null); setPtB(null) }}>Cancel</button>
            {calError && <div className="plan-cal-error">{calError}</div>}
          </div>
        )}
        {tool === 'calibrate' && pendingCal == null && (
          <div className="plan-readout">
            {ptA ? 'Click the second point of a known dimension' : 'Click the first point of a known dimension'}
          </div>
        )}
      </div>
    </div>
  )
}
