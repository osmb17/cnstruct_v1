import { sameClassicInputs } from './lib/classicEvidence'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { UserButton } from '@clerk/clerk-react'
import {
  fetchTemplatesReady, fetchTemplateSchema, fetchTemplateIndex, generateBarlist, fetchDiagram, DiagramSuperseded,
  downloadExport, saveRun, listHistory, loadHistory, deleteHistory,
  checkClassicCorrections, confirmClassicCorrection,
  saveReview, listReviews, deleteReview, fetchMascot, fetchMe,
  fetchStandardTable, CAD_3D_TEMPLATES, CAD_TARGETS,
  fetchOrderLinks, createOrderLink, deleteOrderLink, fetchOrderFileBlob,
  listOrders, loadOrder, setOrderStatus, deleteOrder,
} from './api'
import type {
  DiagramView, DxfFlavor, ExportFormat, HistoryEntry, OrderFileMeta, OrderLink,
  OrderSummary, ReviewRowIn, ReviewSummary,
  StandardTable, TemplateIndexEntry,
} from './api'
import { proHealthOk, uploadProJob } from './proApi'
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
  groupTemplates, expandTemplates, variantSeed, variantNameFor, baseTemplate,
} from './templateGroups'
import type { RaySeed } from './components/RayPanel'
import HistoryPanel from './components/HistoryPanel'
import ArShare from './components/ArShare'
import OrdersPanel from './components/OrdersPanel'
import StandardTablePicker from './components/StandardTablePicker'
import StandardRefSlice from './components/StandardRefSlice'
import ModeSwitch, { type AppMode } from './components/ModeSwitch'
import CnstructPro from './components/CnstructPro'
import CutPlanner from './components/CutPlanner'
import { IS_LAYOUT_PREVIEW } from './lib/runtime'
import { seedFormValues } from './lib/formSeed'
import { makeCutImport, type CutImport } from './lib/cutHandoff'
import {
  SPLIT_DEFAULT, SPLIT_STEP, clampSplit, isDetailing, readSplit, summarizeInputs, writeSplit,
} from './lib/workspace'
import ProfilePanel from './components/ProfilePanel'
import MascotIcon from './components/MascotIcon'
import { useIsPhone } from './lib/useIsPhone'
import MobileBarlist from './components/mobile/MobileBarlist'
import MobileMarkSheet from './components/mobile/MobileMarkSheet'
import MobileJobsSheet from './components/mobile/MobileJobsSheet'
import { EMPTY_PROFILE, fetchProfile, type Profile } from './api'
import './App.css'
// After App.css on purpose: the phone rules win ties on equal specificity.
import './mobile.css'

const MODE_TITLES: Record<AppMode, string> = {
  classic: 'Rebar Detail Generator',
  pro: 'PRO: Upload & Extract',
  cuts: 'Cut Plan: Tags to 60′ Stock',
}

type Job = { detailer: string; project: string; jobNo: string }
type PendingRestore = { template: string; inputs: FormState; job: Job }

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

