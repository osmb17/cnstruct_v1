import { useEffect, useMemo, useRef, useState } from 'react'
import { announceProJobsChanged } from '../lib/proJobsWatch'
import {
  proHealthOk, uploadProJob, pollProJob, getProArtifacts, getProRows, extractProJob,
  proArtifactUrl, proPageImageUrl, proXlsxUrl, overrideProRow, acceptProRows,
  primeProJobToken,
  getProProgress, getProJob, PRO_BASE,
  listProMarkups, saveProMarkup, deleteProMarkup, clearProMarkups,
  getProCalibrations, saveProCalibration, clearProCalibration, getProPageInfo, getProAudit,
  getProSheets,
  reviewProRow, getProEvidenceAt, proReviewerId,
  loadProRowsWithReview, proSessionModel, ProApiError,
} from '../proApi'
import { readProJobRoute, writeProJobRoute } from '../lib/proJobRoute'
import type { ProJobRoute } from '../lib/proJobRoute'
import type { ProEngineReview, ProProgressEvent, ProSheetIdentity, ProTemplateCard } from '../proApi'
import type { ProJob, ProArtifact, ProRow } from '../proApi'
import { downloadBarsExport, saveReview } from '../api'
import type { ReviewRowIn, ShopBarIn } from '../api'
import { getJobFeedback, setJobFeedback } from '../proApi'
import BarlistTable from './BarlistTable'
import PlanViewer from './PlanViewer'
import StudioViewer from '../takeoff/studio/StudioViewer'
import type { StudioHandle, StudioStatus } from '../takeoff/studio/StudioViewer'
import StudioFrame from '../takeoff/studio/StudioFrame'
import type { FrameGroup, FrameTone } from '../takeoff/studio/StudioFrame'
import ZoomCheck from '../takeoff/studio/ZoomCheck'
import { FRAME_ICONS } from '../takeoff/studio/frameIcons'
import { guardLeave, leaveCheckActive } from '../takeoff/studio/leaveGuard'
import { getMarkedCopies } from '../takeoff/studio/studioApi'
import type { MarkedCopies } from '../takeoff/studio/studioApi'
import { sentText } from '../takeoff/studio/studioText'
import { MARKUP_BUNDLE_URL, markupBundleUsable } from '../takeoff/studio/config'
import SheetSidebar from './SheetSidebar'
import { buildSheetList, sheetContext, stepSheet } from '../lib/sheets'
import type { Calibration, Size } from '../lib/planCoords'
import type { Markup } from '../lib/markup'
import type { PageScale, ScaleSource } from '../lib/scale'
import { pageScaleFromCalibration, pageScaleFromEntry, statusForSource, toCalibration } from '../lib/scale'
import type { ReviewFilter } from '../lib/review'
import {
  DERIVED_FIELDS, REVIEWABLE_FIELDS, REVISABLE_FIELDS, cellText, changedFields, isRevisableField,
  matchesReviewFilter, nextUnreviewed, reviewProgress, reviewStatusOf, revisionNotice, stepRow,
} from '../lib/review'
import type { EvidenceLink, RowLike, StructureRegion } from '../lib/evidence'
import {
  evidenceCoverage, evidenceLinksFromRows, linkForEntity, structureRegionsFromAudit,
} from '../lib/evidence'
import ProRayPanel from './ProRayPanel'
import { EvidenceLookupResult, EvidenceStatusPanel } from './EvidenceReview'
import type { LookupState } from './EvidenceReview'
import type { PagePoint } from '../lib/planCoords'
import EngineReviewPanel from './EngineReviewPanel'
import ClearanceApprovalPanel from './ClearanceApprovalPanel'
import ProModelNotice from './ProModelNotice'
import type { Bar, LegValue } from '../types'
import { parseFtInFeet, fmtInches } from '../lib/fmt'
import { claimBackspace, historyDepth } from '../lib/backGuard'

const MODELS = [
  { value: 'claude-sonnet-5-5', label: 'Claude Sonnet 5.5' },
  { value: 'claude-sonnet-4-6', label: 'Claude 4.6' },
  { value: 'claude-opus-5-5', label: 'Claude Opus 5.5' },
]

// PRO renders the SAME BarlistTable as the classic generator, so the two
// modes read identically. Extraction rows map onto the classic Bar shape via
// the engine-faithful feet-inches helpers in lib/fmt.

const EMPTY_LEG: LegValue = { in: null, fmt: '' }

function legFromCell(raw: unknown): LegValue {
  const ft = parseFtInFeet(cellStr(raw) || null)
  if (ft == null || ft <= 0) return EMPTY_LEG
  const inches = ft * 12
  return { in: inches, fmt: fmtInches(inches) }
}

function proRowToBar(r: ProRow): Bar {
  const lenRaw = cellStr(r.CutLengthFinal) || cellStr(r.CutLength)
  const lenFt = parseFtInFeet(lenRaw || null)
  const lenIn = lenFt != null && lenFt > 0 ? lenFt * 12 : 0
  return {
    mark: cellStr(r.BarMark),
    size: cellStr(r.BarSize),
    qty: Math.round(Number(r.Quantity) || 0),
    length_in: lenIn,
    length: lenIn ? fmtInches(lenIn) : lenRaw,
    shape: cellStr(r.BarShape) || 'Str',
    bend_type: cellStr(r.BendType),
    shape_uri: '',
    bend_num: cellStr(r.BendChartType) || cellStr(r.BendType),
    legs: {
      a: legFromCell(r.DimA),
      b: legFromCell(r.DimB),
      c: legFromCell(r.DimC),
      d: EMPTY_LEG, e: EMPTY_LEG, f: EMPTY_LEG,
      g: legFromCell(r.DimG),
      o: EMPTY_LEG, k: EMPTY_LEG, j: EMPTY_LEG, r: EMPTY_LEG, h: EMPTY_LEG,
    },
    notes: cellStr(r.Location),
    ref: cellStr(r.GoverningDetailRef),
    review_flag: flaggedReason(r),
    source_rule: 'cnstructpro_extraction',
  }
}

// Fields an estimator can correct in place. Each save PATCHes an override —
// the underlying barlist.csv is never rewritten, so the original extraction
// stays auditable and the correction is a recorded (predicted, corrected) pair.
const EDIT_FIELDS: { key: string; label: string }[] = [
  { key: 'BarMark', label: 'Mark' },
  { key: 'BarSize', label: 'Size' },
  { key: 'Quantity', label: 'Qty' },
  { key: 'BendChartType', label: 'Type' },
  { key: 'DimA', label: 'A' },
  { key: 'DimB', label: 'B' },
  { key: 'DimC', label: 'C' },
  { key: 'DimG', label: 'G' },
  // No cut length here: a length change is a customer revision (Review → Revise),
  // which keeps the drawing value and keeps every cut length consistent.
  { key: 'Location', label: 'Location' },
]

// Best-effort parse of the LLM-returned row bbox (image pixels: x, y, w, h).
// Often absent — the column exists but the model doesn't always return a box,
// so the overlay is a bonus, not the primary evidence.
function parseBBox(raw: unknown): { x: number; y: number; w: number; h: number } | null {
  if (raw == null) return null
  const s = String(raw).trim()
  if (!s || s.toLowerCase() === 'nan') return null
  const nums = s.match(/-?\d+(?:\.\d+)?/g)
  if (!nums || nums.length < 4) return null
  const [x, y, w, h] = nums.slice(0, 4).map(Number)
  if (![x, y, w, h].every(Number.isFinite) || w <= 0 || h <= 0) return null
  return { x, y, w, h }
}

// Pipeline milestones in order (stage keys from src/pipeline.py _progress calls).
const PIPELINE_STAGES = [
  { key: 'rendering_pdf', label: 'Read pages' },
  { key: 'routing_pages', label: 'Route' },
  { key: 'extracting', label: 'Extract' },
  { key: 'cross_page', label: 'Resolve refs' },
  { key: 'calculating', label: 'Calculate' },
]

// Best-effort client-side PDF page count — no pdf.js dependency. Prefers the
// linearization dict's /N (exact), else the page-tree /Count. Returns null
// rather than guessing when neither parses; the count is informational only.
async function pdfPageCount(f: File): Promise<number | null> {
  try {
    const MAX = 24 * 1024 * 1024
    let text: string
    if (f.size <= MAX) {
      text = new TextDecoder('latin1').decode(new Uint8Array(await f.arrayBuffer()))
    } else {
      const head = new Uint8Array(await f.slice(0, 8 * 1024 * 1024).arrayBuffer())
      const tail = new Uint8Array(await f.slice(f.size - 8 * 1024 * 1024).arrayBuffer())
      text = `${new TextDecoder('latin1').decode(head)}\n${new TextDecoder('latin1').decode(tail)}`
    }
    const lin = /\/Linearized\b[^>]{0,200}?\/N\s+(\d+)/.exec(text)
    if (lin) return parseInt(lin[1], 10)
    let best: number | null = null
    for (const re of [
      /\/Type\s*\/Pages\b[^>]{0,400}?\/Count\s+(\d+)/g,
      /\/Count\s+(\d+)[^>]{0,400}?\/Type\s*\/Pages\b/g,
    ]) {
      for (const m of text.matchAll(re)) {
        const n = parseInt(m[1], 10)
        if (best === null || n > best) best = n
      }
    }
    return best
  } catch {
    return null
  }
}

