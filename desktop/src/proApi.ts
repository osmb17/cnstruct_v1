// Client for VistaProgram's Cnstruct extraction API — "CnstructPRO": upload a
// bid PDF, the Vision pipeline + deterministic solvers do the rest.
//
// This is a SEPARATE backend from api.ts / api/main.py (the manual
// template-input engine). Local dev: run it from the VistaProgram repo with
//   python3 -m src.cli api          # defaults to 127.0.0.1:8081, no Redis needed
// Point VITE_PRO_API_BASE at it if you run it elsewhere.

export const PRO_BASE = (import.meta.env.VITE_PRO_API_BASE as string | undefined) ?? 'http://127.0.0.1:8081'

// The main CNSTRUCT API, which is Clerk-authenticated and mints the signed job
// URLs below. Same resolution as api.ts: empty base means same-origin.
const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? ''

type ClerkWindow = { Clerk?: {
  session?: { getToken: () => Promise<string | null> }
  user?: { id?: string | null } | null
} }

/** Stable reviewer id for review provenance: the Clerk user id, or '' when
 *  signed out. Never an email or name — the id is enough to audit who acted. */
export function proReviewerId(): string {
  return (window as unknown as ClerkWindow).Clerk?.user?.id ?? ''
}
async function clerkHeaders(): Promise<Record<string, string>> {
  const clerk = (window as unknown as ClerkWindow).Clerk
  const token = clerk?.session ? await clerk.session.getToken() : null
  return token ? { Authorization: `Bearer ${token}` } : {}
}

// Identity for the PRO backend is the signed-in user's Clerk session, sent as
// a Bearer token on every call; PRO checks it and enforces job ownership.
//
// LEGACY, being removed: VITE_PRO_API_KEY was a shared key compiled into this
// bundle (readable by anyone), so it never identified a user. It is still
// sent while it is configured so this build keeps working against the PRO
// release that predates Clerk auth; the auth-enabled PRO ignores it. Remove
// VITE_PRO_API_KEY from the Vercel project once PRO is on Clerk auth — the
// build then sends only the session token.
const PRO_API_KEY = ((import.meta.env.VITE_PRO_API_KEY as string | undefined) ?? '').trim()

export async function proHeaders(extra: Record<string, string> = {}): Promise<Record<string, string>> {
  return {
    ...(await clerkHeaders()),
    ...(PRO_API_KEY ? { 'X-API-Key': PRO_API_KEY } : {}),
    ...extra,
  }
}

function withKey(url: string): string {
  if (!PRO_API_KEY) return url
  return `${url}${url.includes('?') ? '&' : '?'}api_key=${encodeURIComponent(PRO_API_KEY)}`
}

// ── Signed job URLs ──────────────────────────────────────────────────────────
// The sheet image, the xlsx export and artifact downloads are loaded by the
// browser itself (<img src>, <a href>), which cannot carry a header.
//
// The PRO backend mints one read-only signature PER RESOURCE ("pages/3",
// "download/barlist.csv", "export/xlsx"), only for the job's owner, valid
// minutes and only for GET (GET /jobs/{id}/link-token). One round trip signs
// every sheet rendered so far plus the downloads; a sheet rendered later has no
// signature yet, fails to load, and the viewer re-mints (refreshJobToken).
//
// TRANSITION ONLY (delete with PRO_API_KEY): a PRO release that predates
// owner-checked links has no link-token route; then the main API's retired
// job-token route is tried (it now answers enabled=false) and, last, the
// legacy key. Neither works against the auth-enabled PRO.
interface JobToken { links?: Record<string, string>; query?: string; fetchedAt: number }
const jobTokens = new Map<string, JobToken>()
// PRO signs for 15 minutes (src/pro_auth.py LINK_TTL_SECONDS).
// Re-mint well inside that so a URL built from the cache always has time left.
const TOKEN_REUSE_MS = 10 * 60 * 1000

/**
 * Fetch this job's signed-URL token, reusing a recent one.
 *
 * `force` re-mints even when the cache looks fresh. That matters because a
 * sheet <img> carries its signature IN THE URL: once the signature expires the
 * browser cannot retry with a header, so the only recovery is a new URL. A
 * caller that has just seen a 401 asks for a new token rather than replaying
 * the dead one.
 */