export default function App() {
  const [mode, setMode] = useState<AppMode>(
    () => (localStorage.getItem('cnstruct.mode') as AppMode | null) ?? 'classic',
  )
  function changeMode(m: AppMode) {
    // Leaving PRO drops an order-seeded job so returning later starts clean.
    if (m !== 'pro') setProSeedJobId(null)
    if (m === 'cuts') setCutsMounted(true)
    setMode(m)
    localStorage.setItem('cnstruct.mode', m)
  }
  // Cut Plan stays mounted (hidden) once opened: the tag table is typed by
  // hand and must survive a look at Classic, and a Send to Cut Plan that lands
  // on rows already there has to be able to ask before replacing them.
  const [cutsMounted, setCutsMounted] = useState(mode === 'cuts')

  const [templates, setTemplates] = useState<string[]>([])
  const [selected, setSelected] = useState<string>('')
  const classicRequest = useRef(0)
  const restoredSchema = useRef<string | null>(null)
  const [openingJob, setOpeningJob] = useState(false)
  useEffect(() => () => { classicRequest.current += 1 }, [])
  function selectClassicTemplate(name: string) {
    classicRequest.current += 1
    restoredSchema.current = null
    pendingRestore.current = null
    setOpeningJob(false)
    setLoading(false)
    setSelected(name)
  }
  // Find-by-sheet search (Dane 7-14): type a Caltrans page number or unit name
  // and pick the structure without knowing our template names.
  const [tplIndex, setTplIndex] = useState<TemplateIndexEntry[]>([])
  const [query, setQuery] = useState('')
  const [schema, setSchema] = useState<TemplateSchema | null>(null)
  const [values, setValues] = useState<FormState>({})
  const [result, setResult] = useState<GenerateResult | null>(null)
  const [reviewNotice, setReviewNotice] = useState('')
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
    if (!diagFull) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setDiagFull(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [diagFull])
  const [exporting, setExporting] = useState<ExportFormat | null>(null)
  const [exportOpen, setExportOpen] = useState(false)
  const [show3D, setShow3D] = useState(false)
  const exportRef = useRef<HTMLDivElement>(null)
  const [cadTarget, setCadTarget] = useState<string>(
    () => localStorage.getItem('cnstruct.cadTarget') ?? CAD_TARGETS[0].label,
  )
  const [booting, setBooting] = useState(true)

  // Job info (header fields; passed to PDF/Excel/XML export and history)
  const [job, setJob] = useState<Job>({ detailer: '', project: '', jobNo: '' })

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

  // Job history
  const [showHistory, setShowHistory] = useState(false)
  const [historyEntries, setHistoryEntries] = useState<HistoryEntry[]>([])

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
    () => new URLSearchParams(window.location.search).get('job'),
  )

  // Review & correct (Dane's correction flywheel): edit the generated barlist
  // against the reviewed one, store the (original, corrected, note) pairs, and
  // export the corrected list as the gold CSV.
  const [reviewing, setReviewing] = useState(false)
  // True once review corrections were folded into result.bars — exports then
  // send the on-screen rows (stamped "Edited by") instead of regenerating.
  const [edited, setEdited] = useState(false)
  const [reviewId, setReviewId] = useState<number | null>(null)
  const [reviewSaving, setReviewSaving] = useState(false)
  const [reviewExporting, setReviewExporting] = useState(false)
  const [showReviews, setShowReviews] = useState(false)
  const [reviewEntries, setReviewEntries] = useState<ReviewSummary[]>([])
  const pendingRestore = useRef<PendingRestore | null>(null)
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
  // view was reached (tab, swipe, or the gallery reloading).
  useEffect(() => {
    if (!isPhone) return
    document.querySelector('.m-view.is-active')
      ?.scrollIntoView({ inline: 'center', block: 'nearest' })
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
  const [showProfile, setShowProfile] = useState(false)

  // Admin tools (weekly review + bug list) live in the avatar menu; team-only.
  // Fails closed: hidden unless /api/me reports is_admin. Preview seeds true.
  const [isAdmin, setIsAdmin] = useState(IS_LAYOUT_PREVIEW)
  const [showFeedback, setShowFeedback] = useState(false)
  const [showBugs, setShowBugs] = useState(false)

  // Resolve admin status once. Any error (backend down, no auth) leaves the
  // admin tools hidden.
  useEffect(() => {
    if (IS_LAYOUT_PREVIEW) return
    let cancelled = false
    fetchMe()
      .then((me) => { if (!cancelled) setIsAdmin(Boolean(me.is_admin)) })
      .catch(() => { if (!cancelled) setIsAdmin(false) })
    return () => { cancelled = true }
  }, [])

  // Load template list once (retries while the API comes up).
  useEffect(() => {
    fetchTemplatesReady()
      .then((t) => {
        setTemplates(t)
        if (t.length) setSelected(t[0])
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
  }, [])

  // Load schema whenever the template changes. Seeds defaults, OR restores a
  // saved job's inputs (and regenerates) when one is being reopened.
  useEffect(() => {
    if (!selected) return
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
    fetchTemplateSchema(selected)
      .then((s) => {
        if (!current()) return
        const seeded = variantSeed(selected)
        setSchema(seeded
          ? { ...s, inputs: s.inputs.filter((f) => !(f.name in seeded)) }
          : s)
        const pr = pendingRestore.current
        if (pr && pr.template === selected) {
          pendingRestore.current = null
          setValues(pr.inputs)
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
        if (seed) {
          setValues({ ...seedFormValues(s.inputs), ...seed })
        } else {
          setValues(seedFormValues(s.inputs))
        }
      })
      .catch((e) => { if (current()) setError(e.message) })
    return () => { active = false }
  }, [selected])

  // Load the Caltrans standard-plan picker table for this template (if any).
  // When a template has a table, auto-open the picker — the table IS the primary
  // way to fill these templates. Closing it does not re-pop (this effect only
  // re-runs on a template switch); the ▦ button reopens it on demand.
  useEffect(() => {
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
    setValues((v) => ({ ...v, ...fills }))
    setPickedSel(selection)
    setShowTable(false)
  }

  // Live structure diagram: re-render shortly after the template or any input
  // changes (debounced so we don't hit the API on every keystroke).
  useEffect(() => {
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
    setValues((v) => ({ ...v, [name]: value }))
  }

  // Every FRESH barlist (generate, reopen a saved job, open an order) hands the
  // screen to the workspace: the form has done its job, so it folds away and
  // the drawing and the barlist take the space. Deliberately not called when a
  // review edit rewrites the rows in place — folding the panel under someone
  // who is mid-edit is exactly the surprise we're avoiding.
  function showResult(res: GenerateResult) {
    setResultNonce(n => n + 1)
    reviewDraft.current = false
    setResult(res)
    setEdited(false)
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
    setExporting(format)
    setError(null)
    try {
      const jobInfo: Record<string, string> = {
        Project: job.project,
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
    Project: job.project, 'Job #': job.jobNo, Detailer: job.detailer,
  })

  // Autosave: every successful Generate lands in Saved Jobs — no button.
  // The backend upserts on (template, project, job #), so iterating on the
  // same job updates one entry instead of stacking duplicates. Best-effort:
  // a failed save never interrupts the barlist the user is looking at.
  function autoSave(template: string, inputs: FormState, ji: Record<string, string>, res: GenerateResult) {
    saveRun(template, inputs, ji, {
      mark_count: res.mark_count,
      total_bars: res.total_bars,
      total_weight_lb: res.total_weight_lb,
    })
      .then(() => listHistory().then(setHistoryEntries).catch(() => {}))
      .catch(() => {})
  }

  async function openHistory() {
    try {
      setHistoryEntries(await listHistory())
      setShowHistory(true)
    } catch (e) {
      setError(`Could not load history: ${(e as Error).message}`)
    }
  }

  async function onOpenRun(id: number) {
    // Invalidate at selection time, before even the history request completes.
    const identity = ++classicRequest.current
    const current = () => identity === classicRequest.current
    pendingRestore.current = null
    restoredSchema.current = null
    setOpeningJob(true)
    setReviewSaving(false)
    setLoading(false)
    setResult(null)
    setViews([])
    setViewIdx(0)
    setSchema(null)
    setValues({})
    setJob({ detailer: '', project: '', jobNo: '' })
    setReviewing(false)
    setReviewId(null)
    setReviewNotice('')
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
      const run = await loadHistory(id)
      if (!current()) return
      const pick = variantNameFor(run.template, run.inputs)
      const loadedSchema = await fetchTemplateSchema(pick)
      if (!current()) return
      const seed = variantSeed(pick)
      if (pick !== selected) {
        restoredSchema.current = pick
        suppressAutoOpen.current = true
      }
      setSelected(pick)
      setSchema(seed
        ? { ...loadedSchema, inputs: loadedSchema.inputs.filter(f => !(f.name in seed)) }
        : loadedSchema)
      setValues(run.inputs)
      setJob({ detailer: run.job_info.Detailer || '', project: run.job_info.Project || '',
        jobNo: run.job_info['Job #'] || '' })
      setShowHistory(false)
      setOpeningJob(false)
      const res = await generateBarlist(run.template, run.inputs)
      if (current()) showResult(res)
    } catch (e) {
      if (current()) setError(`Could not open job: ${(e as Error).message}`)
    } finally {
      if (current()) setOpeningJob(false)
    }
  }

  async function onDeleteRun(id: number) {
    try {
      await deleteHistory(id)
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
        setError('CnstructPRO backend is not reachable right now.')
        return
      }
      const blob = await fetchOrderFileBlob(orderId, file.id)
      const job = await uploadProJob(new File([blob], file.filename, { type: 'application/pdf' }))
      setProSeedJobId(job.job_id)
      setShowOrders(false)
      setMode('pro')
      localStorage.setItem('cnstruct.mode', 'pro')
    } catch (e) {
      setError(`Could not send to PRO: ${(e as Error).message}`)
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
      const restoredJob: Job = { detailer: job.detailer, project: order.project || '', jobNo: '' }
      setShowOrders(false)
      // The panel can be opened from PRO / Cut Plan; an order always opens
      // into the generator.
      if (mode !== 'classic') changeMode('classic')
      if (order.template === selected && schema) {
        setValues(order.inputs)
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

  // Save (or re-save) the current review session to the correction log. The
  // first save returns an id; later saves update that entry in place.
  async function onSaveReview(rows: ReviewRowIn[], overallNote: string) {
    if (!result) return
    const identity = classicRequest.current
    setReviewSaving(true)
    setError(null)
    try {
      const id = await saveReview({
        id: reviewId,
        source: 'classic',
        template: selected,
        job_info: jobInfo(),
        inputs: values,
        overall_note: overallNote,
        row_count: result.bars.length,
        rows,
      })
      if (identity === classicRequest.current) setReviewId(id)
    } catch (e) {
      if (identity === classicRequest.current) setError(`Could not save the review: ${(e as Error).message}`)
    } finally {
      if (identity === classicRequest.current) setReviewSaving(false)
    }
  }

  // Leaving review: fold the corrections back into the on-screen barlist so
  // Done shows the edits instead of the engine's original rows. bars is null
  // when nothing was changed, in which case we leave the result untouched
  // (avoids a needless nonce bump / Ray reset).
  function onDoneReview(bars: Bar[] | null) {
    if (bars) {
      setResult((res) => (res ? { ...res, bars } : res))
      setEdited(true)
    }
    setReviewing(false)
  }

  // A human-edited CSV uses the same source-bound export path as every format.
  async function onExportReviewed(bars: Bar[]) {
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
  const detailing = isDetailing(result)

  // The Caltrans sheets this structure is detailed from. The search index
  // already carries them per template; a variant entry (G1, G5 ...) falls
  // back to its base. Templates with no sheet show nothing rather than a
  // made-up reference.
  const planRefs = useMemo(() => {
    if (!selected) return []
    const hit = tplIndex.find((e) => e.name === selected)
      ?? tplIndex.find((e) => e.name === baseTemplate(selected))
    return hit?.plans ?? []
  }, [tplIndex, selected])

  // What replaces the folded input form — the structure and the dimensions that
  // identify it, read straight off the template's own schema.
  const summaryChips = useMemo(
    () => (schema ? summarizeInputs(schema.inputs, values) : []),
    [schema, values],
  )

  return (
    <div className={`app mode-${mode}${isPhone ? ' is-phone' : ''}${isPhone && markSheet && tagPinned != null ? ' has-mark' : ''}`}>
      <header className="topbar">
        <span className="logo">CNSTRUCT</span>
        <span className="title">{MODE_TITLES[mode]}</span>
        <ModeSwitch mode={mode} onChange={changeMode} />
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
        <span className="badge">Vista Steel</span>
        {/* Business Profile lives in the avatar menu. UserButton needs
            ClerkProvider; the dev layout preview renders <App/> without one,
            so it gets a small button (no avatar to hang it off). */}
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
          <>
            <button
              className="profile-btn"
              onClick={() => setShowProfile(true)}
              title="Business profile: name, logo, and company details for your exports"
            >
              Profile
            </button>
            <button className="profile-btn" onClick={openOrders}
              title="Contractor orders from your shareable order links">
              Orders{newOrders > 0 ? ` (${newOrders} new)` : ''}
            </button>
            <button className="profile-btn" onClick={openReviews}
              title="Every saved barlist correction and why, from Classic reviews and PRO edits">
              Correction log
            </button>
            {isAdmin && (
              <button className="profile-btn" onClick={() => setShowFeedback(true)}
                title="Admin: weekly customer-feedback review">
                Weekly review
              </button>
            )}
            {isAdmin && (
              <button className="profile-btn" onClick={() => setShowBugs(true)}
                title="Admin: bug list">
                Bug list
              </button>
            )}
          </>
        )}
      </header>

      {mode === 'pro' && <CnstructPro seedJobId={proSeedJobId} mascot={mascot} />}

      {cutsMounted && (
        <div className="cuts-host" hidden={mode !== 'cuts'}>
          <CutPlanner seed={pendingCutImport} onSeedConsumed={onCutImportConsumed} />
        </div>
      )}

      {mode === 'classic' && reviewNotice && <div className="classic-review-invalidation" role="status">
        {reviewNotice}<button onClick={() => setReviewNotice('')} aria-label="Dismiss correction notice">Dismiss</button>
      </div>}
      {mode === 'classic' && (
      <div className={'layout'
        + (detailing ? ' is-detailing' : '')
        + (detailing && !inputsOpen ? ' inputs-folded' : '')}>
        {/* ── Left: inputs ─────────────────────────────────────── */}
        {/* Folded, never unmounted: the form keeps its own DOM state (the
            Advanced expander, a half-typed dimension, the scroll position)
            across the fold, and generation keeps reading exactly the same
            `values` — there is no second copy of the inputs anywhere. */}
        <aside className="panel inputs">
          <label className="control-label control-label-hero">Structure</label>

          {/* The structure header: the name as the panel's title, the sheets
              it comes from beneath it. The select is still the select; it is
              styled as a heading with a chevron rather than a form box. */}
          <div className="tpl-head">
            <select
              className="template-select"
              value={selected}
              onChange={(e) => selectClassicTemplate(e.target.value)}
              aria-label="Structure type"
            >
              {groupTemplates(expandTemplates(templates)).map((g) => (
                <optgroup key={g.label} label={g.label}>
                  {g.items.map((t) => <option key={t} value={t}>{t}</option>)}
                </optgroup>
              ))}
            </select>
            {planRefs.length > 0 && (
              <div className="tpl-plans" title="Caltrans Standard Plan sheets this structure is detailed from">
                Caltrans {planRefs.join(', ')}
              </div>
            )}
          </div>

          <div className="tpl-search">
            <input
              className="tpl-search-input"
              type="search"
              placeholder='Find by Caltrans sheet or unit: "D89A", "B3-1", "G3"…'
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

          <div className="job-section-label">Project / Job</div>
          <div className="job-row">
            <input placeholder="Project" value={job.project}
              onChange={(e) => setJob({ ...job, project: e.target.value })} />
            <input placeholder="Job #" value={job.jobNo}
              onChange={(e) => setJob({ ...job, jobNo: e.target.value })} />
          </div>

          {stdTable && (
            <button className="btn-stdtable" onClick={() => setShowTable(true)}>
              ▦ Select from {stdTable.title.split('—')[0].trim()} table
            </button>
          )}

          {schema && selected && baseTemplate(selected) === 'Circular Cage' && (
            <CageCallout onFill={(fills) => setValues((v) => ({ ...v, ...fills }))} />
          )}

          {schema && (
            <DynamicForm fields={schema.inputs} values={values} onChange={onFieldChange}
              layout={selected ? TEMPLATE_LAYOUTS[baseTemplate(selected)] : undefined} />
          )}

          <button className="btn-generate" onClick={onGenerate} disabled={loading || !schema}>
            {loading ? 'Generating…' : 'Generate detail'}
          </button>

          {!isPhone && historyEntries.length > 0 && (
            <div className="side-jobs">
              <label className="control-label">Saved Jobs</label>
              {historyEntries.slice(0, 6).map((e) => (
                <button key={e.id} className="side-job" onClick={() => onOpenRun(e.id)}
                        title={`${e.project || 'No project'} · ${e.total_bars} bars · open this job`}>
                  <span className="side-job-name">{e.template}</span>
                  <span className="side-job-meta">
                    {(e.job_number || e.project || 'no job #')} · {e.created_at.slice(0, 10)}
                  </span>
                </button>
              ))}
              <button className="side-jobs-all" onClick={openHistory}>
                View all{historyEntries.length > 6 ? ` (${historyEntries.length})` : ''}
              </button>
            </div>
          )}

        </aside>

        {/* ── Right: the detailing workspace ───────────────────── */}
        <main className={'panel results' + (detailing ? ' is-workspace' : '')}>
          {/* Detailing state: the folded form becomes one line, and the
              controls a detailer reaches for (export, review, the counts) come
              up here so nothing has to be scrolled to. */}
          {detailing && result && (
            <div className="ws-bar">
              <div className="ws-ident">
                <span className="ws-structure">{selected}</span>
                {summaryChips.map((c) => (
                  <span key={c.name} className="ws-chip">{c.text}</span>
                ))}
              </div>
              {/* Every action in one group. Each label ships long and short:
                  on a phone the short one shows so all three still fit beside
                  the header instead of stacking into their own row. */}
              <div className="ws-actions">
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
                <div className="export-wrap" ref={exportRef}>
                  <button
                    className="btn-export-main"
                    onClick={() => setExportOpen((o) => !o)}
                    disabled={exporting !== null || reviewing}
                    title={reviewing ? 'Use Export reviewed CSV for the draft, or Done to export the updated schedule.' : undefined}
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
                  title="Correct this barlist against a reviewed one. Corrections are stored and the corrected list exports as gold CSV"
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
                        <div className="diagram-stage"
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
                                onCommit={(field, value) =>
                                  setValues((v) => ({ ...v, [field]: value }))}
                              />
                            )}
                            {(() => {
                              // Every tag the engine can place is on from the
                              // start, at every width — the drawing reads as a
                              // detail sheet rather than something you have to
                              // interrogate a row at a time, and on a phone the
                              // callouts ARE the reinforcement information.
                              // Hover and selection pick one out of the set.
                              if (view.name === '2D Detail'
                                  && (selected === 'G1 Inlet' || selected === 'G3 Inlet'
                                    || (selected === 'G Inlet'
                                      && ['G1', 'G3'].includes(String(values.inlet_type ?? 'G1').toUpperCase())))) return null
                              if (selected === 'G2 Expanded Inlet'
                                  && (view.name === 'Plan & Section'
                                      || view.name === 'Standard Plan (D72B)')) return null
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
              <section className="ws-pane ws-barlist" ref={barlistRef}>
                {/* ReviewTable stays mounted (hidden) while review mode is off so
                    toggling out and back never wipes Dane's in-progress drafts —
                    a fresh barlist (new nonce) is what starts a fresh session. */}
                <div className="ws-table" style={{ display: reviewing ? undefined : 'none' }}>
                  <ReviewTable
                    key={resultNonce}
                    bars={result.bars}
                    onCheck={(bars, signal) => checkClassicCorrections(selected, values, result, bars, jobInfo(), signal)}
                    onConfirm={confirmClassicCorrection}
                    onDraftChange={() => { reviewDraft.current = true }}
                    selectedRowId={tagPinned == null ? undefined : result.bars[tagPinned]?.source_row_id}
                    onSelectSource={id => {
                      const index = result.bars.findIndex(b => b.source_row_id === id)
                      if (index >= 0) setTagPinned(index)
                    }}
                    saving={reviewSaving}
                    exporting={reviewExporting}
                    savedId={reviewId}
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
                      <p className="classic-schedule-review">Redline: correction needs review · Gray: explicitly confirmed correction</p>}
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
                    {!(view.name === '2D Detail'
                        && (selected === 'G1 Inlet' || selected === 'G3 Inlet'
                          || (selected === 'G Inlet'
                            && ['G1', 'G3'].includes(String(values.inlet_type ?? 'G1').toUpperCase()))))
                      && !(selected === 'G2 Expanded Inlet'
                        && (view.name === 'Plan & Section'
                          || view.name === 'Standard Plan (D72B)'))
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
      )}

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

      {mode === 'classic' && showHistory && (isPhone ? (
        <MobileJobsSheet
          entries={historyEntries}
          onOpen={onOpenRun}
          onDelete={onDeleteRun}
          onClose={() => setShowHistory(false)}
        />
      ) : (
        <HistoryPanel
          entries={historyEntries}
          onOpen={onOpenRun}
          onDelete={onDeleteRun}
          onClose={() => setShowHistory(false)}
        />
      ))}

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

      {mode === 'classic' && showTable && stdTable && (
        <StandardTablePicker table={stdTable} onPick={onPickStandard} onClose={() => setShowTable(false)} />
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
    </div>
  )
}
