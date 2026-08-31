import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import type { Calibration, PagePoint, ScreenPoint, Size, ViewTransform } from '../lib/planCoords'
import {
  clampToPage, fitPage, fitWidth, formatFeetInches, isInsidePage,
  makeCalibration, measureInches, pageDistance, parseFeetInches,
  screenToPage, zoomAt, zoomByAtCenter,
} from '../lib/planCoords'
import type { Markup, MarkupGeometry, PathGeometry, RectGeometry, SegmentGeometry } from '../lib/markup'
import {
  isPath, isPoint, isRect, isSegment, markupBounds, newMarkupId, pickMarkup, rectFromCorners,
} from '../lib/markup'

export type PlanTool =
  | 'pan' | 'select' | 'calibrate' | 'measure'
  | 'rectangle' | 'point' | 'note' | 'freehand'

/** Tools that create markup by dragging rather than by two discrete clicks. */
const DRAG_TOOLS = new Set<PlanTool>(['rectangle', 'freehand'])

interface Props {
  /** Rendered sheet image (the existing server-rendered page PNG). */
  src: string
  /** Page number — calibration and markup are per page. */
  page: number
  alt?: string
  /** Saved scale for THIS page, or null when uncalibrated. */
  calibration: Calibration | null
  onCalibrationChange: (page: number, cal: Calibration | null) => void
  /** Persisted markup for this JOB (filtered to `page` internally). */
  markups?: Markup[]
  onMarkupCreate?: (m: Markup) => void
  onMarkupUpdate?: (m: Markup) => void
  onMarkupDelete?: (id: string) => void
  onClearPage?: (page: number) => void
  /** Overlays drawn in PAGE space (they scale/pan with the sheet). */
  children?: ReactNode
  /** Reported so callers can keep using natural page size (e.g. bbox math). */
  onPageSize?: (size: Size) => void
}

const ZOOM_STEP = 1.25
const WHEEL_SENSITIVITY = 0.0018
const HIT_SLOP_SCREEN_PX = 6

/**
 * Professional plan viewer: zoom / pan / fit, two-point scale calibration,
 * distance measurement, and detailer markup — over the sheet image the
 * pipeline already renders. The source PDF is never modified.
 *
 * ALL geometry is stored in canonical PAGE space (see lib/planCoords), never
 * CSS pixels, so markup stays aligned through zoom, pan, fit, resize and DPR
 * changes — and so AI overlays can later reuse the same records and the same
 * rendering path.
 */
