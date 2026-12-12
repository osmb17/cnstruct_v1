import { sameClassicInputs } from './lib/classicEvidence'
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { UserButton } from '@clerk/clerk-react'
import {
  fetchTemplatesReady, fetchTemplateSchema, fetchTemplateIndex, generateBarlist, fetchDiagram, DiagramSuperseded,
  downloadExport, saveRun, approveRun, listHistory, loadHistory, deleteHistory, assignJob,
  saveReview, listReviews, deleteReview, fetchMascot, fetchMe,
  fetchStandardTable, CAD_3D_TEMPLATES, CAD_TARGETS,
  fetchOrderLinks, createOrderLink, deleteOrderLink, fetchOrderFileBlob,
  listOrders, loadOrder, setOrderStatus, deleteOrder, ApiError, getClassicEvidence,
} from './api'
import type {
  DiagramView, DxfFlavor, ExportFormat, HistoryEntry, OrderFileMeta, OrderLink,
  OrderSummary, ReviewRowIn, ReviewSummary,
  StandardTable, TemplateIndexEntry,
} from './api'
import { proHealthOk, uploadProJob } from './proApi'
import { recordCageCompletion } from './proApi'
import type { ProCageSource, ProTemplateCard, TakeoffCardSource } from './proApi'
import { proPageImageUrl } from './proApi'
import TakeoffDrawingPanel from './components/TakeoffDrawingPanel'
import { fieldLabel } from './components/EngineReviewPanel'
import type { Bar, FormState, FormValue, GenerateResult, TemplateSchema } from './types'
import DynamicForm from './components/DynamicForm'
import CageCallout from './components/CageCallout'
import { TEMPLATE_LAYOUTS } from './templateLayouts'
import BarlistTable, { askRayQuestion } from './components/BarlistTable'
import ReviewTable from './components/ReviewTable'
import ReviewsPanel from './components/ReviewsPanel'
import DiagramBarTags, { taggableBars } from './components/DiagramBarTags'
import DiagramHotspots from './components/DiagramHotspots'
import FeedbackReview from './components/FeedbackReview'
import BugList from './components/BugList'
import RayPanel from './components/RayPanel'
import {
  expandTemplates, variantSeed, variantNameFor, baseTemplate, supportedSelectorPath,
} from './templateGroups'
import type { SelectorPath } from './templateGroups'
import StructureSelector from './components/StructureSelector'
import type { RaySeed } from './components/RayPanel'
import HistoryPage from './components/HistoryPage'
import JobPackagePanel from './components/JobPackagePanel'
import JobUnitsPanel from './components/JobUnitsPanel'
import HomeIcon from './components/HomeIcon'
import JobWorkspace, { type UnsavedWork } from './components/JobWorkspace'
import { unsavedForJob } from './lib/jobUnsaved'
import InstanceChoice from './components/InstanceChoice'
import RecentJobsMenu from './components/RecentJobsMenu'
import AccountMenu from './components/AccountMenu'
import { companyLabel } from './lib/companyLabel'
import DraftBanner, { type DraftCheck } from './components/DraftBanner'
import {
  DRAFT_VERSION, currentTabId, deleteDraft, draftDownload, forkTabId, heartbeat, isTabLive,
  listDrafts, newWorkspaceKey, releaseTab, storageKeyFor, writeDraft,
  type DraftBaseline, type ReviewDraftState, type StoredDraft,
} from './lib/drafts'
import { useDraftUser } from './lib/draftIdentity'
import { forgetRecent, loadTouches, rankRecent, touchRecent, type RecentTouch } from './lib/recentJobs'
import ArShare from './components/ArShare'
import OrdersPanel from './components/OrdersPanel'
import BidSearchPanel from './bids/BidSearchPanel'
import FrontDeskPanel from './frontdesk/FrontDeskPanel'
import FreestyleBuilder from './freestyle/FreestyleBuilder'
import StandardTablePicker from './components/StandardTablePicker'
import StandardRefSlice from './components/StandardRefSlice'
import ModeSwitch, { type AppMode } from './components/ModeSwitch'
import { toolLaunchers } from './lib/toolLaunchers'
import CnstructPro from './components/CnstructPro'
import { guardLeave } from './takeoff/studio/leaveGuard'
import { ProJobToasts, useProJobs } from './components/ProJobsTray'
import CutPlanner from './components/CutPlanner'
import { IS_LAYOUT_PREVIEW } from './lib/runtime'
import { formatFills, seedFormValues } from './lib/formSeed'
import { makeCutImport, type CutImport } from './lib/cutHandoff'
import {
  SPLIT_DEFAULT, SPLIT_STEP, clampSplit, isDetailing, readSplit, summarizeInputs, writeSplit,
} from './lib/workspace'
import ProfilePanel from './components/ProfilePanel'
import RetainedWorkspace from './components/RetainedWorkspace'
import { readWorkspaceRoute, writeWorkspaceRoute, readPanelRoute, pushPanelRoute } from './lib/navigation'
import { trackHistoryDepth } from './lib/navHistory'
import { readProJobRoute } from './lib/proJobRoute'
import MascotIcon from './components/MascotIcon'
import { PHONE_QUERY, useIsPhone } from './lib/useIsPhone'
import MobileBarlist from './components/mobile/MobileBarlist'
import MobileMarkSheet from './components/mobile/MobileMarkSheet'
import MobileJobsSheet from './components/mobile/MobileJobsSheet'
import { EMPTY_PROFILE, fetchProfile, type Profile } from './api'
import './App.css'
import { gmailDown, useGmailStatus } from './frontdesk/GmailStatusBar'
// After App.css on purpose: the phone rules win ties on equal specificity.
import './mobile.css'

// No subtitle next to the logo: the tool tabs already name each tool.

// unit: the structure's unit name/number on the exports ("Unit 3", "G2-1").
// Optional so drafts saved before it existed still load.
type Job = { detailer: string; project: string; jobNo: string; unit?: string }
// noGenerate: a partial pre-fill (a refused Takeoff cage). Form defaults fill
// the optional fields, the given inputs win, and nothing is generated until the
// detailer has filled the blanks and pressed Generate.
type PendingRestore = { template: string; inputs: FormState; job: Job; noGenerate?: boolean }

// Magnifier icon for the admin "Bid Search" item in the Clerk avatar menu.
const BID_MENU_ICON = (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor"
    strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <circle cx="7" cy="7" r="4.6" />
    <path d="m10.4 10.4 3.4 3.4" />
  </svg>
)
// Inbox icon for the admin-only "Front Desk" item (order drafts from email).
const FRONTDESK_MENU_ICON = (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor"
    strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M2 9.5 4 3h8l2 6.5V13H2z" />
    <path d="M2 9.5h3.5l1 1.5h3l1-1.5H14" />
  </svg>
)
// ID-card icon for the "Business Profile" item in the Clerk avatar menu.
const PROFILE_MENU_ICON = (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor"
    strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="2" y="3.5" width="12" height="9" rx="1.5" />
    <circle cx="5.75" cy="7.1" r="1.5" />
    <path d="M9 6.4h3M9 9h3M3.4 10.7c.45-.95 1.35-1.4 2.35-1.4s1.9.45 2.35 1.4" />
  </svg>
)

// Clipboard-check icon for the admin "Weekly review" item.
const REVIEW_MENU_ICON = (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor"
    strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="3.5" y="2.5" width="9" height="11.5" rx="1.5" />
    <path d="M6 2.5V4h4V2.5M5.5 8l1 1 2.2-2.6M5.5 11.5h5" />
  </svg>
)

// Bug icon for the admin "Bug list" item.
const BUG_MENU_ICON = (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor"
    strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="5" y="5.5" width="6" height="7" rx="3" />
    <path d="M6.2 4.3a2 2 0 0 1 3.6 0M2.8 7.5H5M11 7.5h2.2M2.6 11.5H5M11 11.5h2.4M8 5.6v6.6" />
  </svg>
)

// Inbox-tray icon for the "Orders" item.
const ORDERS_MENU_ICON = (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor"
    strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M2.5 8.5 4 3.5h8l1.5 5" />
    <path d="M2.5 8.5h3.2c.3 1.2 1.2 2 2.3 2s2-.8 2.3-2h3.2v4h-11z" />
  </svg>
)

// Pencil-on-lines icon for the "Correction log" item.
const CORRECTIONS_MENU_ICON = (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor"
    strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M2.5 4h7M2.5 7h4.5M2.5 10h3.5" />
    <path d="M13.4 5.1 9 9.5l-.4 2 2-.4 4.4-4.4a1.1 1.1 0 0 0-1.6-1.6z" />
  </svg>
)

// Why a saved structure's reviewed barlist was NOT restored on reopen. The
// engine result is shown instead; the approval stays in the review history.
const APPROVAL_NOT_RESTORED: Record<string, string> = {
  superseded: 'This structure was regenerated after its barlist was reviewed, so the new engine result is shown. The earlier reviewed barlist is kept in the review history.',
  inputs_changed: 'The saved inputs no longer match the reviewed barlist, so the engine result is shown. Review it again before exporting.',
  engine_changed: 'Vista’s engine was updated after this barlist was reviewed, so the new engine result is shown. Review it again before exporting; the earlier reviewed barlist is kept in the review history.',
  missing: 'The reviewed barlist for this structure could not be loaded, so the engine result is shown.',
}

interface DraftMeta {
  key: string | null
  runId: number | null
  baseSavedAt: string | null
  baseline: DraftBaseline | null
  approvedFp: string | null
  createdAt?: number
}
const freshDraftMeta = (): DraftMeta => ({ key: null, runId: null, baseSavedAt: null, baseline: null, approvedFp: null })
// Unit is job metadata like Project and Job #: changing it alone is unsaved
// work. A baseline from before the Unit field has none, which reads as ''.
const inputsFingerprint = (template: string, values: FormState, project: string, jobNo: string,
  unit?: string) =>
  JSON.stringify([template, values, project.trim(), jobNo.trim(), (unit ?? '').trim()])