export async function primeProJobToken(
  jobId: string, opts: { force?: boolean } = {},
): Promise<void> {
  const cached = jobTokens.get(jobId)
  if (!opts.force && cached && Date.now() - cached.fetchedAt < TOKEN_REUSE_MS) return
  const sources = [
    // Owner-checked, read-only link minted by PRO itself.
    async () => fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/link-token`,
      { headers: await proHeaders() }),
    // Pre-auth PRO releases only: the main API's (now retired) signer.
    async () => fetch(`${API_BASE}/api/pro/job-token/${encodeURIComponent(jobId)}`,
      { headers: await clerkHeaders() }),
  ]
  for (const source of sources) {
    try {
      const res = await source()
      if (!res.ok) continue
      const d = (await res.json()) as { enabled?: boolean; links?: Record<string, string>; query?: string }
      if (d.enabled && d.links) {
        jobTokens.set(jobId, { links: d.links, fetchedAt: Date.now() })
        return
      }
      if (d.enabled && d.query) {
        jobTokens.set(jobId, { query: d.query, fetchedAt: Date.now() })
        return
      }
    } catch {
      /* try the next source; with none, the URL falls back to the legacy key */
    }
  }
}

// The signature for exactly this resource when we hold one; a job-wide legacy
// query from a pre-auth release; otherwise the legacy key (only while
// VITE_PRO_API_KEY is configured). Never more than one of them.
function withJobAuth(url: string, jobId: string, resource: string): string {
  const tok = jobTokens.get(jobId)
  const add = (q: string) => `${url}${url.includes('?') ? '&' : '?'}${q}`
  if (tok?.links) {
    const q = tok.links[resource]
    return q ? add(q) : url
  }
  if (tok?.query) return add(tok.query)
  return withKey(url)
}

export class ProApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
    this.name = 'ProApiError'
  }
}

export async function proErrorText(res: Response): Promise<string> {
  try {
    const body = await res.json()
    return body.detail ?? `${res.status} ${res.statusText}`
  } catch {
    return `${res.status} ${res.statusText}`
  }
}

async function proError(res: Response): Promise<ProApiError> {
  return new ProApiError(res.status, await proErrorText(res))
}

// A Pro request that never reached the backend (service down, or — common in
// the hosted app — Safari refusing to let an https page call an http://127.0.0.1
// backend) rejects with a raw TypeError, not a ProApiError. Callers use this to
// tell "backend unreachable" apart from "backend answered with an error", so the
// UI can explain the former instead of surfacing a bare "Load failed".
export function isProUnreachable(e: unknown): boolean {
  return !(e instanceof ProApiError)
}

// True when PRO_BASE is an http:// backend being called from an https page —
// the mixed-content case the browser blocks even when the backend is running.
export function proMixedContentBlocked(): boolean {
  return typeof window !== 'undefined'
    && window.location.protocol === 'https:'
    && PRO_BASE.startsWith('http://')
}

// 'rendered' = sheets rasterised and viewable, extraction not run yet, so no
// barlist exists and nothing has been billed.
export type ProJobStatus = 'queued' | 'processing' | 'rendered' | 'completed' | 'failed' | string

export interface ProJob {
  job_id: string
  status: ProJobStatus
  message?: string | null
  error?: string | null
  filename?: string | null
  created_at?: string | null
  updated_at?: string | null
  model?: string | null
  ocr?: boolean | null
  // Pages rendered so far. The sheet viewer keys its tabs off this, because a
  // render-only job has no extracted rows to infer page numbers from.
  page_count?: number | null
}

export interface ProArtifact {
  name: string
  exists: boolean
  download_url: string
}

// Barlist row as returned by GET /jobs/{id}/rows — one dict per bar with the
// full BAR_COLUMNS shape from src/export.py, plus _row_idx/_overridden.
export type ProRow = Record<string, string | number | boolean | null>

export async function proHealthOk(): Promise<boolean> {
  try {
    const res = await fetch(`${PRO_BASE}/api/v1/health`)
    if (!res.ok) return false
    const data = (await res.json()) as { ok?: boolean }
    return Boolean(data.ok)
  } catch {
    return false
  }
}

export interface UploadProJobOpts {
  model?: string
  ocr?: boolean
  pages?: string
  // false uploads and renders the sheets only. Rendering is free; extraction
  // calls the model, so it waits for an explicit Generate Barlist.
  extract?: boolean
}

// Model for PRO uploads. Every new PRO job uses Claude Opus 5.5 (the
// live-validated extraction model); the backend applies the same default when a
// client sends none. Sonnet exists only as an explicit TESTING override:
// ?pro_model=sonnet selects it for this browser session (it survives reloads and
// navigation in the tab), ?pro_model=default returns to Opus. No other value can
// select a model, and nothing falls back to Sonnet on its own.
export const PRO_OPUS_MODEL = 'claude-opus-5-5'
export const PRO_DEFAULT_MODEL = PRO_OPUS_MODEL
export const PRO_SONNET_TEST_MODEL = 'claude-sonnet-5-5'
const PRO_MODEL_KEY = 'cnstruct.proModel'

export function proSessionModel(search: string = window.location.search): string {
  try {
    const q = new URLSearchParams(search).get('pro_model')
    if (q === 'sonnet') sessionStorage.setItem(PRO_MODEL_KEY, PRO_SONNET_TEST_MODEL)
    else if (q === 'default' || q === 'opus') sessionStorage.removeItem(PRO_MODEL_KEY)
    return sessionStorage.getItem(PRO_MODEL_KEY) === PRO_SONNET_TEST_MODEL
      ? PRO_SONNET_TEST_MODEL : PRO_DEFAULT_MODEL
  } catch {
    return PRO_DEFAULT_MODEL
  }
}

export async function uploadProJob(file: File, opts: UploadProJobOpts = {}): Promise<ProJob> {
  const fd = new FormData()
  fd.append('file', file)
  fd.append('model', opts.model ?? proSessionModel())
  fd.append('ocr', opts.ocr ? 'true' : 'false')
  fd.append('pages', opts.pages ?? '')
  fd.append('extract', opts.extract === false ? 'false' : 'true')
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/upload`, { method: 'POST', headers: await proHeaders(), body: fd })
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<ProJob>
}

