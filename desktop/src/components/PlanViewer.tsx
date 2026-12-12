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
import type { TakeoffKind } from '../lib/takeoff'
import { rectSides, takeoffValue } from '../lib/takeoff'
import type { PageScale } from '../lib/scale'
import { ARCHITECTURAL_SCALES, ENGINEERING_SCALES, parseScale, sourceLabel } from '../lib/scale'
import type { EvidenceLink, LayerVisibility, StructureRegion } from '../lib/evidence'
import {
  DEFAULT_LAYERS, denormalizeBBox, evidenceCenter, isLayerVisible, linksForPage,
  structureRegionsForPage,
} from '../lib/evidence'

export type PlanTool =
  | 'pan' | 'select' | 'calibrate' | 'measure'
  | 'rectangle' | 'point' | 'note' | 'freehand'
  // Takeoff tools (B3). polyline/area/count collect points across clicks and
  // are committed explicitly; rect_area reuses the rectangle drag.
  | 'polyline' | 'area' | 'rect_area' | 'count'

/** Markup types whose value is a takeoff quantity. */
const TAKEOFF_TYPES = new Set(['measurement', 'polyline', 'area', 'rect_area', 'count_group'])

/** Tools that accumulate points click-by-click until the user commits. */
const MULTI_POINT_TOOLS = new Set<PlanTool>(['polyline', 'area', 'count'])

/** Tools that create markup by dragging rather than by two discrete clicks. */
const DRAG_TOOLS = new Set<PlanTool>(['rectangle', 'freehand', 'rect_area'])

interface Props {
  /** Rendered sheet image (the existing server-rendered page PNG). */
  src: string
  /** Page number — calibration and markup are per page. */
  page: number
  alt?: string
  /** Saved scale for THIS page, or null when uncalibrated. */
  calibration: Calibration | null
  onCalibrationChange: (page: number, cal: Calibration | null) => void
  /** Full scale record for THIS page (ratio + source + trust), when known. */
  pageScale?: PageScale | null
  /** Apply a stated drawing scale, e.g. `1/4" = 1'-0"`. */
  onScaleEntry?: (page: number, input: string) => void
  /** Pixels per PAPER inch for this page; null disables stated-scale entry. */
  pxPerPaperInch?: number | null
  /** Persisted markup for this JOB (filtered to `page` internally). */
  markups?: Markup[]
  onMarkupCreate?: (m: Markup) => void
  onMarkupUpdate?: (m: Markup) => void
  onMarkupDelete?: (id: string) => void
  onClearPage?: (page: number) => void
  /**
   * View only (the job was sent to AI takeoff, or this is the zoom check).
   * Pan, select, zoom, fit and the AI evidence stay; markup, measuring,
   * calibration, scale and "clear page" are gone, and existing markup cannot
   * be picked, edited or deleted. Old markup still shows when there is any.
   */
  readOnly?: boolean
  /**
   * AI evidence for this JOB (filtered to `page` internally). These come from
   * provenance the extraction already recorded — links with no coordinates are
   * simply not drawn; nothing here is inferred from text.
   */
  evidence?: EvidenceLink[]
  /**
   * Structure/detail regions for this JOB. Context only — a separate layer and
   * a separate visual language, never clickable as bar evidence.
   */
  structures?: StructureRegion[]
  /** Entity (barlist row) currently selected, from either direction. */
  selectedEntityId?: string | null
  /** Fired when the user clicks an evidence box: drawing -> barlist. */
  onEvidenceSelect?: (link: EvidenceLink | null) => void
  /**
   * Drawing -> barlist reverse lookup: fired with a PAGE-space point (rendered
   * page pixels) when the Select tool clicks the sheet but hits no markup or
   * evidence box. The caller asks the server which rows are recorded there.
   */
  onDrawingPoint?: (page: number, p: PagePoint) => void
  /**
   * Bumped by the caller to request "show me this evidence": the viewer
   * centres it. A counter rather than the id, so asking twice re-centres.
   */
  focusNonce?: number
  /** Overlays drawn in PAGE space (they scale/pan with the sheet). */
  children?: ReactNode
  /** Reported so callers can keep using natural page size (e.g. bbox math). */
  onPageSize?: (size: Size) => void
  /** Shown while the sheet raster loads, e.g. "Loading sheet 47 of 78…". */
  loadingLabel?: string
  /**
   * Called before a retry. The sheet URL carries a signed, expiring token, so
   * simply re-requesting the same URL cannot recover — the caller mints a new
   * one and the retry uses it.
   */
  onRetryLoad?: () => void | Promise<void>
}