export default function PlanViewer({
  src, page, alt, calibration, onCalibrationChange,
  markups = [], onMarkupCreate, onMarkupUpdate, onMarkupDelete, onClearPage,
  children, onPageSize,
}: Props) {
  const canvasRef = useRef<HTMLDivElement>(null)
  const [pageSize, setPageSize] = useState<Size | null>(null)
  const [tf, setTf] = useState<ViewTransform>({ scale: 1, tx: 0, ty: 0 })
  const [tool, setTool] = useState<PlanTool>('pan')

  // Two-point interactions (calibrate / measure), in page space.
  const [ptA, setPtA] = useState<PagePoint | null>(null)
  const [ptB, setPtB] = useState<PagePoint | null>(null)
  const [cursor, setCursor] = useState<PagePoint | null>(null)
  const [pendingCal, setPendingCal] = useState<number | null>(null)
  const [calInput, setCalInput] = useState('')
  const [calError, setCalError] = useState('')

  // Markup drafting + selection.
  const [draft, setDraft] = useState<MarkupGeometry | null>(null)
  const dragStart = useRef<PagePoint | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [noteDraft, setNoteDraft] = useState<{ at: PagePoint; text: string; id?: string } | null>(null)
  const [confirmClear, setConfirmClear] = useState(false)

  const panning = useRef<{ x: number; y: number } | null>(null)
  const [isPanning, setIsPanning] = useState(false)

  const pageMarkups = markups.filter((m) => m.page === page)
  const selected = pageMarkups.find((m) => m.id === selectedId) ?? null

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

  /** Abandon anything in progress without persisting it. */
  const cancelInProgress = useCallback(() => {
    setPtA(null); setPtB(null); setPendingCal(null); setCalError('')
    setDraft(null); dragStart.current = null
    setNoteDraft(null); setConfirmClear(false)
  }, [])

  // Changing sheet clears transient state; saved markup reloads from props.
  useEffect(() => { cancelInProgress(); setSelectedId(null) }, [page, src, cancelInProgress])

  // Escape cancels the current operation, then clears the selection.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      if (draft || ptA || pendingCal != null || noteDraft || confirmClear) cancelInProgress()
      else setSelectedId(null)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [draft, ptA, pendingCal, noteDraft, confirmClear, cancelInProgress])

  // Refit on viewport resize so the sheet never ends up stranded off-screen.
  useLayoutEffect(() => {
    const el = canvasRef.current
    if (!el || !pageSize) return
    const ro = new ResizeObserver(() => setTf((prev) => {
      const fitted = fitPage(pageSize, rect())
      return prev.scale <= fitted.scale ? fitted : prev
    }))
    ro.observe(el)
    return () => ro.disconnect()
  }, [pageSize])

  // Wheel zoom around the pointer, non-passive so the page does not scroll.
  useEffect(() => {
    const el = canvasRef.current
    if (!el) return
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      const anchor: ScreenPoint = { x: e.clientX, y: e.clientY }
      setTf((prev) => {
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

  function toPage(e: React.PointerEvent): PagePoint {
    return screenToPage({ x: e.clientX, y: e.clientY }, rect(), tf)
  }

  function emit(type: Markup['type'], geometry: MarkupGeometry, metadata: Record<string, unknown> = {}) {
    onMarkupCreate?.({
      id: newMarkupId(), page, type, geometry, source: 'user', metadata,
    })
  }

  function selectTool(t: PlanTool) {
    cancelInProgress()
    if (t !== 'select') setSelectedId(null)
    setTool(t)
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
    // A calibration is waiting for its length: clicks must not restart the pair
    // and yank the entry box away mid-typing.
    if (pendingCal != null || noteDraft) return

    const raw = toPage(e)
    if (!isInsidePage(raw, pageSize)) return
    const p = clampToPage(raw, pageSize)

    if (tool === 'select') {
      setSelectedId(pickMarkup(pageMarkups, p, HIT_SLOP_SCREEN_PX / tf.scale)?.id ?? null)
      return
    }
    if (tool === 'point') { emit('point', { x: p.x, y: p.y }); return }
    if (tool === 'note') { setNoteDraft({ at: p, text: '' }); return }

    if (DRAG_TOOLS.has(tool)) {
      dragStart.current = p
      setDraft(tool === 'freehand' ? { points: [p] } : rectFromCorners(p, p))
      ;(e.target as Element).setPointerCapture?.(e.pointerId)
      return
    }

    // Two-click tools: calibrate + measure.
    if (!ptA || ptB) { setPtA(p); setPtB(null); setCalError('') } else {
      setPtB(p)
      if (tool === 'calibrate') { setPendingCal(pageDistance(ptA, p)); setCalInput('') }
      if (tool === 'measure') {
        const inches = measureInches(ptA, p, calibration)
        emit('measurement', { a: ptA, b: p },
             inches != null ? { inches, label: formatFeetInches(inches) } : {})
        setPtA(null); setPtB(null)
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
    if (!pageSize) return
    const p = clampToPage(toPage(e), pageSize)
    if (dragStart.current) {
      setDraft(tool === 'freehand'
        ? (prev) => ({ points: [...((prev as PathGeometry)?.points ?? []), p] })
        : rectFromCorners(dragStart.current, p))
      return
    }
    if (tool !== 'pan') setCursor(p)
  }

  function onPointerUp() {
    panning.current = null
    setIsPanning(false)
    if (!dragStart.current || !draft) { dragStart.current = null; return }
    // Discard specks: a click that never really dragged is not a shape.
    const b = markupBounds(draft)
    const tiny = !b || (b.w * tf.scale < 3 && b.h * tf.scale < 3)
    if (!tiny) emit(tool === 'freehand' ? 'freehand' : 'rectangle', draft)
    dragStart.current = null
    setDraft(null)
  }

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

  function commitNote() {
    if (!noteDraft) return
    const text = noteDraft.text.trim()
    if (text) {
      if (noteDraft.id) {
        const existing = pageMarkups.find((m) => m.id === noteDraft.id)
        if (existing) onMarkupUpdate?.({ ...existing, metadata: { ...existing.metadata, text } })
      } else {
        emit('note', { x: noteDraft.at.x, y: noteDraft.at.y }, { text })
      }
    }
    setNoteDraft(null)
  }

  const liveB = ptB ?? ((tool === 'calibrate' || tool === 'measure') ? cursor : null)
  const liveInches = ptA && liveB ? measureInches(ptA, liveB, calibration) : null
  const zoomPct = Math.round(tf.scale * 100)
  const inv = 1 / (tf.scale || 1)         // counter-scale for constant-size UI

  const TOOLS: [PlanTool, string, string][] = [
    ['pan', 'Pan', 'Pan and zoom the sheet'],
    ['select', 'Select', 'Select markup to edit or delete'],
    ['calibrate', 'Calibrate', "Click two points of a known dimension to set this sheet's scale"],
    ['measure', 'Measure', calibration ? 'Click two points to measure' : 'Calibrate this sheet first'],
    ['rectangle', 'Rect', 'Drag a rectangle'],
    ['point', 'Point', 'Click to drop a marker'],
    ['note', 'Note', 'Click to place a text note'],
    ['freehand', 'Draw', 'Drag to highlight freehand'],
  ]

  function renderGeom(g: MarkupGeometry, key: string, cls: string) {
    if (isRect(g)) {
      const r = g as RectGeometry
      return <rect key={key} className={cls} x={r.x} y={r.y} width={r.w} height={r.h}
        strokeWidth={2 * inv} />
    }
    if (isSegment(g)) {
      const s = g as SegmentGeometry
      return <g key={key}>
        <line className={cls} x1={s.a.x} y1={s.a.y} x2={s.b.x} y2={s.b.y} strokeWidth={2 * inv} />
        {[s.a, s.b].map((p, i) => (
          <circle key={i} className={cls} cx={p.x} cy={p.y} r={4 * inv} strokeWidth={2 * inv} />
        ))}
      </g>
    }
    if (isPath(g)) {
      const pts = (g as PathGeometry).points.map((p) => `${p.x},${p.y}`).join(' ')
      return <polyline key={key} className={cls} points={pts} fill="none" strokeWidth={6 * inv} />
    }
    if (isPoint(g)) {
      return <circle key={key} className={cls} cx={(g as PagePoint).x} cy={(g as PagePoint).y}
        r={7 * inv} strokeWidth={2 * inv} />
    }
    return null
  }

  return (
    <div className="plan-viewer">
      <div className="plan-toolbar">
        <div className="plan-tools">
          {TOOLS.map(([t, label, title]) => (
            <button
              key={t}
              className={`plan-tool${tool === t ? ' is-active' : ''}`}
              onClick={() => selectTool(t)}
              title={title}
              disabled={t === 'measure' && !calibration}
            >
              {label}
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
              <button className="plan-recal" onClick={() => { onCalibrationChange(page, null); selectTool('calibrate') }}>
                recalibrate
              </button>
            </span>
          ) : (
            <span className="plan-cal warn">Page {page} not calibrated</span>
          )}
          {pageMarkups.length > 0 && (
            <span className="plan-markup-count">
              {pageMarkups.length} markup{pageMarkups.length === 1 ? '' : 's'} on this page
              <button className="plan-clear-page" onClick={() => setConfirmClear(true)}>clear page</button>
            </span>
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

          {pageSize && (
            <svg className="plan-geom" width={pageSize.w} height={pageSize.h}>
              {/* Saved markup */}
              {pageMarkups.map((m) => renderGeom(
                m.geometry, m.id,
                `mk mk-${m.type}${m.id === selectedId ? ' is-selected' : ''}`,
              ))}
              {/* Selection frame */}
              {selected && (() => {
                const b = markupBounds(selected.geometry)
                if (!b) return null
                const pad = 6 * inv
                return <rect className="mk-selection" x={b.x - pad} y={b.y - pad}
                  width={b.w + pad * 2} height={b.h + pad * 2} strokeWidth={1.5 * inv} />
              })()}
              {/* In-progress draft */}
              {draft && renderGeom(draft, 'draft', `mk mk-draft mk-${tool}`)}
              {/* Two-click rubber band (calibrate / measure) */}
              {ptA && liveB && renderGeom({ a: ptA, b: liveB }, 'band',
                `mk mk-band ${tool === 'calibrate' ? 'is-cal' : 'is-measure'}`)}
            </svg>
          )}

          {/* Note text — counter-scaled so it stays legible at any zoom. */}
          {pageMarkups.filter((m) => m.type === 'note').map((m) => {
            const g = m.geometry as PagePoint
            return (
              <div key={m.id} className={`mk-note-box${m.id === selectedId ? ' is-selected' : ''}`}
                style={{ left: g.x, top: g.y, transform: `scale(${inv})`, transformOrigin: '0 0' }}>
                {String(m.metadata?.text ?? '')}
              </div>
            )
          })}

          {/* Measurement labels — also counter-scaled. */}
          {pageMarkups.filter((m) => m.type === 'measurement' && m.metadata?.label).map((m) => {
            const s = m.geometry as SegmentGeometry
            return (
              <div key={`${m.id}-lbl`} className="mk-measure-label mono"
                style={{
                  left: (s.a.x + s.b.x) / 2, top: (s.a.y + s.b.y) / 2,
                  transform: `scale(${inv})`, transformOrigin: '0 0',
                }}>
                {String(m.metadata.label)}
              </div>
            )
          })}
        </div>

        {/* Live measurement readout */}
        {tool === 'measure' && liveInches != null && (
          <div className="plan-readout mono">{formatFeetInches(liveInches)}</div>
        )}
        {tool === 'measure' && !calibration && (
          <div className="plan-readout warn">Calibrate this page first</div>
        )}
        {tool === 'calibrate' && pendingCal == null && (
          <div className="plan-readout">
            {ptA ? 'Click the second point of a known dimension' : 'Click the first point of a known dimension'}
          </div>
        )}

        {/* Calibration entry. Inside the canvas so it floats over the sheet, so
            it must stop pointer events reaching the canvas handler. */}
        {pendingCal != null && (
          <div className="plan-cal-entry"
            onPointerDown={(e) => e.stopPropagation()}
            onPointerMove={(e) => e.stopPropagation()}>
            <label htmlFor="plan-cal-input">Actual distance</label>
            <input
              id="plan-cal-input" autoFocus value={calInput} placeholder={`5'-2"`}
              onChange={(e) => { setCalInput(e.target.value); setCalError('') }}
              onKeyDown={(e) => { if (e.key === 'Enter') applyCalibration() }}
            />
            <button className="plan-tool is-active" onClick={applyCalibration}>Set scale</button>
            <button className="plan-tool" onClick={cancelInProgress}>Cancel</button>
            {calError && <div className="plan-cal-error">{calError}</div>}
          </div>
        )}

        {/* Note entry */}
        {noteDraft && (
          <div className="plan-cal-entry"
            onPointerDown={(e) => e.stopPropagation()}
            onPointerMove={(e) => e.stopPropagation()}>
            <label htmlFor="plan-note-input">Note</label>
            <input
              id="plan-note-input" autoFocus value={noteDraft.text}
              placeholder="e.g. verify bar size against S-3"
              onChange={(e) => setNoteDraft({ ...noteDraft, text: e.target.value })}
              onKeyDown={(e) => { if (e.key === 'Enter') commitNote() }}
            />
            <button className="plan-tool is-active" onClick={commitNote}>Save</button>
            <button className="plan-tool" onClick={cancelInProgress}>Cancel</button>
          </div>
        )}

        {/* Selected-markup actions */}
        {selected && !noteDraft && (
          <div className="plan-sel-actions"
            onPointerDown={(e) => e.stopPropagation()}>
            <span className="mono">{selected.type}</span>
            {selected.type === 'note' && (
              <button className="plan-tool" onClick={() => setNoteDraft({
                at: selected.geometry as PagePoint,
                text: String(selected.metadata?.text ?? ''),
                id: selected.id,
              })}>Edit</button>
            )}
            <button className="plan-tool" onClick={() => {
              onMarkupDelete?.(selected.id); setSelectedId(null)
            }}>Delete</button>
          </div>
        )}

        {/* Clear-page confirmation */}
        {confirmClear && (
          <div className="plan-confirm" onPointerDown={(e) => e.stopPropagation()}>
            <span>Delete all {pageMarkups.length} markup{pageMarkups.length === 1 ? '' : 's'} on page {page}?</span>
            <button className="plan-tool is-active" onClick={() => {
              onClearPage?.(page); setSelectedId(null); setConfirmClear(false)
            }}>Clear page</button>
            <button className="plan-tool" onClick={() => setConfirmClear(false)}>Cancel</button>
          </div>
        )}
      </div>
    </div>
  )
}