// Run extraction on a job whose sheets are already rendered. This is the call
// that spends credits, so it is deliberately separate from upload and fires
// only from an explicit user action.
export async function extractProJob(jobId: string): Promise<ProJob> {
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/extract`,
    { method: 'POST', headers: await proHeaders() },
  )
  if (!res.ok) throw new ProApiError(res.status, await proErrorText(res))
  return res.json() as Promise<ProJob>
}

export async function getProJob(jobId: string): Promise<ProJob> {
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}`, { headers: await proHeaders() })
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<ProJob>
}

export async function listProJobs(limit = 20): Promise<ProJob[]> {
  const res = await fetch(`${PRO_BASE}/api/v1/jobs?limit=${limit}`, { headers: await proHeaders() })
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<ProJob[]>
}

export async function getProArtifacts(jobId: string): Promise<ProArtifact[]> {
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/artifacts`, { headers: await proHeaders() })
  if (!res.ok) throw await proError(res)
  const data = (await res.json()) as { artifacts?: ProArtifact[] | null }
  // Defensive: a missing/null artifacts field must not white-screen the PRO
  // view (downloads memo does artifacts.filter on whatever lands in state).
  return data.artifacts ?? []
}

// Latest pipeline progress milestone. Stages (src/pipeline.py): rendering_pdf
// (5%) → routing_pages (10%) → extracting (10–80%, carries page_current/total)
// → cross_page (82%) → calculating (90%) → done (100%).
export interface ProProgressEvent {
  stage: string
  message: string | null
  pct: number
  page_current: number | null
  page_total: number | null
}

export async function getProProgress(jobId: string): Promise<ProProgressEvent | null> {
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/progress`, { headers: await proHeaders() })
  if (!res.ok) throw await proError(res)
  const data = (await res.json()) as { latest_event?: ProProgressEvent | null }
  return data.latest_event ?? null
}

/**
 * The extraction's audit record, used only for structure/detail context
 * regions. Returns null rather than throwing when a job has none — this is
 * supplementary context and must never block the barlist.
 */
export async function getProAudit(jobId: string): Promise<unknown> {
  try {
    const res = await fetch(
      `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/download/audit.json`,
      { headers: await proHeaders() },
    )
    return res.ok ? await res.json() : null
  } catch {
    return null
  }
}

/** One extracted cage parameter behind a withheld cage, with its provenance. */
export interface ProEngineReviewValue {
  field: string
  verbatim?: string | null
  authority?: string | null
  source_ref?: string | null
  bar_size?: string | null
  spacing?: string | null
}

/**
 * A cage the pipeline withheld from fabrication (INPUT_BLOCKED / ENGINE_REFUSED).
 * A review item, never a bar: it has no fabrication rows and is never
 * approval-ready until a detailer resolves it.
 */
/** Where a refused cage was read: the job and its drawing page (1-based),
 *  so the opened form can show the drawing beside it. */
export interface TakeoffCardSource {
  jobId: string
  page: number | null
  /** The withheld cage the card came from (structure ref + review status), so
   *  Generate can bank the values typed to finish it. */
  cage?: { structureRef: string | null; status: string }
}

export interface ProEngineReview {
  page_number: number | null
  structure_ref: string | null
  structure_label: string | null
  plan_code: string | null
  status: string
  reason: string | null
  problems: string[]
  extracted_values: ProEngineReviewValue[]
  withheld_rows: number
  cross_pass_conflict: boolean
  fabrication_rows: number
  approval_ready: boolean
  /** Pre-fill for the Classic form, present when enough of the cage was read
   *  (PRO cage_engine.template_card). Read values only: a missing required
   *  field is absent here and listed in missing_required, never defaulted. */
  template_card?: ProTemplateCard | null
}

export interface ProTemplateCardField {
  value: string | number | null
  class: 'OBSERVED' | 'INFERRED' | 'COMPANY_STANDARD' | 'UNRESOLVED'
  evidence: string | null
  conflict?: (string | number)[]
}

/** Which withheld cage a card came from; the backend keys the completion to it. */
export interface ProCageSource {
  jobId: string
  pageNumber: number | null
  structureRef: string | null
  status: string
}

/**
 * Bank the values a detailer typed to finish a withheld cage (the label that
 * pairs with the refused read). Best-effort: it never blocks Generate.
 */