function formatBytes(n: number): string {
  if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`
  return `${(n / (1024 * 1024)).toFixed(1)} MB`
}

const TRUTHY = new Set(['true', '1', 'yes'])
function isTruthyFlag(v: unknown): boolean {
  return TRUTHY.has(String(v ?? '').trim().toLowerCase())
}

function flaggedReason(r: ProRow): string {
  return isTruthyFlag(r.NeedsReview) ? String(r.NeedsReviewReason ?? 'flagged') : ''
}

// Pandas serializes empty cells as "nan" — treat those as blank.
function cellStr(v: unknown): string {
  const s = String(v ?? '').trim()
  return s.toLowerCase() === 'nan' ? '' : s
}

// Map one extraction row onto the classic engine's bars-export payload. The
// server re-validates (size/qty/length) and rejects unusable rows by mark.
function rowToShopBar(r: ProRow): ShopBarIn {
  return {
    mark: cellStr(r.BarMark),
    size: cellStr(r.BarSize),
    qty: Math.round(Number(r.Quantity) || 0),
    length: cellStr(r.CutLengthFinal) || cellStr(r.CutLength),
    shape: cellStr(r.BarShape),
    bend_type: cellStr(r.BendChartType) || cellStr(r.BendType),
    leg_a: cellStr(r.DimA),
    leg_b: cellStr(r.DimB),
    leg_c: cellStr(r.DimC),
    leg_g: cellStr(r.DimG),
    notes: cellStr(r.Location),
    ref: cellStr(r.GoverningDetailRef),
    review_flag: flaggedReason(r),
  }
}

function statusClass(status: string): string {
  const s = status.toLowerCase()
  if (['queued', 'processing'].includes(s)) return 'status-processing'
  if (s === 'rendered') return 'status-rendered'
  if (s === 'completed') return 'status-completed'
  if (s === 'failed') return 'status-failed'
  return ''
}

function modelLabel(v?: string | null): string {
  return MODELS.find((m) => m.value === v)?.label ?? (v || '—')
}

// Filter token: 'all' | 'review' | 's:<StructureLabel>' | 'ref:<DetailRef>'.
type RowFilter = string

// Does this row cite the given detail ref (as governing detail or plan view)?
function rowCitesRef(r: ProRow, ref: string): boolean {
  return cellStr(r.GoverningDetailRef) === ref || cellStr(r.PlanViewRef) === ref
}

// PDF Studio answered for a job in this tab, so the next job's frame shows at
// once instead of after its own probe (which still decides).
let studioSeenOn = false

const readStudioView = () => new URL(window.location.href).searchParams.get('proView') === 'studio'
// The pages step of a sent job is marked "PDF Studio is one Back behind". The
// mark also records the step it was written on (the history depth): a state
// copied onto a later step by other navigation still carries `studioBehind`,
// but there the step behind is something else, so the mark does not count.
function studioBehindMark(jobId: string): { studioBehind: string; studioBehindAt: number } {
  return { studioBehind: jobId, studioBehindAt: historyDepth() + 1 }
}
function studioIsBehind(jobId: string): boolean {
  const st = window.history.state as Record<string, unknown> | null
  const depth = historyDepth()
  return !!st && st.studioBehind === jobId && depth > 0 && st.studioBehindAt === depth
}
function studioHref(studio: boolean): string {
  const url = new URL(window.location.href)
  if (studio) url.searchParams.set('proView', 'studio')
  else url.searchParams.delete('proView')
  return url.pathname + url.search + url.hash
}

// seedJobId: a PRO job started elsewhere (an order attachment sent to PRO) —
// adopted on mount so the handoff lands straight in the results workspace.
export default function CnstructPro({ seedJobId = null, seedNonce = 0, mascot = null, active = true, onOpenCard }: {
  seedJobId?: string | null
  /** Opens a refused cage's pre-fill in the Classic form (App switches tools). */
  onOpenCard?: (card: ProTemplateCard, name: string) => void
  /** Bumped by the Takeoff jobs tray so asking for the same job again (after
   *  leaving it for a new upload) reopens it. */
  seedNonce?: number
  mascot?: string | null
  /** Takeoff is the tool on screen (it stays mounted, hidden, behind the
   *  others): its page-wide keys act only then. */
  active?: boolean
}) {
  const [backendOk, setBackendOk] = useState<boolean | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [dragOver, setDragOver] = useState(false)
  // Model + OCR are deliberately NOT user-facing: the server default model is
  // ours to tune, and the pipeline already auto-OCRs weak-text pages. Both stay
  // as API params for debugging via curl.

  // Preparation is upload + render only. It never extracts: that is what
  // Generate Barlist does, and it is the step that costs credits.
  const [prepPhase, setPrepPhase] = useState<'idle' | 'uploading' | 'preparing' | 'error'>('idle')
  const preparingRef = useRef(false)
  // Which operation the progress panel is describing. Preparation renders
  // sheets; only Generate Barlist runs the extraction pipeline, and showing
  // its stages during a render would claim work that is not happening.
  const [extractionStarted, setExtractionStarted] = useState(false)

  const [job, setJob] = useState<ProJob | null>(null)

  // Fetch this job's signed-URL token before the sheet image or any download
  // link is built. The token is what authorises those browser-loaded URLs now
  // that the shared key no longer rides in them; primeProJobToken caches per
  // job, so re-renders do not re-request, and a failure just leaves the old
  // key path in place rather than breaking the viewer.
  // Bumped whenever a fresh token is minted so every signed URL is rebuilt.
  const [tokenNonce, setTokenNonce] = useState(0)

  useEffect(() => {
    const id = job?.job_id
    if (!id) return
    let alive = true
    const prime = async (force = false) => {
      await primeProJobToken(id, { force })
      if (alive) setTokenNonce((n) => n + 1)
    }
    void prime()
    // The signature lives INSIDE the sheet <img> URL and the server expires it
    // after 15 minutes. Priming only on job change meant that browsing a large
    // set for longer than that made every NOT-YET-CACHED sheet 401 — the
    // sheets already on screen kept working, so it looked like one bad page
    // rather than an expired token. Re-mint on a timer well inside the TTL.
    const t = window.setInterval(() => { void prime(true) }, 9 * 60 * 1000)
    return () => { alive = false; window.clearInterval(t) }
  }, [job?.job_id])

  // Links are signed per resource. When the job reaches a new state (sheets
  // rendered, barlist ready) new sheets and downloads exist that the last
  // mint could not sign, so re-mint once on each status change.
  const linkStatus = job?.status
  useEffect(() => {
    const id = job?.job_id
    if (!id || !linkStatus) return
    let alive = true
    void primeProJobToken(id, { force: true }).then(() => { if (alive) setTokenNonce((n) => n + 1) })
    return () => { alive = false }
  }, [linkStatus, job?.job_id])

  /**
   * Sheet image URL, rebuilt whenever the token changes. tokenNonce is read
   * (not appended) so the browser cache still works — the signature itself is
   * what changes when a new token is minted.
   */
  function sheetImageUrl(page: number): string {
    void tokenNonce
    return job ? proPageImageUrl(job.job_id, page) : ''
  }

  /** A sheet failed to load: mint a new token and rebuild its URL. */
  async function refreshJobToken() {
    const id = job?.job_id
    if (!id) return
    await primeProJobToken(id, { force: true })
    setTokenNonce((n) => n + 1)
  }

  // Safety net: a job that has reached a terminal state is not "busy", whatever
  // happened to the run that adopted it. Without this, opening a job by URL
  // could strand busy=true and leave Generate Barlist disabled forever — the
  // seed effect's abort guard can skip its own finally, and StrictMode's
  // second pass returns early on the seededRef guard so nobody clears it.
  useEffect(() => {
    const st = job?.status
    if (st === 'rendered' || st === 'completed' || st === 'failed') setBusy(false)
  }, [job?.status])

  // Load this job's saved plan-workspace state (markup + per-page scale) when
  // the job changes. This is what makes markup survive navigation and reload.
  useEffect(() => {
    const jobId = job?.job_id
    if (!jobId) { setMarkups([]); setCalByPage({}); return }
    void reloadPlanState(jobId)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.job_id])
  const [artifacts, setArtifacts] = useState<ProArtifact[]>([])
  const [rows, setRows] = useState<ProRow[] | null>(null)
  // Cages withheld from fabrication. Kept apart from rows: they are review
  // items, never bars, and never count as extracted or approved.
  const [engineReview, setEngineReview] = useState<ProEngineReview[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Non-error feedback (e.g. what the engine recalculated after a correction).
  const [notice, setNotice] = useState<string | null>(null)
  const [filter, setFilter] = useState<RowFilter>('all')
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null)
  const [pageNum, setPageNum] = useState<number>(1)
  // Sheet scale is per page and lives with the job on screen. Stored against
  // canonical page-space distance, so zoom/pan/resize never disturb it.
  const [calByPage, setCalByPage] = useState<Record<number, Calibration | null>>({})
  // Plan-workspace markup for the whole job (PlanViewer filters to its page).
  const [markups, setMarkups] = useState<Markup[]>([])
  // Full scale record per page (ratio + source + trust), and the paper-size
  // measurement a stated scale needs to become a measuring basis.
  const [scaleByPage, setScaleByPage] = useState<Record<number, PageScale | null>>({})
  const [pxPerInchByPage, setPxPerInchByPage] = useState<Record<number, number | null>>({})
  // Rendered pixel size per page — the basis AI evidence boxes are normalised
  // against, so a re-render at a different DPI cannot move them.
  const [pageSizeByPage, setPageSizeByPage] = useState<Record<number, Size>>({})
  // Bumped to ask the viewer to centre on the selected row's evidence.
  const [focusNonce, setFocusNonce] = useState(0)

  // ── PDF Studio as the drawing viewer (takeoff/studio) ─────────────────────
  // On only when the PRO backend answers this job's marked-copies route (its
  // switch CNSTRUCT_TAKEOFF_PDF_STUDIO) and this site has a PDF Studio bundle
  // to frame. Off, or no answer: this screen is exactly what it was without
  // PDF Studio, and without a bundle the backend is not even asked.
  //   Before sending ("Sheets ready"): PDF Studio replaces the sheet viewer.
  //   After sending: the pages, view only. A button, Backspace and the
  //   browser's Back open the job's PDF Studio view, which is its own history
  //   step (?proView=studio) with full access; the AI read the original, so
  //   saves there never change the barlist.
  const studioJobId = job?.job_id ?? null
  const studioJobStatus = job?.status
  const [studioProbe, setStudioProbe] = useState<{ jobId: string; copies: MarkedCopies | null } | null>(null)
  const [studioTick, setStudioTick] = useState(0)
  const [studioUsable] = useState(() => markupBundleUsable(MARKUP_BUNDLE_URL))
  useEffect(() => {
    if (!studioJobId || !studioUsable) return
    let live = true
    // A job that has shown PDF Studio keeps it: a failed re-read must not close an open drawing.
    const settle = (copies: MarkedCopies | null) => {
      if (!live) return
      if (copies) studioSeenOn = true
      setStudioProbe((prev) => (!copies && prev?.jobId === studioJobId && prev.copies ? prev : { jobId: studioJobId, copies }))
    }
    getMarkedCopies(studioJobId).then(settle, () => settle(null))
    return () => { live = false }
    // The status is here so the "sent" record is read again once the job goes to AI takeoff.
  }, [studioJobId, studioJobStatus, studioTick, studioUsable])
  const studioAnswer = studioProbe && studioProbe.jobId === studioJobId ? studioProbe : null
  const studioOn = !!job && studioUsable && (studioAnswer ? studioAnswer.copies !== null : studioSeenOn)
  const [studioView, setStudioView] = useState(readStudioView)
  const studioViewRef = useRef(studioView)
  useEffect(() => { studioViewRef.current = studioView })
  // A sent job: its barlist is on screen.
  const sentJobId = studioOn && job && rows ? job.job_id : null
  const sentStudio = !!sentJobId && studioView
  // PDF Studio is on screen: before sending, or a sent job's drawing reopened.
  const inStudio = studioOn && !!job && ((job.status === 'rendered' && !rows) || sentStudio)
  const studioRef = useRef<StudioHandle>(null)
  // What PDF Studio last said (opened, saved, refused), shown in the job frame.
  const [studioStatus, setStudioStatus] = useState<StudioStatus | null>(null)
  // Zoom check: the sheet whose page picture is open over PDF Studio, or null (every way out of PDF Studio closes it).
  const [zoomPage, setZoomPage] = useState<number | null>(null)
  // Where the sent job's PDF Studio step is, to put it back when a Back/Forward out of it is refused.
  const studioHereRef = useRef<{ href: string; state: unknown } | null>(null)
  useEffect(() => {
    studioHereRef.current = sentStudio ? { href: studioHref(true), state: window.history.state } : null
  })
  const allowedPopRef = useRef(false)
  // Only while Takeoff is the tool on screen: behind another tool it stays as it is.
  useEffect(() => {
    if (!studioOn || !active) return
    // Capture: a refused step must not reach the app's own Back/Forward handling.
    const onPop = (e: PopStateEvent) => {
      const next = readStudioView()
      const here = studioHereRef.current
      if (allowedPopRef.current) allowedPopRef.current = false
      else if (studioViewRef.current && !next && here && leaveCheckActive()) {
        // Back/Forward out of PDF Studio: stay (put its step back), ask about unsaved markups, then go.
        e.stopImmediatePropagation()
        window.history.pushState(here.state, '', here.href)
        guardLeave(() => { allowedPopRef.current = true; window.history.back() })
        return
      }
      setStudioView(next)
      setZoomPage(null)
    }
    window.addEventListener('popstate', onPop, true)
    return () => window.removeEventListener('popstate', onPop, true)
  }, [studioOn, active])
  // A sent job's pages always have its PDF Studio view one Back step behind them.
  useEffect(() => {
    if (!sentJobId || !active) return
    if (studioView) {
      // Back on screen after another tool: the address says what is shown.
      if (!readStudioView()) window.history.replaceState(window.history.state, '', studioHref(true))
      return
    }
    if (studioIsBehind(sentJobId)) return
    const st = { ...((window.history.state ?? {}) as Record<string, unknown>) }
    delete st.studioBehind
    delete st.studioBehindAt
    window.history.replaceState(st, '', studioHref(true))
    window.history.pushState({ ...st, ...studioBehindMark(sentJobId) }, '', studioHref(false))
  }, [sentJobId, studioView, active])
  // Leaving a job (New Upload, another job) leaves its PDF Studio view too.
  const lastStudioJobRef = useRef<string | null>(null)
  useEffect(() => {
    const prev = lastStudioJobRef.current
    lastStudioJobRef.current = studioJobId
    if (!prev || prev === studioJobId || !readStudioView()) return
    window.history.replaceState(window.history.state, '', studioHref(false))
    setStudioView(false)
  }, [studioJobId])
  function openStudioView() {
    if (!sentJobId || studioView) return
    // Back only when the step behind really is this job's PDF Studio view;
    // anything else (a copied or stale mark) opens it as a new step.
    if (studioIsBehind(sentJobId)) {
      window.history.back()
      return
    }
    window.history.pushState(window.history.state, '', studioHref(true))
    setStudioView(true)
  }
  /** Takeoff Results: back to the pages, after PDF Studio is asked about unsaved markups. */
  function openPagesView() {
    if (!sentJobId) return
    guardLeave(() => {
      window.history.pushState({ ...((window.history.state ?? {}) as Record<string, unknown>), ...studioBehindMark(sentJobId) },
        '', studioHref(false))
      setStudioView(false)
      setZoomPage(null)
    })
  }
  // Backspace outside a text box, on the sent job's pages: back to PDF Studio.
  useEffect(() => {
    if (!sentJobId || studioView || !active) return
    // The app's Backspace guard owns the key (text boxes, modifiers, held
    // keys); while this applies, Takeoff's action wins over its plain "back".
    return claimBackspace(() => { openStudioView() })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sentJobId, studioView, active])
  async function openZoomCheck() {
    const total = Number(job?.page_count ?? 0)
    const shown = await studioRef.current?.currentPage() ?? null
    setZoomPage(shown !== null && (total < 1 || shown <= total) ? shown : 1)
  }
  // Structure/detail regions from the job's audit record. Context layer only.
  const [auditRecords, setAuditRecords] = useState<unknown>(null)
  // Sheet-list collapse, remembered for the session so it survives navigating
  // between jobs without becoming a stored preference.
  const [sheetsCollapsed, setSheetsCollapsed] = useState(false)
  // Sheet identity read from the PDF text layer at render time.
  const [sheetIds, setSheetIds] = useState<ProSheetIdentity[]>([])
  // Track B7 review surface.
  const [reviewFilter, setReviewFilter] = useState<ReviewFilter>('all')
  const [correcting, setCorrecting] = useState(false)
  const [revising, setRevising] = useState(false)
  // A draft belongs to the row it was opened on. Selecting another row hides
  // it and blocks its save, so one row's values can never land on another.
  const [rvRowIdx, setRvRowIdx] = useState<number | null>(null)
  const draftIsForSelected = rvRowIdx != null && rvRowIdx === selectedIdx
  const [rvDraft, setRvDraft] = useState<Record<string, string>>({})
  const [reviewBusy, setReviewBusy] = useState(false)
  const [lookup, setLookup] = useState<LookupState>({ state: 'idle' })
  const lookupSeq = useRef(0)
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState<Record<string, string>>({})
  const [noteDraft, setNoteDraft] = useState('')
  const [rowNotes, setRowNotes] = useState<Record<number, string>>({})
  const [feedGold, setFeedGold] = useState(true)
  const [saving, setSaving] = useState(false)
  // Job-level "how's this barlist?" sentiment — the customer's overall read,
  // saved to the PRO store and surfaced in the weekly review.
  const [jobLowConf, setJobLowConf] = useState(false)
  const [jobComment, setJobComment] = useState('')
  const [jobFbSaved, setJobFbSaved] = useState<{ low: boolean; comment: string }>({ low: false, comment: '' })
  const [jobFbSaving, setJobFbSaving] = useState(false)
  const [fileMeta, setFileMeta] = useState<{ pages: number | null; bytes: number } | null>(null)
  const [progress, setProgress] = useState<ProProgressEvent | null>(null)
  const pollAbort = useRef<AbortController | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const fileRef = useRef<File | null>(null)
  const progressTimer = useRef<ReturnType<typeof setInterval> | null>(null)

  function stopProgressPolling() {
    if (progressTimer.current) {
      clearInterval(progressTimer.current)
      progressTimer.current = null
    }
  }

  function startProgressPolling(jobId: string) {
    stopProgressPolling()
    progressTimer.current = setInterval(() => {
      getProProgress(jobId)
        .then((ev) => { if (ev) setProgress(ev) })
        .catch(() => {})
    }, 1200)
  }

  useEffect(() => () => stopProgressPolling(), [])
  // First-load snapshot of the extraction, per job — corrections are recorded
  // against what the model originally said, not against the last edit.
  const originalsRef = useRef<{ jobId: string | null; rows: Map<number, ProRow> }>(
    { jobId: null, rows: new Map() },
  )
  // Correction-log entry per job, so repeat edits update one review in place.
  const reviewIdsRef = useRef<Record<string, number>>({})

  const reviewCount = useMemo(
    () => (rows ? rows.filter((r) => isTruthyFlag(r.NeedsReview)).length : 0),
    [rows],
  )

  const structures = useMemo(() => {
    const seen = new Set<string>()
    for (const r of rows ?? []) {
      const s = String(r.StructureLabel ?? '').trim()
      if (s) seen.add(s)
    }
    return Array.from(seen)
  }, [rows])

  const filteredRows = useMemo(() => {
    if (!rows) return []
    if (filter === 'review') return rows.filter((r) => isTruthyFlag(r.NeedsReview))
    if (filter.startsWith('s:')) {
      const label = filter.slice(2)
      return rows.filter((r) => String(r.StructureLabel ?? '').trim() === label)
    }
    if (filter.startsWith('ref:')) {
      const ref = filter.slice(4)
      return rows.filter((r) => rowCitesRef(r, ref))
    }
    return rows
  }, [rows, filter])

  // The review filter composes with the existing structure/ref filters rather
  // than replacing them, so "unreviewed bars on this detail" works.
  const visibleRows = useMemo(
    () => filteredRows.filter((r) => matchesReviewFilter(r, reviewFilter)),
    [filteredRows, reviewFilter],
  )
  const reviewStats = useMemo(() => reviewProgress(rows ?? []), [rows])

  // Rudus-style detail navigation: clicking a Ref pill filters to every bar
  // governed by that detail and lists the pages that cite it.
  const activeRef = filter.startsWith('ref:') ? filter.slice(4) : null
  const refPages = useMemo(() => {
    if (!activeRef || !rows) return []
    const seen = new Set<number>()
    for (const r of rows) {
      if (!rowCitesRef(r, activeRef)) continue
      const p = Number(r.PageNumber)
      if (Number.isFinite(p) && p > 0) seen.add(p)
    }
    return Array.from(seen).sort((a, b) => a - b)
  }, [rows, activeRef])

  function gotoRef(ref: string) {
    if (!ref) return
    setFilter(`ref:${ref}`)
    const first = rows?.find((r) => rowCitesRef(r, ref))
    if (first) {
      const p = Number(first.PageNumber)
      if (Number.isFinite(p) && p > 0) setPageNum(p)
    }
  }

  // Sheet index derived from the extraction (SheetNumber column): page -> sheet
  // label, e.g. 10 -> "S2.0". Feeds the page tabs and Ray's plan-set context.
  const sheetByPage = useMemo(() => {
    const m = new Map<number, string>()
    for (const r of rows ?? []) {
      const p = Number(r.PageNumber)
      const s = cellStr(r.SheetNumber)
      if (Number.isFinite(p) && p > 0 && s && !m.has(p)) m.set(p, s)
    }
    return m
  }, [rows])

  const downloads = useMemo(() => artifacts.filter((a) => a.exists), [artifacts])

  // Sheet identity is available the moment a job renders, so this deliberately
  // does NOT wait on rows or artifacts. Failure is silent: the list falls back
  // to "Page N", which is the same thing it showed before this existed.
  useEffect(() => {
    const jobId = job?.job_id
    if (!jobId) { setSheetIds([]); return }
    let cancelled = false
    getProSheets(jobId).then((v) => { if (!cancelled) setSheetIds(v) })
    return () => { cancelled = true }
  }, [job?.job_id, job?.status])

  // Structure regions ride along with the extraction's audit artifact, so they
  // refresh whenever a new result lands and reset to nothing on job switch —
  // no stale regions from a previous run or a previous job.
  useEffect(() => {
    const jobId = job?.job_id
    const audit = downloads.find((a) => a.name === 'audit.json')
    if (!jobId || !audit) { setAuditRecords(null); return }
    let cancelled = false
    // Context only — never blocks or warns if it is missing.
    getProAudit(jobId).then((d) => { if (!cancelled) setAuditRecords(d) })
    return () => { cancelled = true }
  }, [job?.job_id, downloads])

  const docPages = useMemo(() => {
    const seen = new Set<number>()
    for (const r of rows ?? []) {
      const p = Number(r.PageNumber)
      if (Number.isFinite(p) && p > 0) seen.add(p)
    }
    // Before extraction there are no rows to infer pages from, so fall back to
    // the rendered page count — that is the whole point of looking at the
    // sheets first. Rows still win once they exist, since they name only the
    // pages that actually carry bars.
    if (seen.size === 0) {
      const n = Number(job?.page_count ?? 0)
      if (Number.isFinite(n) && n > 0) {
        return Array.from({ length: n }, (_, i) => i + 1)
      }
    }
    return Array.from(seen).sort((a, b) => a - b)
  }, [rows, job?.page_count])
  const activePage = docPages.includes(pageNum) ? pageNum : (docPages[0] ?? 1)

  // Paper size for the page on screen. Needed before a stated architectural
  // scale can be converted into a measuring basis, and cached per page since
  // the renderer's effective DPI varies page to page.
  // Paper size AND rendered pixel size for EVERY sheet in the set, not just
  // the one on screen. Evidence coverage and the per-sheet badges normalise
  // against page size, so fetching lazily made a sheet look like it had no
  // located evidence until you happened to open it.
  useEffect(() => {
    const jobId = job?.job_id
    if (!jobId || !docPages.length) return
    const missing = docPages.filter((p) => pxPerInchByPage[p] === undefined)
    if (!missing.length) return
    let cancelled = false
    Promise.all(missing.map((p) => getProPageInfo(jobId, p)
      .then((info) => ({ p, info }))
      .catch(() => ({ p, info: null }))))
      .then((results) => {
        if (cancelled) return
        setPxPerInchByPage((prev) => {
          const next = { ...prev }
          // Without paper size only two-point calibration is offered; not fatal.
          for (const { p, info } of results) next[p] = info ? info.px_per_paper_inch : null
          return next
        })
        setPageSizeByPage((prev) => {
          const next = { ...prev }
          for (const { p, info } of results) {
            if (info?.width_px && info?.height_px) next[p] = { w: info.width_px, h: info.height_px }
          }
          return next
        })
      })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.job_id, docPages.join(',')])


  const selectedRow = useMemo(
    () => (rows && selectedIdx != null ? rows.find((r) => Number(r._row_idx) === selectedIdx) ?? null : null),
    [rows, selectedIdx],
  )
  const selBox = selectedRow ? parseBBox(selectedRow.BBox) : null

  // ── Drawing <-> barlist links (B5) ────────────────────────────────────────
  // Built from provenance the extraction already wrote. Rows whose BBox is
  // absent still get a link (so "go to sheet" works) but no drawn box.
  const evidenceLinks = useMemo(
    () => evidenceLinksFromRows((rows ?? []) as RowLike[], pageSizeByPage),
    [rows, pageSizeByPage],
  )
  const evidenceStats = useMemo(() => evidenceCoverage(evidenceLinks), [evidenceLinks])
  const structureRegions = useMemo<StructureRegion[]>(
    () => structureRegionsFromAudit(auditRecords, pageSizeByPage),
    [auditRecords, pageSizeByPage],
  )
  // One sheet list for the whole plan set, built from the RENDERED page list so
  // a freshly uploaded set is navigable before any extraction has run. Row
  // detail (sheet numbers, structures, review counts) layers on when it exists.
  const evidenceByPage = useMemo(() => {
    const m: Record<number, number> = {}
    for (const l of evidenceLinks) {
      if (l.bbox_normalized) m[l.page] = (m[l.page] ?? 0) + 1
    }
    return m
  }, [evidenceLinks])
  const sheets = useMemo(
    () => buildSheetList(docPages, rows, evidenceByPage, sheetIds),
    [docPages, rows, evidenceByPage, sheetIds],
  )
  const activeSheet = sheets.find((s2) => s2.page === activePage) ?? null
  const pageContext = sheetContext(activeSheet, docPages.length)
  const goSheet = (delta: 1 | -1) => {
    const next = stepSheet(docPages, activePage, delta)
    if (next != null) setPageNum(next)
  }

  const selectedLink = selectedIdx != null
    ? linkForEntity(evidenceLinks, String(selectedIdx))
    : null

  /** Barlist -> drawing: open the right sheet, then ask the viewer to centre. */
  function showRowOnDrawing(idx: number) {
    const link = linkForEntity(evidenceLinks, String(idx))
    if (!link) return
    setSelectedIdx(idx)
    setPageNum(link.page)
    // Even with no box we have navigated to the sheet; the viewer leaves the
    // view untouched rather than centring on a guess.
    setFocusNonce((n) => n + 1)
  }

  /** Select a row from the drawing side and bring it into view. */
  function selectRowFromDrawing(idx: number) {
    setSelectedIdx(idx)
    requestAnimationFrame(() => {
      document.querySelector('table.barlist tr.is-selected')
        ?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    })
  }

  /**
   * Drawing -> barlist for a click that hit no drawn box: ask the server which
   * rows are recorded at that point (GET /evidence/at). Nothing is inferred
   * from proximity here; an empty answer is shown as empty.
   */
  async function onDrawingPoint(page: number, p: PagePoint) {
    if (!job) return
    const seq = ++lookupSeq.current
    setLookup({ state: 'loading', page })
    try {
      const res = await getProEvidenceAt(job.job_id, page, Math.round(p.x), Math.round(p.y), 4)
      if (seq !== lookupSeq.current) return          // a newer click superseded this one
      if (!res) { setLookup({ state: 'unsupported' }); return }
      setLookup({ state: 'done', result: res })
      if (res.hits.length) selectRowFromDrawing(res.hits[0].row_idx)
    } catch (e) {
      if (seq !== lookupSeq.current) return
      setLookup({ state: 'error', message: e instanceof Error ? e.message : String(e) })
    }
  }

  function rowLabel(idx: number): string {
    const r = rows?.find((x) => Number(x._row_idx) === idx)
    if (!r) return `Row ${idx + 1}`
    return `${String(r.BarMark ?? '') || `Row ${idx + 1}`} ${String(r.BarSize ?? '')} ×${String(r.Quantity ?? '')}`.trim()
  }

  /** Drawing -> barlist: clicking an evidence box selects its row. */
  function onEvidenceSelect(link: EvidenceLink | null) {
    if (!link) return
    const idx = Number(link.entity_id)
    if (!Number.isFinite(idx)) return
    // Match on the stable row id, never on evidence text.
    setSelectedIdx(idx)
    // Bring the row into view: selecting a row you cannot see is not selection.
    requestAnimationFrame(() => {
      document.querySelector('table.barlist tr.is-selected')
        ?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    })
  }

  // Per-page scale. Kept in one place so the sheet viewer and the review
  // workspace share the same calibration, and persisted with the job so a
  // calibrated sheet stays calibrated across reloads and reviewers.
  function setPageCalibration(page: number, cal: Calibration | null) {
    setCalByPage((prev) => ({ ...prev, [page]: cal }))
    if (!job) return
    const jobId = job.job_id
    // A two-point calibration also implies a drawing ratio once the page's
    // paper size is known, so record it — the estimator sees "1/4\" = 1'-0\""
    // rather than an opaque pixel factor.
    const scale = cal ? pageScaleFromCalibration(page, cal, pxPerInchByPage[page] ?? null) : null
    setScaleByPage((prev) => ({ ...prev, [page]: scale }))
    const save = cal && scale
      ? saveProCalibration(jobId, page, {
          inches_per_page_px: cal.inchesPerPagePx,
          ref_page_px: cal.refPagePx,
          ref_inches: cal.refInches,
          source: 'manual_calibration',
          label: scale.label,
          scale_factor: scale.scaleFactor,
        })
      : clearProCalibration(jobId, page)
    // Local state already reflects the change; a failed write must not wipe
    // the user's calibration mid-session, so surface it and move on.
    save.catch((e) => setError(`Could not save the page scale: ${(e as Error).message}`))
  }

  // ── Markup persistence ───────────────────────────────────────────────────
  // Optimistic: the drawing appears immediately, then the write is confirmed.
  // A failed write reloads from the server so the screen can never disagree
  // with what is actually stored.
  async function reloadPlanState(jobId: string) {
    try {
      const [mk, cals] = await Promise.all([
        listProMarkups(jobId),
        getProCalibrations(jobId),
      ])
      setMarkups(mk)
      const byPage: Record<number, Calibration | null> = {}
      const scales: Record<number, PageScale | null> = {}
      for (const [pg, c] of Object.entries(cals)) {
        const p = Number(pg)
        byPage[p] = {
          inchesPerPagePx: c.inches_per_page_px,
          refPagePx: c.ref_page_px,
          refInches: c.ref_inches,
        }
        const src = (c.source ?? 'manual_calibration') as ScaleSource
        scales[p] = {
          page: p,
          inchesPerPagePx: c.inches_per_page_px,
          scaleFactor: c.scale_factor ?? null,
          label: c.label ?? '',
          source: src,
          status: (c.status as PageScale['status']) ?? statusForSource(src),
          confidence: c.confidence ?? null,
          refPagePx: c.ref_page_px,
          refInches: c.ref_inches,
          createdAt: c.created_at,
          updatedAt: c.updated_at,
        }
      }
      setCalByPage(byPage)
      setScaleByPage(scales)
    } catch {
      // Plan state is additive; never block the barlist on it.
    }
  }

  /**
   * Optimistic plan-state writes revert on failure by reloading from the
   * server. Reverting SILENTLY is what makes a rejected write look like a
   * dead button — the markup simply reappears with no explanation. Always say
   * what failed, so "it didn't work" is distinguishable from "nothing
   * happened".
   */
  function planWriteFailed(what: string, err: unknown) {
    const detail = err instanceof Error && err.message ? ` (${err.message})` : ''
    setError(`Could not ${what} on the server${detail}. Your change was undone.`)
    if (job) reloadPlanState(job.job_id)
  }

  function onMarkupCreate(m: Markup) {
    if (!job) return
    setMarkups((prev) => [...prev, m])
    saveProMarkup(job.job_id, m).catch((e) => planWriteFailed('save that markup', e))
  }

  function onMarkupUpdate(m: Markup) {
    if (!job) return
    setMarkups((prev) => prev.map((x) => (x.id === m.id ? m : x)))
    saveProMarkup(job.job_id, m).catch((e) => planWriteFailed('save that markup', e))
  }

  function onMarkupDelete(id: string) {
    if (!job) return
    setMarkups((prev) => prev.filter((x) => x.id !== id))
    deleteProMarkup(job.job_id, id).catch((e) => planWriteFailed('delete that markup', e))
  }

  function onClearPage(page: number) {
    if (!job) return
    setMarkups((prev) => prev.filter((x) => x.page !== page))
    clearProMarkups(job.job_id, page)
      .catch((e) => planWriteFailed(`clear the markups on page ${page}`, e))
  }


  // ── Track B7: confirm / correct ───────────────────────────────────────────
  // Both go through one endpoint so a multi-field fix lands as ONE review
  // decision. Failures are surfaced, never swallowed: the row is re-read from
  // the server so the UI can't keep showing a change that did not persist.

  async function submitReview(action: 'confirm' | 'correct' | 'revise', fields?: Record<string, string>) {
    if (!job || selectedIdx == null) return
    setReviewBusy(true)
    // A new attempt supersedes the last one's failure; a stale "Could not save"
    // beside a save that succeeded would tell the reviewer the opposite of the truth.
    setError(null)
    try {
      const res = await reviewProRow(job.job_id, selectedIdx, {
        action, fields, note: noteDraft.trim(),
        // Who acted. The server stores it with a snapshot of the pipeline
        // evidence the row had at that moment.
        corrector: proReviewerId(),
      })
      const recalc = Object.entries(res.recalculated ?? {})
      // Say what the engine changed on the reviewer's behalf. A cut length that
      // moves silently after a size fix is exactly what an estimator needs to
      // see now, not discover in the shop.
      if (action === 'revise') {
        setNotice(revisionNotice(res.changed, res.recalculated ?? {}))
      } else {
        setNotice(recalc.length
          ? `Recalculated from the corrected bar size — ${recalc.map(([f, v]) => `${f} ${v}`).join(', ')}`
          : null)
      }
      // A revision is deliberately never banked: it is not a reading correction.
      if (!res.banked && action !== 'revise') {
        // The review persisted but the learning signal did not. Say so —
        // silently losing it is how the bank ended up with zero corrections.
        setError(`Review saved, but the correction log was not written`
          + `${res.bank_error ? ` (${res.bank_error})` : ''}.`)
      }
      const data = await getProRows(job.job_id)
      setRows(data.rows)
      setCorrecting(false)
      setRevising(false)
      goNextUnreviewed(data.rows)
    } catch (e) {
      const detail = e instanceof Error && e.message ? ` (${e.message})` : ''
      const what = { confirm: 'confirmation', correct: 'correction', revise: 'revision' }[action]
      setError(`Could not save that ${what}${detail}. Nothing was changed.`)
      if (job) getProRows(job.job_id).then((d) => setRows(d.rows)).catch(() => {})
    } finally {
      setReviewBusy(false)
    }
  }

  function startCorrecting() {
    if (!selectedRow) return
    const d: Record<string, string> = {}
    for (const f of REVIEWABLE_FIELDS) d[f.key] = cellText(selectedRow[f.key])
    setRvDraft(d)
    setRvRowIdx(selectedIdx)
    setRevising(false)
    setCorrecting(true)
  }

  function startRevising() {
    if (!selectedRow) return
    const d: Record<string, string> = {}
    for (const f of REVISABLE_FIELDS) d[f.key] = cellText(selectedRow[f.key])
    setRvDraft(d)
    setRvRowIdx(selectedIdx)
    setNoteDraft('')
    setCorrecting(false)
    setRevising(true)
  }

  function saveRevision() {
    if (!selectedRow || !draftIsForSelected) return
    const changed = changedFields(selectedRow, rvDraft, isRevisableField)
    if (!Object.keys(changed).length) {
      setError('No values changed. A revision must change at least one value.')
      return
    }
    if (!noteDraft.trim()) {
      // It overrides the drawing: the record must say who asked and why.
      setError('Say who requested this revision and why (e.g. "Carlos 10/30: verticals 48in").')
      return
    }
    void submitReview('revise', changed)
  }

  function saveCorrection() {
    if (!selectedRow || !draftIsForSelected) return
    const changed = changedFields(selectedRow, rvDraft)
    if (!Object.keys(changed).length) {
      // Nothing changed: that is a confirmation, not a correction. Say so
      // rather than banking a no-op event.
      setError('No values changed. Use Confirm to accept the row as extracted.')
      return
    }
    void submitReview('correct', changed)
  }

  /** Move to the next row still needing review, and show it on the drawing. */
  function goNextUnreviewed(list?: ProRow[]) {
    const pool = (list ?? rows ?? []).filter((r) => matchesReviewFilter(r, reviewFilter))
    const next = nextUnreviewed(pool.length ? pool : (list ?? rows ?? []), selectedIdx)
    if (!next) { setSelectedIdx(null); return }
    showRowOnDrawing(Number(next._row_idx))
  }

  function goStep(delta: 1 | -1) {
    const next = stepRow(visibleRows, selectedIdx, delta)
    if (next) showRowOnDrawing(Number(next._row_idx))
  }

  /** Apply a stated drawing scale (e.g. `1/4" = 1'-0"`) to one page. */
  function setPageScaleEntry(page: number, input: string) {
    const scale = pageScaleFromEntry(page, input, pxPerInchByPage[page] ?? null)
    if (!scale) {
      setError(`Could not apply the scale "${input}" to page ${page}.`)
      return
    }
    setScaleByPage((prev) => ({ ...prev, [page]: scale }))
    setCalByPage((prev) => ({ ...prev, [page]: toCalibration(scale) }))
    if (!job) return
    saveProCalibration(job.job_id, page, {
      inches_per_page_px: scale.inchesPerPagePx,
      ref_page_px: scale.refPagePx ?? 1,
      ref_inches: scale.refInches ?? scale.inchesPerPagePx,
      source: 'manual_scale_entry',
      label: scale.label,
      scale_factor: scale.scaleFactor,
    }).catch((e) => setError(`Could not save the page scale: ${(e as Error).message}`))
  }

  function selectRow(r: ProRow) {
    setSelectedIdx(Number(r._row_idx))
    setEditing(false)
    const p = Number(r.PageNumber)
    if (Number.isFinite(p) && p > 0) setPageNum(p)
  }

  function startEdit() {
    if (!selectedRow) return
    const d: Record<string, string> = {}
    for (const f of EDIT_FIELDS) d[f.key] = String(selectedRow[f.key] ?? '')
    setDraft(d)
    setNoteDraft(rowNotes[Number(selectedRow._row_idx)] ?? '')
    setEditing(true)
  }

  async function refreshRows(jobId: string): Promise<ProRow[]> {
    // A job whose cages were all withheld resolves to zero rows plus the
    // review items (409 on /rows), not an error.
    const data = await loadProRowsWithReview(jobId)
    setEngineReview(data.engineReview)
    if (originalsRef.current.jobId !== jobId) {
      originalsRef.current = {
        jobId,
        rows: new Map(data.rows.map((r) => [Number(r._row_idx), r])),
      }
    }
    setRows(data.rows)
    return data.rows
  }

  // Manual re-sync — rows can change outside this view (reprocess, another
  // tab, assistant edits), and completion is the only automatic fetch.
  async function refreshJob() {
    if (!job) return
    setSaving(true)
    setError(null)
    try {
      await refreshRows(job.job_id)
      setArtifacts(await getProArtifacts(job.job_id))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  async function saveEdit() {
    if (!job || !selectedRow || selectedIdx == null) return
    const changed = EDIT_FIELDS.filter(
      (f) => (draft[f.key] ?? '') !== String(selectedRow[f.key] ?? ''),
    )
    const note = noteDraft.trim()
    if (changed.length === 0 && note === (rowNotes[selectedIdx] ?? '')) {
      setEditing(false)
      return
    }
    setSaving(true)
    setError(null)
    try {
      for (const f of changed) {
        await overrideProRow(job.job_id, selectedIdx, f.key, draft[f.key] ?? '', feedGold, note)
      }
      const nextNotes = { ...rowNotes, [selectedIdx]: note }
      setRowNotes(nextNotes)
      const fresh = await refreshRows(job.job_id)
      setEditing(false)
      await recordReview(fresh, nextNotes)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  // Mirror the correction into the shared correction log (same store the
  // classic Review & correct mode writes to), as (original, corrected, note)
  // pairs against the first-load extraction. Best-effort: the override already
  // persisted in the PRO job store, so a log hiccup must not fail the save.
  async function recordReview(current: ProRow[], notes: Record<number, string>) {
    if (!job) return
    const reviewRows: ReviewRowIn[] = []
    for (const r of current) {
      const idx = Number(r._row_idx)
      const note = notes[idx] ?? ''
      if (r._overridden !== true && !note) continue
      const orig = originalsRef.current.rows.get(idx)
      const original: Record<string, string> = {}
      const corrected: Record<string, string> = {}
      for (const f of EDIT_FIELDS) {
        if (orig) original[f.key] = cellStr(orig[f.key])
        corrected[f.key] = cellStr(r[f.key])
      }
      reviewRows.push({
        mark: cellStr(r.BarMark),
        status: 'edited',
        note,
        original: orig ? original : null,
        corrected,
      })
    }
    const title = (job.filename || 'CnstructPRO').replace(/\.pdf$/i, '')
    try {
      const id = await saveReview({
        id: reviewIdsRef.current[job.job_id] ?? null,
        source: 'pro',
        template: job.filename || 'CnstructPRO',
        job_info: { Project: title, 'Job #': job.job_id },
        pro_job_id: job.job_id,
        overall_note: jobComment.trim(),
        row_count: current.length,
        rows: reviewRows,
      })
      reviewIdsRef.current[job.job_id] = id
    } catch {
      // Correction log unreachable (e.g. classic backend down) — the override
      // itself is saved in the PRO job store, so stay quiet.
    }
  }

  const [shopBusy, setShopBusy] = useState<'pdf' | 'xlsx' | 'csv' | 'xml' | 'gold' | null>(null)
  const [exportOpen, setExportOpen] = useState(false)

  async function shopExport(format: 'pdf' | 'xlsx' | 'csv' | 'xml', gold = false) {
    if (!rows || !job) return
    setShopBusy(gold ? 'gold' : format)
    setError(null)
    try {
      const title = (job.filename || 'CnstructPRO').replace(/\.pdf$/i, '')
      // Re-read the rows from the backend first: a clearance approval or withdrawal
      // (here, in another tab, or by another reviewer) changes which cuts are released,
      // and the file must match the backend's fabrication status, not this screen's copy.
      // Rows carry every saved override, so the gold CSV is simply the corrected
      // list under a GOLD title — review it, then export.
      const fresh = await refreshRows(job.job_id)
      // A shop barlist goes out only when every cut is released. Classic refuses a row with
      // no length anyway; this names the held marks instead of showing a length parse error.
      const noCut = fresh.filter((r) => !cellStr(r.CutLengthFinal) && !cellStr(r.CutLength))
        .map((r) => cellStr(r.BarMark) || '(no mark)')
      if (noCut.length > 0) {
        setError(`Not exported: ${noCut.length === 1 ? `mark ${noCut[0]} has` : `marks ${noCut.join(', ')} have`} `
          + 'no released cut length (held for a reviewer, or not calculated). A shop barlist goes out only when '
          + 'every cut is released: decide the held rows above, then export.')
        return
      }
      await downloadBarsExport(format, fresh.map(rowToShopBar), gold ? `${title} GOLD` : title, {
        Project: title,
        'Job #': job.job_id,
      })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setShopBusy(null)
    }
  }

  async function acceptFlagged() {
    if (!job) return
    setSaving(true)
    setError(null)
    try {
      await acceptProRows(job.job_id, true)
      await refreshRows(job.job_id)
      if (filter === 'review') setFilter('all')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  useEffect(() => {
    let cancelled = false
    proHealthOk().then((ok) => { if (!cancelled) setBackendOk(ok) })
    return () => { cancelled = true }
  }, [])

  // Load any saved sentiment when a completed job appears, so the control
  // reflects (and edits) what's already on record rather than resetting it.
  const completedJobId = job?.status === 'completed' ? job.job_id : null
  useEffect(() => {
    if (!completedJobId) return
    let cancelled = false
    getJobFeedback(completedJobId)
      .then((fb) => {
        if (cancelled) return
        const comment = fb.comment ?? ''
        setJobLowConf(fb.low_confidence)
        setJobComment(comment)
        setJobFbSaved({ low: fb.low_confidence, comment })
      })
      .catch(() => {})
    return () => { cancelled = true }
  }, [completedJobId])

  useEffect(() => () => pollAbort.current?.abort(), [])

  function pickFile(f: File | null) {
    // Selecting a file IS the intent to open the plan set — there is nothing
    // useful to decide between choosing a PDF and seeing its sheets, so the
    // old "Extract Barlist" button in between only added a step and misnamed
    // what it did. Guard against the picker and a drop both firing.
    if (preparingRef.current) return
    setFile(f)
    fileRef.current = f
    setJob(null)
    setArtifacts([])
    setRows(null)
    setEngineReview([])
    setError(null)
    setFilter('all')
    setSelectedIdx(null)
    setRowNotes({})
    resetJobSentiment()
    setProgress(null)
    setFileMeta(null)
    setPrepPhase('idle')
    setExtractionStarted(false)
    if (f) {
      pdfPageCount(f).then((pages) => {
        // Ignore stale results if another file was picked meanwhile.
        if (fileRef.current === f) setFileMeta({ pages, bytes: f.size })
      })
      void preparePlanSet(f)
    }
  }

  // "New upload" — clear the workspace back to the empty/upload state.
  function reset() {
    pollAbort.current?.abort()
    stopProgressPolling()
    setBusy(false)
    setExtractionStarted(false)
    setPrepPhase('idle')
    setProgress(null)
    setFileMeta(null)
    fileRef.current = null
    setFile(null)
    setJob(null)
    setArtifacts([])
    setRows(null)
    setEngineReview([])
    setError(null)
    setFilter('all')
    setSelectedIdx(null)
    setRowNotes({})
    resetJobSentiment()
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  function resetJobSentiment() {
    setJobLowConf(false)
    setJobComment('')
    setJobFbSaved({ low: false, comment: '' })
  }

  // Persist the customer's overall read on this barlist. Best-effort — the
  // export and row edits don't depend on it, so a hiccup just surfaces inline.
  async function saveJobSentiment() {
    if (!job) return
    setJobFbSaving(true)
    setError(null)
    try {
      await setJobFeedback(job.job_id, jobLowConf, jobComment.trim())
      setJobFbSaved({ low: jobLowConf, comment: jobComment.trim() })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setJobFbSaving(false)
    }
  }

  // Adopt a job and follow it to completion — shared by Extract (right after
  // its upload) and the order-attachment handoff (job started in the inbox).
  async function followJob(created: ProJob, ctrl: AbortController) {
    setJob(created)
    startProgressPolling(created.job_id)
    // Extraction runs on the server's worker queue, not in this tab. Leaving
    // the job (New upload, or opening another from the jobs tray) aborts this
    // poll only; a poll answer that lands after that must not pull the user
    // back onto the job they left.
    const adopt = (j: ProJob) => { if (!ctrl.signal.aborted) setJob(j) }
    const final = created.status === 'completed' || created.status === 'rendered'
      ? created
      : await pollProJob(created.job_id, adopt, { signal: ctrl.signal })
    if (ctrl.signal.aborted) return
    const art = await getProArtifacts(final.job_id)
    if (ctrl.signal.aborted) return
    setArtifacts(art)
    if (final.status === 'completed') {
      setFilter('all')
      setSelectedIdx(null)
      setRowNotes({})
      await refreshRows(final.job_id)
    } else if (final.status === 'failed') {
      setError(final.error || final.message || 'Extraction failed.')
    }
    // 'rendered' needs nothing here: the sheets are on screen and there are no
    // rows to load until the user runs the extraction.
  }

  // Second half of the split upload: this is the call that spends credits.
  async function onGenerateBarlist() {
    if (!job) return
    pollAbort.current?.abort()
    const ctrl = new AbortController()
    pollAbort.current = ctrl
    setExtractionStarted(true)
    setBusy(true)
    setError(null)
    setProgress(null)
    try {
      const started = await extractProJob(job.job_id)
      announceProJobsChanged()
      await followJob(started, ctrl)
    } catch (e) {
      if (!ctrl.signal.aborted) setError((e as Error).message)
    } finally {
      // Aborted = the user moved on while the server keeps extracting; the
      // workspace now belongs to whatever they opened next.
      if (!ctrl.signal.aborted) {
        stopProgressPolling()
        setBusy(false)
      }
    }
  }

  /**
   * Upload the PDF and render its sheets, then open the workspace.
   *
   * Render only — `extract: false`. Extraction is what costs credits, so it
   * waits for the user to look at the sheets and press Generate Barlist.
   * The whole plan set is prepared; there is no page-range control here
   * because the sheets cannot be identified until they are rendered.
   */
  async function preparePlanSet(f: File) {
    if (preparingRef.current) return
    preparingRef.current = true
    pollAbort.current?.abort()
    const ctrl = new AbortController()
    pollAbort.current = ctrl

    setBusy(true)
    setExtractionStarted(false)
    setPrepPhase('uploading')
    setError(null)
    setRows(null)
    setEngineReview([])
    setArtifacts([])
    setProgress(null)
    try {
      const created = await uploadProJob(f, { extract: false, model: proSessionModel() })
      announceProJobsChanged()
      setPrepPhase('preparing')
      await followJob(created, ctrl)
      setPrepPhase('idle')
    } catch (e) {
      if (!ctrl.signal.aborted) {
        setError((e as Error).message)
        setPrepPhase('error')
      }
    } finally {
      preparingRef.current = false
      if (!ctrl.signal.aborted) {
        stopProgressPolling()
        setBusy(false)
      }
    }
  }

  /** Retry preparation for the file already chosen. Never extracts. */
  function retryPrepare() {
    const f = fileRef.current
    if (f) void preparePlanSet(f)
  }

  /** Clear the current file and reopen the picker. */
  function chooseAnotherPdf() {
    preparingRef.current = false
    pickFile(null)
    setPrepPhase('idle')
    requestAnimationFrame(() => fileInputRef.current?.click())
  }

  // Order-attachment handoff: the App already uploaded the PDF and started the
  // job; look it up and follow it like a local extract.
  const seededRef = useRef<string | null>(null)
  // Refresh / shared link: the sheet and row the URL names for the seeded
  // job, applied once its rows are in. Captured at mount, before the URL is
  // rewritten for the live workspace.
  const restoreRef = useRef<ProJobRoute | null>((() => {
    const r = readProJobRoute(new URL(window.location.href))
    return r && r.job === seedJobId ? r : null
  })())
  // True while a seeded job is being looked up: the URL keeps naming it until
  // the API answers, so an early render with no job does not erase it.
  const seedPendingRef = useRef(Boolean(seedJobId))
  const [reopen, setReopen] = useState<{ state: 'idle' | 'loading' | 'missing' | 'error'; detail?: string }>(
    { state: 'idle' })
  const seedKey = seedJobId ? `${seedJobId}#${seedNonce}` : null
  useEffect(() => {
    if (!seedJobId || !seedKey || seededRef.current === seedKey) return
    seededRef.current = seedKey
    seedPendingRef.current = true
    setReopen({ state: 'loading' })
    pollAbort.current?.abort()
    const ctrl = new AbortController()
    pollAbort.current = ctrl
    setBusy(true)
    setError(null)
    setRows(null)
    setEngineReview([])
    setArtifacts([])
    setProgress(null)
    setExtractionStarted(false)
    setPrepPhase('idle')
    setFilter('all')
    setSelectedIdx(null)
    setRowNotes({})
    resetJobSentiment()
    getProJob(seedJobId)
      .then((created) => {
        if (ctrl.signal.aborted) return
        seedPendingRef.current = false
        setReopen({ state: 'idle' })
        return followJob(created, ctrl)
      })
      .catch((e) => {
        // An aborted poll isn't an error to show: StrictMode's double-mount
        // (and any re-seed) cancels the superseded run's controller.
        if (ctrl.signal.aborted) return
        if (seedPendingRef.current) {
          seedPendingRef.current = false
          restoreRef.current = null
          if (e instanceof ProApiError && (e.status === 404 || e.status === 403)) {
            // Deleted, or another account's job: the API will not say which.
            // Drop it from the URL so a refresh lands on a clean upload page.
            writeProJobRoute(null)
            setReopen({ state: 'missing' })
          } else {
            // Network / server trouble: keep the URL so a refresh retries.
            setReopen({ state: 'error', detail: (e as Error).message })
          }
          return
        }
        setError((e as Error).message)
      })
      .finally(() => {
        if (!ctrl.signal.aborted) {
          stopProgressPolling()
          setBusy(false)
        }
      })
    // An unmount (StrictMode's dev double-mount included) aborts this run;
    // forget the seed so the remount looks the job up again instead of
    // waiting forever on the aborted request.
    const seeded = seedKey
    return () => {
      ctrl.abort()
      if (seededRef.current === seeded) seededRef.current = null
    }
    // followJob is stable in practice (state setters + refs); re-running on
    // seedJobId alone is the intended contract.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seedKey])

  // Keep the URL naming the open job, its sheet and its selected row, so a
  // refresh reopens the same place. Replace-only; see lib/proJobRoute.
  const openJobId = job?.job_id ?? null
  useEffect(() => {
    if (!openJobId) {
      if (!seedPendingRef.current) writeProJobRoute(null)
      return
    }
    writeProJobRoute({ job: openJobId, page: pageNum, row: selectedIdx ?? undefined })
  }, [openJobId, pageNum, selectedIdx])

  // Restore the sheet/row from the URL once the seeded job has loaded. Only
  // selection and navigation: nothing is confirmed, accepted or edited.
  const jobStatus = job?.status
  useEffect(() => {
    const want = restoreRef.current
    if (!want || !openJobId || openJobId !== want.job) return
    if (rows === null && jobStatus !== 'rendered') return
    restoreRef.current = null
    const hit = want.row === undefined ? undefined
      : rows?.find((r) => Number(r._row_idx) === want.row)
    if (hit) { selectRow(hit); return }
    const pages = Number(job?.page_count ?? 0)
    if (want.page !== undefined && (!pages || want.page <= pages)) setPageNum(want.page)
    // selectRow is stable for this purpose; restore runs once per seed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openJobId, rows, jobStatus])

  // Two states: an upload-focused empty state (no job yet), then a results
  // workspace once a job exists — the uploader collapses to a compact source
  // bar and the barlist becomes the hero.
  const inWorkspace = job !== null
  // A job reopened from the tray or a reload did not start here, so
  // extractionStarted is false. Any stage past rasterising means the extractor
  // is running (render-only jobs stop at rendering_pdf → rendered).
  const extracting = extractionStarted
    || (progress != null && progress.stage !== 'rendering_pdf' && progress.stage !== 'rendered')

  return (
    <main className="panel pro-view">
      {backendOk === false && (
        <div className="alert error">
          Can't reach the Cnstruct extraction API. Start it from VistaProgram:{' '}
          <code>python3 -m src.cli api</code> (defaults to 127.0.0.1:8081).
          {window.location.protocol === 'https:' && PRO_BASE.startsWith('http://') && (
            <>
              {' '}Note: Safari blocks this page (https) from calling a local http
              backend even when it's running. Use Chrome, or a hosted backend URL.
            </>
          )}
        </div>
      )}

      {!inWorkspace && reopen.state === 'loading' && (
        <div className="alert notice" role="status">Reopening your job…</div>
      )}
      {!inWorkspace && reopen.state === 'missing' && (
        <div className="alert warn" role="alert">
          That job couldn't be opened. It may have been deleted, or it belongs to a
          different account. Upload a plan set to start a new job.
        </div>
      )}
      {!inWorkspace && reopen.state === 'error' && (
        <div className="alert error" role="alert">
          Couldn't reopen your job ({reopen.detail}). Refresh the page to try again.
        </div>
      )}

      {!inWorkspace && (
        <>
          <div className="pro-hero">
            <h2>Upload bid plans. Get a barlist.</h2>
            <p>The extractor reads your sheets and drafts every bar. You review each one against the drawing before it goes to the shop.</p>
          </div>

          <div className="pro-panel pro-upload-panel">
            <div
              className={`pro-dropzone${dragOver ? ' is-dragover' : ''}${file ? ' has-file' : ''}`}
              onClick={() => fileInputRef.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault()
                setDragOver(false)
                const f = e.dataTransfer.files?.[0]
                if (f) pickFile(f)
              }}
            >
              <span className="pro-tick tl" /><span className="pro-tick tr" />
              <span className="pro-tick bl" /><span className="pro-tick br" />
              <input
                ref={fileInputRef}
                type="file"
                accept="application/pdf"
                onChange={(e) => pickFile(e.target.files?.[0] ?? null)}
              />
              {file ? (
                <span className="pro-file-chip">
                  <span className="pro-file-name">{file.name}</span>
                  <span className="pro-file-detail mono">
                    {fileMeta
                      ? `${fileMeta.pages != null ? `${fileMeta.pages} page${fileMeta.pages === 1 ? '' : 's'} · ` : ''}${formatBytes(fileMeta.bytes)}`
                      : 'inspecting…'}
                  </span>
                  <span className="pro-file-swap">Choose a different file</span>
                </span>
              ) : (
                <span className="pro-drop-cta">
                  <span className="pro-drop-main">Drop your bid PDF here</span>
                  <span className="pro-drop-sub">or click to browse — full plan sets are fine</span>
                </span>
              )}
            </div>
            {!file && <ProModelNotice model={proSessionModel()} />}

            {/* Preparation runs itself once a file is chosen, so there is no
                button here. The only controls that appear are the ones needed
                when it fails. */}
            {prepPhase === 'error' ? (
              <div className="pro-prep is-error" role="alert">
                <span className="pro-prep-title">Could not prepare {file?.name ?? 'that PDF'}.</span>
                {error && <span className="pro-prep-detail">{error}</span>}
                <span className="pro-prep-actions">
                  <button className="btn-generate" onClick={retryPrepare}>Retry</button>
                  <button className="btn-source" onClick={chooseAnotherPdf}>Choose another PDF</button>
                </span>
              </div>
            ) : prepPhase !== 'idle' ? (
              <div className="pro-prep" role="status">
                {/* Indeterminate on purpose: rendering reports a start and a
                    finish, not per-sheet progress, so a percentage or a sheet
                    count here would be invented. */}
                <span className="pro-prep-spinner" aria-hidden="true" />
                <span className="pro-prep-title">
                  {prepPhase === 'uploading'
                    ? `Uploading ${file?.name ?? 'plan set'}…`
                    : `Preparing sheets in ${file?.name ?? 'your plan set'}…`}
                </span>
                <span className="pro-prep-detail">
                  {fileMeta?.pages != null
                    ? `${fileMeta.pages} sheet${fileMeta.pages === 1 ? '' : 's'} — this can take a moment for a full set.`
                    : 'This can take a moment for a full plan set.'}
                </span>
              </div>
            ) : null}
          </div>

          {backendOk !== false && (
            <div className="pro-steps-strip">
              <div className="pro-step-card">
                <span className="pro-step-num mono">01</span>
                <span className="pro-step-title">Upload plans</span>
                <span className="pro-step-desc">Drop the bid set. CNStruct prepares every sheet.</span>
              </div>
              <div className="pro-step-card">
                <span className="pro-step-num mono">02</span>
                <span className="pro-step-title">Review each bar</span>
                <span className="pro-step-desc">Every row links back to the drawing it came from. Fix anything in place.</span>
              </div>
              <div className="pro-step-card">
                <span className="pro-step-num mono">03</span>
                <span className="pro-step-title">Export to the shop</span>
                <span className="pro-step-desc">Vista-format barlist as PDF, Excel, or CSV.</span>
              </div>
            </div>
          )}
        </>
      )}

      {inWorkspace && job && (
        <>
          {studioOn ? (() => {
            // The job frame in PDF Studio's look: one ribbon row, on PDF Studio and above the pages.
            const st = job.status
            const status: { text: string; tone: FrameTone } = st === 'rendered' ? { text: 'Sheets ready', tone: 'ready' }
              : st === 'queued' || st === 'processing' ? { text: extracting ? 'AI takeoff running' : 'Preparing sheets', tone: 'busy' }
                : st === 'completed' ? { text: sentStudio ? 'Sent to AI takeoff' : 'Barlist ready', tone: 'done' }
                  : st === 'failed' ? { text: 'Failed', tone: 'failed' } : { text: String(st), tone: 'done' }
            const takeoff: FrameGroup = { label: 'Takeoff', large: [
              // Generate Barlist first asks PDF Studio about unsaved markups (the same check as leaving it).
              ...(st === 'rendered' ? [{ key: 'generate', label: busy ? 'Generating…' : 'Generate Barlist', icon: FRAME_ICONS.generate,
                onClick: () => guardLeave(() => { setZoomPage(null); void onGenerateBarlist() }), disabled: busy || saving, primary: true,
                title: 'Read these sheets and produce a barlist. This is the step that uses AI credits.' }] : []),
              ...(sentStudio ? [{ key: 'results', label: 'Takeoff Results', icon: FRAME_ICONS.results,
                onClick: openPagesView, primary: true, title: 'Back to the barlist and the pages' }] : []),
              ...(sentJobId && !studioView ? [{ key: 'studio', label: 'Back to PDF Studio', icon: FRAME_ICONS.studio,
                onClick: openStudioView, title: "Open this job's drawing in PDF Studio (Backspace)" }] : []),
            ] }
            const view: FrameGroup = { label: 'View', large: inStudio ? [{ key: 'zoom', label: 'Zoom Check', icon: FRAME_ICONS.zoom,
              onClick: () => { void openZoomCheck() },
              title: 'A sharp close-up of the sheet picture, view only. Use it when PDF Studio looks soft zoomed in.' }] : [] }
            const fileGroup: FrameGroup = { label: 'File', small: [
              ...(st === 'completed' ? [{ key: 'refresh', label: 'Refresh', icon: FRAME_ICONS.refresh, onClick: refreshJob,
                disabled: busy || saving }] : []),
              { key: 'new', label: 'New Upload', icon: FRAME_ICONS.upload, onClick: () => guardLeave(() => { setZoomPage(null); reset() }),
                disabled: busy && !(extracting && (st === 'queued' || st === 'processing')),
                title: extracting && busy ? 'The barlist keeps generating on the server. Find it again under Takeoff jobs.' : undefined },
            ] }
            const sentLine = sentText(studioAnswer?.copies ?? null)
            const said = inStudio && studioStatus?.tone === 'info' ? studioStatus.text : null
            const note = sentStudio ? ["Sent to AI takeoff. Changes here don't change the barlist.", sentLine, said]
              : sentJobId ? [sentLine] : [said]
            // Errors show as a PDF Studio-style bar inside the frame while it is open.
            const alert = !inStudio ? null
              : error ? { text: error, onDismiss: () => setError(null) }
                : studioStatus?.tone === 'error' ? { text: studioStatus.text, onDismiss: () => setStudioStatus(null) } : null
            const sheetPages = Array.from({ length: Math.max(1, Number(job.page_count ?? 0)) }, (_, i) => i + 1)
            return (
              <StudioFrame filename={job.filename || file?.name || 'bid PDF'} sub={`Job ${job.job_id} · ${modelLabel(job.model)}`}
                status={status} groups={[takeoff, view, fileGroup]} note={note} alert={alert}>
                {inStudio && (
                  <>
                    <StudioViewer key={job.job_id} ref={studioRef} jobId={job.job_id} filename={job.filename ?? null}
                      onStatus={setStudioStatus} onSaved={() => setStudioTick((n) => n + 1)} />
                    {zoomPage !== null && (
                      <ZoomCheck src={sheetImageUrl(zoomPage)} page={zoomPage} pages={sheetPages}
                        onPage={setZoomPage} onClose={() => setZoomPage(null)} onRetryLoad={refreshJobToken} />
                    )}
                  </>
                )}
              </StudioFrame>
            )
          })() : (
          <div className="pro-source-bar">
            <div className="pro-source-meta">
              <div className="pro-source-name">{job.filename || file?.name || 'bid PDF'}</div>
              <div className="pro-source-sub mono">
                {modelLabel(job.model)} · {job.job_id}
              </div>
            </div>
            <span className={`pro-pill ${statusClass(job.status)}`}>{job.status}</span>
            {job.status === 'rendered' && (
              <button
                className="btn-primary btn-source"
                onClick={onGenerateBarlist}
                disabled={busy || saving}
                title="Read these sheets and produce a barlist. This is the step that uses AI credits."
              >
                {busy ? 'Generating…' : 'Generate Barlist'}
              </button>
            )}
            {job.status === 'completed' && (
              <button className="btn-source" onClick={refreshJob} disabled={busy || saving}>Refresh</button>
            )}
            {/* Extraction runs on the server; leaving the job only stops
                watching it here. Preparation stays locked: it is short and
                the upload must finish before there is a job to come back to. */}
            <button className="btn-source" onClick={reset}
              disabled={busy && !(extracting && (job.status === 'queued' || job.status === 'processing'))}
              title={extracting && busy ? 'The barlist keeps generating on the server. Find it again under Takeoff jobs.' : undefined}>
              New upload
            </button>
          </div>
          )}

          {(job.status === 'queued' || job.status === 'processing') && (
            <div className="pro-panel pro-progress">
              <div className="pro-progress-top">
                <span className="pro-progress-msg mono">
                  {extracting
                    ? (progress?.message || job.message || 'Queued…')
                    : `Preparing sheets in ${job.filename ?? 'your plan set'}…`}
                </span>
                {progress?.page_total ? (
                  <span className="pro-progress-pages mono">
                    page {progress.page_current ?? '—'} / {progress.page_total}
                  </span>
                ) : null}
                <span className="pro-progress-pct mono">{progress?.pct ?? 0}%</span>
              </div>
              <div className="pro-bar-track">
                <div className="pro-bar-fill" style={{ width: `${Math.max(2, progress?.pct ?? 2)}%` }} />
              </div>
              {/* The extraction stage strip belongs to Generate Barlist. During
                  preparation the backend only renders, so listing Extract /
                  Resolve refs / Calculate would claim work that is not
                  running. */}
              {extracting && (
                <div className="pro-prep-note pro-bg-note">
                  This runs on the server. You can start a new upload, open
                  another job or switch tabs; Takeoff jobs (top bar) shows its
                  progress and tells you when the barlist is ready.
                </div>
              )}
              {!extracting && (
                <div className="pro-prep-note">
                  Reading your plan set. Generate Barlist stays yours to press
                  once the sheets are open.
                </div>
              )}
              <div className="pro-steps" hidden={!extracting}>
                {PIPELINE_STAGES.map((s, i) => {
                  const cur = PIPELINE_STAGES.findIndex((x) => x.key === progress?.stage)
                  const state =
                    progress?.stage === 'done' || (cur >= 0 && i < cur)
                      ? ' done'
                      : cur === i
                        ? ' active'
                        : ''
                  return (
                    <span key={s.key} className={`pro-step${state}`}>
                      <span className="pro-step-dot" />
                      {s.label}
                    </span>
                  )
                })}
              </div>
            </div>
          )}

          {error && !inStudio && <div className="alert error">{error}</div>}
          {rows && !sentStudio && <EngineReviewPanel items={engineReview} hasBars={rows.length > 0} onOpenCard={onOpenCard} />}
          {/* PRO engineering clearance approval. The backend decides what is released; after
              every decision the rows are reloaded so the table and exports show its answer. */}
          {rows && job && !sentStudio && (
            <ClearanceApprovalPanel key={job.job_id} jobId={job.job_id} rowsVersion={rows}
              onRowsChanged={() => refreshRows(job.job_id)} />
          )}
          {notice && (
            <div className="alert notice">
              {notice}
              <button className="btn-source" onClick={() => setNotice(null)}>Dismiss</button>
            </div>
          )}

          {/* Sheets rendered, nothing extracted yet. The barlist half of the
              workspace has no data to show, so this is the sheet viewer on its
              own — page through the set, decide what is worth reading, then
              press Generate Barlist. */}
          {!studioOn && job.status === 'rendered' && !rows && (
            <div className="pro-panel">
              <div className="pro-sheets-ready mono">
                {job.page_count ?? 0} sheet{(job.page_count ?? 0) === 1 ? '' : 's'} ready.
                Review them, then generate the barlist.
              </div>
              <div className="pro-doc">
                {docPages.length > 1 && (
                  <SheetSidebar
                    sheets={sheets}
                    activePage={activePage}
                    onSelect={setPageNum}
                    collapsed={sheetsCollapsed}
                    onToggleCollapsed={() => setSheetsCollapsed((v) => !v)}
                  />
                )}
                <div className="pro-doc-main">
                  <div className="sheet-context">
                    <span className="sheet-context-where mono">{pageContext}</span>
                    <span className="sheet-context-nav">
                      <button className="btn-source" onClick={() => goSheet(-1)}
                        disabled={docPages.indexOf(activePage) <= 0}>‹ Prev sheet</button>
                      <button className="btn-source" onClick={() => goSheet(1)}
                        disabled={docPages.indexOf(activePage) >= docPages.length - 1}>Next sheet ›</button>
                    </span>
                  </div>
                  <PlanViewer
                    src={sheetImageUrl(activePage)}
                    page={activePage}
                    loadingLabel={`Loading sheet ${activePage} of ${docPages.length}…`}
                    calibration={calByPage[activePage] ?? null}
                    onCalibrationChange={setPageCalibration}
                    pageScale={scaleByPage[activePage] ?? null}
                    onScaleEntry={setPageScaleEntry}
                    pxPerPaperInch={pxPerInchByPage[activePage] ?? null}
                    markups={markups}
                    onMarkupCreate={onMarkupCreate}
                    onMarkupUpdate={onMarkupUpdate}
                    onMarkupDelete={onMarkupDelete}
                    onClearPage={onClearPage}
                  />
                </div>
              </div>
            </div>
          )}

          {rows && !sentStudio && (
            <>
              <div className="pro-tiles">
                <div className="pro-tile">
                  <div className="pro-tile-label">Bars</div>
                  <div className="pro-tile-value">{rows.length}</div>
                </div>
                <div className={`pro-tile${reviewCount > 0 ? ' is-warn' : ''}`}>
                  <div className="pro-tile-label">Needs review</div>
                  <div className="pro-tile-value">{reviewCount}</div>
                </div>
                <div className="pro-tile">
                  <div className="pro-tile-label">Structures</div>
                  <div className="pro-tile-value">{structures.length}</div>
                </div>
              </div>

              <div className={`pro-sentiment${jobLowConf ? ' is-flagged' : ''}`}>
                <label className="pro-sentiment-flag">
                  <input
                    type="checkbox"
                    checked={jobLowConf}
                    onChange={(e) => setJobLowConf(e.target.checked)}
                  />
                  I don’t fully trust this barlist
                </label>
                <input
                  type="text"
                  className="pro-sentiment-comment"
                  placeholder="Overall comment (optional): what felt off about this one?"
                  value={jobComment}
                  onChange={(e) => setJobComment(e.target.value)}
                />
                <button
                  className="btn-source"
                  onClick={saveJobSentiment}
                  disabled={jobFbSaving || (jobLowConf === jobFbSaved.low && jobComment.trim() === jobFbSaved.comment)}
                >
                  {jobFbSaving
                    ? 'Saving…'
                    : (jobLowConf === jobFbSaved.low && jobComment.trim() === jobFbSaved.comment)
                      ? 'Saved'
                      : 'Save feedback'}
                </button>
              </div>

              {rows.length > 0 && (
                <div className="pro-toolbar">
                  <div className="pro-filter-group" role="tablist" aria-label="Filter rows">
                    <button
                      className={`pro-filter-btn${filter === 'all' ? ' is-active' : ''}`}
                      onClick={() => setFilter('all')}
                    >
                      All {rows.length}
                    </button>
                    {reviewCount > 0 && (
                      <button
                        className={`pro-filter-btn${filter === 'review' ? ' is-active' : ''}`}
                        onClick={() => setFilter('review')}
                      >
                        Review {reviewCount}
                      </button>
                    )}
                    {structures.map((s) => (
                      <button
                        key={s}
                        className={`pro-filter-btn${filter === `s:${s}` ? ' is-active' : ''}`}
                        onClick={() => setFilter(`s:${s}`)}
                      >
                        {s}
                      </button>
                    ))}
                    {activeRef && (
                      <span className="pro-ref-chip">
                        <span className="pro-ref-chip-label">
                          Detail {activeRef} · {filteredRows.length} bar{filteredRows.length === 1 ? '' : 's'}
                        </span>
                        {refPages.map((p) => (
                          <button
                            key={p}
                            className={`pro-filter-btn pro-ref-page${p === activePage ? ' is-active' : ''}`}
                            onClick={() => setPageNum(p)}
                            title={`Go to ${sheetByPage.get(p) ?? `page ${p}`}`}
                          >
                            {sheetByPage.get(p) ?? `p.${p}`}
                          </button>
                        ))}
                        <button
                          className="pro-ref-clear"
                          onClick={() => setFilter('all')}
                          aria-label="Clear detail filter"
                        >
                          ×
                        </button>
                      </span>
                    )}
                  </div>
                  {reviewCount > 0 && (
                    <button className="btn-source" onClick={acceptFlagged} disabled={saving}>
                      Accept flagged ({reviewCount})
                    </button>
                  )}
                  <div className="export-wrap pro-export-wrap">
                    <button
                      className="btn-export-main"
                      onClick={() => setExportOpen((o) => !o)}
                      disabled={shopBusy !== null}
                      aria-haspopup="menu"
                      aria-expanded={exportOpen}
                    >
                      {shopBusy !== null ? 'Exporting…' : 'Export'}
                      <span className="export-chev" aria-hidden>▾</span>
                    </button>
                    {exportOpen && (
                      <div className="export-menu" role="menu">
                        {([
                          ['csv', 'CSV'],
                          ['xlsx', 'Excel'],
                          ['xml', 'XML'],
                          ['pdf', 'PDF'],
                        ] as ['csv' | 'xlsx' | 'xml' | 'pdf', string][]).map(([fmt, label]) => (
                          <button key={fmt} className="export-item" role="menuitem"
                            onClick={() => { setExportOpen(false); shopExport(fmt) }}>
                            {label}
                          </button>
                        ))}
                        <div className="export-sep" />
                        <button className="export-item" role="menuitem"
                          title="Download the corrected barlist as the gold CSV: review rows first, then export"
                          onClick={() => { setExportOpen(false); shopExport('csv', true) }}>
                          Gold CSV
                        </button>
                      </div>
                    )}
                  </div>
                  <details className="pro-files">
                    <summary>Pipeline files</summary>
                    <div className="pro-downloads">
                      <a href={proXlsxUrl(job.job_id)} target="_blank" rel="noreferrer">barlist.xlsx</a>
                      {downloads.map((a) => (
                        <a key={a.name} href={proArtifactUrl(a.download_url)} target="_blank" rel="noreferrer">
                          {a.name}
                        </a>
                      ))}
                    </div>
                  </details>
                </div>
              )}

              {rows.length === 0 ? (
                <div className="empty-hint">
                  {engineReview.length > 0
                    ? 'No fabrication rows: every cage on this job was withheld for detailer review (see above).'
                    : 'No bars extracted for this job.'}
                </div>
              ) : (
                <div className="pro-review">
                  <div className="pro-doc">
                    {docPages.length > 1 && (
                      <SheetSidebar
                        sheets={sheets}
                        activePage={activePage}
                        onSelect={setPageNum}
                        collapsed={sheetsCollapsed}
                        onToggleCollapsed={() => setSheetsCollapsed((v) => !v)}
                      />
                    )}
                    <div className="pro-doc-main">
                      <div className="sheet-context">
                        <span className="sheet-context-where mono">{pageContext}</span>
                        <span className="sheet-context-nav">
                          <button className="btn-source" onClick={() => goSheet(-1)}
                            disabled={docPages.indexOf(activePage) <= 0}>‹ Prev sheet</button>
                          <button className="btn-source" onClick={() => goSheet(1)}
                            disabled={docPages.indexOf(activePage) >= docPages.length - 1}>Next sheet ›</button>
                        </span>
                      </div>
                      <PlanViewer
                        src={sheetImageUrl(activePage)}
                        page={activePage}
                        loadingLabel={`Loading sheet ${activePage} of ${docPages.length}…`}
                      onRetryLoad={refreshJobToken}
                        // Sent to AI takeoff: the pages are view only (PDF Studio is where markup happens).
                        readOnly={studioOn}
                        calibration={calByPage[activePage] ?? null}
                        onCalibrationChange={setPageCalibration}
                        pageScale={scaleByPage[activePage] ?? null}
                        onScaleEntry={setPageScaleEntry}
                        pxPerPaperInch={pxPerInchByPage[activePage] ?? null}
                        markups={markups}
                        onMarkupCreate={onMarkupCreate}
                        onMarkupUpdate={onMarkupUpdate}
                        onMarkupDelete={onMarkupDelete}
                        onClearPage={onClearPage}
                        onPageSize={(size) => setPageSizeByPage((prev) => (
                          prev[activePage]?.w === size.w && prev[activePage]?.h === size.h
                            ? prev
                            : { ...prev, [activePage]: size }
                        ))}
                        evidence={evidenceLinks}
                        structures={structureRegions}
                        selectedEntityId={selectedIdx == null ? null : String(selectedIdx)}
                        onEvidenceSelect={onEvidenceSelect}
                        onDrawingPoint={onDrawingPoint}
                        focusNonce={focusNonce}
                      />
                      <EvidenceLookupResult
                        lookup={lookup.state === 'done' && lookup.result.job_id !== job?.job_id ? { state: 'idle' } : lookup}
                        rowLabel={rowLabel}
                        onSelectRow={selectRowFromDrawing}
                        onClose={() => { lookupSeq.current++; setLookup({ state: 'idle' }) }} />
                    </div>
                  </div>

                  <div className="pro-list">
                    {/* Review progress + filter. AI rows never count as
                        reviewed, so this always starts at 0. */}
                    {reviewStats.total > 0 && (
                      <div className="rv-progress">
                        <span className="rv-progress-count">
                          Reviewed <strong>{reviewStats.reviewed}</strong> / {reviewStats.total}
                        </span>
                        <span className="rv-progress-split mono">
                          <span className="is-confirmed">● {reviewStats.confirmed} confirmed</span>
                          <span className="is-corrected">● {reviewStats.corrected} corrected</span>
                          {reviewStats.revised > 0 && (
                            <span className="is-revised">● {reviewStats.revised} revised</span>
                          )}
                        </span>
                        <span className="rv-filters">
                          {(['all', 'unreviewed', 'confirmed', 'corrected', 'revised'] as ReviewFilter[]).map((f) => (
                            <button key={f}
                              className={`pro-filter-btn${reviewFilter === f ? ' is-active' : ''}`}
                              onClick={() => setReviewFilter(f)}>
                              {f}
                            </button>
                          ))}
                        </span>
                      </div>
                    )}
                    {evidenceStats.total > 0 && evidenceStats.withBox < evidenceStats.total && (
                      <div className="pro-evidence-coverage">
                        {evidenceStats.withBox} of {evidenceStats.total} rows have a located
                        region on the drawing; the rest link to a page only.
                      </div>
                    )}
                    <BarlistTable
                      bars={visibleRows.map(proRowToBar)}
                      onRowClick={(i) => selectRow(visibleRows[i])}
                      selectedIndex={visibleRows.findIndex((r) => Number(r._row_idx) === selectedIdx)}
                      editedIndexes={new Set(
                        visibleRows.flatMap((r, i) => (r._overridden === true ? [i] : [])),
                      )}
                      reviewStatuses={visibleRows.map(reviewStatusOf)}
                      onRefClick={gotoRef}
                    />

                    {selectedRow ? (
                      <div className="pro-evidence">
                        <div className="pro-evidence-head">
                          <span>
                            Mark {String(selectedRow.BarMark ?? '—')} · {String(selectedRow.BarSize ?? '')} · {String(selectedRow.Quantity ?? '')}×
                            {selectedRow._overridden === true && <span className="pro-edited-chip">edited</span>}
                          </span>
                          {!editing ? (
                            <span className="pro-edit-actions">
                              <span className={`rv-chip is-${reviewStatusOf(selectedRow)}`}>
                                {reviewStatusOf(selectedRow)}
                              </span>
                              {/* Barlist -> drawing. Always offered when the
                                  row names a page; the label says plainly
                                  whether a located box exists, so "go to
                                  sheet" is never mistaken for "here it is". */}
                              {selectedLink && (
                                <button className="btn-source"
                                  onClick={() => showRowOnDrawing(Number(selectedLink.entity_id))}
                                  title={selectedLink.bbox_normalized
                                    ? `Centre the cited region on page ${selectedLink.page}`
                                    : `The extraction recorded page ${selectedLink.page} but no region for this row`}>
                                  {selectedLink.bbox_normalized
                                    ? 'Show on drawing'
                                    : `Go to page ${selectedLink.page}`}
                                </button>
                              )}
                              <button className="btn-source" onClick={startEdit}>Edit</button>
                            </span>
                          ) : (
                            <span className="pro-edit-actions">
                              <button className="btn-source" onClick={saveEdit} disabled={saving}>
                                {saving ? 'Saving…' : 'Save'}
                              </button>
                              <button className="btn-source" onClick={() => setEditing(false)} disabled={saving}>
                                Cancel
                              </button>
                            </span>
                          )}
                        </div>

                        <EvidenceStatusPanel link={selectedLink} row={selectedRow}
                          onGoPage={(p) => { setPageNum(p); setFocusNonce((n) => n + 1) }} />

                        {/* ── Review surface (B7) ──────────────────────────
                            Compact and inline: the drawing stays visible, so a
                            reviewer checks the evidence and decides in place
                            rather than being taken to a separate form. */}
                        {!editing && (
                          <div className="rv-panel">
                            {revising && draftIsForSelected ? (
                              <>
                                <p className="rv-revise-intro">
                                  Customer revision: changes what this job builds, not how the
                                  drawing was read. The drawing value is kept on the export and the
                                  change never trains the extractor. A bent bar's cut length is
                                  withheld for engineering review.
                                </p>
                                <div className="rv-grid">
                                  {REVISABLE_FIELDS.map((f) => {
                                    const was = cellText(selectedRow[f.key])
                                    const now = rvDraft[f.key] ?? ''
                                    return (
                                      <label key={f.key} className={now !== was ? 'is-changed' : ''}>
                                        <span className="rv-label">{f.label}</span>
                                        <input value={now}
                                          placeholder={f.key === 'Length' ? 'e.g. 4-0 or 48in' : undefined}
                                          onChange={(e) => setRvDraft((d) => ({ ...d, [f.key]: e.target.value }))} />
                                        {now !== was && (
                                          <span className="rv-was mono" title="Value on the drawing / extraction">
                                            drawing {was || '—'}
                                          </span>
                                        )}
                                      </label>
                                    )
                                  })}
                                </div>
                                <label className="rv-revise-note">
                                  <span className="rv-label">Requested by / reason (required)</span>
                                  <input value={noteDraft}
                                    placeholder='e.g. "Carlos 10/30: verticals 48in"'
                                    onChange={(e) => setNoteDraft(e.target.value)} />
                                </label>
                                <div className="rv-actions">
                                  <button className="btn-source is-primary" onClick={saveRevision}
                                    disabled={reviewBusy}>
                                    {reviewBusy ? 'Saving…' : 'Save revision'}
                                  </button>
                                  <button className="btn-source" onClick={() => setRevising(false)}
                                    disabled={reviewBusy}>Cancel</button>
                                </div>
                              </>
                            ) : correcting && draftIsForSelected ? (
                              <>
                                <div className="rv-grid">
                                  {REVIEWABLE_FIELDS.map((f) => {
                                    const was = cellText(selectedRow[f.key])
                                    const now = rvDraft[f.key] ?? ''
                                    return (
                                      <label key={f.key} className={now !== was ? 'is-changed' : ''}>
                                        <span className="rv-label">{f.label}</span>
                                        <input value={now}
                                          onChange={(e) => setRvDraft((d) => ({ ...d, [f.key]: e.target.value }))} />
                                        {/* The extracted value stays visible beside
                                            the correction — the reviewer must always
                                            see what the model said. */}
                                        {now !== was && (
                                          <span className="rv-was mono" title="Extracted value">
                                            was {was || '—'}
                                          </span>
                                        )}
                                      </label>
                                    )
                                  })}
                                </div>
                                <div className="rv-actions">
                                  <button className="btn-source is-primary" onClick={saveCorrection}
                                    disabled={reviewBusy}>
                                    {reviewBusy ? 'Saving…' : 'Save correction'}
                                  </button>
                                  <button className="btn-source" onClick={() => setCorrecting(false)}
                                    disabled={reviewBusy}>Cancel</button>
                                </div>
                              </>
                            ) : (
                              <div className="rv-actions">
                                <button className="btn-source is-primary"
                                  onClick={() => void submitReview('confirm')}
                                  disabled={reviewBusy}
                                  title="You inspected this row and accept the extracted values">
                                  {reviewBusy ? 'Saving…' : 'Confirm'}
                                </button>
                                <button className="btn-source" onClick={startCorrecting}
                                  disabled={reviewBusy}
                                  title="The extraction misread the drawing">Correct</button>
                                <button className="btn-source" onClick={startRevising}
                                  disabled={reviewBusy}
                                  title="The customer wants something other than the drawing (e.g. a different length)">
                                  Revise
                                </button>
                                <span className="rv-nav">
                                  <button className="btn-source" onClick={() => goStep(-1)}>‹ Prev</button>
                                  <button className="btn-source" onClick={() => goStep(1)}>Next ›</button>
                                  <button className="btn-source" onClick={() => goNextUnreviewed()}
                                    title="Jump to the next row nobody has reviewed">
                                    Next unreviewed
                                  </button>
                                </span>
                              </div>
                            )}
                            {/* Calculator-owned values, shown for context and
                                deliberately not editable here. */}
                            <div className="rv-derived mono">
                              {DERIVED_FIELDS.filter((f) => cellText(selectedRow[f.key])).map((f) => (
                                <span key={f.key}>{f.label} {cellText(selectedRow[f.key])}</span>
                              ))}
                              <span className="rv-derived-note">derived by the calculator</span>
                            </div>
                          </div>
                        )}

                        {editing ? (
                          <>
                            <div className="pro-edit-grid">
                              {EDIT_FIELDS.map((f) => (
                                <div key={f.key}>
                                  <label htmlFor={`pro-edit-${f.key}`}>{f.label}</label>
                                  <input
                                    id={`pro-edit-${f.key}`}
                                    type="text"
                                    value={draft[f.key] ?? ''}
                                    onChange={(e) => setDraft({ ...draft, [f.key]: e.target.value })}
                                  />
                                </div>
                              ))}
                            </div>
                            <div className="pro-edit-note-wrap">
                              <label htmlFor="pro-edit-note">Explanation (optional)</label>
                              <textarea
                                id="pro-edit-note"
                                className="pro-edit-note"
                                rows={2}
                                placeholder='What was wrong and where the correct value comes from, e.g. "schedule says 12, plan note 5 governs". Saved to the correction log'
                                value={noteDraft}
                                onChange={(e) => setNoteDraft(e.target.value)}
                              />
                            </div>
                            <label className="pro-feed-gold" title="Flags this edit as a good example in the weekly review; the team confirms before it teaches the extractor">
                              <input
                                type="checkbox"
                                checked={feedGold}
                                onChange={(e) => setFeedGold(e.target.checked)}
                              />
                              Suggest as a good example to teach (★ in weekly review)
                            </label>
                          </>
                        ) : (
                          <dl className="pro-evidence-dl">
                            <dt>Location</dt>
                            <dd>{String(selectedRow.Location || '—')}</dd>
                            <dt>Dims</dt>
                            <dd className="mono">
                              A {String(selectedRow.DimA || '—')} · B {String(selectedRow.DimB || '—')} · C {String(selectedRow.DimC || '—')} · G {String(selectedRow.DimG || '—')} · L {String(selectedRow.CutLengthFinal || '—')}
                            </dd>
                            <dt>Detail</dt>
                            <dd>
                              {Array.from(new Set(
                                [cellStr(selectedRow.GoverningDetailRef), cellStr(selectedRow.PlanViewRef)].filter(Boolean),
                              ))
                                .map((ref) => (
                                  <button
                                    key={ref}
                                    type="button"
                                    className="ref-pill"
                                    title={`Show every bar governed by ${ref}`}
                                    onClick={() => gotoRef(ref)}
                                  >
                                    {ref}
                                  </button>
                                ))}
                              {!cellStr(selectedRow.GoverningDetailRef) && !cellStr(selectedRow.PlanViewRef) && '—'}
                            </dd>
                            <dt>Evidence</dt>
                            <dd>{String(selectedRow.EvidenceText || '—')}</dd>
                            {(rowNotes[Number(selectedRow._row_idx)] ?? '') !== '' && (
                              <>
                                <dt>Correction</dt>
                                <dd className="pro-correction-note">
                                  “{rowNotes[Number(selectedRow._row_idx)]}”
                                </dd>
                              </>
                            )}
                          </dl>
                        )}

                        {flaggedReason(selectedRow) && (
                          <div className="pro-evidence-flag">⚠ {flaggedReason(selectedRow)}</div>
                        )}
                        {!editing && !selBox && (
                          <div className="pro-evidence-note">
                            No pixel region captured for this bar. Evidence shown from the extraction, not a box on the sheet.
                          </div>
                        )}
                      </div>
                    ) : (
                      <div className="pro-evidence pro-evidence-empty">
                        Select a bar to see its drawing evidence.
                      </div>
                    )}
                  </div>
                </div>
              )}

              {rows.length > 0 && (
                <ProRayPanel job={job} rows={rows} sheetByPage={sheetByPage} mascot={mascot} />
              )}
            </>
          )}
        </>
      )}

    </main>
  )
}