export default function App() {
  const [entryRoute] = useState(() => readWorkspaceRoute(new URL(window.location.href),
    (['classic', 'pro', 'cuts'].includes(localStorage.getItem('cnstruct.mode') ?? '')
      ? localStorage.getItem('cnstruct.mode') : 'classic') as AppMode))
  const [mode, setMode] = useState<AppMode>(
    entryRoute.mode,
  )
  const [selector, setSelector] = useState<SelectorPath | undefined>(entryRoute.selector)
  function restoreMode(m: AppMode) {
    if (m === 'pro') setProMounted(true)
    if (m === 'cuts') setCutsMounted(true)
    setMode(m)
    localStorage.setItem('cnstruct.mode', m)
  }
  function changeMode(m: AppMode) {
    // Picking a tool leaves Front Desk in the same history step.
    writeWorkspaceRoute({ mode: m, template: selected, selector }, 'push', true)
    setShowFrontDesk(false)
    setShowHistory(false)
    setShowFreestyle(false); setFreestyleJob(null)
    restoreMode(m)
  }
  // Cut Plan stays mounted (hidden) once opened: the tag table is typed by
  // hand and must survive a look at Classic, and a Send to Cut Plan that lands
  // on rows already there has to be able to ask before replacing them.
  const [cutsMounted, setCutsMounted] = useState(mode === 'cuts')
  // Keep PRO's job, review drafts and plan tools owned by the same component.
  // Lazy mount avoids starting PRO's requests before its first visit.
  const [proMounted, setProMounted] = useState(mode === 'pro')

  const [templates, setTemplates] = useState<string[]>([])
  const [selected, setSelected] = useState<string>('')
  const [classicNames, setClassicNames] = useState<string[]>([])
  const classicRequest = useRef(0)
  const restoredSchema = useRef<string | null>(null)
  const [openingJob, setOpeningJob] = useState(false)
  useEffect(() => () => { classicRequest.current += 1 }, [])
  // One history entry per structure change. Menu levels only replace the
  // current entry (the route effect below), so the entry being left is first
  // cleared of menu state and Back lands on the previous structure, closed.
  function selectClassicTemplate(name: string) {
    if (name !== selected) {
      writeWorkspaceRoute({ mode: 'classic', template: selected }, 'replace')
      writeWorkspaceRoute({ mode: 'classic', template: name }, 'push')
    }
    setSelector(undefined)
    activateClassicTemplate(name)
  }
  function browseStructures(path: SelectorPath | undefined) {
    setSelector(path)
  }
  // The CNSTRUCT mark is the way home: from any mode it lands on Classic with
  // the structure picker open at its top level (the menu the structure button
  // opens), so the next click picks a template.
  function goToTemplates() {
    if (mode !== 'classic') changeMode('classic')
    // A generated structure folds the input column (and with it the picker) into
    // the summary header; unfold it or the open menu would be off screen.
    setInputsOpen(true)
    browseStructures({})
  }
  function activateClassicTemplate(name: string) {
    if (name === selected) return
    persistRef.current()
    if (selected) classicWorkspaces.current.set(selected, captureClassic())
    setClassicNames(names => Array.from(new Set([...names, selected, name])).filter(Boolean))
    classicRequest.current += 1
    restoredSchema.current = null
    pendingRestore.current = null
    setOpeningJob(false)
    setLoading(false)
    const saved = classicWorkspaces.current.get(name)
    if (saved) {
      classicWorkspaces.current.delete(name)
      restoreClassic(saved)
      skipRestoredSchema.current = !!saved.schema
      skipRestoredTable.current = true
      skipRestoredDiagram.current = saved.views.length > 0
      skipRestoredReview.current = saved.resultNonce !== resultNonce
    } else {
      // A new workspace must not briefly mount the previous job's editors or
      // seeded Ray question before its schema effect runs.
      setSchema(null); loadValues({}); setResult(null); setViews([]); setViewIdx(0)
      setReviewing(false); setReviewId(null); setRaySeed(null); setApproval(null)
      setDiagFull(false); setMarkSheet(false); setExportOpen(false)
      draftMeta.current = freshDraftMeta(); reviewDraftState.current = null
      setDraftCheck(null); setReviewSeed(null); setCurrentRunId(null)
    }
    setSelected(name)
    refreshDrafts()
  }
  // Another unit of the SAME structure starts clean (Dane, 2026-11-20): the
  // form goes back to the structure's defaults and the previous unit's
  // barlist, review and saved-row link are dropped from the workspace, so
  // nothing of the unit just finished is carried into the next one. The
  // previous unit itself is untouched: it is already saved on its own row.
  function startCleanUnit(unit: string, project = job.project, jobNo = job.jobNo) {
    persistRef.current()
    classicRequest.current += 1
    pendingRestore.current = null
    const nextJob = { ...job, project, jobNo, unit }
    setJob(nextJob)
    setLoading(false); setOpeningJob(false); setError(null); setReviewNotice('')
    setResult(null); setViews([]); setViewIdx(0); setEdited(false); setInputsOpen(true)
    setReviewing(false); setReviewId(null); setRaySeed(null); setApproval(null)
    setTagPinned(null); setTagHover(null); setDiagFull(false); setMarkSheet(false); setExportOpen(false)
    lastGenInputs.current = null; setPrevInputs(null)
    reviewDraft.current = false; reviewDraftState.current = null
    setDraftCheck(null); setReviewSeed(null); setCurrentRunId(null)
    const seed = variantSeed(selected)
    const seededValues = schema ? { ...seedFormValues(schema.inputs), ...(seed ?? {}) } : {}
    loadValues(seededValues)
    draftMeta.current = { ...freshDraftMeta(), baseline: { template: selected, values: seededValues,
      project, jobNo, unit } }
  }
  // Find-by-sheet search (Dane 7-14): type a Caltrans page number or unit name
  // and pick the structure without knowing our template names.
  const [tplIndex, setTplIndex] = useState<TemplateIndexEntry[]>([])
  const [query, setQuery] = useState('')
  const [schema, setSchema] = useState<TemplateSchema | null>(null)
  const [values, setValues] = useState<FormState>({})
  // Fields the detailer edited by hand in this form, so Cage Callout's Apply
  // keeps them even when the value equals the template default. Loading a
  // whole form (template seed, saved run, order, draft) clears it.
  const [editedFields, setEditedFields] = useState<Record<string, boolean>>({})
  function loadValues(next: FormState) {
    setValues(next)
    setEditedFields({})
  }
  function markEdited(fields: Record<string, unknown>) {
    setEditedFields((e) => ({ ...e, ...Object.fromEntries(Object.keys(fields).map((k) => [k, true])) }))
  }
  const [result, setResult] = useState<GenerateResult | null>(null)
  const [reviewNotice, setReviewNotice] = useState('')
  // The detailer-approved barlist on screen (persisted on Done, or restored
  // when a saved structure is reopened). Generate asks before replacing it.
  const [approval, setApproval] = useState<{ at?: string | null; by?: string | null } | null>(null)
  const reviewDraft = useRef(false)
  // Bumped on every fresh barlist so Ray drops a stale walkthrough.
  const [resultNonce, setResultNonce] = useState(0)
  // Inputs behind the currently generated barlist, and behind the one before
  // it — the pair Ray needs for "explain what changed".
  const lastGenInputs = useRef<FormState | null>(null)
  const [prevInputs, setPrevInputs] = useState<FormState | null>(null)
  // A question seeded from a barlist row's "Ask Ray" button.
  const [raySeed, setRaySeed] = useState<RaySeed | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  // Circular Cage callout items still waiting for the detailer (cage vs hole
  // size, "extra" rings, a value the customer did not give). Generate is held
  // until they are settled so no barlist is shown as definitive before then.
  const [calloutPending, setCalloutPending] = useState<string[]>([])
  const [calloutFlagged, setCalloutFlagged] = useState<ReadonlySet<string>>(() => new Set())
  const onCalloutPending = useCallback((titles: string[], fields: string[]) => {
    setCalloutPending(titles)
    setCalloutFlagged(new Set(fields))
  }, [])
  // Classic workspace. Setup state = the input form owns the left column;
  // detailing state = a barlist exists, so the form folds into a one-line
  // summary and the drawing sits beside the barlist. The form is never
  // unmounted (its DOM and its in-progress edits survive the fold), so
  // "Edit dimensions" brings back exactly what was there.
  const [inputsOpen, setInputsOpen] = useState(true)
  const [split, setSplit] = useState(() => readSplit(sessionStorage))
  const splitRef = useRef<HTMLDivElement>(null)
  const dragging = useRef(false)
  // Diagram gallery: ordered views (2D detail, isometric, ...) paged one at a
  // time with a flag on the right. viewIdx tracks the visible view.
  const [views, setViews] = useState<DiagramView[]>([])
  const [viewIdx, setViewIdx] = useState(0)
  // Diagram bar tags: hover raises one, selection keeps it up, fullscreen shows
  // them all. Selection is a single index, mirroring the barlist's own.
  const [tagHover, setTagHover] = useState<number | null>(null)
  const [tagPinned, setTagPinned] = useState<number | null>(null)
  const [diagFull, setDiagFull] = useState(false)
  useEffect(() => {
    if (!diagFull || mode !== 'classic') return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setDiagFull(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [diagFull, mode])
  const [exporting, setExporting] = useState<ExportFormat | null>(null)
  const [exportOpen, setExportOpen] = useState(false)
  const [show3D, setShow3D] = useState(false)
  const exportRef = useRef<HTMLDivElement>(null)
  const [cadTarget, setCadTarget] = useState<string>(
    () => localStorage.getItem('cnstruct.cadTarget') ?? CAD_TARGETS[0].label,
  )
  const [booting, setBooting] = useState(true)

  // Job info (header fields; passed to PDF/Excel/XML export and history)
  const [job, setJob] = useState<Job>({ detailer: '', project: '', jobNo: '', unit: '' })

  // Classic → Cut Plan: the current on-screen rows as cut tags, held here only
  // until CutPlanner has taken them (see lib/cutHandoff). In memory on purpose.
  const [pendingCutImport, setPendingCutImport] = useState<CutImport | null>(null)
  const onCutImportConsumed = useCallback(
    (taken: CutImport) => setPendingCutImport((p) => (p === taken ? null : p)),
    [],
  )
  function sendToCutPlan() {
    if (!result) return
    setPendingCutImport(makeCutImport(result.bars, {
      template: selected, project: job.project, jobNo: job.jobNo, edited,
    }))
    changeMode('cuts')
  }

  // Job history. On a computer it is a full page and a step in the browser's
  // history (cnPanel=history), so the browser's Back returns to where the user
  // was; whatever was on screen stays mounted under it. A phone keeps its sheet.
  const [showHistory, setShowHistory] = useState(() => readPanelRoute(new URL(window.location.href)) === 'history'
    && !(typeof window.matchMedia === 'function' && window.matchMedia(PHONE_QUERY).matches))
  const [jobPackage, setJobPackage] = useState<{ project: string; jobNumber: string; ids?: number[] } | null>(null)
  const [jobUnits, setJobUnits] = useState<{ project: string; jobNumber: string } | null>(null)
  // Generate could not be saved: several instances of this template in the job.
  const [instanceChoice, setInstanceChoice] = useState<{
    template: string; inputs: FormState; ji: Record<string, string>; res: GenerateResult } | null>(null)
  const [instanceBusy, setInstanceBusy] = useState(false)
  const [historyEntries, setHistoryEntries] = useState<HistoryEntry[]>([])
  // Recent jobs (top bar): who is signed in, which saved job is on screen,
  // and when this browser last opened/generated each saved job.
  const [meId, setMeId] = useState<string | null>(IS_LAYOUT_PREVIEW ? 'layout-preview' : null)
  const [currentRunId, setCurrentRunId] = useState<number | null>(null)
  const [recentTouches, setRecentTouches] = useState<RecentTouch[]>([])

  // Orders inbox: contractor submissions from the shareable order links.
  const [showOrders, setShowOrders] = useState(false)
  const [orderEntries, setOrderEntries] = useState<OrderSummary[]>([])
  const [newOrders, setNewOrders] = useState(0)
  const [orderLinks, setOrderLinks] = useState<OrderLink[]>([])
  // CnstructPRO bridge: whether the PRO backend answers, and a job started
  // from an order attachment for the PRO screen to adopt.
  const [proAvailable, setProAvailable] = useState(false)
  // `?job=<id>` opens a PRO job directly. Without it there is no way back to a
  // job after a reload, which would make the plan workspace's saved markup and
  // page scale unreachable — and the workspace un-shareable between reviewers.
  const [proSeedJobId, setProSeedJobId] = useState<string | null>(
    () => readProJobRoute(new URL(window.location.href))?.job ?? null,
  )
  // Bumped per tray request so reopening the job last seeded still reopens it.
  const [proSeedNonce, setProSeedNonce] = useState(0)
  function openProJob(jobId: string) {
    // An open PDF Studio in Takeoff is asked about unsaved markups first
    // (runs at once when none is open).
    guardLeave(() => {
      setProSeedJobId(jobId)
      setProSeedNonce((n) => n + 1)
      setShowOrders(false)
      changeMode('pro')
    })
  }

  // Review & correct (Dane's correction flywheel): edit the generated barlist
  // against the reviewed one, store the (original, corrected, note) pairs, and
  // export the corrected list as the gold CSV.
  const [reviewing, setReviewing] = useState(false)
  // True once review corrections were folded into result.bars — exports then
  // send the on-screen rows (stamped "Edited by") instead of regenerating.
  const [edited, setEdited] = useState(false)
  const [reviewId, setReviewId] = useState<number | null>(null)
  const [reviewSaving, setReviewSaving] = useState(false)

  // ── Draft recovery (Phase 1E) ────────────────────────────────────────────
  // Unfinished Classic work is kept in this browser per signed-in user (see
  // lib/drafts). draftMeta belongs to the active Classic workspace and travels
  // with it through captureClassic/restoreClassic (Phase 1A).
  const draftUser = useDraftUser()
  const draftTab = useRef(currentTabId())
  const draftMeta = useRef<DraftMeta>(freshDraftMeta())
  const draftRevs = useRef(new Map<string, number>())
  const reviewDraftState = useRef<ReviewDraftState | null>(null)
  const restoringDraft = useRef(false)
  const draftsReady = useRef(false)
  const [draftTick, setDraftTick] = useState(0)
  const [drafts, setDrafts] = useState<StoredDraft[]>([])
  const [draftOtherTabs, setDraftOtherTabs] = useState(0)
  const [draftWarning, setDraftWarning] = useState<string | null>(null)
  const [draftCheck, setDraftCheck] = useState<(DraftCheck & { forResult: GenerateResult }) | null>(null)
  const [reviewSeed, setReviewSeed] = useState<{ forResult: GenerateResult; draft: ReviewDraftState } | null>(null)
  const persistRef = useRef<() => 'ok' | 'none' | 'failed'>(() => 'none')
  const [reviewExporting, setReviewExporting] = useState(false)
  const [showReviews, setShowReviews] = useState(false)
  const [reviewEntries, setReviewEntries] = useState<ReviewSummary[]>([])
  const pendingRestore = useRef<PendingRestore | null>(null)
  const [takeoffDrawing, setTakeoffDrawing] = useState<{ src: string; name: string; page: number } | null>(null)
  const takeoffCardBlanks = useRef<{ template: string; fields: string[] } | null>(null)
  // Which withheld cage the open card came from, so Generate can bank the values typed to finish it.
  const takeoffCardSource = useRef<{ template: string; src: ProCageSource } | null>(null)
  // One-shot: skip the standard-table auto-open for the next template switch
  // (set when reopening a saved job, so the picker doesn't pop over restored inputs).
  const suppressAutoOpen = useRef(false)
  const [mascot, setMascot] = useState<string | null>(null)

  // ── Phone shell ──────────────────────────────────────────────────────────
  // Below 700px Classic swaps a few presentations (the schedule becomes cards,
  // the view pager becomes a tab strip, Saved Jobs moves off the page into a
  // sheet, Ray loses its corner dock). Same data, same handlers, same
  // selection index; nothing here is rendered at tablet or desktop width.
  const isPhone = useIsPhone()
  const phoneRef = useRef(isPhone)
  useEffect(() => { phoneRef.current = isPhone })
  // Every screen change is a counted history step (Takeoff reads the count).
  useEffect(() => trackHistoryDepth(), [])
  // Takeoff jobs, watched for the one job history menu and its toasts.
  const proJobs = useProJobs(proAvailable && !isPhone, mode === 'pro')
  const [rayOpenSignal, setRayOpenSignal] = useState(0)
  // The mark sheet is for a tag tapped ON THE DRAWING, where there is no row
  // to read. A card tapped in the schedule pins its tag but keeps the sheet
  // down: the card itself is already open under the finger.
  const [markSheet, setMarkSheet] = useState(false)
  const drawingRef = useRef<HTMLElement>(null)
  const barlistRef = useRef<HTMLElement>(null)
  // Touch paging of the drawing gallery: a horizontal swipe on the stage.
  const swipeStart = useRef<{ x: number; y: number } | null>(null)
  // Keep the active view's tab in sight in the phone's view strip, however the
  // view was reached (tab, swipe, or the gallery reloading). Scroll the strip
  // sideways only: scrollIntoView also moved the PAGE to reach the strip below
  // the fold, which on load pushed the draft banner off screen under the
  // standard-table picker.
  useEffect(() => {
    if (!isPhone) return
    const tab = document.querySelector<HTMLElement>('.m-view.is-active')
    const strip = tab?.closest<HTMLElement>('.m-views')
    if (!tab || !strip) return
    const offset = tab.getBoundingClientRect().left - strip.getBoundingClientRect().left
    strip.scrollLeft += offset - (strip.clientWidth - tab.offsetWidth) / 2
  }, [isPhone, viewIdx, views])

  // Caltrans standard-plan picker
  const [stdTable, setStdTable] = useState<StandardTable | null>(null)
  const [showTable, setShowTable] = useState(false)
  // Axis values from the last standard-table pick → drives the reference slice
  // shown beside the diagram.
  const [pickedSel, setPickedSel] = useState<Record<string, number | string> | null>(null)

  // Business profile (name, company, logo) for export branding. Replaces the old
  // Detailer form field: seeded on boot, edited in the ProfilePanel modal.
  const [profile, setProfile] = useState<Profile>(EMPTY_PROFILE)
  const company = companyLabel(profile)
  const [showProfile, setShowProfile] = useState(false)

  // Admin tools (weekly review + bug list) live in the avatar menu; team-only.
  // Fails closed: hidden unless /api/me reports is_admin. Preview seeds true.
  const [isAdmin, setIsAdmin] = useState(IS_LAYOUT_PREVIEW)
  // Front Desk's Gmail inbox: the avatar menu says so when it stops being read.
  const fdGmailDown = gmailDown(useGmailStatus(isAdmin, 5 * 60_000))
  const [showFeedback, setShowFeedback] = useState(false)
  const [showBugs, setShowBugs] = useState(false)
  const [showBids, setShowBids] = useState(false)
  // Bar Entry is a step in the browser's history too (cnPanel=barentry), so
  // the browser's Back / Forward step into and out of it.
  const [showFreestyle, setShowFreestyle] = useState(() => readPanelRoute(new URL(window.location.href)) === 'barentry')
  // A Bar Entry job to open when Bar Entry is shown from the unit list.
  const [freestyleJob, setFreestyleJob] = useState<string | null>(null)
  // Front Desk is a step in the browser's history (cnPanel), so Back, Forward
  // and a refresh all agree with what is on screen.
  const [showFrontDesk, setShowFrontDesk] = useState(() => readPanelRoute(new URL(window.location.href)) === 'frontdesk')
  const openFrontDesk = () => { setShowFreestyle(false); setFreestyleJob(null); setShowHistory(false); pushPanelRoute('frontdesk'); setShowFrontDesk(true) }
  // Bar Entry is a tool tab: opening it leaves Front Desk and History; any tool tab leaves it.
  const openBarEntry = () => { setShowFrontDesk(false); setShowHistory(false); pushPanelRoute('barentry'); setShowFreestyle(true) }
  const closeBarEntry = () => { pushPanelRoute(null); setShowFreestyle(false); setFreestyleJob(null) }
  // Leaves whichever page (Front Desk, History) the address names.
  const closeFrontDesk = () => { pushPanelRoute(null); setShowFrontDesk(false); setShowHistory(false) }
  // Front Desk and Bar Entry open under the top bar, so they need to know where the bar ends.
  const topbarRef = useRef<HTMLElement>(null)
  useLayoutEffect(() => {
    const el = topbarRef.current
    const doc = document.documentElement
    if (!(showFrontDesk || showFreestyle || showHistory) || !el) return
    const publish = () => doc.style.setProperty('--cn-topbar-bottom', `${Math.round(el.getBoundingClientRect().bottom)}px`)
    publish()
    const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(publish) : null
    ro?.observe(el)
    window.addEventListener('resize', publish)
    return () => { ro?.disconnect(); window.removeEventListener('resize', publish); doc.style.removeProperty('--cn-topbar-bottom') }
  }, [showFrontDesk, showFreestyle, showHistory])

  // Only inactive workspaces live in this map. The active workspace continues
  // to use the existing state, provenance and safeguards above. Moving it in
  // and out retains object identities; it neither regenerates nor clones bars.
  const classicWorkspaces = useRef(new Map<string, ReturnType<typeof captureClassic>>())
  const skipRestoredSchema = useRef(false)
  const skipRestoredTable = useRef(false)
  const skipRestoredDiagram = useRef(false)
  const skipRestoredReview = useRef(false)
  function captureClassic() {
    return { schema, values, editedFields, result, reviewNotice, approval, resultNonce, prevInputs,
      raySeed, error, inputsOpen, views, viewIdx, tagPinned, diagFull, job, reviewing,
      edited, reviewId, stdTable, showTable, pickedSel, markSheet, rayOpenSignal,
      // The find-by-sheet text is transient: a search that switched structures
      // would otherwise come back typed (and its menu open) on return.
      query: '', exportOpen, reviewDraft: reviewDraft.current, lastGenInputs: lastGenInputs.current,
      draftMeta: { ...draftMeta.current }, reviewDraftState: reviewDraftState.current, draftCheck, reviewSeed }
  }
  function restoreClassic(s: ReturnType<typeof captureClassic>) {
    setSchema(s.schema); setValues(s.values); setEditedFields(s.editedFields); setResult(s.result); setReviewNotice(s.reviewNotice)
    setApproval(s.approval); setResultNonce(s.resultNonce); setPrevInputs(s.prevInputs)
    setRaySeed(s.raySeed); setError(s.error); setInputsOpen(s.inputsOpen); setViews(s.views)
    setViewIdx(s.viewIdx); setTagPinned(s.tagPinned); setTagHover(null); setDiagFull(s.diagFull)
    setJob(s.job); setReviewing(s.reviewing); setEdited(s.edited); setReviewId(s.reviewId)
    setStdTable(s.stdTable); setShowTable(s.showTable); setPickedSel(s.pickedSel)
    setMarkSheet(s.markSheet); setRayOpenSignal(s.rayOpenSignal); setQuery(s.query)
    setExportOpen(s.exportOpen); setReviewSaving(false); setReviewExporting(false)
    reviewDraft.current = s.reviewDraft; lastGenInputs.current = s.lastGenInputs
    draftMeta.current = { ...s.draftMeta }; reviewDraftState.current = s.reviewDraftState
    setDraftCheck(s.draftCheck); setReviewSeed(s.reviewSeed); setCurrentRunId(s.draftMeta.runId)
  }

  // The listener calls the current render's handlers, never an old closure.
  const traverse = useRef<(route: ReturnType<typeof readWorkspaceRoute>) => void>(() => {})
  useEffect(() => {
    const onPop = () => {
      const url = new URL(window.location.href)
      const panel = readPanelRoute(url)
      // History sits over whatever was open, Front Desk included: stepping
      // back from it must not close what is underneath.
      setShowFrontDesk((was) => panel === 'frontdesk' || (panel === 'history' && was))
      setShowFreestyle((was) => panel === 'barentry' || (panel === 'history' && was))
      if (!phoneRef.current) setShowHistory(panel === 'history')
      traverse.current(readWorkspaceRoute(url))
    }
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])
  useEffect(() => {
    traverse.current = route => {
      const available = [...templates, ...expandTemplates(templates)]
      const target = available.includes(route.template) ? route.template : templates[0]
      // Folder traversal changes the selector only. Its template parameter is
      // a refresh fallback, not permission to replace the live workspace.
      if (!route.selector && target && target !== selected) activateClassicTemplate(variantNameFor(target, {}))
      setSelector(supportedSelectorPath(route.selector, templates))
      restoreMode(route.mode)
    }
  })
  // Initial normalization and programmatic saved-job/template restoration
  // replace the current entry. Typing and review changes never write history.
  useEffect(() => {
    writeWorkspaceRoute({ mode, template: selected || readWorkspaceRoute(new URL(window.location.href)).template, selector }, 'replace')
  }, [mode, selected, selector])

  // Resolve admin status once. Any error (backend down, no auth) leaves the
  // admin tools hidden.
  useEffect(() => {
    if (IS_LAYOUT_PREVIEW) return
    let cancelled = false
    fetchMe()
      .then((me) => { if (!cancelled) { setIsAdmin(Boolean(me.is_admin)); setMeId(me.user_id ?? null) } })
      .catch(() => { if (!cancelled) setIsAdmin(false) })
    return () => { cancelled = true }
  }, [])

  useEffect(() => { setRecentTouches(loadTouches(meId)) }, [meId])

  // Load template list once (retries while the API comes up).
  useEffect(() => {
    fetchTemplatesReady()
      .then((t) => {
        setTemplates(t)
        if (t.length) {
          const requested = readWorkspaceRoute(new URL(window.location.href)).template || entryRoute.template
          setSelected(variantNameFor([...t, ...expandTemplates(t)].includes(requested) ? requested : t[0], {}))
          setSelector(path => supportedSelectorPath(path, t))
        }
        // Fetch the mascot only once the API is up (templates loaded), so a
        // slow start doesn't leave us on the built-in fallback.
        fetchMascot().then(setMascot).catch(() => setMascot(null))
        // Sidebar recents: fetch AFTER templates resolve — that proves the API
        // and the auth token are ready, so we don't race Clerk at first mount
        // and silently 401 into a forever-empty list. Quietly on failure.
        listHistory().then(setHistoryEntries).catch(() => {})
        // Orders inbox badge; quietly optional.
        listOrders()
          .then(({ orders, newCount }) => { setOrderEntries(orders); setNewOrders(newCount) })
          .catch(() => {})
        // Whether the CnstructPRO backend answers (drives the "→ PRO" buttons).
        proHealthOk().then(setProAvailable).catch(() => setProAvailable(false))
        // Search index for the find-by-sheet box; quietly optional.
        fetchTemplateIndex().then(setTplIndex).catch(() => {})
        // Business profile → seed the detailer (replaces the Detailer input).
        const profileIdentity = classicRequest.current
        fetchProfile()
          .then((p) => {
            setProfile(p)
            if (profileIdentity === classicRequest.current) setJob((j) => (j.detailer ? j : { ...j, detailer: p.detailer_name }))
          })
          .catch(() => {})
      })
      .catch((e) => setError(`Cannot reach the calculation engine: ${e.message}`))
      .finally(() => setBooting(false))
  }, [entryRoute.template])

  // Load schema whenever the template changes. Seeds defaults, OR restores a
  // saved job's inputs (and regenerates) when one is being reopened.
  useEffect(() => {
    if (!selected) return
    if (skipRestoredSchema.current) { skipRestoredSchema.current = false; return }
    if (restoredSchema.current === selected) {
      restoredSchema.current = null
      return
    }
    const identity = classicRequest.current
    let active = true
    const current = () => active && identity === classicRequest.current
    setResult(null)
    setEdited(false)
    setError(null)
    // No barlist for this structure yet — back to setup.
    setInputsOpen(true)
    setTagPinned(null)
    setTagHover(null)
    // A different structure has nothing to compare against — drop the pair
    // behind "explain what changed".
    lastGenInputs.current = null
    setPrevInputs(null)
    setApproval(null)
    fetchTemplateSchema(selected)
      .then((s) => {
        if (!current()) return
        const seeded = variantSeed(selected)
        setSchema(seeded
          ? { ...s, inputs: s.inputs.filter((f) => !(f.name in seeded)) }
          : s)
        const pr = pendingRestore.current
        if (pr && pr.template === selected && pr.noGenerate) {
          pendingRestore.current = null
          loadValues({ ...seedFormValues(s.inputs), ...pr.inputs })
          setJob(pr.job)
          return
        }
        if (pr && pr.template === selected) {
          pendingRestore.current = null
          loadValues(pr.inputs)
          setJob(pr.job)
          generateBarlist(selected, pr.inputs)
            .then((res) => { if (current()) showResult(res) })
            .catch((e) => { if (current()) setError((e as Error).message) })
          return
        }
        // A per-type entry (G1, G5, ...) already answers the variant field,
        // so drop it from the form and set it here — leaving it visible would
        // let the picker and the dropdown disagree.
        const seed = variantSeed(selected)
        const seededValues = seed ? { ...seedFormValues(s.inputs), ...seed } : seedFormValues(s.inputs)
        loadValues(seededValues)
        // Nothing typed yet: this is the clean state a draft is measured against.
        draftMeta.current = { ...freshDraftMeta(), baseline: { template: selected, values: seededValues,
          project: jobRef.current.project, jobNo: jobRef.current.jobNo, unit: jobRef.current.unit ?? '' } }
        reviewDraftState.current = null
      })
      .catch((e) => { if (current()) setError(e.message) })
    return () => { active = false }
  }, [selected])

  // Load the Caltrans standard-plan picker table for this template (if any).
  // When a template has a table, auto-open the picker — the table IS the primary
  // way to fill these templates. Closing it does not re-pop (this effect only
  // re-runs on a template switch); the ▦ button reopens it on demand.
  useEffect(() => {
    if (skipRestoredTable.current) { skipRestoredTable.current = false; return }
    setStdTable(null)
    setShowTable(false)
    setPickedSel(null)
    if (!selected) return
    let active = true
    const identity = classicRequest.current
    const target = selected
    const suppress = suppressAutoOpen.current
    suppressAutoOpen.current = false
    fetchStandardTable(target)
      .then((tbl) => {
        if (!active || identity !== classicRequest.current) return
        setStdTable(tbl)
        if (tbl && !suppress) setShowTable(true)
      })
      .catch(() => { if (active && identity === classicRequest.current) setStdTable(null) })
    return () => { active = false }
  }, [selected])

  function onPickStandard(fills: Record<string, string>, selection: Record<string, number | string>) {
    setValues((v) => ({ ...v, ...fills })); markEdited(fills)
    setPickedSel(selection)
    setShowTable(false)
  }

  // Live structure diagram: re-render shortly after the template or any input
  // changes (debounced so we don't hit the API on every keystroke).
  useEffect(() => {
    if (skipRestoredDiagram.current) { skipRestoredDiagram.current = false; return }
    if (!selected || !schema || openingJob) return
    const identity = classicRequest.current
    let active = true
    const current = () => active && identity === classicRequest.current
    const handle = setTimeout(() => {
      fetchDiagram(selected, values)
        .then((v) => { if (!current()) return; setViews(v); setViewIdx((i) => Math.min(i, Math.max(0, v.length - 1))) })
        .catch((err) => {
          // A superseded request means a newer render is already in flight —
          // keep the current gallery on screen rather than flashing it empty.
          if (!current() || err instanceof DiagramSuperseded) return
          setViews([]); setViewIdx(0)
        })
    }, 350)
    return () => { active = false; clearTimeout(handle) }
  }, [selected, schema, values, openingJob])

  // showResult advances the source session. Editing the same run must retain
  // its mounted review draft and server-confirmed correction identities.

  // A fresh barlist starts a fresh review session — stale drafts against the
  // old bars must not survive a regenerate (ReviewTable is keyed on the nonce).
  useEffect(() => {
    if (skipRestoredReview.current) { skipRestoredReview.current = false; return }
    setReviewing(false)
    setReviewId(null)
  }, [resultNonce])

  // Close the export menu on outside click or Escape.
  useEffect(() => {
    if (!exportOpen) return
    const onDown = (ev: MouseEvent) => {
      if (exportRef.current && !exportRef.current.contains(ev.target as Node)) setExportOpen(false)
    }
    const onKey = (ev: KeyboardEvent) => { if (ev.key === 'Escape') setExportOpen(false) }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [exportOpen])

  useEffect(() => {
    if (result?.source_inputs && !sameClassicInputs(result.source_inputs, values)) {
      if (reviewDraft.current || result.bars.some(b => b.trust_state === 'HUMAN_EDITED' || b.trust_state === 'HUMAN_CONFIRMED')) {
        setReviewNotice('Inputs changed. Previous corrections belong to the earlier run. Generate and review a new schedule; corrections are not carried forward.')
      }
      reviewDraft.current = false
      setResult(null)
      setEdited(false)
      setReviewing(false)
      setInputsOpen(true)
    }
  }, [values, result])

  function onFieldChange(name: string, value: FormValue) {
    setValues((v) => ({ ...v, [name]: value })); markEdited({ [name]: value })
  }

  // Every FRESH barlist (generate, reopen a saved job, open an order) hands the
  // screen to the workspace: the form has done its job, so it folds away and
  // the drawing and the barlist take the space. Deliberately not called when a
  // review edit rewrites the rows in place — folding the panel under someone
  // who is mid-edit is exactly the surprise we're avoiding.
  function showResult(res: GenerateResult) {
    draftMeta.current.approvedFp = null
    setResultNonce(n => n + 1)
    reviewDraft.current = false
    setResult(res)
    setEdited(false)
    setApproval(null)
    setInputsOpen(false)
    // Selection is an index into the OLD bars. Carrying it over pins a tag on
    // whatever bar happens to land at that position in the new barlist.
    setTagPinned(null)
    setTagHover(null)
  }

  // ── Drawing / barlist divider ────────────────────────────────────────────
  // Fraction of the workspace given to the drawing. Dragged with the pointer,
  // nudged with the arrow keys, remembered for the session.
  function moveSplit(fraction: number) {
    setSplit(() => {
      const next = clampSplit(fraction)
      writeSplit(next, sessionStorage)
      return next
    })
  }

  function onGutterDown(e: React.PointerEvent<HTMLDivElement>) {
    e.preventDefault()
    dragging.current = true
    e.currentTarget.setPointerCapture(e.pointerId)
  }

  function onGutterMove(e: React.PointerEvent<HTMLDivElement>) {
    if (!dragging.current || !splitRef.current) return
    const rect = splitRef.current.getBoundingClientRect()
    if (rect.width <= 0) return
    moveSplit((e.clientX - rect.left) / rect.width)
  }

  function onGutterUp(e: React.PointerEvent<HTMLDivElement>) {
    if (!dragging.current) return
    dragging.current = false
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId)
    }
  }

  function onGutterKey(e: React.KeyboardEvent<HTMLDivElement>) {
    if (e.key === 'ArrowLeft') { e.preventDefault(); moveSplit(split - SPLIT_STEP) }
    else if (e.key === 'ArrowRight') { e.preventDefault(); moveSplit(split + SPLIT_STEP) }
  }

  async function onGenerate() {
    if (!selected || openingJob) return
    if (calloutPending.length > 0) return
    // A Takeoff card's missing required values: a blank here would run as the
    // template default (e.g. a 5'-0" hole), so Generate waits for them.
    const card = takeoffCardBlanks.current
    if (card && card.template === selected) {
      const blank = card.fields.filter((f) => String(values[f] ?? '').trim() === '')
      if (blank.length) {
        setError(`Fill in ${blank.map(fieldLabel).join(', ')} first: Takeoff could not read ${blank.length === 1 ? 'it' : 'them'} from the drawing.`)
        return
      }
      takeoffCardBlanks.current = null
    }
    if (approval && !window.confirm(
      'This structure has a reviewed barlist' + (approval.at ? ` (approved ${approval.at.slice(0, 16).replace('T', ' ')})` : '') + '.\n\n'
      + 'Generate creates a NEW engine result. Your reviewed rows will not be carried over; '
      + 'the earlier approval stays in the review history.\n\nGenerate anyway?')) return
    if (!approval && reviewPending && !window.confirm(
      'This barlist has review corrections that are not approved yet.\n\n'
      + 'Generate creates a NEW engine result and the corrections will not be carried over.\n\nGenerate anyway?')) return
    const identity = classicRequest.current
    setLoading(true)
    setResult(null)
    setEdited(false)
    setError(null)
    try {
      const res = await generateBarlist(selected, values)
      if (identity !== classicRequest.current) return
      // Remember the inputs behind the barlist we're replacing, so Ray can
      // explain what this edit changed and why. Only meaningful within one
      // template — a different structure has nothing to compare against.
      setPrevInputs(lastGenInputs.current)
      lastGenInputs.current = { ...values }
      showResult(res)
      autoSave(selected, values, jobInfo(), res)
      // The detailer finished a cage Takeoff withheld: bank what they typed, once.
      // Best-effort; a failed write never touches the barlist on screen.
      const from = takeoffCardSource.current
      if (from && from.template === selected) {
        takeoffCardSource.current = null
        const typed: Record<string, string> = {}
        for (const [k, v] of Object.entries(values)) typed[k] = String(v ?? '')
        void recordCageCompletion(from.src, typed,
          job.detailer || profile.detailer_name || profile.business_name || 'user').catch(() => {})
      }
    } catch (e) {
      if (identity !== classicRequest.current) return
      setError((e as Error).message)
      setResult(null)
      // Nothing to detail — put the form back so the inputs can be fixed.
      setInputsOpen(true)
    } finally {
      if (identity === classicRequest.current) setLoading(false)
    }
  }

  async function onExport(format: ExportFormat, flavor?: DxfFlavor) {
    if (!selected) return
    if (exportBlocked) { setError(`Export is unavailable: ${activeCheck?.message ?? ''}`); return }
    setExporting(format)
    setError(null)
    try {
      const jobInfo: Record<string, string> = {
        Project: job.project,
        Unit: job.unit ?? '',
        'Job #': job.jobNo,
        Detailer: job.detailer,
      }
      // Edited barlist: send the on-screen rows so the export matches what
      // the user sees, stamped with who edited it.
      const editedPayload = result
        ? {
            bars: result.bars,
            sourceRunId: result.source_run_id,
            sourceInputRevision: result.source_input_revision,
            editedBy: edited ? (job.detailer || profile.detailer_name || profile.business_name || 'user') : '',
          }
        : undefined
      await downloadExport(format, selected, values, jobInfo, flavor, editedPayload)
    } catch (e) {
      setError(`Export failed: ${(e as Error).message}`)
    } finally {
      setExporting(null)
    }
  }

  const jobInfo = (): Record<string, string> => ({
    Project: job.project, Unit: job.unit ?? '', 'Job #': job.jobNo, Detailer: job.detailer,
  })

  // Autosave: every successful Generate lands in Saved Jobs — no button.
  // The backend upserts on (template, project, job #), so iterating on the
  // same job updates one entry instead of stacking duplicates. Best-effort:
  // a failed save never interrupts the barlist the user is looking at.
  function autoSave(template: string, inputs: FormState, ji: Record<string, string>, res: GenerateResult) {
    const identity = classicRequest.current
    setInstanceChoice(null)
    saveRun(template, inputs, ji, {
      mark_count: res.mark_count,
      total_bars: res.total_bars,
      total_weight_lb: res.total_weight_lb,
    }, res.source_run_id, draftMeta.current.runId)
      .then((id) => {
        if (typeof id === 'number') {
          setRecentTouches(touchRecent(meId, id))
          if (identity === classicRequest.current) {
            setCurrentRunId(id)
            draftMeta.current = { ...draftMeta.current, runId: id, baseSavedAt: null,
              baseline: { template, values: inputs, project: ji.Project ?? '', jobNo: ji['Job #'] ?? '',
                unit: ji.Unit ?? '' } }
            setDraftTick(t => t + 1)
          }
        }
        return listHistory().then((entries) => {
          setHistoryEntries(entries)
          const saved = entries.find(e => e.id === id)
          if (saved && draftMeta.current.runId === id) draftMeta.current.baseSavedAt = saved.created_at
        }).catch(() => {})
      })
      .catch((e) => {
        // The one save failure worth interrupting for: this job holds several
        // instances of the structure and the server will not guess which one
        // this workspace is. Nothing was written.
        if (e instanceof ApiError && e.status === 409 && identity === classicRequest.current) {
          setInstanceChoice({ template, inputs, ji, res })
        }
      })
  }

  // "Save as a new instance" from the instance chooser: add an instance to
  // the job explicitly, holding what is on screen. One request creates and
  // fills the instance atomically, so a failure leaves no empty structure.
  async function saveAsNewInstance(fromRunId: number) {
    const pending = instanceChoice
    if (!pending) return
    setInstanceBusy(true)
    try {
      const newId = await saveRun(pending.template, pending.inputs, pending.ji, {
        mark_count: pending.res.mark_count, total_bars: pending.res.total_bars,
        total_weight_lb: pending.res.total_weight_lb,
      }, pending.res.source_run_id, null, fromRunId)
      setInstanceChoice(null)
      setRecentTouches(touchRecent(meId, newId))
      setCurrentRunId(newId)
      draftMeta.current = { ...draftMeta.current, runId: newId, baseSavedAt: null,
        baseline: { template: pending.template, values: pending.inputs,
          project: pending.ji.Project ?? '', jobNo: pending.ji['Job #'] ?? '', unit: pending.ji.Unit ?? '' } }
      setDraftTick(t => t + 1)
      listHistory().then(setHistoryEntries).catch(() => {})
    } catch (e) {
      setError(`Could not save as a new instance: ${(e as Error).message}`)
    } finally {
      setInstanceBusy(false)
    }
  }

  async function openHistory() {
    try {
      setHistoryEntries(await listHistory())
      if (!isPhone) pushPanelRoute('history')
      setShowHistory(true)
    } catch (e) {
      setError(`Could not load history: ${(e as Error).message}`)
    }
  }
  // Opening a saved Standards job from the clock or the History page: Standards
  // comes to the front and whatever page was over it is left in the same step.
  function openSavedJob(id: number) {
    if (mode !== 'classic' || showFrontDesk || showFreestyle || (showHistory && !isPhone)) changeMode('classic')
    onOpenRun(id)
  }

  async function onOpenRun(id: number) {
    // Invalidate at selection time, before even the history request completes.
    const identity = ++classicRequest.current
    const current = () => identity === classicRequest.current
    // Load the saved job BEFORE touching the workspace: a deleted or failing
    // job leaves what is on screen exactly as it was.
    setOpeningJob(true)
    setError(null)
    setInstanceChoice(null)
    let run: Awaited<ReturnType<typeof loadHistory>>
    let pick: string
    let loadedSchema: Awaited<ReturnType<typeof fetchTemplateSchema>>
    try {
      run = await loadHistory(id)
      if (!current()) return
      pick = variantNameFor(run.template, run.inputs)
      loadedSchema = await fetchTemplateSchema(pick)
      if (!current()) return
    } catch (e) {
      if (!current()) return
      setOpeningJob(false)
      setLoading(false)
      if (e instanceof ApiError && e.status === 404) {
        setRecentTouches(forgetRecent(meId, id))
        if (currentRunId === id) setCurrentRunId(null)
        listHistory().then(setHistoryEntries).catch(() => {})
        setError('That saved job was deleted or is no longer available.')
      } else {
        setError(`Could not open job: ${(e as Error).message}`)
      }
      return
    }
    if (persistRef.current() === 'failed' && !window.confirm(
      'Your unsaved changes here could not be kept as a draft (browser storage problem).\n\nOpen the other job anyway and lose them?')) {
      setOpeningJob(false)
      return
    }
    setRecentTouches(touchRecent(meId, id))
    setCurrentRunId(id)
    draftMeta.current = { ...freshDraftMeta(), runId: id,
      baseSavedAt: historyEntries.find(e => e.id === id)?.created_at ?? null,
      baseline: { template: pick, values: run.inputs, project: run.job_info.Project || '', jobNo: run.job_info['Job #'] || '',
        unit: run.job_info.Unit || '' } }
    reviewDraftState.current = null
    setDraftCheck(null)
    setReviewSeed(null)
    refreshDrafts()
    setSelector(undefined)
    pendingRestore.current = null
    restoredSchema.current = null
    setOpeningJob(true)
    setReviewSaving(false)
    setLoading(false)
    setResult(null)
    setViews([])
    setViewIdx(0)
    setSchema(null)
    loadValues({})
    setJob({ detailer: '', project: '', jobNo: '', unit: '' })
    setReviewing(false)
    setReviewId(null)
    setReviewNotice('')
    setApproval(null)
    reviewDraft.current = false
    setEdited(false)
    setTagPinned(null)
    setTagHover(null)
    setInputsOpen(true)
    setError(null)
    lastGenInputs.current = null
    setPrevInputs(null)
    setRaySeed(null)
    setStdTable(null)
    setShowTable(false)
    setPickedSel(null)
    try {
      const seed = variantSeed(pick)
      if (pick !== selected) {
        restoredSchema.current = pick
        suppressAutoOpen.current = true
      }
      setSelected(pick)
      setSchema(seed
        ? { ...loadedSchema, inputs: loadedSchema.inputs.filter(f => !(f.name in seed)) }
        : loadedSchema)
      loadValues(run.inputs)
      setJob({ detailer: run.job_info.Detailer || '', project: run.job_info.Project || '',
        jobNo: run.job_info['Job #'] || '', unit: run.job_info.Unit || '' })
      setShowHistory(false)
      setOpeningJob(false)
      const res = await generateBarlist(run.template, run.inputs)
      if (!current()) return
      showResult(res)
      // Restore the detailer-approved rows, but only when they still belong to
      // this structure's engine run, inputs and engine (checked server-side).
      // Anything else shows the engine result and says why, never silently.
      const ap = run.approved
      if (ap?.status === 'current' && ap.rows && ap.source_run_id) {
        setResult({ ...res, bars: ap.rows, source_run_id: ap.source_run_id,
          source_input_revision: ap.source_input_revision })
        setEdited(true)
        setApproval({ at: ap.approved_at, by: ap.approved_by })
        if (ap.review_id) setReviewId(ap.review_id)
        setReviewNotice(`Reviewed barlist restored${ap.approved_at ? ` (approved ${ap.approved_at.slice(0, 16).replace('T', ' ')}${ap.approved_by ? ` by ${ap.approved_by}` : ''})` : ''}.`)
      } else if (ap) {
        setReviewNotice(APPROVAL_NOT_RESTORED[ap.status] ?? APPROVAL_NOT_RESTORED.missing)
      }
    } catch (e) {
      if (current()) setError(`Could not open job: ${(e as Error).message}`)
    } finally {
      if (current()) setOpeningJob(false)
    }
  }

  async function onDeleteRun(id: number) {
    try {
      await deleteHistory(id)
      setRecentTouches(forgetRecent(meId, id))
      if (currentRunId === id) setCurrentRunId(null)
      setHistoryEntries(await listHistory())
    } catch (e) {
      setError(`Could not delete: ${(e as Error).message}`)
    }
  }

  // ── Orders inbox (contractor submissions from the public order link) ──────

  function refreshOrders() {
    listOrders()
      .then(({ orders, newCount }) => { setOrderEntries(orders); setNewOrders(newCount) })
      .catch(() => {})
  }

  function openOrders() {
    refreshOrders()
    if (orderLinks.length === 0) fetchOrderLinks().then(setOrderLinks).catch(() => {})
    setShowOrders(true)
  }

  async function onCreateOrderLink(label: string) {
    try {
      setOrderLinks(await createOrderLink(label))
    } catch (e) {
      setError(`Could not create the link: ${(e as Error).message}`)
    }
  }

  async function onDeleteOrderLink(link: OrderLink) {
    try {
      await deleteOrderLink(link.id)
      setOrderLinks(await fetchOrderLinks())
    } catch (e) {
      setError(`Could not delete the link: ${(e as Error).message}`)
    }
  }

  // Order attachment → CnstructPRO extraction: fetch the PDF, start a PRO job,
  // and land on the PRO screen with that job adopted.
  async function onSendToPro(orderId: number, file: OrderFileMeta) {
    try {
      if (!(await proHealthOk())) {
        setProAvailable(false)
        setError('The Takeoff backend is not reachable right now.')
        return
      }
      const blob = await fetchOrderFileBlob(orderId, file.id)
      const job = await uploadProJob(new File([blob], file.filename, { type: 'application/pdf' }))
      setProSeedJobId(job.job_id)
      setShowOrders(false)
      changeMode('pro')
    } catch (e) {
      setError(`Could not send to Takeoff: ${(e as Error).message}`)
    }
  }

  // A cage Takeoff refused, opened in Classic with what was read. Missing
  // required values are set blank (never the template default) and named in
  // the notice; nothing is generated here.
  function onOpenTakeoffCard(card: ProTemplateCard, name: string, source?: TakeoffCardSource) {
    setTakeoffDrawing(source?.page
      ? { src: proPageImageUrl(source.jobId, source.page), name, page: source.page } : null)
    takeoffCardSource.current = source?.cage
      ? { template: card.template, src: { jobId: source.jobId, pageNumber: source.page, ...source.cage } }
      : null
    const inputs: FormState = {}
    for (const [k, f] of Object.entries(card.fields)) inputs[k] = f.value == null ? '' : String(f.value)
    for (const k of card.missing_required) inputs[k] = ''
    if (!inputs.description) inputs.description = name
    takeoffCardBlanks.current = card.missing_required.length || card.conflicts.length
      ? { template: card.template, fields: [...card.missing_required, ...card.conflicts] } : null
    const restoredJob: Job = { ...job }
    const fill = card.missing_required.map(fieldLabel)
    const conflict = card.conflicts.map(fieldLabel)
    setReviewNotice(`Filled from Takeoff (${name}): read values only, nothing generated yet.`
      + (fill.length ? ` Fill in: ${fill.join(', ')}.` : '')
      + (conflict.length ? ` The drawing disagrees on: ${conflict.join(', ')}.` : ''))
    changeMode('classic')
    if (card.template === selected && schema) {
      loadValues({ ...seedFormValues(schema.inputs), ...inputs })
      setJob(restoredJob)
      setResult(null)
      setError(null)
    } else {
      pendingRestore.current = { template: card.template, inputs, job: restoredJob, noGenerate: true }
      suppressAutoOpen.current = true
      setSelected(card.template)
    }
  }

  // Open an order into the generator: restore its inputs, seed the job header
  // from the order, and regenerate — same restore path as a saved job.
  async function onOpenOrder(id: number) {
    try {
      const order = await loadOrder(id)
      // Best-effort read receipt; the inbox badge only counts 'new'.
      if (order.status === 'new') {
        setOrderStatus(id, 'opened').then(refreshOrders).catch(() => {})
      }
      const restoredJob: Job = { detailer: job.detailer, project: order.project || '', jobNo: '', unit: '' }
      setShowOrders(false)
      // The panel can be opened from PRO / Cut Plan; an order always opens
      // into the generator.
      if (mode !== 'classic') changeMode('classic')
      if (order.template === selected && schema) {
        loadValues(order.inputs)
        setJob(restoredJob)
        setError(null)
        const res = await generateBarlist(order.template, order.inputs)
        showResult(res)
      } else {
        const pick = variantNameFor(order.template, order.inputs)
        pendingRestore.current = { template: pick, inputs: order.inputs, job: restoredJob }
        suppressAutoOpen.current = true
        setSelected(pick)
      }
    } catch (e) {
      setError(`Could not open the order: ${(e as Error).message}`)
    }
  }

  async function onMarkOrderQuoted(id: number) {
    try {
      await setOrderStatus(id, 'quoted')
      refreshOrders()
    } catch (e) {
      setError(`Could not update the order: ${(e as Error).message}`)
    }
  }

  async function onMarkOrderDone(id: number) {
    try {
      await setOrderStatus(id, 'done')
      refreshOrders()
    } catch (e) {
      setError(`Could not update the order: ${(e as Error).message}`)
    }
  }

  async function onDeleteOrder(id: number) {
    try {
      await deleteOrder(id)
      refreshOrders()
    } catch (e) {
      setError(`Could not delete: ${(e as Error).message}`)
    }
  }

  // Persist the Review & Correct session. One session per engine run: the key
  // is the immutable source_run_id, so Save, Export reviewed CSV and Done (and
  // a re-save after a refresh) all upsert the SAME stored review — the one
  // Weekly Review reads — instead of creating copies. Resolves true once stored.
  async function onSaveReview(rows: ReviewRowIn[], overallNote: string): Promise<boolean> {
    if (!result) return false
    const identity = classicRequest.current
    setReviewSaving(true)
    setError(null)
    try {
      const id = await saveReview({
        id: reviewId,
        session_key: result.source_run_id ? `classic:${result.source_run_id}` : '',
        source_run_id: result.source_run_id ?? '',
        source: 'classic',
        template: selected,
        job_info: jobInfo(),
        inputs: values,
        overall_note: overallNote,
        row_count: result.bars.length,
        rows,
      })
      if (identity === classicRequest.current) setReviewId(id)
      return true
    } catch (e) {
      if (identity === classicRequest.current) setError(`Changes couldn’t be saved. Try again. (${(e as Error).message})`)
      return false
    } finally {
      if (identity === classicRequest.current) setReviewSaving(false)
    }
  }

  // Leaving review: fold the corrections back into the on-screen barlist so
  // Done shows the edits instead of the engine's original rows. bars is null
  // when nothing was changed, in which case we leave the result untouched
  // (avoids a needless nonce bump / Ray reset).
  //
  // Done with no edits approves the barlist as generated (owner 2026-11-21):
  // a structure that was right the first time can go into a job PDF like an
  // edited one. The engine rows are approved against their own run; the
  // server's gates (stale runs, unknown type 17 form) apply exactly as for an edit.
  function onDoneReview(bars: Bar[] | null) {
    if (!bars && !exportBlocked && !approval && result?.bars?.length) {
      approveReviewed(result.bars, false)
      setReviewing(false)
      return
    }
    if (bars && exportBlocked) {
      setResult((res) => (res ? { ...res, bars } : res))
      setEdited(true)
      setReviewNotice(`Your reviewed rows are on screen and kept in the draft, but approval is unavailable: ${activeCheck?.message ?? ''}`)
      setReviewing(false)
      return
    }
    if (bars) {
      setResult((res) => (res ? { ...res, bars } : res))
      setEdited(true)
      approveReviewed(bars, true)
    }
    setReviewing(false)
  }

  /** Persist the approved rows with the saved structure, bound to the engine
   *  run they were reviewed against. The engine result itself is never
   *  overwritten. `edited` false = approved as generated. */
  function approveReviewed(bars: Bar[], edited: boolean) {
    {
      const res = result
      if (res?.source_run_id) {
        const identity = classicRequest.current
        approveRun({
          template: selected, inputs: values, jobInfo: jobInfo(), bars,
          sourceRunId: res.source_run_id, sourceInputRevision: res.source_input_revision,
          reviewId, approvedBy: job.detailer || profile.detailer_name || '',
          summary: { mark_count: res.mark_count, total_bars: res.total_bars, total_weight_lb: res.total_weight_lb },
          runId: draftMeta.current.runId,
        })
          .then(() => {
            if (identity !== classicRequest.current) return
            draftMeta.current.approvedFp = reviewDraftState.current?.fingerprint ?? null
            setApproval({ at: new Date().toISOString(), by: job.detailer || profile.detailer_name || null })
            setReviewNotice(n => (n.startsWith('Restored draft') ? '' : n))
            listHistory().then(setHistoryEntries).catch(() => {})
          })
          .catch((e) => {
            if (identity === classicRequest.current) {
              setReviewNotice(edited
                ? `Your reviewed rows are on screen but could not be saved with the job: ${(e as Error).message}`
                : `This barlist could not be approved as generated: ${(e as Error).message}`)
            }
          })
      }
    }
  }

  // A human-edited CSV uses the same source-bound export path as every format.
  async function onExportReviewed(bars: Bar[]) {
    if (exportBlocked) { setError(`Export is unavailable: ${activeCheck?.message ?? ''}`); return }
    setReviewExporting(true)
    setError(null)
    try {
      if (!result) throw new Error('Regenerate and review this barlist first.')
      await downloadExport('csv', selected, values, jobInfo(), undefined, {
        bars, editedBy: job.detailer || 'user',
        sourceRunId: result.source_run_id,
        sourceInputRevision: result.source_input_revision,
      })
    } catch (e) {
      setError(`Reviewed export failed: ${(e as Error).message}`)
    } finally {
      setReviewExporting(false)
    }
  }

  async function openReviews() {
    try {
      setReviewEntries(await listReviews())
      setShowReviews(true)
    } catch (e) {
      setError(`Could not load the correction log: ${(e as Error).message}`)
    }
  }

  async function onDeleteReview(id: number) {
    try {
      await deleteReview(id)
      setReviewEntries(await listReviews())
      if (id === reviewId) setReviewId(null)
    } catch (e) {
      setError(`Could not delete: ${(e as Error).message}`)
    }
  }

  // Find-by-sheet matches: case-insensitive, punctuation-insensitive substring
  // over the template name, its Caltrans sheets, and detailer terms — so
  // "b31a", "B3-1A", "d89", "wing", or "junction" all land on the structure.
  const searchMatches = useMemo(() => {
    const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, '')
    const q = norm(query)
    if (!q) return []
    return tplIndex
      .map((e) => {
        const hitPlan = e.plans.find((p) => norm(p).includes(q) || q.includes(norm(p)))
        const hitTerm = e.terms.find((t) => norm(t).includes(q))
        const hitName = norm(e.name).includes(q)
        if (!hitPlan && !hitTerm && !hitName) return null
        return { entry: e, hitPlan: hitPlan ?? null }
      })
      .filter((m): m is { entry: TemplateIndexEntry; hitPlan: string | null } => m !== null)
      .slice(0, 8)
  }, [query, tplIndex])

  function pickSearchMatch(name: string) {
    setQuery('')
    const pick = variantNameFor(name, {})
    if (pick !== selected) selectClassicTemplate(pick)
  }

  // Detailing state: a generated barlist is the readiness signal, so the layout
  // can never disagree with what is on screen.
  // ── Draft recovery controller (Phase 1E) ──────────────────────────────────
  const jobRef = useRef(job)
  jobRef.current = job
  const resultRef = useRef(result)
  resultRef.current = result
  const activeCheck = draftCheck && draftCheck.forResult === result ? draftCheck : null
  const exportBlocked = !!activeCheck && activeCheck.state !== 'valid'
  const rds = reviewDraftState.current
  const reviewChanges = !!rds && rds.changeCount > 0 && rds.fingerprint !== draftMeta.current.approvedFp
  // Unsaved review corrections: changed rows not yet approved with the job.
  const reviewPending = !!result && (reviewChanges || (edited && !approval))
  const baseline = draftMeta.current.baseline
  const inputsDirty = !!baseline && inputsFingerprint(selected, values, job.project, job.jobNo, job.unit)
    !== inputsFingerprint(baseline.template, baseline.values, baseline.project, baseline.jobNo, baseline.unit)
  const needsDraft = !!draftUser && !!selected && !!schema && (inputsDirty || reviewPending)

  function persistDraft(): 'ok' | 'none' | 'failed' {
    if (!draftUser || !draftsReady.current || restoringDraft.current) return 'none'
    const meta = draftMeta.current
    const ownKey = (key: string) => storageKeyFor(draftUser, key, draftTab.current)
    const dropOwn = (key: string) => {
      const sk = ownKey(key)
      const rev = draftRevs.current.get(sk)
      if (rev !== undefined && deleteDraft(sk, draftUser, rev)) draftRevs.current.delete(sk)
    }
    if (!needsDraft) {
      // Everything on screen is saved on the server (or nothing was changed).
      if (meta.key) { dropOwn(meta.key); meta.key = null; refreshDrafts() }
      return 'none'
    }
    const key = meta.runId != null ? `run-${meta.runId}` : meta.key?.startsWith('new-') ? meta.key : newWorkspaceKey()
    const now = Date.now()
    const record = {
      v: DRAFT_VERSION, user: draftUser, key, tab: draftTab.current,
      createdAt: meta.createdAt ?? now, updatedAt: now,
      baseRunId: meta.runId, baseSavedAt: meta.baseSavedAt, baseline: meta.baseline,
      template: selected, values, job,
      // The barlist and its engine-run identity; the engine log is not kept.
      result: result ? { ...result, log: [] } : null,
      edited, reviewId, reviewing,
      review: rds && rds.changeCount > 0 ? rds : null,
    }
    let written = writeDraft(record, draftRevs.current.get(ownKey(key)))
    if (!written.ok && written.reason === 'conflict') {
      // Another window (a duplicated tab) wrote this draft: keep both.
      draftTab.current = forkTabId()
      heartbeat(draftUser, draftTab.current)
      written = writeDraft({ ...record, tab: draftTab.current }, undefined)
      if (written.ok) setDraftWarning('This draft was also changed in another window. Your changes in this window were kept as a separate draft.')
    }
    if (!written.ok) {
      setDraftWarning(`Unsaved work here is not protected: ${written.message}`)
      return 'failed'
    }
    draftRevs.current.set(written.storageKey, written.rev)
    if (meta.key && meta.key !== key) dropOwn(meta.key)
    meta.key = key
    meta.createdAt = meta.createdAt ?? now
    setDraftWarning(w => (w?.startsWith('Unsaved work here is not protected') ? null : w))
    refreshDrafts()
    return 'ok'
  }
  persistRef.current = persistDraft

  function refreshDrafts() {
    if (!draftUser) return
    const mine = new Set<string>()
    if (draftMeta.current.key) mine.add(storageKeyFor(draftUser, draftMeta.current.key, draftTab.current))
    for (const ws of classicWorkspaces.current.values()) {
      if (ws.draftMeta.key) mine.add(storageKeyFor(draftUser, ws.draftMeta.key, draftTab.current))
    }
    let otherTabs = 0
    const list = listDrafts(draftUser).filter((s) => {
      if (mine.has(s.storageKey)) return false
      if (s.draft && s.draft.tab !== draftTab.current && isTabLive(draftUser, s.draft.tab)) { otherTabs++; return false }
      return true
    })
    setDrafts(list)
    setDraftOtherTabs(otherTabs)
  }

  const refreshRef = useRef(refreshDrafts)
  useEffect(() => { refreshRef.current = refreshDrafts })
  // Autosave (debounced), flush on hide/close, tab heartbeat, other tabs' writes.
  useEffect(() => {
    if (!draftUser) return
    const t = setTimeout(() => persistRef.current(), 800)
    return () => clearTimeout(t)
  }, [draftUser, selected, schema, values, job, result, edited, approval, reviewing, reviewId, draftTick])
  useEffect(() => {
    if (!draftUser) return
    heartbeat(draftUser, draftTab.current)
    draftsReady.current = true
    refreshRef.current()
    const beat = setInterval(() => { heartbeat(draftUser, draftTab.current); refreshRef.current() }, 5000)
    const flush = () => { persistRef.current() }
    const onHide = () => { if (document.visibilityState === 'hidden') flush() }
    const onPageHide = () => { flush(); releaseTab(draftUser, draftTab.current) }
    const onStorage = (e: StorageEvent) => { if (!e.key || e.key.startsWith('cnstruct.draft')) refreshRef.current() }
    window.addEventListener('pagehide', onPageHide)
    document.addEventListener('visibilitychange', onHide)
    window.addEventListener('storage', onStorage)
    return () => {
      clearInterval(beat)
      window.removeEventListener('pagehide', onPageHide)
      document.removeEventListener('visibilitychange', onHide)
      window.removeEventListener('storage', onStorage)
    }
  }, [draftUser])
  // Leaving the page with review corrections that are not approved yet.
  useEffect(() => {
    if (!reviewPending) return
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = '' }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [reviewPending])

  const currentJobDraft = currentRunId != null
    ? drafts.find(d => d.draft?.key === `run-${currentRunId}`)?.storageKey ?? null : null
  const bannerDrafts = drafts
  // Unfinished work is not asked about on open: it waits at the top of Saved
  // Jobs, where opening one closes the list and restores it.
  const unfinishedWork = draftUser && (bannerDrafts.length > 0 || draftOtherTabs > 0) ? (
    <DraftBanner part="drafts" drafts={bannerDrafts} currentJobDraft={currentJobDraft} otherTabCount={draftOtherTabs}
      warning={null} onDismissWarning={() => {}} check={null} onRetryCheck={() => {}}
      onRestore={(d) => {
        // Unfinished work is Standards work: bring Standards up, leaving the History page.
        if (showHistory && !isPhone) changeMode('classic'); else setShowHistory(false)
        void restoreDraft(d)
      }} onDownload={downloadDraft} onDiscard={discardDraft} />
  ) : null
  // This job's unsaved work outside the visible workspace, for the job panel
  // and the workspace bar: background workspaces of this tab, then drafts kept
  // in this browser. Read at render; the map is a ref but every switch renders.
  const jobUnsaved = unsavedForJob({ project: job.project, jobNo: job.jobNo },
    Array.from(classicWorkspaces.current, ([name, ws]) => ({
      name, job: ws.job, draftKey: ws.draftMeta.key, runId: ws.draftMeta.runId, hasResult: !!ws.result,
    })).filter(w => w.name !== selected),
    bannerDrafts)
  const jobUnsavedWork: UnsavedWork[] = jobUnsaved.map(u => ({
    key: u.key, label: u.label, detail: u.detail, kind: u.kind,
    onResume: () => { if (u.workspace) selectClassicTemplate(u.workspace); else if (u.stored) void restoreDraft(u.stored) },
    onDiscard: u.stored ? () => discardDraft(u.stored!) : undefined,
  }))

  async function validateRestored(res: GenerateResult) {
    const invalid = (why: string) => ({ forResult: res, state: 'invalid' as const,
      message: `Restored draft kept for inspection: ${why}. Approval and export are off. Download the draft, or generate a fresh barlist and re-apply the corrections.` })
    if (!res.source_run_id) { setDraftCheck(invalid('it has no engine-run identity')); return }
    setDraftCheck({ forResult: res, state: 'checking',
      message: 'Checking the restored barlist against its engine run. Approval and export are off until this finishes.' })
    try {
      const source = await getClassicEvidence(res.source_run_id)
      let why = ''
      if (source.source_input_revision !== res.source_input_revision) why = 'its inputs no longer match the engine run'
      else {
        const fresh = await generateBarlist(source.template, source.inputs)
        if (fresh.engine_version !== source.engine_version) why = 'the calculation engine changed after this barlist was generated'
      }
      setDraftCheck(c => (c && c.forResult !== res) ? c
        : why ? invalid(why) : { forResult: res, state: 'valid', message: '' })
    } catch (e) {
      const gone = e instanceof ApiError && e.status === 404
      setDraftCheck(c => (c && c.forResult !== res) ? c
        : gone ? invalid('its engine run no longer exists')
        : { forResult: res, state: 'unverified',
            message: `The restored barlist could not be checked (${(e as Error).message}). Approval and export stay off until it is checked.` })
    }
  }

  async function restoreDraft(s: StoredDraft) {
    const d = s.draft
    if (!d || !draftUser) return
    if (d.tab !== draftTab.current && isTabLive(draftUser, d.tab)) {
      setDraftWarning('That draft is open in another tab. Finish or close it there first.')
      return
    }
    if (needsDraft) {
      const kept = persistRef.current()
      if (!window.confirm(kept === 'failed'
        ? 'Your current unsaved work could NOT be kept as a draft (browser storage problem).\n\nReplace it with the selected draft anyway?'
        : 'Replace the current workspace with this draft?\n\nYour current unsaved work stays saved as a separate draft.')) return
    }
    const identity = ++classicRequest.current
    restoringDraft.current = true
    let loaded: TemplateSchema
    try {
      loaded = await fetchTemplateSchema(d.template)
    } catch (e) {
      if (identity === classicRequest.current) {
        setDraftWarning(`This draft can't be opened: its structure "${d.template}" is not available (${(e as Error).message}). Download it to keep its information.`)
      }
      restoringDraft.current = false
      return
    }
    if (identity !== classicRequest.current) { restoringDraft.current = false; return }
    // Adopt the draft into this tab (copy first, then remove the original).
    let storageKey = s.storageKey
    let rev = d.rev
    if (d.tab !== draftTab.current) {
      const copy = writeDraft({ ...d, tab: draftTab.current }, undefined)
      if (!copy.ok) {
        setDraftWarning(`This draft can't be opened here: ${copy.message}`)
        restoringDraft.current = false
        return
      }
      deleteDraft(s.storageKey, draftUser, d.rev)
      storageKey = copy.storageKey
      rev = copy.rev
    }
    draftRevs.current.set(storageKey, rev)
    setSelector(undefined)
    pendingRestore.current = null
    setOpeningJob(false); setReviewSaving(false); setLoading(false); setError(null); setReviewNotice('')
    setTagPinned(null); setTagHover(null); setViews([]); setViewIdx(0)
    lastGenInputs.current = null; setPrevInputs(null); setRaySeed(null)
    setStdTable(null); setShowTable(false); setPickedSel(null)
    const seed = variantSeed(d.template)
    if (d.template !== selected) {
      restoredSchema.current = d.template
      suppressAutoOpen.current = true
    }
    setSelected(d.template)
    setSchema(seed ? { ...loaded, inputs: loaded.inputs.filter(f => !(f.name in seed)) } : loaded)
    loadValues(d.values)
    setJob(d.job)
    draftMeta.current = { key: d.key, runId: d.baseRunId, baseSavedAt: d.baseSavedAt, baseline: d.baseline,
      approvedFp: null, createdAt: d.createdAt }
    reviewDraftState.current = d.review
    setCurrentRunId(d.baseRunId)
    setApproval(null)
    reviewDraft.current = !!d.review
    if (d.result) {
      const res = d.result
      // Keep the restored review mode and review id (the nonce effect would reset them).
      skipRestoredReview.current = true
      setResultNonce(n => n + 1)
      setResult(res)
      setEdited(d.edited)
      setInputsOpen(false)
      setReviewId(d.reviewId)
      setReviewing(d.reviewing)
      setReviewSeed(d.review ? { forResult: res, draft: d.review } : null)
      validateRestored(res)
    } else {
      setResult(null); setEdited(false); setInputsOpen(true); setReviewing(false)
      setReviewId(d.reviewId); setReviewSeed(null); setDraftCheck(null)
    }
    if (d.baseRunId != null) {
      const saved = historyEntries.find(e => e.id === d.baseRunId)
      if (!saved) setReviewNotice('Restored draft. Its saved job is no longer in your saved jobs; nothing has been saved yet.')
      else if (d.baseSavedAt && saved.created_at !== d.baseSavedAt) {
        setReviewNotice(`Restored draft. The saved job was saved again (${saved.created_at}) after this draft began; nothing has been saved over it yet.`)
      } else setReviewNotice('Restored draft. Nothing has been saved yet.')
    } else setReviewNotice('Restored draft. Nothing has been saved yet.')
    restoringDraft.current = false
    refreshDrafts()
  }

  function discardDraft(s: StoredDraft) {
    if (!draftUser) return
    if (s.draft && s.draft.tab !== draftTab.current && isTabLive(draftUser, s.draft.tab)) {
      setDraftWarning('That draft is open in another tab.')
      return
    }
    if (!deleteDraft(s.storageKey, draftUser, s.draft?.rev)) setDraftWarning('The draft changed in another window and was not discarded.')
    refreshDrafts()
  }

  function downloadDraft(s: StoredDraft) {
    const { filename, body } = draftDownload(s)
    const url = URL.createObjectURL(new Blob([body], { type: 'application/json' }))
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  const detailing = isDetailing(result)

  // The Caltrans sheets this structure is detailed from. The search index
  // already carries them per template; a variant entry (G1, G5 ...) falls
  // back to its base. Templates with no sheet show nothing rather than a
  // made-up reference.
  const planEntry = selected
    ? tplIndex.find((e) => e.name === selected)
      ?? tplIndex.find((e) => e.name === baseTemplate(selected))
    : undefined
  const planRefs = planEntry?.plans ?? []

  // What replaces the folded input form — the structure and the dimensions that
  // identify it, read straight off the template's own schema.
  const summaryChips = useMemo(
    () => (schema ? summarizeInputs(schema.inputs, values) : []),
    [schema, values],
  )

  return (
    <div className={`app mode-${mode}${isPhone ? ' is-phone' : ''}${isPhone && markSheet && tagPinned != null ? ' has-mark' : ''}`}>
      <header className="topbar" ref={topbarRef}>
        <button type="button" className="logo" onClick={() => { closeFrontDesk(); goToTemplates() }}
          aria-label="CNSTRUCT: back to the structure templates"
          title="Back to the structure templates"><HomeIcon />CNSTRUCT</button>
        {/* Who sees which tool is decided in lib/toolLaunchers.ts. */}
        {/* Picking a tool leaves Front Desk: it sits under this bar like a tab. */}
        <ModeSwitch mode={mode} onChange={changeMode}
          launchers={toolLaunchers({ isAdmin, isPhone }, { frontDesk: openFrontDesk, barEntry: openBarEntry },
            { frontDesk: showFrontDesk, barEntry: showFreestyle }).map((l) => (l.id === 'front-desk' && fdGmailDown
              ? { ...l, alert: 'Gmail stopped: new emails are not coming in' } : l))} />
        {isPhone && mode === 'classic' && (
          <button type="button" className="m-jobs-btn" onClick={openHistory}
            aria-label="Jobs and history" title="Saved jobs">
            <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor"
              strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <circle cx="8" cy="8" r="6.2" />
              <path d="M8 4.6V8l2.4 1.5" />
            </svg>
            Jobs
          </button>
        )}
        {company && <span className="badge" title={company}>{company}</span>}
        {/* Bid Search sits beside Recent (owner 2026-11-15); Front Desk moved to
            the tool launcher with the other tools (2026-11-18). Icon only,
            desktop only: the phone bar stays one row and keeps them in the
            account menu. The servers enforce admin again on every call. */}
        {!isPhone && isAdmin && (
          <>
            <button type="button" className="recent-jobs-btn recent-jobs-icon" onClick={() => setShowBids(true)}
              aria-label="Bid Search" title="Bid Search: public projects that may need rebar">
              {BID_MENU_ICON}
            </button>
          </>
        )}
        {/* One job history (owner 2026-11-22): Takeoff jobs, Standards saved
            jobs and, for staff, Bar Entry barlists, behind one clock on every
            tab. Takeoff jobs still run on the server; their "ready" toasts show
            whatever tab is up. */}
        {!isPhone && (
          <RecentJobsMenu
            jobs={rankRecent(historyEntries, recentTouches)}
            currentId={mode === 'classic' && result ? currentRunId : null}
            onOpenMenu={() => { listHistory().then(setHistoryEntries).catch(() => {}) }}
            onOpenJob={openSavedJob}
            unfinished={draftUser ? bannerDrafts.length : 0}
            onAllJobs={() => { if (!showHistory) void openHistory() }}
            takeoff={proAvailable ? { state: proJobs, takeoffVisible: mode === 'pro' && !showFrontDesk && !showFreestyle && !showHistory, onOpen: openProJob } : undefined}
            barEntry={isAdmin ? { onOpen: (id) => { setFreestyleJob(id); openBarEntry() } } : undefined} />
        )}
        {!isPhone && proAvailable && <ProJobToasts state={proJobs} onOpen={openProJob} />}
        {/* Business Profile lives in the avatar menu. UserButton needs
            ClerkProvider; the dev layout preview renders <App/> without one,
            so it gets AccountMenu, a profile circle with the same items. */}
        {!IS_LAYOUT_PREVIEW ? (
          <UserButton afterSignOutUrl="/">
            <UserButton.MenuItems>
              <UserButton.Action
                label="Business Profile"
                labelIcon={PROFILE_MENU_ICON}
                onClick={() => setShowProfile(true)}
              />
              <UserButton.Action
                label={newOrders > 0 ? `Orders (${newOrders} new)` : 'Orders'}
                labelIcon={ORDERS_MENU_ICON}
                onClick={openOrders}
              />
              <UserButton.Action
                label="Correction log"
                labelIcon={CORRECTIONS_MENU_ICON}
                onClick={openReviews}
              />
              {/* Bid Search lives in the avatar menu (owner sketch 2026-11-07),
                  on phones too: the one-row phone bar has no room for it. */}
              {isAdmin && (
                <UserButton.Action
                  label="Bid Search"
                  labelIcon={BID_MENU_ICON}
                  onClick={() => setShowBids(true)}
                />
              )}
              {isAdmin && (
                <UserButton.Action
                  label={fdGmailDown ? 'Front Desk · Gmail stopped' : 'Front Desk'}
                  labelIcon={FRONTDESK_MENU_ICON}
                  onClick={openFrontDesk}
                />
              )}
              {isAdmin && (
                <UserButton.Action
                  label="Weekly review"
                  labelIcon={REVIEW_MENU_ICON}
                  onClick={() => setShowFeedback(true)}
                />
              )}
              {isAdmin && (
                <UserButton.Action
                  label="Bug list"
                  labelIcon={BUG_MENU_ICON}
                  onClick={() => setShowBugs(true)}
                />
              )}
            </UserButton.MenuItems>
          </UserButton>
        ) : (
          <AccountMenu items={[
            { label: 'Business Profile', onSelect: () => setShowProfile(true) },
            { label: newOrders > 0 ? `Orders (${newOrders} new)` : 'Orders', onSelect: openOrders },
            { label: 'Correction log', onSelect: openReviews },
            ...(isAdmin ? [{ label: 'Bid Search', onSelect: () => setShowBids(true) }] : []),
            ...(isAdmin ? [{ label: 'Front Desk', onSelect: openFrontDesk }] : []),
            ...(isAdmin ? [
              { label: 'Weekly review', onSelect: () => setShowFeedback(true) },
              { label: 'Bug list', onSelect: () => setShowBugs(true) },
            ] : []),
          ]} />
        )}
      </header>

      {proMounted && (
        <div hidden={mode !== 'pro'} style={{ display: mode === 'pro' ? 'contents' : 'none' }}>
          <CnstructPro seedJobId={proSeedJobId} seedNonce={proSeedNonce} mascot={mascot}
            active={mode === 'pro' && !showFrontDesk && !showFreestyle} onOpenCard={onOpenTakeoffCard} />
        </div>
      )}

      {cutsMounted && (
        <div className="cuts-host" hidden={mode !== 'cuts'}>
          <CutPlanner seed={pendingCutImport} onSeedConsumed={onCutImportConsumed} />
        </div>
      )}

      {mode === 'classic' && draftUser && (
        <DraftBanner part="notices" drafts={[]} otherTabCount={0}
          warning={draftWarning} onDismissWarning={() => setDraftWarning(null)}
          check={activeCheck} onRetryCheck={() => { if (result) validateRestored(result) }}
          onRestore={restoreDraft} onDownload={downloadDraft} onDiscard={discardDraft} />
      )}
      {mode === 'classic' && takeoffDrawing && (
        <TakeoffDrawingPanel {...takeoffDrawing} onClose={() => setTakeoffDrawing(null)} />
      )}
      {mode === 'classic' && reviewNotice && <div className="classic-review-invalidation" role="status">
        {reviewNotice}<button onClick={() => setReviewNotice('')} aria-label="Dismiss correction notice">Dismiss</button>
      </div>}
      {Array.from(new Set([selected, ...classicNames])).map(name => (
        <RetainedWorkspace key={name || 'initial'} current={name === selected}
          visible={name === selected && mode === 'classic'}>
          {name === selected ? <>
      {/* Preserve local form buffers, review drafts, table state and Ray's
          conversation when another workspace is visible. Inline display also
          keeps layout/mobile CSS from overriding the hidden attribute. */}
      <div className={'layout'
        + (detailing ? ' is-detailing' : '')
        + (detailing && !inputsOpen ? ' inputs-folded' : '')}>
        {/* ── Left: inputs ─────────────────────────────────────── */}
        {/* Folded, never unmounted: the form keeps its own DOM state (the
            Advanced expander, a half-typed dimension, the scroll position)
            across the fold, and generation keeps reading exactly the same
            `values` — there is no second copy of the inputs anywhere. */}
        <aside className="panel inputs">
          {/* Job first (owner sketch 2026-11-07): who the work is for, then
              which structure. Same inputs and state as before, only moved. */}
          <div className="job-section-label">Project / Job</div>
          <div className="job-row">
            <input placeholder="Project" value={job.project} aria-label="Project"
              onChange={(e) => setJob({ ...job, project: e.target.value })} />
            <input placeholder="Unit" value={job.unit ?? ''} aria-label="Unit"
              onChange={(e) => setJob({ ...job, unit: e.target.value })} />
            <input placeholder="Job #" value={job.jobNo} aria-label="Job number"
              onChange={(e) => setJob({ ...job, jobNo: e.target.value })} />
          </div>
          {selected && (result || currentRunId !== null) && (
            <button type="button" className="job-next-unit"
              title="Keeps Project and Job #, clears the Unit, the inputs and the barlist on screen. The unit you just finished stays saved."
              onClick={() => startCleanUnit('')}>
              Next unit: clean form
            </button>
          )}

          <JobWorkspace project={job.project} jobNumber={job.jobNo} template={selected}
            currentRunId={currentRunId} dirty={needsDraft} refreshKey={historyEntries}
            unsaved={jobUnsavedWork}
            onOpen={onOpenRun}
            onAddStructure={() => browseStructures({})}
            onExport={() => setJobPackage({ project: job.project, jobNumber: job.jobNo })}
            onUnits={() => setJobUnits({ project: job.project, jobNumber: job.jobNo })}
            onRemoved={(id) => {
              setRecentTouches(forgetRecent(meId, id))
              if (currentRunId === id) setCurrentRunId(null)
              listHistory().then(setHistoryEntries).catch(() => {})
            }} />

          {/* Structure: the search line is the block's label, then the
              category path and the name with its sheets on one line. */}
          <div className="tpl-search tpl-search-lead">
            <input
              className="tpl-search-input"
              type="search"
              placeholder="Find structure: D72B, B3-1, G3…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && searchMatches.length > 0) {
                  e.preventDefault()
                  pickSearchMatch(searchMatches[0].entry.name)
                } else if (e.key === 'Escape') {
                  setQuery('')
                }
              }}
              aria-label="Find structure by Caltrans sheet or unit name"
            />
            {query.trim() !== '' && (
              <div className="tpl-search-menu" role="listbox">
                {searchMatches.length === 0 && (
                  <div className="tpl-search-empty">No match. Try a sheet like D89A or a word like wingwall.</div>
                )}
                {searchMatches.map((m) => (
                  <button key={m.entry.name} className="tpl-search-item" role="option"
                          onMouseDown={(e) => { e.preventDefault(); pickSearchMatch(m.entry.name) }}>
                    <span className="tpl-search-name">{m.entry.name}</span>
                    {m.entry.plans.length > 0 && (
                      <span className="tpl-search-plans">
                        {m.entry.plans.map((p) => (
                          <span key={p} className={'tpl-plan-chip' + (p === m.hitPlan ? ' is-hit' : '')}>{p}</span>
                        ))}
                      </span>
                    )}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* The name is the block's title, its Caltrans sheets beside it.
              The selector is unchanged; only its place in the panel moved. */}
          <div className="tpl-head">
            <StructureSelector templates={templates} selected={selected} path={selector}
              onBrowse={browseStructures} onSelect={selectClassicTemplate} />
            {planRefs.length > 0 && (
              <div className="tpl-plans" title="Caltrans Standard Plan sheets this structure is detailed from">
                Caltrans {planRefs.join(', ')}
              </div>
            )}
          </div>

          {stdTable && (
            <button className="btn-stdtable" onClick={() => setShowTable(true)}>
              ▦ Select from {stdTable.title.split('—')[0].trim()} table
            </button>
          )}

          {schema && selected && baseTemplate(selected) === 'Circular Cage' && (
            <CageCallout
              values={values}
              edited={editedFields}
              onPendingChange={onCalloutPending}
              labels={Object.fromEntries(schema.inputs.map((f) => [f.name, f.label]))}
              defaults={seedFormValues(schema.inputs)}
              formatFills={(fills) => formatFills(schema.inputs, fills)}
              onFill={(fills) => setValues((v) => ({ ...v, ...formatFills(schema.inputs, fills) }))} />
          )}

          {schema && (
            <DynamicForm fields={schema.inputs} values={values} onChange={onFieldChange}
              flagged={calloutFlagged}
              layout={selected ? TEMPLATE_LAYOUTS[baseTemplate(selected)] : undefined} />
          )}

          <button className={'btn-generate' + (calloutPending.length > 0 ? ' is-held' : '')} onClick={onGenerate}
            disabled={loading || !schema || calloutPending.length > 0}
            title={calloutPending.length > 0 ? 'Confirm the Cage Callout items first' : undefined}>
            {loading ? 'Generating…' : 'Generate detail'}
          </button>
          {calloutPending.length > 0 && (
            <div className="generate-held" role="status">
              Confirm the Cage Callout first: {calloutPending.join(', ')}
            </div>
          )}


        </aside>

        {/* The input form's handle: a tab on the edge between the form and the
            workspace. It keeps the old button's names so nothing that looks
            for "Edit dimensions" has to change. */}
        {detailing && result && !isPhone && (
          <button type="button"
            className={'ws-edge-tab' + (inputsOpen ? ' is-open' : '')}
            onClick={() => setInputsOpen((o) => !o)}
            aria-expanded={inputsOpen}
            aria-label={inputsOpen ? 'Hide dimensions' : 'Edit dimensions'}
            title={inputsOpen ? 'Hide the input form' : 'Edit dimensions. Nothing you typed is lost while the form is folded'}>
            <svg viewBox="0 0 10 16" width="10" height="16" aria-hidden="true">
              <path d={inputsOpen ? 'M7 2 2 8l5 6' : 'M3 2l5 6-5 6'} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
        )}

        {/* ── Right: the detailing workspace ───────────────────── */}
        <main className={'panel results' + (detailing ? ' is-workspace' : '')}>
          {/* Detailing state: the folded form becomes one line, and the
              controls a detailer reaches for (export, review, the counts) come
              up here so nothing has to be scrolled to. */}
          {detailing && result && (
            <div className="ws-bar">
              <div className="ws-ident">
                {/* Which job this barlist belongs to stays on screen once the
                    form folds; it opens the job panel to move between its
                    structures. */}
                {(job.project.trim() || job.jobNo.trim()) && (
                  <button type="button" className="ws-job"
                    onClick={() => setInputsOpen(true)}
                    title="Show this job's structures"
                    aria-label={`Job ${[job.project.trim(), job.jobNo.trim()].filter(Boolean).join(', ')}: show its structures`}>
                    {[job.project.trim(), job.jobNo.trim() && `Job ${job.jobNo.trim()}`].filter(Boolean).join(' · ')}
                    {jobUnsaved.length > 0 && <span className="ws-job-unsaved"> · {jobUnsaved.length} unsaved</span>}
                  </button>
                )}
                <span className="ws-structure">{selected}</span>
                {summaryChips.map((c) => (
                  <span key={c.name} className="ws-chip">{c.text}</span>
                ))}
              </div>
              {/* Every action in one group. Each label ships long and short:
                  on a phone the short one shows so all three still fit beside
                  the header instead of stacking into their own row. */}
              <div className="ws-actions">
                {/* A phone has no left edge to hang the tab on, so the
                    toolbar keeps the button there. */}
                {isPhone && (
                  <button
                    className={'ws-edit' + (inputsOpen ? ' is-open' : '')}
                    onClick={() => setInputsOpen((o) => !o)}
                    aria-expanded={inputsOpen}
                    aria-label={inputsOpen ? 'Hide dimensions' : 'Edit dimensions'}
                    title="Reopen the input form. Nothing you typed is lost while it is folded"
                  >
                    <span className="ws-full">{inputsOpen ? 'Hide dimensions' : 'Edit dimensions'}</span>
                    <span className="ws-abbr">{inputsOpen ? 'Hide' : 'Edit'}</span>
                  </button>
                )}
                <div className="export-wrap" ref={exportRef}>
                  <button
                    className="btn-export-main"
                    onClick={() => setExportOpen((o) => !o)}
                    disabled={exporting !== null || reviewing || exportBlocked}
                    title={exportBlocked ? activeCheck?.message
                      : reviewing ? 'Use Export reviewed CSV for the draft, or Done to export the updated schedule.' : undefined}
                    aria-haspopup="menu"
                    aria-expanded={exportOpen}
                  >
                    {exporting !== null ? 'Exporting…' : 'Export'}
                    <span className="export-chev" aria-hidden>▾</span>
                  </button>
                  {exportOpen && !reviewing && (
                    <div className="export-menu" role="menu">
                      {([
                        ['csv', 'CSV'],
                        ['xlsx', 'Excel'],
                        ['xml', 'XML'],
                        ['pdf', 'PDF'],
                      ] as [ExportFormat, string][]).map(([fmt, label]) => (
                        <button key={fmt} className="export-item" role="menuitem"
                          onClick={() => { setExportOpen(false); onExport(fmt) }}>
                          {label}
                        </button>
                      ))}
                      {CAD_3D_TEMPLATES.includes(selected) && (
                        <>
                          <div className="export-sep" />
                          <div className="export-cad-block">
                            <span className="export-cad-label">3D model for</span>
                            <select
                              className="cad-target"
                              value={cadTarget}
                              onChange={(e) => {
                                setCadTarget(e.target.value)
                                localStorage.setItem('cnstruct.cadTarget', e.target.value)
                              }}
                            >
                              {CAD_TARGETS.map((t) => (
                                <option key={t.label} value={t.label}>{t.label}</option>
                              ))}
                            </select>
                            <button className="export-item export-cad-go"
                              onClick={() => {
                                const t = CAD_TARGETS.find((c) => c.label === cadTarget) ?? CAD_TARGETS[0]
                                setExportOpen(false)
                                onExport(t.format, t.flavor)
                              }}>
                              Download 3D model
                            </button>
                            <button className="export-item export-cad-go"
                              onClick={() => {
                                setExportOpen(false)
                                setShow3D(true)
                              }}>
                              View in 3D
                            </button>
                          </div>
                        </>
                      )}
                    </div>
                  )}
                </div>
                <button
                  className="btn-export btn-send-cuts"
                  onClick={sendToCutPlan}
                  disabled={reviewing}
                  aria-label="Send to Cut Plan"
                  title="Fill the Cut Plan tag table with these rows. The plan is not built until you press Build cut plan there"
                >
                  <span className="ws-full">Send to Cut Plan</span>
                  <span className="ws-abbr">Cut</span>
                </button>
                <button
                  className={`btn-export btn-review${reviewing ? ' is-active' : ''}`}
                  onClick={() => setReviewing((r) => !r)}
                  aria-label={reviewing ? 'Exit review' : 'Review & correct'}
                  title="Review the generated barlist. Make any changes needed before export."
                >
                  <span className="ws-full">{reviewing ? 'Exit review' : 'Review & correct'}</span>
                  <span className="ws-abbr">{reviewing ? 'Exit' : 'Review'}</span>
                </button>
              </div>
            </div>
          )}

          {result && result.warnings.length > 0 && (
            <div className="alert warn ws-warn">
              {result.warnings.map((w, i) => <div key={i}>⚠ {w}</div>)}
            </div>
          )}

          {/* The workspace itself. In setup state this is a plain column (the
              drawing pane only); once a barlist exists it becomes the two-pane
              split, each pane scrolling on its own so neither the drawing nor
              the barlist can be scrolled off the screen. */}
          <div
            className={'ws-split' + (detailing ? ' is-split' : '')}
            ref={splitRef}
            style={detailing
              ? {
                  // Rounded: 1 - 0.55 lands on 0.44999999999999996 otherwise.
                  gridTemplateColumns: `minmax(0, ${split.toFixed(4)}fr)`
                    + ` var(--ws-gutter) minmax(0, ${(1 - split).toFixed(4)}fr)`,
                }
              : undefined}
          >
            <section className="ws-pane ws-drawing" ref={drawingRef}>
              {booting && !error && (
                <div className="placeholder">
                  <div className="placeholder-icon">▦</div>
                  <p>Starting the calculation engine…</p>
                  <p className="diagram-hint">First launch can take up to a minute.</p>
                </div>
              )}

              {error && <div className="alert error">{error}</div>}
              {instanceChoice && (
                <InstanceChoice
                  template={instanceChoice.template}
                  project={instanceChoice.ji.Project ?? ''}
                  jobNumber={instanceChoice.ji['Job #'] ?? ''}
                  busy={instanceBusy}
                  onOpen={(id) => { void onOpenRun(id) }}
                  onSaveAsNew={(id) => { void saveAsNewInstance(id) }}
                  onDismiss={() => setInstanceChoice(null)}
                />
              )}

              {(views.length > 0 || (pickedSel && stdTable)) && (
                <div className="diagram-row">
                  {views.length > 0 && (() => {
                    const idx = Math.min(viewIdx, views.length - 1)
                    const view = views[idx]
                    const multi = views.length > 1
                    const go = (d: number) =>
                      setViewIdx((idx + d + views.length) % views.length)
                    return (
                      <div className="diagram-wrap">
                        {/* Open Cage Callout questions: the drawing is still the
                            live view of the inputs, but not a confirmed cage. */}
                        {calloutPending.length > 0 && (
                          <div className="diagram-unconfirmed" role="status"
                               data-testid="diagram-unconfirmed"
                               title={`Open: ${calloutPending.join(', ')}`}>
                            Unconfirmed — review cage inputs
                          </div>
                        )}
                        <div className={'diagram-stage' + (calloutPending.length > 0 ? ' is-unconfirmed' : '')}
                             onTouchStart={isPhone && multi ? (e) => {
                               const t = e.touches[0]
                               swipeStart.current = { x: t.clientX, y: t.clientY }
                             } : undefined}
                             onTouchEnd={isPhone && multi ? (e) => {
                               const s0 = swipeStart.current
                               swipeStart.current = null
                               if (!s0) return
                               const t = e.changedTouches[0]
                               const dx = t.clientX - s0.x, dy = t.clientY - s0.y
                               // A deliberate sideways swipe, not a scroll or a tap.
                               if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy) * 1.5) go(dx < 0 ? 1 : -1)
                             } : undefined}>
                          {/* Shrink-wraps the image so hotspot percentages map to
                              the drawing, not to the wider stage. */}
                          <div className="diagram-canvas">
                            <img className="diagram-img" src={view.image}
                                 alt={`${selected} ${view.name}`} />
                            {view.hotspots && view.hotspots.length > 0 && (
                              <DiagramHotspots
                                hotspots={view.hotspots}
                                values={values}
                                limits={schema ? Object.fromEntries(schema.inputs.map((f) =>
                                  [f.name, { min: f.min, max: f.max, choices: f.choices }])) : undefined}
                                onCommit={(field, value) =>
                                  { setValues((v) => ({ ...v, [field]: value })); markEdited({ [field]: value }) }}
                              />
                            )}
                            {(() => {
                              // Every tag the engine can place is on from the
                              // start, at every width — the drawing reads as a
                              // detail sheet rather than something you have to
                              // interrogate a row at a time, and on a phone the
                              // callouts ARE the reinforcement information.
                              // Hover and selection pick one out of the set.
                              // Server view policy (web/view_policy.py) decides
                              // which drawings may carry marks; ZERO views ship
                              // with no zones and supports_bar_marks=false.
                              if (view.supports_bar_marks === false) return null
                              const bars = result?.bars ?? []
                              const bz = view.barZones ?? {}
                              const zs = view.zones ?? {}
                              if (!taggableBars(bars, bz, zs).length) return null
                              return (
                                <DiagramBarTags
                                  bars={bars} barZones={bz} zones={zs}
                                  tagLayout={view.tag_layout} barZonesAll={view.bar_zones_all} viewName={view.name}
                                  hoveredIndex={tagHover} selectedIndex={tagPinned}
                                  showAll onSelect={(i) => { setTagPinned(i); setMarkSheet(i != null) }}
                                />
                              )
                            })()}
                          </div>
                          <button className="diagram-expand" onClick={() => setDiagFull(true)}
                                  aria-label="Expand diagram"
                                  title="Expand diagram — shows every bar tag">⤢</button>
                        </div>
                        {/* The pager lives under the drawing, not beside it: the
                            bar tags hang off both sides of the canvas, and a
                            chevron at mid-height sat right in the densest run
                            of them (Waldo 9-11). Each chevron still names its
                            destination -- the gallery mixes plans, cuts and
                            the iso, and which one you want is the whole
                            question. */}
                        {isPhone && multi ? (
                          /* Phone: every view by name in one strip that scrolls
                             sideways, the active one underlined. Replaces the
                             prev/next flags, whose destination names had
                             nowhere to go at 390px and clipped off the edge. */
                          <div className="m-views" role="tablist" aria-label="Drawing views">
                            {views.map((v, i) => (
                              <button key={v.name} type="button" role="tab"
                                      aria-selected={i === idx}
                                      className={'m-view' + (i === idx ? ' is-active' : '')}
                                      onClick={() => setViewIdx(i)}>
                                {v.name}
                              </button>
                            ))}
                          </div>
                        ) : (
                        <div className="diagram-caption">
                          {multi && (() => {
                            const prev = views[(idx - 1 + views.length) % views.length]
                            return (
                              <button className="diagram-flag diagram-flag-prev"
                                      onClick={() => go(-1)}
                                      aria-label={`Previous view: ${prev?.name ?? ''}`}
                                      title={prev?.name}>
                                <span aria-hidden="true">‹</span>
                                <span className="diagram-flag-name">{prev?.name}</span>
                              </button>
                            )
                          })()}
                          <span className="diagram-current">
                            <span className="diagram-view-name">{view.name}</span>
                            {multi && (
                              <span className="diagram-dots">
                                {views.map((v, i) => (
                                  <button key={v.name}
                                          className={'diagram-dot' + (i === idx ? ' is-active' : '')}
                                          onClick={() => setViewIdx(i)}
                                          aria-label={v.name} title={v.name} />
                                ))}
                              </span>
                            )}
                          </span>
                          {multi && (() => {
                            const next = views[(idx + 1) % views.length]
                            return (
                              <button className="diagram-flag diagram-flag-next"
                                      onClick={() => go(1)}
                                      aria-label={`Next view: ${next?.name ?? ''}`}
                                      title={next?.name}>
                                <span className="diagram-flag-name">{next?.name}</span>
                                <span aria-hidden="true">›</span>
                              </button>
                            )
                          })()}
                        </div>
                        )}
                      </div>
                    )
                  })()}
                  {pickedSel && stdTable && (
                    <StandardRefSlice table={stdTable} selection={pickedSel} />
                  )}
                </div>
              )}

              {!result && !error && views.length === 0 && !booting && (
                <div className="placeholder">
                  <div className="placeholder-icon">▦</div>
                  <p>Pick a structure, enter dimensions, and generate a barlist.</p>
                </div>
              )}

            </section>

            {detailing && (
              <div
                className="ws-gutter"
                role="separator"
                aria-orientation="vertical"
                aria-label="Resize the drawing and barlist panes"
                aria-valuenow={Math.round(split * 100)}
                aria-valuemin={35}
                aria-valuemax={75}
                tabIndex={0}
                onPointerDown={onGutterDown}
                onPointerMove={onGutterMove}
                onPointerUp={onGutterUp}
                onPointerCancel={onGutterUp}
                onKeyDown={onGutterKey}
                onDoubleClick={() => moveSplit(SPLIT_DEFAULT)}
                title="Drag to resize. Double-click to reset; arrow keys nudge"
              >
                <span className="ws-gutter-grip" aria-hidden="true" />
              </div>
            )}

            {detailing && result && (
              <section className={`ws-pane ws-barlist${loading ? ' is-busy' : ''}`} aria-busy={loading || undefined} ref={barlistRef}>
                {/* ReviewTable stays mounted (hidden) while review mode is off so
                    toggling out and back never wipes Dane's in-progress drafts —
                    a fresh barlist (new nonce) is what starts a fresh session. */}
                <div className="ws-table" style={{ display: reviewing ? undefined : 'none' }}>
                  <ReviewTable
                    key={resultNonce}
                    bars={result.bars}
                    onDraftChange={() => { reviewDraft.current = true }}
                    initialDraft={reviewSeed && reviewSeed.forResult === result ? reviewSeed.draft : undefined}
                    onDraftState={(state) => {
                      if (resultRef.current !== result) return
                      reviewDraftState.current = state
                      setDraftTick(t => t + 1)
                    }}
                    selectedRowId={tagPinned == null ? undefined : result.bars[tagPinned]?.source_row_id}
                    onSelectSource={id => {
                      const index = result.bars.findIndex(b => b.source_row_id === id)
                      if (index >= 0) setTagPinned(index)
                    }}
                    saving={reviewSaving}
                    exporting={reviewExporting}
                    onSave={onSaveReview}
                    onExportReviewed={onExportReviewed}
                    onDone={onDoneReview}
                  />
                </div>
                {!reviewing && isPhone && (
                  <MobileBarlist
                    bars={result.bars}
                    selectedIndex={tagPinned}
                    onSelect={(i) => { setMarkSheet(false); setTagPinned((p) => (p === i ? null : i)) }}
                    onAskRay={(bar) => setRaySeed({
                      question: askRayQuestion(bar),
                      nonce: Date.now(),
                    })}
                  />
                )}
                {!reviewing && !isPhone && (
                  <div className="ws-table">
                    {result.bars.some(b => b.trust_state === 'HUMAN_EDITED' || b.trust_state === 'HUMAN_CONFIRMED') &&
                      <p className="classic-schedule-review">● Changed from Vista’s generated value</p>}
                    <BarlistTable
                      bars={result.bars}
                      reviewStatuses={result.bars.map(b => b.trust_state === 'HUMAN_CONFIRMED' ? 'confirmed'
                        : b.trust_state === 'HUMAN_EDITED' ? 'corrected' : 'unreviewed')}
                      onRowHover={setTagHover}
                      onRowSelect={(i) => setTagPinned((p) => (p === i ? null : i))}
                      selectedIndex={tagPinned}
                      onAskRay={(bar) => setRaySeed({
                        question: askRayQuestion(bar),
                        nonce: Date.now(),
                      })}
                    />
                  </div>
                )}
              </section>
            )}
          </div>

          {result && (
            <RayPanel
              template={selected}
              inputs={values}
              resultNonce={resultNonce}
              hasResult={!!result}
              mascot={mascot}
              prevInputs={prevInputs}
              seed={raySeed}
              hideDock={isPhone}
              openSignal={rayOpenSignal}
              context={isPhone ? {
                structure: selected,
                view: views[Math.min(viewIdx, Math.max(0, views.length - 1))]?.name ?? null,
                mark: tagPinned != null ? (result.bars[tagPinned]?.mark ?? null) : null,
              } : null}
            />
          )}

          {/* Phone: the selected mark's card, above the bottom bar, and the
              bottom bar itself (jump to the drawing, jump to the schedule,
              open Ray). Both exist only in the detailing state on a phone. */}
          {isPhone && detailing && result && !reviewing && (() => {
            const bar = markSheet && tagPinned != null ? result.bars[tagPinned] : null
            const pinnedBar = tagPinned != null ? result.bars[tagPinned] : null
            const viewName = views[Math.min(viewIdx, Math.max(0, views.length - 1))]?.name
            const askAbout = (b: Bar) => setRaySeed({
              question: `About ${selected}${viewName ? `, ${viewName}` : ''}: ` + askRayQuestion(b),
              nonce: Date.now(),
            })
            return (
              <>
                {bar && (
                  <MobileMarkSheet
                    bar={bar}
                    viewName={viewName}
                    onClose={() => setMarkSheet(false)}
                    onAskRay={askAbout}
                    onShowInList={() => {
                      // The selected card, not the top of the schedule.
                      const card = barlistRef.current?.querySelector('.m-bar.is-selected')
                      ;(card ?? barlistRef.current)?.scrollIntoView({ block: 'center', behavior: 'smooth' })
                    }}
                  />
                )}
                <nav className="m-bar-nav" aria-label="Detail navigation">
                  <button type="button" onClick={() => drawingRef.current?.scrollIntoView({ behavior: 'smooth' })}>
                    Drawing
                  </button>
                  <button type="button" onClick={() => barlistRef.current?.scrollIntoView({ behavior: 'smooth' })}>
                    Barlist
                  </button>
                  <button type="button" className="m-bar-nav-ray"
                    onClick={() => setRayOpenSignal((n) => n + 1)}>
                    <MascotIcon size={18} src={mascot} />
                    {pinnedBar ? `Ask Ray · MK ${pinnedBar.mark}` : 'Ask Ray'}
                  </button>
                </nav>
              </>
            )
          })()}

          {/* Expanded diagram: same view, every bar tag on. There is no barlist
              to hover in here, so showAll is the only sensible state. */}
          {diagFull && views.length > 0 && (() => {
            const view = views[Math.min(viewIdx, views.length - 1)]
            const bars = result?.bars ?? []
            const bz = view.barZones ?? {}
            const zs = view.zones ?? {}
            return (
              <div className="diagram-full" role="dialog" aria-modal="true"
                   aria-label={`${selected} ${view.name}, expanded`}
                   onClick={(e) => {
                     if (e.target === e.currentTarget) setDiagFull(false)
                   }}>
                <div className="diagram-full-head">
                  <span className="diagram-view-name">{selected} · {view.name}</span>
                  <button className="diagram-full-close"
                          onClick={() => setDiagFull(false)}>Close  Esc</button>
                </div>
                <div className="diagram-full-body">
                  <div className="diagram-canvas">
                    <img className="diagram-img" src={view.image}
                         alt={`${selected} ${view.name}`} />
                    {view.supports_bar_marks !== false
                      && taggableBars(bars, bz, zs).length > 0 && (
                      <DiagramBarTags
                        bars={bars} barZones={bz} zones={zs}
                                  tagLayout={view.tag_layout} barZonesAll={view.bar_zones_all} viewName={view.name}
                        hoveredIndex={tagHover} selectedIndex={tagPinned}
                        showAll onSelect={(i) => { setTagPinned(i); setMarkSheet(i != null); if (i != null) setDiagFull(false) }}
                      />
                    )}
                  </div>
                </div>
              </div>
            )
          })()}
        </main>
      </div>

      {showTable && stdTable && (
        <StandardTablePicker table={stdTable} onPick={onPickStandard} onClose={() => setShowTable(false)} />
      )}
          </> : null}
        </RetainedWorkspace>
      ))}

      {showProfile && (
        <ProfilePanel
          initial={profile}
          onSaved={(p) => {
            setProfile(p)
            setJob((j) => ({ ...j, detailer: p.detailer_name }))
          }}
          onClose={() => setShowProfile(false)}
        />
      )}

      {mode === 'classic' && show3D && selected && (
        <ArShare
          template={selected}
          inputs={values}
          onClose={() => setShow3D(false)}
        />
      )}

      {showHistory && (isPhone ? mode === 'classic' && (
        <MobileJobsSheet
          entries={historyEntries}
          onOpen={onOpenRun}
          onDelete={onDeleteRun}
          unfinished={unfinishedWork}
          onClose={() => setShowHistory(false)}
        />
      ) : (
        <HistoryPage
          entries={historyEntries}
          currentId={mode === 'classic' && result ? currentRunId : null}
          onOpen={openSavedJob}
          onDelete={onDeleteRun}
          onPackage={(project, jobNumber, ids) => setJobPackage({ project, jobNumber, ids })}
          onAssignJob={async (ids, project, jobNumber) => {
            await assignJob(ids, project, jobNumber)
            setHistoryEntries(await listHistory())
          }}
          takeoff={proAvailable ? { state: proJobs, onOpen: openProJob } : undefined}
          barEntry={isAdmin ? { onOpen: (id) => { setFreestyleJob(id); openBarEntry() } } : undefined}
          unfinished={unfinishedWork}
          onClose={closeFrontDesk}
        />
      ))}

      {mode === 'classic' && jobUnits && (
        <JobUnitsPanel
          project={jobUnits.project}
          jobNumber={jobUnits.jobNumber}
          detailer={job.detailer || profile.detailer_name || ''}
          refreshKey={historyEntries}
          onOpen={(id) => { setJobUnits(null); onOpenRun(id) }}
          onStartUnit={(label) => {
            // The label moves and the form starts clean. The server keeps a
            // unit's save on that unit's own row, so the structure open now
            // is never overwritten.
            setJobUnits(null)
            startCleanUnit(label, jobUnits.project, jobUnits.jobNumber)
          }}
          onClose={() => setJobUnits(null)}
          // Bar Entry is Vista staff only; the Classic API checks it again.
          onOpenBarEntry={isAdmin ? (jobId) => { setJobUnits(null); setFreestyleJob(jobId); openBarEntry() } : undefined}
        />
      )}

      {(mode === 'classic' || showHistory) && jobPackage && (
        <JobPackagePanel
          project={jobPackage.project}
          jobNumber={jobPackage.jobNumber}
          initialIds={jobPackage.ids}
          detailer={job.detailer || profile.detailer_name || ''}
          onOpen={(id) => { setJobPackage(null); openSavedJob(id) }}
          onChanged={() => { listHistory().then(setHistoryEntries).catch(() => {}) }}
          onClose={() => setJobPackage(null)}
        />
      )}

      {/* Orders opens from the avatar menu, so it renders over any mode
          (opening an order jumps to the generator). */}
      {showOrders && (
        <OrdersPanel
          entries={orderEntries}
          links={orderLinks}
          businessName={profile.business_name}
          proAvailable={proAvailable}
          onCreateLink={onCreateOrderLink}
          onDeleteLink={onDeleteOrderLink}
          onOpen={onOpenOrder}
          onMarkQuoted={onMarkOrderQuoted}
          onMarkDone={onMarkOrderDone}
          onDelete={onDeleteOrder}
          onSendToPro={onSendToPro}
          onClose={() => setShowOrders(false)}
        />
      )}


      {/* Correction log opens from the avatar menu, so it renders over any mode. */}
      {showReviews && (
        <ReviewsPanel
          entries={reviewEntries}
          onDelete={onDeleteReview}
          onClose={() => setShowReviews(false)}
        />
      )}

      {/* Admin tools open from the avatar menu, so they live here (not in a
          single mode) and render over whatever screen is up. */}
      {showFeedback && <FeedbackReview onClose={() => setShowFeedback(false)} />}
      {showBugs && <BugList onClose={() => setShowBugs(false)} />}
      {showBids && <BidSearchPanel onClose={() => setShowBids(false)} />}
      {/* admin-only, fails closed with isAdmin; the PRO server enforces it again */}
      {/* admin-only while it is new; the Classic API enforces staff on every call */}
      {showFreestyle && isAdmin && <FreestyleBuilder openJobId={freestyleJob} embedded={!isPhone}
        onClose={closeBarEntry} />}
      {showFrontDesk && isAdmin && <FrontDeskPanel embedded={!isPhone} onClose={closeFrontDesk}
        onHome={() => { closeFrontDesk(); goToTemplates() }}
        onOpenJob={(project, jobNumber) => { changeMode('classic'); setJobUnits({ project, jobNumber }) }} />}
    </div>
  )
}