export async function recordCageCompletion(
  src: ProCageSource, inputs: Record<string, string>, corrector: string,
): Promise<void> {
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(src.jobId)}/cage-completions`, {
    method: 'POST',
    headers: await proHeaders({ 'content-type': 'application/json' }),
    body: JSON.stringify({
      page_number: src.pageNumber, structure_ref: src.structureRef,
      status: src.status, inputs, corrector,
    }),
  })
  if (!res.ok) throw await proError(res)
}

export interface ProTemplateCard {
  template: string
  fields: Record<string, ProTemplateCardField>
  missing_required: string[]
  conflicts: string[]
  fabrication_rows: 0
  approval_ready: false
}

/**
 * Withheld cages for a job. Works when /rows returns 409 (every cage withheld).
 * Returns [] rather than throwing: an older API without the endpoint must not
 * block the barlist.
 */
export async function getProEngineReview(jobId: string): Promise<ProEngineReview[]> {
  try {
    const res = await fetch(
      `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/engine-review`,
      { headers: await proHeaders() },
    )
    if (!res.ok) return []
    const body = await res.json()
    return Array.isArray(body?.engine_review) ? body.engine_review : []
  } catch {
    return []
  }
}

/**
 * Rows plus withheld cages for the review screen. A 409 from /rows means the
 * job finished with every cage withheld: that resolves to zero rows and the
 * review items, not an error. Any other failure (or a 409 with no review
 * items to show) is rethrown unchanged.
 */
export async function loadProRowsWithReview(
  jobId: string,
): Promise<{ rows: ProRow[]; engineReview: ProEngineReview[] }> {
  try {
    const data = await getProRows(jobId)
    return { rows: data.rows, engineReview: data.engine_review ?? [] }
  } catch (e) {
    if (e instanceof ProApiError && e.status === 409) {
      const engineReview = await getProEngineReview(jobId)
      if (engineReview.length > 0) return { rows: [], engineReview }
    }
    throw e
  }
}

export interface RowReviewResult {
  ok: boolean
  status: 'confirmed' | 'corrected' | 'revised'
  reviewed_at: string
  changed: Record<string, { old_value: string; new_value: string }>
  /** Derived values the engine refreshed as a consequence of the correction. */
  recalculated: Record<string, string>
  row_key: string | null
  banked: boolean
  bank_error: string | null
}

/**
 * Record a human review of one barlist row.
 *
 * Confirm carries no field changes. Correct carries every field the reviewer
 * changed in ONE call, so it lands as a single coherent review decision
 * rather than a series of anonymous edits.
 */
export async function reviewProRow(
  jobId: string,
  rowIdx: number,
  body: {
    action: 'confirm' | 'correct' | 'revise'
    fields?: Record<string, string>
    note?: string
    corrector?: string
    /** Where the reviewer checked the row (rendered page pixels). Provenance
     *  only: the server stores it beside the pipeline evidence snapshot and
     *  never turns it into the row's BBox. Ignored by servers before PR #4. */
    evidence_location?: { page: number; bbox: [number, number, number, number] }
  },
): Promise<RowReviewResult> {
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/rows/${rowIdx}/review`,
    { method: 'POST', headers: await proHeaders({ 'content-type': 'application/json' }), body: JSON.stringify(body) },
  )
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<RowReviewResult>
}

// ── Evidence-linked review (VistaProgram src/row_evidence.py) ──────────────
// Machine evidence status says how well the PIPELINE located a row on the
// drawing. It is independent of the human review status: a 'confirmed'
// evidence box is not a confirmed row.

export type ProEvidenceStatus = 'confirmed' | 'approximate' | 'missing'

export interface ProEvidenceLocation {
  page: number
  /** [x, y, w, h] in rendered page pixels (pages/page_NNN.png). */
  bbox: [number, number, number, number]
  /** Only exact locations may be drawn as the row's own evidence. */
  exact: boolean
  source: string
  text: string
}

export interface ProRowEvidence {
  status: ProEvidenceStatus
  reason: string
  page: number | null
  text: string
  locations: ProEvidenceLocation[]
}

export interface ProReviewEvidenceRecord {
  pipeline: ProRowEvidence
  reviewer_location: { page: number; bbox: [number, number, number, number]; source: 'reviewer' } | null
}

export interface ProEvidenceAt {
  job_id: string
  page: number
  x: number
  y: number
  /** Rows whose exact box contains the point, smallest box first. */
  hits: { row_idx: number; evidence_status: ProEvidenceStatus; area: number }[]
  /** Rows with a box there the pipeline flagged as ambiguous. */
  candidates: { row_idx: number; evidence_status: ProEvidenceStatus }[]
  /** Rows with drawing text on this page but no box at all. */
  page_only: number[]
}

/**
 * Drawing -> barlist: which rows have recorded evidence at (x, y) on `page`
 * (rendered page pixels). Returns null when the server predates the endpoint
 * (404 on the route itself), so the UI can say so instead of guessing.
 */