/**
 * Tool glyphs. Inline SVG (no icon dependency, no font) drawn on a 16x16 grid
 * with currentColor, so each one inherits the button's active/disabled state.
 * Each glyph depicts what the tool DOES — the shape it produces — rather than
 * a generic abstract mark.
 */
const TOOL_ICONS: Record<PlanTool, ReactNode> = {
  // Open hand.
  pan: <path d="M5 8V4.5a1 1 0 0 1 2 0V8m0-.5V3.5a1 1 0 0 1 2 0V8m0-.5v-3a1 1 0 0 1 2 0V9m0-2.5a1 1 0 0 1 2 0V11a4 4 0 0 1-4 4H8.5A5.5 5.5 0 0 1 3 9.5V8.5a1 1 0 0 1 2 0" />,
  // Arrow cursor.
  select: <path d="M4 2.5l8 5.5-3.5.8L10.5 13 9 13.7 6.8 9.9 4 12z" />,
  // Ruler between two endpoints — setting the scale.
  calibrate: <><path d="M2 11.5L11.5 2" /><path d="M1.5 12.5l2 2M4 10l1.5 1.5M6.5 7.5L8 9M9 5l1.5 1.5" /><circle cx="12.8" cy="1.2" r="1.2" /></>,
  // Dimension line with end ticks.
  measure: <><path d="M2 8h12M3 5.5v5M13 5.5v5" /></>,
  rectangle: <rect x="2.5" y="3.5" width="11" height="9" rx="1" />,
  point: <><circle cx="8" cy="8" r="2.5" /><path d="M8 1v2.5M8 12.5V15M1 8h2.5M12.5 8H15" /></>,
  // Sticky note with a folded corner.
  note: <><path d="M3 2.5h7l3 3v8H3z" /><path d="M10 2.5v3h3" /><path d="M5.5 8h5M5.5 10.5h3" /></>,
  freehand: <path d="M2 11c2-4 3 2 5-1s2-5 3-3 1 5 4 3" />,
  // Connected segments.
  polyline: <><path d="M2.5 12l3.5-6 3 3.5 4.5-7" /><circle cx="2.5" cy="12" r="1.3" /><circle cx="13.5" cy="2.5" r="1.3" /></>,
  // Closed polygon.
  area: <path d="M8 2l5.5 4-2 7.5h-7L2.5 6z" />,
  rect_area: <><rect x="2.5" y="4" width="11" height="8" rx="1" /><path d="M2.5 4l11 8M13.5 4l-11 8" /></>,
  // Tally marks.
  count: <path d="M3 3v10M6 3v10M9 3v10M1.5 11.5l10-8" />,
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
  pageScale = null, onScaleEntry, pxPerPaperInch = null,
  markups = [], onMarkupCreate, onMarkupUpdate, onMarkupDelete, onClearPage, readOnly = false,
  evidence = [], structures = [], selectedEntityId = null, onEvidenceSelect, onDrawingPoint, focusNonce = 0,
  children, onPageSize, loadingLabel, onRetryLoad,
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
  // Points collected so far for a polyline / area / count in progress.
  const [chain, setChain] = useState<PagePoint[]>([])
  const [countLabel, setCountLabel] = useState('')
  const [showResults, setShowResults] = useState(false)
  const [scaleOpen, setScaleOpen] = useState(false)
  const [scaleInput, setScaleInput] = useState('')
  const [scaleError, setScaleError] = useState('')
  const [confirmClear, setConfirmClear] = useState(false)

  const panning = useRef<{ x: number; y: number } | null>(null)
  const [isPanning, setIsPanning] = useState(false)

  const [layers, setLayers] = useState<LayerVisibility>(DEFAULT_LAYERS)
  // Sheet raster state. A large sheet takes a moment; a blank white canvas
  // with no explanation reads as a broken app rather than a loading one.
  // Derived from WHICH src loaded or failed, never reset by an effect: a
  // memory-cached sheet can fire its load event before React runs effects, and
  // an effect that reset to 'loading' on src change then stranded the viewer on
  // "Loading sheet…" forever (no second load event ever comes).
  const [loadedSrc, setLoadedSrc] = useState<string | null>(null)
  const [failedSrc, setFailedSrc] = useState<string | null>(null)
  const imgState: 'loading' | 'ready' | 'error' =
    failedSrc === src ? 'error' : loadedSrc === src ? 'ready' : 'loading'
  const [reloadNonce, setReloadNonce] = useState(0)
  // The sheet (URL path) whose image is on screen. A re-signed URL for the SAME page (the
  // job token is re-minted on every status change and on a timer) swaps src
  // while the old image stays painted, so it must not cover the sheet with a
  // loading card mid-pan, and must not refit the view the user chose.
  const [loadedPath, setLoadedPath] = useState<string | null>(null)
  const fittedFor = useRef<string | null>(null)
  // The sheet's identity without its signature: the query string is the
  // short-lived auth, the path is the job + page actually on screen.
  const srcPath = src.split('?')[0]

  const pageMarkups = markups.filter((m) => m.page === page)
  const selected = pageMarkups.find((m) => m.id === selectedId) ?? null

  // AI evidence for this page. Links without coordinates are kept out of the
  // drawn set entirely — a row we cannot locate gets no box rather than a
  // plausible-looking one.
  const pageEvidence = linksForPage(evidence, page)
  // Every recorded region, not just the primary one: a bar read from two
  // places on the sheet is shown in both, with the corroborating region drawn
  // more faintly so the primary still reads as the main citation.
  const drawnEvidence = pageSize
    ? pageEvidence.flatMap((link) => link.regions.flatMap((region, i) => {
      const box = denormalizeBBox(region.bbox_normalized, pageSize)
      return box ? [{ link, region, box, key: `${link.id}_r${i}` }] : []
    }))
    : []
  // Boxes the pipeline recorded but did not trust as exact (ambiguous /
  // mislocated). Drawn only for the selected row, dotted and inert, so they
  // read as "possibly here" and can never be clicked as the row's evidence.
  const candidateEvidence = pageSize
    ? pageEvidence.filter((l) => l.entity_id === selectedEntityId)
      .flatMap((link) => (link.candidates ?? []).flatMap((region, i) => {
        const box = denormalizeBBox(region.bbox_normalized, pageSize)
        return box ? [{ link, region, box, key: `${link.id}_c${i}` }] : []
      }))
    : []
  const pageStructures = pageSize
    ? structureRegionsForPage(structures, page).flatMap((r) => {
      const box = denormalizeBBox(r.bbox_normalized, pageSize)
      return box ? [{ region: r, box }] : []
    })
    : []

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

  /** Put a page-space point in the middle of the canvas, keeping the zoom. */
  const centerOn = useCallback((p: PagePoint) => {
    const r = rect()
    setTf((prev) => ({
      ...prev,
      tx: r.width / 2 - p.x * prev.scale,
      ty: r.height / 2 - p.y * prev.scale,
    }))
  }, [])

  // "Show me this row on the drawing." Only ever centres on a REAL box; when
  // the row has no coordinates the caller has still switched to the right
  // page, and the view is deliberately left alone.
  useEffect(() => {
    if (!focusNonce || !pageSize || !selectedEntityId) return
    const link = pageEvidence.find((l) => l.entity_id === selectedEntityId)
    const c = link ? evidenceCenter(link, pageSize) : null
    if (c) {
      // set-state-in-effect: this effect is a one-shot imperative command
      // ("centre on this"), not derived state — the nonce IS the message.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setLayers((prev) => (prev.aiEvidence ? prev : { ...prev, aiEvidence: true }))
      centerOn(c)
    }
    // Re-running on nonce alone is the point: same row, focus again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusNonce])

  /** Abandon anything in progress without persisting it. */
  const cancelInProgress = useCallback(() => {
    setPtA(null); setPtB(null); setPendingCal(null); setCalError('')
    setDraft(null); dragStart.current = null
    setNoteDraft(null); setConfirmClear(false)
    setChain([]); setCountLabel('')
  }, [])

  // Changing sheet clears transient state; saved markup reloads from props.
  // Keyed on the path, not the signed URL: a re-mint must not throw away a
  // measurement or markup the user is halfway through.
  useEffect(() => { cancelInProgress(); setSelectedId(null) }, [page, srcPath, cancelInProgress])

  // Escape cancels the current operation, then clears the selection.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      // A mounted workspace may be hidden while the detailer uses another
      // mode. Enter/Escape there must not commit or discard this plan's draft.
      if (canvasRef.current?.closest('[hidden]')) return
      if (e.key === 'Enter' && chain.length && !noteDraft && pendingCal == null) {
        commitChain(); return
      }
      if (e.key !== 'Escape') return
      if (draft || ptA || chain.length || pendingCal != null || noteDraft || confirmClear) cancelInProgress()
      else setSelectedId(null)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
    // commitChain closes over the live chain/tool; re-bound on each change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft, ptA, chain, pendingCal, noteDraft, confirmClear, cancelInProgress])

  // Refit on viewport resize so the sheet never ends up stranded off-screen.
  useLayoutEffect(() => {
    const el = canvasRef.current
    if (!el || !pageSize) return
    const ro = new ResizeObserver(() => setTf((prev) => {
      // Only rescue a view that is now smaller than fit-page; never undo a
      // zoom the user chose.
      const fitted = fitPage(pageSize, rect())
      return prev.scale < fitted.scale ? fitted : prev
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
    setLoadedSrc(src)
    setLoadedPath(srcPath)
    setFailedSrc(null)
    onPageSize?.(size)
    const fitKey = `${srcPath}:${size.w}x${size.h}`
    if (fittedFor.current === fitKey) return
    fittedFor.current = fitKey
    // Open at fit-WIDTH, not fit-page. A sheet is worked on by reading detail,
    // and fit-page on a portrait sheet in a wide workspace leaves the drawing
    // too small to read — you would zoom in immediately every time. Scrolling
    // down a full-width sheet is how every other plan tool behaves.
    const r = rect()
    const byWidth = fitWidth(size, r)
    const byPage = fitPage(size, r)
    // ...unless the sheet is landscape, where fit-page already fills the width.
    setTf(byWidth.scale > byPage.scale ? byWidth : byPage)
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
      const hit = readOnly ? null : pickMarkup(pageMarkups, p, HIT_SLOP_SCREEN_PX / tf.scale)?.id ?? null
      setSelectedId(hit)
      if (!hit) onDrawingPoint?.(page, p)
      return
    }
    if (tool === 'point') { emit('point', { x: p.x, y: p.y }); return }
    if (tool === 'note') { setNoteDraft({ at: p, text: '' }); return }

    // Takeoff chains: each click appends a vertex / marker. The run is
    // committed explicitly (Finish, Enter or double-click) so a stray click
    // never ends a measurement early.
    if (MULTI_POINT_TOOLS.has(tool)) { setChain((prev) => [...prev, p]); return }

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
    if (!tiny) {
      emit(tool === 'freehand' ? 'freehand'
        : tool === 'rect_area' ? 'rect_area' : 'rectangle', draft)
    }
    dragStart.current = null
    setDraft(null)
  }

  /** Minimum vertices before a chain can be committed. */
  function chainMinPoints(t: PlanTool): number {
    return t === 'area' ? 3 : t === 'polyline' ? 2 : 1
  }

  /** Commit the in-progress polyline / area / count group. */
  function commitChain() {
    if (!MULTI_POINT_TOOLS.has(tool) || chain.length < chainMinPoints(tool)) return
    if (tool === 'polyline') emit('polyline', { points: chain })
    else if (tool === 'area') emit('area', { points: chain })
    else if (tool === 'count') {
      emit('count_group', { points: chain }, { label: countLabel.trim() || 'Count' })
    }
    setChain([]); setCountLabel('')
  }

  /** Drop the last vertex of the chain (per-marker undo while placing). */
  function undoChainPoint() { setChain((prev) => prev.slice(0, -1)) }

  /**
   * Remove ONE marker from a saved count group; the group's count is derived
   * from its points, so the tally updates itself. Removing the last marker
   * deletes the whole group rather than leaving an empty one behind.
   */
  function deleteCountMarker(m: Markup, index: number) {
    const pts = (m.geometry as PathGeometry).points ?? []
    const next = pts.filter((_, i) => i !== index)
    if (!next.length) { onMarkupDelete?.(m.id); setSelectedId(null); return }
    onMarkupUpdate?.({ ...m, geometry: { points: next } })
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
    ['polyline', 'Polyline', calibration ? 'Click along a run; Enter or Finish to total it' : 'Calibrate this sheet first'],
    ['area', 'Area', calibration ? 'Click a closed shape; Enter or Finish for its area' : 'Calibrate this sheet first'],
    ['rect_area', 'Rect area', calibration ? 'Drag a rectangle to get its area' : 'Calibrate this sheet first'],
    ['count', 'Count', 'Click each instance; Enter or Finish to save the group'],
  ]

  // Takeoff tools need a scale before they can report anything real. Count is
  // exempt: a tally is a tally.
  const needsScale = (t: PlanTool) =>
    (t === 'measure' || t === 'polyline' || t === 'area' || t === 'rect_area') && !calibration

  const pageTakeoffs = pageMarkups.filter((m) => TAKEOFF_TYPES.has(m.type))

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
      const points = (g as PathGeometry).points
      // A count group is a set of independent markers, not a path.
      if (cls.includes('mk-count_group')) {
        return <g key={key} className={cls}>
          {points.map((p, i) => (
            <circle key={i} cx={p.x} cy={p.y} r={7 * inv} strokeWidth={2 * inv} />
          ))}
        </g>
      }
      const pts = points.map((p) => `${p.x},${p.y}`).join(' ')
      // Areas close back to the first vertex; polylines and freehand do not.
      if (cls.includes('mk-area')) {
        return <polygon key={key} className={cls} points={pts} strokeWidth={2 * inv} />
      }
      const width = cls.includes('mk-freehand') ? 6 : 2
      return <polyline key={key} className={cls} points={pts} fill="none" strokeWidth={width * inv} />
    }
    if (isPoint(g)) {
      return <circle key={key} className={cls} cx={(g as PagePoint).x} cy={(g as PagePoint).y}
        r={7 * inv} strokeWidth={2 * inv} />
    }
    return null
  }

  return (
    <div className="plan-viewer">
      {/* Vertical tool rail. Tools are a fixed palette, so they belong in a
          column that never reflows — the old wrapping toolbar grew to three
          rows on a narrow pane and ate the sheet's vertical space. */}
      <div className="plan-rail">
        <div className="plan-tools">
          {TOOLS.filter(([t]) => !readOnly || t === 'pan' || t === 'select').map(([t, label, title]) => (
            <button
              key={t}
              className={`plan-tool${tool === t ? ' is-active' : ''}`}
              onClick={() => selectTool(t)}
              title={title}
              disabled={needsScale(t)}
            >
              <svg className="plan-tool-ico" viewBox="0 0 16 16" aria-hidden="true">
                {TOOL_ICONS[t]}
              </svg>
              <span>{label}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="plan-main">
        <div className="plan-topbar">
        <div className="plan-zoom">
          <button className="plan-tool" onClick={() => setTf((p) => zoomByAtCenter(p, 1 / ZOOM_STEP, rect()))} title="Zoom out">−</button>
          <span className="plan-zoom-pct mono">{zoomPct}%</span>
          <button className="plan-tool" onClick={() => setTf((p) => zoomByAtCenter(p, ZOOM_STEP, rect()))} title="Zoom in">+</button>
          <button className="plan-tool" onClick={doFitWidth} title="Fit width">Fit width</button>
          <button className="plan-tool" onClick={() => doFitPage()} title="Fit page">Fit page</button>
          <button className="plan-tool" onClick={() => doFitPage()} title="Reset view">Reset</button>
        </div>
        {/* Layer visibility. AI evidence is deliberately its own switch and
            its own colour: what the model claims must stay distinguishable
            from what a person drew. */}
        <div className="plan-layers">
          {([
            ['aiEvidence', `AI evidence${drawnEvidence.length ? ` (${drawnEvidence.length})` : ''}`,
              'Regions the extraction cited for rows on this page'],
            // Offered only when the job actually has structure geometry —
            // no dead switch on jobs that recorded none.
            ...(pageStructures.length
              ? [['structures', `Structures (${pageStructures.length})`,
                  'Structure/detail regions the extraction recorded. Context only — not bar evidence.'] as
                  [keyof LayerVisibility, string, string]]
              : []),
            // View only: these switches show only when the page still has old markup.
            ...(!readOnly || pageMarkups.length
              ? [['userMarkup', 'Markup', 'Your rectangles, points and notes'],
                  ['measurements', 'Measurements', 'Distances, areas and counts']] as [keyof LayerVisibility, string, string][]
              : []),
          ] as [keyof LayerVisibility, string, string][]).map(([k, label, title]) => (
            <button key={k} className={`plan-layer${layers[k] ? ' is-on' : ''}`} title={title}
              onClick={() => setLayers((p) => ({ ...p, [k]: !p[k] }))}>
              {label}
            </button>
          ))}
        </div>
        {!readOnly && <div className="plan-scale-state">
          {calibration ? (
            <span className={`plan-cal ${pageScale?.status === 'suggested' ? 'suggested' : 'ok'}`}
              title={`${formatFeetInches(calibration.refInches)} over ${Math.round(calibration.refPagePx)} page px`}>
              {/* The number AND where it came from: an estimator must never
                  mistake a machine's guess for a confirmed measuring basis. */}
              Scale: {pageScale?.label || 'set by calibration'}
              <span className="plan-scale-src">
                Source: {sourceLabel(pageScale?.source ?? 'manual_calibration')}
                {pageScale?.status === 'suggested' && ' · unconfirmed'}
                {pageScale?.confidence != null && ` · ${Math.round(pageScale.confidence * 100)}%`}
              </span>
              <button className="plan-recal" onClick={() => { onCalibrationChange(page, null); selectTool('calibrate') }}>
                recalibrate
              </button>
              {onScaleEntry && (
                <button className="plan-recal" onClick={() => { setScaleOpen((v) => !v); setScaleError('') }}>
                  set scale
                </button>
              )}
            </span>
          ) : (
            <span className="plan-cal warn">
              Page {page} has no scale
              {onScaleEntry && (
                <button className="plan-recal" onClick={() => { setScaleOpen((v) => !v); setScaleError('') }}>
                  set scale
                </button>
              )}
            </span>
          )}
          {pageTakeoffs.length > 0 && (
            <span className="plan-markup-count">
              <button className="plan-recal" onClick={() => setShowResults((v) => !v)}>
                {showResults ? 'hide' : 'show'} takeoffs ({pageTakeoffs.length})
              </button>
            </span>
          )}
          {pageMarkups.length > 0 && (
            <span className="plan-markup-count">
              {pageMarkups.length} markup{pageMarkups.length === 1 ? '' : 's'} on this page
              <button className="plan-clear-page" onClick={() => setConfirmClear(true)}>clear page</button>
            </span>
          )}
        </div>}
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
          <img key={reloadNonce} src={src} alt={alt ?? `Sheet page ${page}`}
            onLoad={onImgLoad} onError={() => setFailedSrc(src)} draggable={false} />
          {children}

          {pageSize && (
            <svg className="plan-geom" width={pageSize.w} height={pageSize.h}>
              {/* AI evidence — the same page-space overlay path as user markup,
                  but a separate, separately toggleable layer, drawn beneath it
                  so a detailer's own marks always win visually. */}
              {/* Structure/detail context, beneath everything. Dotted and
                  unclickable so it can never be mistaken for, or act as, the
                  evidence for an individual bar. */}
              {layers.structures && pageStructures.map(({ region, box }) => (
                <rect key={region.id} className="mk mk-structure-region"
                  x={box.x} y={box.y} width={box.w} height={box.h}
                  strokeWidth={1.5 * inv}>
                  <title>{`${region.element_label || region.element_type} (structure)`}</title>
                </rect>
              ))}
              {layers.aiEvidence && drawnEvidence.map(({ link, region, box, key }) => (
                <rect
                  key={key}
                  className={'mk mk-ai-evidence'
                    + (region.primary ? '' : ' is-corroborating')
                    + (link.entity_id === selectedEntityId ? ' is-selected' : '')}
                  x={box.x} y={box.y} width={box.w} height={box.h}
                  strokeWidth={2 * inv}
                  onPointerDown={(e) => {
                    if (tool !== 'select' && tool !== 'pan') return
                    e.stopPropagation()
                    onEvidenceSelect?.(link)
                  }}
                >
                  <title>
                    {region.text || link.evidence_text || 'AI evidence'}
                    {region.primary ? '' : ` — also read from ${region.source_kind}`}
                  </title>
                </rect>
              ))}
              {layers.aiEvidence && candidateEvidence.map(({ region, box, key }) => (
                <rect key={key} className="mk mk-ai-candidate"
                  x={box.x} y={box.y} width={box.w} height={box.h}
                  strokeWidth={2 * inv}>
                  <title>{`Possible location (not confirmed by the extraction)${region.text ? `: ${region.text}` : ''}`}</title>
                </rect>
              ))}
              {/* Saved markup */}
              {pageMarkups.filter((m) => isLayerVisible(m.type, layers)).map((m) => renderGeom(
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

              {/* In-progress takeoff chain: committed vertices, the leg to the
                  cursor, and (for area) the closing leg so the shape reads as
                  the polygon it will become. */}
              {chain.length > 0 && (
                <g className="mk-chain">
                  {tool !== 'count' && (
                    <polyline className="mk mk-draft" fill="none" strokeWidth={2 * inv}
                      points={[...chain, ...(cursor ? [cursor] : [])].map((p) => `${p.x},${p.y}`).join(' ')} />
                  )}
                  {tool === 'area' && chain.length > 1 && (
                    <line className="mk mk-draft mk-close" strokeWidth={2 * inv}
                      x1={(cursor ?? chain[chain.length - 1]).x} y1={(cursor ?? chain[chain.length - 1]).y}
                      x2={chain[0].x} y2={chain[0].y} />
                  )}
                  {chain.map((p, i) => (
                    <circle key={i} className="mk mk-draft" cx={p.x} cy={p.y}
                      r={4 * inv} strokeWidth={2 * inv} />
                  ))}
                </g>
              )}
              {/* Two-click rubber band (calibrate / measure) */}
              {ptA && liveB && renderGeom({ a: ptA, b: liveB }, 'band',
                `mk mk-band ${tool === 'calibrate' ? 'is-cal' : 'is-measure'}`)}
            </svg>
          )}

          {/* Note text — counter-scaled so it stays legible at any zoom. */}
          {layers.userMarkup && pageMarkups.filter((m) => m.type === 'note').map((m) => {
            const g = m.geometry as PagePoint
            return (
              <div key={m.id} className={`mk-note-box${m.id === selectedId ? ' is-selected' : ''}`}
                style={{ left: g.x, top: g.y, transform: `scale(${inv})`, transformOrigin: '0 0' }}>
                {String(m.metadata?.text ?? '')}
              </div>
            )
          })}

          {/* Takeoff value labels — counter-scaled, and ALWAYS recomputed from
              the page's current calibration so an uncalibrated sheet can never
              show a real-world number left over from a previous scale. */}
          {layers.measurements && pageTakeoffs.map((m) => {
            const v = takeoffValue(m.type as TakeoffKind, m.geometry as never, calibration)
            if (v.needsCalibration) return null
            const b = markupBounds(m.geometry)
            if (!b) return null
            const label = m.type === 'count_group'
              ? `${String(m.metadata?.label ?? 'Count')}: ${v.display}`
              : v.display
            return (
              <div key={`${m.id}-val`} className="mk-measure-label mono"
                style={{
                  left: b.x + b.w / 2, top: b.y + b.h / 2,
                  transform: `scale(${inv})`, transformOrigin: '0 0',
                }}>
                {label}
              </div>
            )
          })}
        </div>

        {imgState === 'loading' && loadedPath !== srcPath && (
          <div className="plan-state" role="status">
            <span className="plan-state-spinner" aria-hidden="true" />
            {loadingLabel ?? `Loading sheet ${page}…`}
          </div>
        )}
        {imgState === 'error' && (
          <div className="plan-state is-error" role="alert">
            <span>Could not load sheet {page}.</span>
            <button className="plan-tool" onClick={async () => {
              setFailedSrc(null)
              // Re-mint first: replaying the same expired URL would just fail.
              await onRetryLoad?.()
              setReloadNonce((n) => n + 1)
            }}>Retry</button>
          </div>
        )}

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

        {/* Stated drawing scale. Needs the page's paper size: an architectural
            scale is defined against paper inches, page space is pixels. */}
        {scaleOpen && (
          <div className="plan-scale-entry" onPointerDown={(e) => e.stopPropagation()}>
            <div className="plan-scale-head">Set drawing scale · page {page}</div>
            {pxPerPaperInch ? (
              <>
                <div className="plan-scale-grid">
                  {[...ARCHITECTURAL_SCALES, ...ENGINEERING_SCALES].map((sc) => (
                    <button key={sc.label} className="plan-tool"
                      onClick={() => { onScaleEntry?.(page, sc.label); setScaleOpen(false) }}>
                      {sc.label}
                    </button>
                  ))}
                </div>
                <div className="plan-scale-custom">
                  <input value={scaleInput} placeholder={`or type: 1/4" = 1'-0"`}
                    onChange={(e) => { setScaleInput(e.target.value); setScaleError('') }}
                    onKeyDown={(e) => {
                      if (e.key !== 'Enter') return
                      if (parseScale(scaleInput) == null) { setScaleError('Not a scale we can read.'); return }
                      onScaleEntry?.(page, scaleInput); setScaleOpen(false); setScaleInput('')
                    }} />
                  <button className="plan-tool is-active" onClick={() => {
                    if (parseScale(scaleInput) == null) { setScaleError('Not a scale we can read.'); return }
                    onScaleEntry?.(page, scaleInput); setScaleOpen(false); setScaleInput('')
                  }}>Apply</button>
                  <button className="plan-tool" onClick={() => setScaleOpen(false)}>Close</button>
                </div>
                {scaleError && <div className="plan-cal-error">{scaleError}</div>}
              </>
            ) : (
              <div className="plan-scale-unavailable">
                This page's paper size is unavailable, so a stated scale cannot be
                converted. Use two-point Calibrate instead.
                <button className="plan-tool" onClick={() => setScaleOpen(false)}>Close</button>
              </div>
            )}
          </div>
        )}

        {/* Live takeoff-in-progress bar: running total, Finish, undo, cancel. */}
        {chain.length > 0 && (
          <div className="plan-chain-bar" onPointerDown={(e) => e.stopPropagation()}>
            {tool === 'count' ? (
              <>
                <label htmlFor="plan-count-label">Group</label>
                <input id="plan-count-label" value={countLabel} placeholder="Dowels"
                  onChange={(e) => setCountLabel(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter') commitChain() }} />
                <span className="mono">{chain.length} placed</span>
              </>
            ) : (
              <span className="mono">
                {takeoffValue(
                  tool === 'area' ? 'area' : 'polyline',
                  { points: cursor ? [...chain, cursor] : chain },
                  calibration,
                ).display}
                {tool === 'area' ? ' (area)' : ' (running)'}
              </span>
            )}
            <button className="plan-tool is-active" onClick={commitChain}
              disabled={chain.length < chainMinPoints(tool)}>Finish</button>
            <button className="plan-tool" onClick={undoChainPoint}>Undo point</button>
            <button className="plan-tool" onClick={cancelInProgress}>Cancel</button>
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

        {/* Compact takeoff results for THIS page — a list, not a spreadsheet. */}
        {showResults && pageTakeoffs.length > 0 && (
          <div className="plan-results" onPointerDown={(e) => e.stopPropagation()}>
            <div className="plan-results-head">
              <span>Takeoffs · page {page}</span>
              <button className="plan-recal" onClick={() => setShowResults(false)}>close</button>
            </div>
            <ul>
              {/* Not gated by the layer toggle: this panel is opened
                  explicitly, and hiding the overlay should not empty it. */}
              {pageTakeoffs.map((m) => {
                const v = takeoffValue(m.type as TakeoffKind, m.geometry as never, calibration)
                return (
                  <li key={m.id}
                    className={m.id === selectedId ? 'is-selected' : ''}
                    onClick={() => { setSelectedId(m.id); selectTool('select') }}>
                    <span className="t-kind mono">
                      {m.type === 'count_group' ? String(m.metadata?.label ?? 'Count') : m.type}
                    </span>
                    <span className={`t-val mono${v.needsCalibration ? ' needs-scale' : ''}`}>
                      {v.needsCalibration ? 'needs scale' : v.display}
                    </span>
                  </li>
                )
              })}
            </ul>
          </div>
        )}

        {/* Selected-markup actions */}
        {selected && !noteDraft && !readOnly && (
          <div className="plan-sel-actions"
            onPointerDown={(e) => e.stopPropagation()}>
            <span className="mono">
              {selected.type === 'count_group'
                ? String(selected.metadata?.label ?? 'Count')
                : selected.type}
            </span>
            {TAKEOFF_TYPES.has(selected.type) && (() => {
              const v = takeoffValue(selected.type as TakeoffKind, selected.geometry as never, calibration)
              const sides = selected.type === 'rect_area'
                ? rectSides(selected.geometry as never, calibration) : null
              return (
                <span className="mono t-val">
                  {v.needsCalibration ? 'needs scale' : v.display}
                  {sides && ` (${sides.w} x ${sides.h})`}
                </span>
              )
            })()}
            {selected.type === 'count_group' && (
              <button className="plan-tool" title="Remove the last marker from this group"
                onClick={() => deleteCountMarker(
                  selected, ((selected.geometry as PathGeometry).points?.length ?? 1) - 1,
                )}>Remove marker</button>
            )}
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
    </div>
  )
}