export async function getProEvidenceAt(
  jobId: string, page: number, x: number, y: number, pad = 0,
): Promise<ProEvidenceAt | null> {
  const q = new URLSearchParams({ page: String(page), x: String(x), y: String(y), pad: String(pad) })
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/evidence/at?${q}`,
    { headers: await proHeaders() },
  )
  if (res.status === 404) {
    const body = await res.clone().json().catch(() => null) as { detail?: string } | null
    // FastAPI's unknown-route 404 says "Not Found"; a missing job says "Job not found".
    if (!body || body.detail === 'Not Found') return null
  }
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<ProEvidenceAt>
}

export async function clearProRowReview(jobId: string, rowIdx: number): Promise<void> {
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/rows/${rowIdx}/review`,
    { method: 'DELETE', headers: await proHeaders() },
  )
  if (!res.ok) throw await proError(res)
}

export interface ProSheetIdentity {
  page: number
  sheet_number: string | null
  sheet_title: string | null
  /** 'pdf_text' — deterministic text-layer read, never a model. */
  source: string | null
  confidence: 'high' | 'medium' | 'low' | 'none'
}

/**
 * Sheet identity read from the PDF text layer at render time. Available as
 * soon as a job renders, so the sheet list is scannable without extraction.
 * Returns [] for older jobs rendered before this existed.
 */
export async function getProSheets(jobId: string): Promise<ProSheetIdentity[]> {
  try {
    const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/sheets`,
      { headers: await proHeaders() })
    if (!res.ok) return []
    const data = (await res.json()) as { sheets?: ProSheetIdentity[] }
    return data.sheets ?? []
  } catch {
    return []
  }
}

export async function getProRows(
  jobId: string,
): Promise<{ total: number; rows: ProRow[]; engine_review?: ProEngineReview[] }> {
  // no-store: the backend applies clearance approvals when it serves rows, so a
  // cached copy could show a cut as withheld after release, or released after withdrawal.
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/rows`, {
    headers: await proHeaders(), cache: 'no-store',
  })
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<{ total: number; rows: ProRow[]; engine_review?: ProEngineReview[] }>
}

// download_url from the API is a relative path (e.g.
// "/api/v1/jobs/CN_.../download/barlist.csv") — resolve it against PRO_BASE.
export function proArtifactUrl(downloadUrl: string): string {
  // download_url carries the job id: /api/v1/jobs/<id>/download/<name>
  const parts = downloadUrl.split('/')
  const jobId = decodeURIComponent(parts[4] ?? '')
  const name = decodeURIComponent(parts[6] ?? '')
  return withJobAuth(`${PRO_BASE}${downloadUrl}`, jobId, `download/${name}`)
}

// Rendered page image (page is 1-based) — the source drawing for the
// evidence-linked review view.
export function proPageImageUrl(jobId: string, page: number): string {
  return withJobAuth(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/pages/${page}`, jobId, `pages/${page}`)
}

// On-the-fly Excel export of the barlist (openpyxl server-side).
export function proXlsxUrl(jobId: string): string {
  return withJobAuth(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/export/xlsx`, jobId, 'export/xlsx')
}

// Override one field of one barlist row. Overrides persist in the job store
// and are merged into GET /rows. `feedToGold` marks the correction as a
// (predicted, corrected) training pair for the retrieval-memory flywheel;
// `note` is the reviewer's explanation, stored with the override so gold
// pairs carry the reasoning (older backends ignore the extra field).
export async function overrideProRow(
  jobId: string,
  rowIdx: number,
  field: string,
  newValue: string,
  feedToGold = false,
  note = '',
): Promise<void> {
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/rows/${rowIdx}`, {
    method: 'PATCH',
    headers: await proHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ field, new_value: newValue, feed_to_gold: feedToGold, note }),
  })
  if (!res.ok) throw await proError(res)
}

// ── Customer-feedback review (weekly triage) ─────────────────────────────────
// Every customer row edit is feedback the team reviews weekly. Each edit gets
// a triage outcome; only 'gold' teaches the retrieval memory on rebuild.
// 'bug' flags an engine issue to fix, 'dismissed' is no-action, 'pending' is
// untriaged. Job-level sentiment (the "didn't feel good about this" signal)
// rides alongside so whole-barlist distrust is visible next to the edits.

export type TriageStatus = 'pending' | 'gold' | 'bug' | 'dismissed'

export interface FeedbackCorrection {
  job_id: string
  filename: string | null
  row_idx: number
  field: string
  old_value: string | null
  new_value: string | null
  note: string | null
  feed_to_gold: number
  curation_status: TriageStatus
  created_at: string | null
}

export interface JobFeedback {
  job_id: string
  filename?: string | null
  low_confidence: boolean
  comment: string | null
  updated_at?: string | null
}

export interface FeedbackCorrectionKey {
  job_id: string
  row_idx: number
  field: string
}

export async function listFeedback(): Promise<{ corrections: FeedbackCorrection[]; jobFeedback: JobFeedback[] }> {
  const res = await fetch(`${PRO_BASE}/api/v1/feedback/corrections`, { headers: await proHeaders() })
  if (!res.ok) throw await proError(res)
  const data = (await res.json()) as { corrections: FeedbackCorrection[]; job_feedback: JobFeedback[] }
  return { corrections: data.corrections, jobFeedback: data.job_feedback }
}

export async function triageFeedback(
  items: FeedbackCorrectionKey[],
  status: TriageStatus,
): Promise<number> {
  const res = await fetch(`${PRO_BASE}/api/v1/feedback/corrections/triage`, {
    method: 'POST',
    headers: await proHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ items, status }),
  })
  if (!res.ok) throw await proError(res)
  const data = (await res.json()) as { updated: number }
  return data.updated
}

// Rebuild the retrieval corpus from the gold-triaged edits — the moment
// approved feedback starts influencing future takeoffs.
export async function rebuildFeedbackCorpus(): Promise<{ entries: number; corpus_path: string }> {
  const res = await fetch(`${PRO_BASE}/api/v1/feedback/corpus/rebuild`, { method: 'POST', headers: await proHeaders() })
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<{ entries: number; corpus_path: string }>
}

// ── Bug list ─────────────────────────────────────────────────────────────────
// Edits triaged 'bug' become engine issues to fix, tracked open → resolved.

export type BugStatus = 'open' | 'resolved'

export interface BugItem {
  job_id: string
  filename: string | null
  row_idx: number
  field: string
  old_value: string | null
  new_value: string | null
  note: string | null
  created_at: string | null
  status: BugStatus
  resolution: string | null
  resolved_at: string | null
}

export async function listBugs(status?: BugStatus): Promise<{ bugs: BugItem[]; open: number }> {
  const qs = status ? `?status=${status}` : ''
  const res = await fetch(`${PRO_BASE}/api/v1/bugs${qs}`, { headers: await proHeaders() })
  if (!res.ok) throw await proError(res)
  const data = (await res.json()) as { bugs: BugItem[]; open: number }
  return { bugs: data.bugs, open: data.open }
}

export async function setBugStatus(
  items: FeedbackCorrectionKey[],
  status: BugStatus,
  resolution = '',
): Promise<number> {
  const res = await fetch(`${PRO_BASE}/api/v1/bugs/status`, {
    method: 'POST',
    headers: await proHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ items, status, resolution }),
  })
  if (!res.ok) throw await proError(res)
  const data = (await res.json()) as { updated: number }
  return data.updated
}

// The customer's overall read on a barlist — "didn't feel good about this one" —
// separate from per-row edits.
export async function getJobFeedback(jobId: string): Promise<JobFeedback> {
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/feedback`, { headers: await proHeaders() })
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<JobFeedback>
}

export async function setJobFeedback(
  jobId: string,
  lowConfidence: boolean,
  comment: string,
): Promise<void> {
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/feedback`, {
    method: 'PUT',
    headers: await proHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ low_confidence: lowConfidence, comment }),
  })
  if (!res.ok) throw await proError(res)
}

// Clear NeedsReview flags — all rows, or only the currently-flagged ones.
export async function acceptProRows(jobId: string, reviewedOnly: boolean): Promise<{ accepted: number }> {
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/accept?reviewed_only=${reviewedOnly}`,
    { method: 'POST', headers: await proHeaders() },
  )
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<{ accepted: number }>
}

// Poll a job until it reaches a terminal state, calling onUpdate after every
// poll. Simple + robust beats SSE for a first cut — no EventSource
// reconnect/CORS edge cases to chase. Returns the final job.
export async function pollProJob(
  jobId: string,
  onUpdate: (job: ProJob) => void,
  opts: { intervalMs?: number; timeoutMs?: number; signal?: AbortSignal } = {},
): Promise<ProJob> {
  const intervalMs = opts.intervalMs ?? 2000
  const timeoutMs = opts.timeoutMs ?? 20 * 60 * 1000
  const start = Date.now()
  for (;;) {
    if (opts.signal?.aborted) throw new ProApiError(0, 'Polling cancelled.')
    const job = await getProJob(jobId)
    onUpdate(job)
    // 'rendered' is terminal too: the sheets are ready and nothing further
    // happens until the user asks for extraction, so polling on would spin.
    if (job.status === 'completed' || job.status === 'failed'
        || job.status === 'rendered') return job
    if (Date.now() - start > timeoutMs) {
      throw new ProApiError(0, 'Timed out waiting for the job to finish.')
    }
    await new Promise((r) => setTimeout(r, intervalMs))
  }
}

// ── Plan workspace: markups + per-page scale (Track B2) ─────────────────────
// Markup geometry is canonical PAGE space; the source PDF is never modified.

import type { Markup } from './lib/markup'
import { sanitizeMarkups } from './lib/markup'

export async function listProMarkups(jobId: string, page?: number): Promise<Markup[]> {
  const qs = page == null ? '' : `?page=${page}`
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/markups${qs}`,
    { headers: await proHeaders() })
  if (!res.ok) throw await proError(res)
  const data = (await res.json()) as { markups?: unknown }
  return sanitizeMarkups(data.markups)
}

export async function saveProMarkup(jobId: string, m: Markup): Promise<void> {
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/markups/${encodeURIComponent(m.id)}`,
    {
      method: 'PUT',
      headers: await proHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        page: m.page, type: m.type, geometry: m.geometry,
        source: m.source, metadata: m.metadata,
      }),
    },
  )
  if (!res.ok) throw await proError(res)
}

export async function deleteProMarkup(jobId: string, markupId: string): Promise<void> {
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/markups/${encodeURIComponent(markupId)}`,
    { method: 'DELETE', headers: await proHeaders() },
  )
  if (!res.ok) throw await proError(res)
}

export async function clearProMarkups(jobId: string, page: number): Promise<number> {
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/markups?page=${page}`,
    { method: 'DELETE', headers: await proHeaders() },
  )
  if (!res.ok) throw await proError(res)
  return ((await res.json()) as { deleted?: number }).deleted ?? 0
}

export interface ProCalibration {
  inches_per_page_px: number
  ref_page_px: number
  ref_inches: number
  // Track B4: where this page's scale came from and how far to trust it.
  source?: string
  status?: string
  label?: string
  scale_factor?: number | null
  confidence?: number | null
  created_at?: string
  updated_at?: string
}

/** Rendered pixel size AND paper size for one page — the pair needed to turn a
 *  stated architectural scale into a measuring basis. */
export interface ProPageInfo {
  page: number
  width_px: number
  height_px: number
  width_pt: number | null
  height_pt: number | null
  px_per_paper_inch: number | null
}

export async function getProPageInfo(jobId: string, page: number): Promise<ProPageInfo> {
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/pages/${page}/info`,
    { headers: await proHeaders() },
  )
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<ProPageInfo>
}

export async function getProCalibrations(jobId: string): Promise<Record<number, ProCalibration>> {
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/calibration`,
    { headers: await proHeaders() })
  if (!res.ok) throw await proError(res)
  const data = (await res.json()) as { pages?: Record<string, ProCalibration> }
  const out: Record<number, ProCalibration> = {}
  for (const [k, v] of Object.entries(data.pages ?? {})) out[Number(k)] = v
  return out
}

export async function saveProCalibration(
  jobId: string, page: number, cal: ProCalibration,
): Promise<{ ok: boolean; skipped_reason?: string | null }> {
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/calibration/${page}`,
    {
      method: 'PUT',
      headers: await proHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(cal),
    },
  )
  if (!res.ok) throw await proError(res)
  // ok:false is not an error — it means a suggested scale declined to
  // overwrite one a human confirmed.
  return res.json() as Promise<{ ok: boolean; skipped_reason?: string | null }>
}

export async function clearProCalibration(jobId: string, page: number): Promise<void> {
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/calibration/${page}`,
    { method: 'DELETE', headers: await proHeaders() },
  )
  if (!res.ok) throw await proError(res)
}

// ── Engineering clearance approval ──────────────────────────────────────────
// Contract: VistaProgram docs/CLEARANCE_APPROVAL.md. A cage vertical /
// longitudinal whose end clearance is not on the drawing runs on the engine's
// default and its cut is withheld. An authorized reviewer approves the actual
// clearance value; the backend re-runs the engine and decides whether the cut
// is released. Nothing here decides that, and no request carries a reviewer
// identity: the backend takes it from the verified session.

export type ProClearanceSource = 'drawing' | 'company_default' | 'unresolved' | 'inferred'
export type ProClearanceFieldState = 'stated' | 'missing' | 'approved' | 'superseded' | 'revoked'
export type ProClearanceField =
  | 'top_clear_in' | 'bot_clear_in'                          // end clearances (inches)
  | 'spiral_end_turns'                                       // spiral finishing turns each end (turns)
  | 'brace_leg_in' | 'brace_count'                           // rack braces (inches, bars)
  | 'inlet_height_in' | 'inlet_count'                        // G inlet: height for every bar (inches), count (inlets)

/** How a held value is decided: type a value in range, pick one shown option, or confirm the one shown. */
export type ProHeldKind = 'enter' | 'choose' | 'confirm'

export interface ProHeldOption {
  value: number
  /** drawing = printed on the drawing; shop_convention = Vista's confirmed rule; shop_default = shown estimate. */
  source: 'drawing' | 'shop_convention' | 'shop_default' | string
  label: string
  rule_id?: string | null
  class?: string | null
  evidence?: string | null
}

export interface ProClearanceDimension {
  field: string
  value: number | string | null
  class?: string | null
  source: ProClearanceSource
  authority?: string | null
  verbatim?: string | null
  source_ref?: string | null
  needs_approval?: boolean
  state?: ProClearanceFieldState
  engine_default_in?: number
  head_id?: number | null
  approved_value_in?: number | null
  decided_by?: string | null
  decided_at?: string | null
  /** Held-value fields (spiral turns, brace legs / count). Clearances carry them too. */
  label?: string
  kind?: ProHeldKind
  unit?: 'in' | 'turns' | 'bars' | string
  min?: number
  max?: number
  options?: ProHeldOption[]
  value_origin?: string | null
  rule_id?: string | null
  why?: string | null
  printed?: { value: number | null; class?: string | null; evidence?: string | null } | null
}

export interface ProClearanceItem {
  structure_key: string
  structure_ref: string | null
  structure_label: string | null
  page_number: number | null
  family: string
  family_label: string
  row_idx: number | null
  /** null on an item that covers a whole structure (inlet height, inlet / cage count). */
  bar: { mark: string | null; size: string | null; quantity: number | null; shape: string } | null
  estimated_length: string | null
  /** The cage extent a clearance is measured from; null for spiral / brace items. */
  extent: ProClearanceDimension | null
  clearances: ProClearanceDimension[]
  /** `approximate`: the drawing texts recorded for a row the extraction could not tie to one place. */
  evidence: { text: string | null; bbox: string | null; page: number | null; review_reasons: string[]; approximate?: string[] }
  other_restrictions: string[]
  calc_fingerprint: string
  drawing_revision: string | null
  /** The backend's verdict. `released` is the ONLY thing that means a cut is approved. */
  outcome: {
    released: boolean; cut_length: string | null; cut_length_in: number | null; blockers: string[]
    /** Inlet height: every bar of the inlet is released (or held) together. */
    rows?: number | null
    /** Inlet count once approved; it changes no bar. */
    inlet_count?: number | null
  }
}

export interface ProClearanceDecision {
  id: number
  job_id: string
  structure_key: string
  family: string
  field: ProClearanceField
  action: 'approve' | 'revoke'
  value_in: number | null
  reason: string
  reviewer_id: string
  reviewer_kind: string
  decided_at: string
  calc_fingerprint: string
  drawing_revision: string
  /** JSON: what the reviewer was shown when deciding (value, source, the drawing's words). Empty on a withdrawal or an older decision. */
  original_evidence?: string | null
}

export interface ProClearanceState {
  job_id: string
  items: ProClearanceItem[]
  history: ProClearanceDecision[]
  can_approve: boolean
  reviewer: { id: string; kind: string } | null
  limits: { min_in: number; max_in: number; engine_default_in: number }
}

export interface ProClearanceResult extends ProClearanceState {
  decision: ProClearanceDecision
  /** false = this request_id was already recorded; nothing new was written. */
  created: boolean
}

/**
 * Clearance approvals for a job, or null when the backend has no such endpoint
 * (a PRO release from before the approval API): the panel then stays hidden
 * instead of breaking the review screen. Never cached.
 */
export async function getProClearanceApprovals(jobId: string): Promise<ProClearanceState | null> {
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/clearance-approvals`,
    { headers: await proHeaders(), cache: 'no-store' },
  )
  if (res.status === 404 || res.status === 405) return null
  if (!res.ok) throw await proError(res)
  // Anything that is not the contract's shape (a proxy page, another service
  // answering 200) is treated as "no approval API here", never rendered.
  const body = await res.json().catch(() => null) as Partial<ProClearanceState> | null
  if (!body || !Array.isArray(body.items) || !Array.isArray(body.history) || !body.limits) return null
  return body as ProClearanceState
}

/** Fields of an approval request. There is deliberately no reviewer field. */
export interface ProClearanceApproveBody {
  structure_key: string
  family: string
  field: ProClearanceField
  value_in: number | null
  confirm_value_in: number | null
  /** The cage the reviewer ticked, or '' when they did not confirm it. */
  confirm_structure_ref: string
  reason: string
  /** The calculation and the latest decision the reviewer was shown. */
  calc_fingerprint: string
  expected_head_id: number | null
  /** One per decision; resending the same id never records twice. */
  request_id: string
}

export async function approveProClearance(jobId: string, body: ProClearanceApproveBody): Promise<ProClearanceResult> {
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/clearance-approvals`,
    { method: 'POST', headers: await proHeaders({ 'content-type': 'application/json' }), body: JSON.stringify(body) },
  )
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<ProClearanceResult>
}

export interface ProClearanceRevokeBody {
  structure_key: string
  family: string
  field: ProClearanceField
  reason: string
  expected_head_id: number | null
  request_id: string
}

export async function revokeProClearance(jobId: string, body: ProClearanceRevokeBody): Promise<ProClearanceResult> {
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/clearance-approvals/revoke`,
    { method: 'POST', headers: await proHeaders({ 'content-type': 'application/json' }), body: JSON.stringify(body) },
  )
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<ProClearanceResult>
}
