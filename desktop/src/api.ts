import type { Bar, CutPlan, FormState, GenerateResult, TemplateSchema } from './types'

// Empty base = same-origin (dev proxy). In production builds VITE_API_BASE
// points at the hosted API (see .env.production / the Vercel project env),
// e.g. VITE_API_BASE=https://cnstruct-api.fly.dev.
const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? ''

// Attach the Clerk session token so the API can verify the signed-in user.
// @clerk/clerk-react exposes window.Clerk; no session sends no header, which
// the local dev backend (no CLERK_DOMAIN) accepts.
type ClerkWindow = { Clerk?: { session?: { getToken: () => Promise<string | null> } } }
export async function authHeaders(): Promise<Record<string, string>> {
  const clerk = (window as unknown as ClerkWindow).Clerk
  const token = clerk?.session ? await clerk.session.getToken() : null
  return token ? { Authorization: `Bearer ${token}` } : {}
}

async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { headers: await authHeaders() })
  if (!res.ok) throw await apiError(res)
  return res.json() as Promise<T>
}

async function errorText(res: Response): Promise<string> {
  try {
    const body = await res.json()
    return body.detail ?? `${res.status} ${res.statusText}`
  } catch {
    return `${res.status} ${res.statusText}`
  }
}

// Error that carries the HTTP status, so callers can special-case 401
// (re-authenticate) and 402 (plan required -> show upgrade) instead of dumping a
// raw string. Use `err instanceof ApiError && err.status === 402`.
export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
    this.name = 'ApiError'
  }
}

async function apiError(res: Response): Promise<ApiError> {
  return new ApiError(res.status, await errorText(res))
}

export interface Me {
  user_id: string | null
  email?: string | null
  plan: string
  is_admin: boolean
}

export async function fetchMe(): Promise<Me> {
  return getJSON<Me>('/api/me')
}

// ── Business profile ─────────────────────────────────────────────────────────
// The user's saved identity: signed-in person + company details + logo. Drives
// the export title block and auto-fills the "detailer", so there is no Detailer
// form field. `logo` is a base64 data URI ("data:image/png;base64,...").
export interface Profile {
  detailer_name: string
  detailer_title: string
  business_name: string
  logo: string
  address: string
  city_state_zip: string
  phone: string
  email: string
  website: string
  license_no: string
}

export const EMPTY_PROFILE: Profile = {
  detailer_name: '', detailer_title: '', business_name: '', logo: '',
  address: '', city_state_zip: '', phone: '', email: '', website: '', license_no: '',
}

export async function fetchProfile(): Promise<Profile> {
  const data = await getJSON<{ profile: Partial<Profile> }>('/api/profile')
  return { ...EMPTY_PROFILE, ...data.profile }
}

export async function saveProfile(profile: Profile): Promise<Profile> {
  const res = await fetch(`${BASE}/api/profile`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ profile }),
  })
  if (!res.ok) throw await apiError(res)
  const data = (await res.json()) as { profile: Partial<Profile> }
  return { ...EMPTY_PROFILE, ...data.profile }
}

// A circular-cage callout in shop lingo -> the form fields it fills. The
// engine owns the reader; this just hands the text over and applies what
// comes back. `understood` is the one-line receipt shown under the box.
export interface CageCalloutOption {
  label: string
  fields: Record<string, string | number>
}
export interface CageCalloutConfirm {
  id: string
  fields: string[]
  message: string
  options: CageCalloutOption[]
}
export interface CageCalloutMissing {
  field: string
  label: string
  message: string
}
// Structured ring schedule: top / middle / bottom zones as the callout said
// them. `engine_schedule` is the terse form the engine places, or null when
// the engine cannot place this layout (then Ring Schedule is not filled).
export interface CageRingPlan {
  bar_size: string | null
  top: { count: number; within_in?: number; spacing_in?: number; extra?: boolean } | null
  middle: { spacing_in?: number; evenly_spaced_count?: number; count?: number } | null
  bottom: { count: number; within_in?: number } | null
  extra_each_end: number
  zones: [number | null, number][] | null
  engine_schedule: string | null
  representable: boolean
  unplaceable: string[]
  total_rings?: number
  /** A confirmation id that must be settled before the schedule is used. */
  pending?: string
}
export interface CageCalloutResult {
  fields: Record<string, string | number>
  understood: string[]
  unparsed: string
  // Older API builds omit these; the box treats them as empty.
  needs_confirmation?: CageCalloutConfirm[]
  missing?: CageCalloutMissing[]
  notes?: string[]
  ring_plan?: CageRingPlan | null
}

export async function parseCageCallout(
  text: string, current?: Record<string, number>,
): Promise<CageCalloutResult> {
  const res = await fetch(`${BASE}/api/cage/callout`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify(current ? { text, current } : { text }),
  })
  if (!res.ok) throw await apiError(res)
  return (await res.json()) as CageCalloutResult
}

export async function startCheckout(): Promise<string> {
  const res = await fetch(`${BASE}/api/billing/checkout`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
  })
  if (!res.ok) throw await apiError(res)
  return (await res.json()).url as string
}

// Open the Stripe billing portal so a subscriber can update their card, view
// invoices, or cancel. Returns the portal URL to redirect to.
export async function startPortal(): Promise<string> {
  const res = await fetch(`${BASE}/api/billing/portal`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
  })
  if (!res.ok) throw await apiError(res)
  return (await res.json()).url as string
}

export async function fetchTemplates(): Promise<string[]> {
  const data = await getJSON<{ templates: string[] }>('/api/templates')
  return data.templates
}

// Retry instead of erroring on the first failure, so a deploy rollover or a
// transient blip doesn't drop the user on an error screen. onTry fires before
// each attempt so the UI can show progress. The ~90s budget is inherited from
// the retired desktop sidecar (Gatekeeper scan + PyInstaller extraction on
// first launch); the Fly API keeps a machine warm, so it is now far longer
// than needed and could be trimmed.
export async function fetchTemplatesReady(
  attempts = 90,
  delayMs = 1000,
  onTry?: (attempt: number) => void,
): Promise<string[]> {
  let lastErr: unknown
  for (let i = 0; i < attempts; i++) {
    onTry?.(i + 1)
    try {
      return await fetchTemplates()
    } catch (e) {
      lastErr = e
      await new Promise((r) => setTimeout(r, delayMs))
    }
  }
  throw lastErr
}

// The stored engine run behind a Classic barlist (read-only). Used to check a
// restored draft's run still exists and matches before approval or export.
export interface ClassicSourceRecord {
  id: string
  kind: string
  template: string
  inputs: FormState
  source_input_revision: string
  engine_version: string
}
export async function getClassicEvidence(id: string): Promise<ClassicSourceRecord> {
  return getJSON<ClassicSourceRecord>(`/api/classic/evidence/${encodeURIComponent(id)}`)
}

export async function fetchTemplateSchema(name: string): Promise<TemplateSchema> {
  return getJSON<TemplateSchema>(`/api/templates/${encodeURIComponent(name)}`)
}

// Search index for the find-by-sheet box: Caltrans plan sheets + detailer
// terms per template (e.g. "D89A" or "wingwall" -> the right structure).
export interface TemplateIndexEntry {
  name: string
  plans: string[]
  terms: string[]
}

export async function fetchTemplateIndex(): Promise<TemplateIndexEntry[]> {
  const data = await getJSON<{ entries: TemplateIndexEntry[] }>('/api/templates/index')
  return data.entries
}

export async function generateBarlist(
  template: string,
  inputs: FormState,
): Promise<GenerateResult> {
  const res = await fetch(`${BASE}/api/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ template, inputs, call_ai: false }),
  })
  if (!res.ok) throw await apiError(res)
  return res.json() as Promise<GenerateResult>
}

export type ExportFormat = 'csv' | 'pdf' | 'xml' | 'xlsx' | 'dxf' | 'ifc'

// ── Standalone Cut Plan: hand-entered fabrication tags ───────────────────────
// No template and no barlist — just what is written on the tags.

export interface CutTag {
  mark: string
  size: string
  length: string   // feet-inches ("5-6", 5'-6") or decimal feet
  qty: number | string
}

interface CutTagOpts { stockLenFt?: number; kerfIn?: number }

function tagBody(tags: CutTag[], opts: CutTagOpts) {
  return {
    tags: tags.map((t) => ({
      mark: t.mark ?? '',
      size: t.size ?? '',
      length: t.length ?? '',
      qty: Number(t.qty) || 0,
    })),
    stock_len_ft: opts.stockLenFt ?? 60.0,
    kerf_in: opts.kerfIn ?? 0.0,
  }
}

export async function fetchCutPlanFromTags(
  tags: CutTag[],
  opts: CutTagOpts = {},
): Promise<CutPlan> {
  const res = await fetch(`${BASE}/api/cut-plan/tags`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify(tagBody(tags, opts)),
  })
  if (!res.ok) throw await apiError(res)
  return res.json() as Promise<CutPlan>
}

// Paid fallback for a tag the in-browser OCR could not read. One photo per
// call: this bills the owner's Anthropic key, so it runs only on the tags that
// actually need it, never the whole batch.
export interface TagRead {
  size: string
  length: string
  qty: string
  mark: string
  uncertain: string[]
  note: string
  usage?: { input_tokens: number; output_tokens: number }
}

export async function readTagWithAI(imageDataUrl: string): Promise<TagRead> {
  const res = await fetch(`${BASE}/api/cut-plan/read-tag`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ image: imageDataUrl }),
  })
  if (!res.ok) throw await apiError(res)
  return res.json() as Promise<TagRead>
}

export async function downloadCutPlanTags(
  tags: CutTag[],
  opts: CutTagOpts = {},
): Promise<void> {
  const res = await fetch(`${BASE}/api/export/cutplan-tags`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify(tagBody(tags, opts)),
  })
  if (!res.ok) throw await apiError(res)

  const blob = await res.blob()
  const filename = filenameFromDisposition(res.headers.get('Content-Disposition')) ?? 'cut_plan.csv'
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
export type DxfFlavor = 'modern' | 'legacy'

// Target CAD programs for the 3D export. Each maps to the file format + DXF
// flavor that program actually opens: "modern" = R2018+MESH (AutoCAD 2018+),
// "legacy" = R2000+POLYFACE (readable by every DXF viewer since ~2000,
// incl. DesignCAD 3D Max), IFC = BIM tools.
export interface CadTarget {
  label: string
  format: 'dxf' | 'ifc'
  flavor?: DxfFlavor
}
export const CAD_TARGETS: CadTarget[] = [
  { label: 'AutoCAD 2018+', format: 'dxf', flavor: 'modern' },
  { label: 'AutoCAD 2000–2017', format: 'dxf', flavor: 'legacy' },
  { label: 'DesignCAD', format: 'dxf', flavor: 'legacy' },
  { label: 'TurboCAD', format: 'dxf', flavor: 'legacy' },
  { label: 'BricsCAD / DraftSight', format: 'dxf', flavor: 'modern' },
  { label: 'SketchUp', format: 'dxf', flavor: 'legacy' },
  { label: 'Autodesk Viewer (web)', format: 'dxf', flavor: 'modern' },
  { label: 'Revit (IFC)', format: 'ifc' },
  { label: 'Tekla Structures (IFC)', format: 'ifc' },
  { label: 'Other / universal DXF', format: 'dxf', flavor: 'legacy' },
]

// Templates with a 3D layout in web/rebar3d.py (keep in sync with LAYOUT_REGISTRY).
export const CAD_3D_TEMPLATES = [
  'Box Culvert',
  'Double Box Culvert',
  'Junction Structure',
  'Straight Headwall',
  'L Headwall',
  'Box Culvert Wingwall',
  'Retaining Wall Type 1',
  'G2 Inlet',
  'G2 Inlet Top',
  'G2 Expanded Inlet',
  'G2 Expanded Inlet Top',
  'OS Inlet',
  'OL Inlet',
  'GOL Inlet',
  'GO Inlet',
  'GDO Inlet',
  'GT1 Inlet',
  'GT2 Inlet',
  'GT3 Inlet',
  'GT4 Inlet',
  'Flat Slab',
  'Slab on Grade',
]

// Download a generated barlist as CSV or PDF. Fetches the file from the API and
// triggers a browser download via a temporary object URL.
export async function downloadExport(
  format: ExportFormat,
  template: string,
  inputs: FormState,
  jobInfo: Record<string, string> = {},
  flavor?: DxfFlavor,
  // When the on-screen barlist was edited, pass the current rows so the
  // export reflects the edits (barlist formats only — the 3D exports always
  // rebuild from the engine).
  edited?: { bars: Bar[]; editedBy: string; sourceRunId?: string; sourceInputRevision?: string },
): Promise<void> {
  const qs = format === 'dxf' && flavor ? `?flavor=${flavor}` : ''
  const withRows = edited && format !== 'dxf' && format !== 'ifc'
  const res = await fetch(`${BASE}/api/export/${format}${qs}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({
      template, inputs, job_info: jobInfo, call_ai: false,
      ...(withRows ? { bars: edited.bars, edited_by: edited.editedBy, source_run_id: edited.sourceRunId, source_input_revision: edited.sourceInputRevision } : {}),
    }),
  })
  if (!res.ok) throw await apiError(res)

  const blob = await res.blob()
  const filename = filenameFromDisposition(res.headers.get('Content-Disposition'))
    ?? exportFilename(template, format, jobInfo)

  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

// The AR page (opened on a phone, outside the Clerk wall) needs absolute API
// URLs — same-origin relative paths only work in the desktop app shell.
export const API_BASE = BASE

// Classic review reads the existing immutable evidence, never derives IDs or
// corrections from visual row order. Checking prepares a real CSV through the
// existing export boundary; only the explicit confirmation POST signs it off.
export interface ClassicRowValues {
  mark: string
  size: string
  qty: number
  length_in: number
  shape: string
  bend_type: string
  [field: string]: string | number | null
}
export interface ClassicCorrection {
  id: string
  source_run_id: string
  source_input_revision: string
  source_row_id: string
  original_row: ClassicRowValues
  corrected_row: ClassicRowValues
  changed_fields: string[]
  gold: false
  reviewed: boolean
  review_state: string
  candidate_state: string
}
export interface ClassicCheck {
  source_run_id: string
  source_input_revision: string
  rows: { source_row_id: string; correction_id: string | null;
    final_row?: { review_flag: string };
    trust_state: NonNullable<Bar['trust_state']> }[]
  corrections: ClassicCorrection[]
}

async function classicJSON<T>(path: string, signal: AbortSignal, body?: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    signal, method: body === undefined ? 'GET' : 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  })
  if (!res.ok) throw await apiError(res)
  return res.json() as Promise<T>
}

export async function checkClassicCorrections(template: string, inputs: FormState,
  result: GenerateResult, bars: Bar[], jobInfo: Record<string, string>, signal: AbortSignal): Promise<ClassicCheck> {
  if (!result.source_run_id || !result.source_input_revision) throw new Error('Regenerate this schedule before reviewing corrections.')
  const res = await fetch(`${BASE}/api/export/csv`, {
    signal, method: 'POST', headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ template, inputs, bars, job_info: jobInfo, edited_by: jobInfo.Detailer || '',
      source_run_id: result.source_run_id, source_input_revision: result.source_input_revision }),
  })
  if (!res.ok) throw await apiError(res)
  // Consume the prepared artifact. Download remains a separate user action.
  await res.blob()
  const id = res.headers.get('X-CNSTRUCT-Evidence-ID')
  if (!id) throw new Error('Export evidence is unavailable. Corrections cannot be confirmed.')
  const receipt = await classicJSON<ClassicCheck & { kind: string }>(`/api/classic/evidence/${encodeURIComponent(id)}`, signal)
  const { candidates } = await classicJSON<{ candidates: ClassicCorrection[] }>('/api/classic/candidates', signal)
  if (receipt.kind !== 'export' || receipt.source_run_id !== result.source_run_id
    || receipt.source_input_revision !== result.source_input_revision
    // Added, duplicated and deleted rows are allowed; the server flags them.
    || receipt.rows.length !== bars.length) {
    throw new Error('Review identity mismatch. Regenerate and review the schedule again.')
  }
  const corrections = receipt.rows.filter(r => r.correction_id).map(row => {
    const c = candidates.find(c => c.id === row.correction_id)
    if (!c || c.source_run_id !== receipt.source_run_id || c.source_input_revision !== receipt.source_input_revision
      || c.source_row_id !== row.source_row_id || c.gold !== false) throw new Error('Correction evidence does not match this schedule.')
    return c
  })
  return { ...receipt, corrections }
}

export async function confirmClassicCorrection(correction: ClassicCorrection, signal: AbortSignal): Promise<ClassicCorrection> {
  const receipt = await classicJSON<ClassicCorrection & { correction_id: string; trust_state: string }>(
    '/api/classic/confirmations', signal, { source_run_id: correction.source_run_id,
      source_row_id: correction.source_row_id, correction_id: correction.id })
  if (receipt.source_run_id !== correction.source_run_id || receipt.source_input_revision !== correction.source_input_revision
    || receipt.source_row_id !== correction.source_row_id || receipt.correction_id !== correction.id
    || receipt.trust_state !== 'HUMAN_CONFIRMED' || receipt.gold !== false) throw new Error('Confirmation identity mismatch. Check corrections again.')
  const { candidates } = await classicJSON<{ candidates: ClassicCorrection[] }>('/api/classic/candidates?reviewed=true', signal)
  const confirmed = candidates.find(c => c.id === correction.id && c.source_run_id === correction.source_run_id
    && c.source_row_id === correction.source_row_id && c.source_input_revision === correction.source_input_revision)
  if (!confirmed || !confirmed.reviewed || confirmed.gold !== false) throw new Error('Confirmation could not be verified. Check corrections again.')
  return confirmed
}

// Mint a short-lived AR share: the server builds the GLB and stashes it under
// an unguessable token so phones (and Scene Viewer / Quick Look, which can't
// send auth headers) can GET it plainly for about an hour.
export interface ModelShare {
  token: string
  glb_path: string
  template: string
  expires_in: number
}
export async function shareModel(
  template: string,
  inputs: FormState,
): Promise<ModelShare> {
  const res = await fetch(`${BASE}/api/share/model`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ template, inputs, job_info: {}, call_ai: false }),
  })
  if (!res.ok) throw await apiError(res)
  return res.json() as Promise<ModelShare>
}

function filenameFromDisposition(header: string | null): string | null {
  if (!header) return null
  const m = /filename="?([^"]+)"?/.exec(header)
  return m ? m[1] : null
}

// Mirrors api/main.py _safe_filename, for when the header is not readable:
// <Job#>_<Unit>_<Template>.<ext>, an empty Job # or Unit left out, and the old
// <Template>_barlist.<ext> when both are empty.
const filenamePart = (s: string) =>
  (s || '').trim().replace(/[^A-Za-z0-9._-]/g, '_').replace(/_+/g, '_').replace(/^[._]+|[._]+$/g, '')

export function exportFilename(name: string, format: string, jobInfo: Record<string, string> = {}): string {
  const ext = format === 'xml-asa' ? 'xml' : format
  const suffix = format === 'xml-asa' ? 'asa_release' : 'barlist'
  const lead = [filenamePart(jobInfo['Job #'] ?? ''), filenamePart(jobInfo.Unit ?? '')].filter(Boolean)
  const base = filenamePart(name) || 'barlist'
  if (!lead.length) return `${base}_${suffix}.${ext}`
  return [...lead, base, ...(suffix === 'barlist' ? [] : [suffix])].join('_') + `.${ext}`
}

// ── CnstructPRO bridge: bars-based shop exports ──────────────────────────────
// POST /api/export_bars/{format} — same writers as the exports above, but fed
// an explicit bar list (e.g. a reviewed extraction) instead of a template run.

export interface ShopBarIn {
  mark: string
  size: string
  qty: number
  length: string
  shape?: string
  bend_type?: string
  leg_a?: string
  leg_b?: string
  leg_c?: string
  leg_d?: string
  leg_g?: string
  leg_j?: string
  leg_k?: string
  leg_o?: string
  notes?: string
  ref?: string
  review_flag?: string
}

export async function downloadBarsExport(
  format: 'csv' | 'pdf' | 'xml' | 'xlsx',
  bars: ShopBarIn[],
  title: string,
  jobInfo: Record<string, string> = {},
): Promise<void> {
  const res = await fetch(`${BASE}/api/export_bars/${format}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ bars, title, job_info: jobInfo }),
  })
  if (!res.ok) throw await apiError(res)

  const blob = await res.blob()
  const filename = filenameFromDisposition(res.headers.get('Content-Disposition'))
    ?? exportFilename(title, format, jobInfo)

  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

// ── Job history ──────────────────────────────────────────────────────────────

export interface HistoryEntry {
  id: number
  created_at: string
  template: string
  project: string
  job_number: string
  detailer: string
  mark_count: number
  total_bars: number
  total_weight_lb: number
  // Stable identity of this saved structure (labels are display only).
  structure_instance_id?: string
  duplicated_from?: string | null
  structure_label?: string
  bid_item?: string
  sub_code?: string
  // Unit typed with the job ('' when none); job_info.Unit on a loaded run.
  unit?: string
}

export interface HistoryRun {
  id: number
  created_at: string
  template: string
  job_info: Record<string, string>
  inputs: FormState
  mark_count: number
  total_bars: number
  total_weight_lb: number
  // The engine run behind this saved structure, and its latest detailer
  // approval (Review & Correct -> Done). rows only when status is "current".
  source_run_id?: string | null
  approved?: ApprovedState | null
}

export type ApprovedStatus = 'current' | 'superseded' | 'inputs_changed' | 'engine_changed' | 'missing'

export interface ApprovedState {
  status: ApprovedStatus
  approved_id: string
  approved_at?: string | null
  approved_by?: string | null
  review_id?: number | null
  source_run_id?: string
  source_input_revision?: string
  rows?: Bar[]
}

export async function saveRun(
  template: string,
  inputs: FormState,
  jobInfo: Record<string, string>,
  summary: { mark_count: number; total_bars: number; total_weight_lb: number },
  sourceRunId?: string,
  // The saved structure instance this workspace came from. The server only
  // consults it when the job holds several instances of this template, and
  // refuses (409) rather than guessing when it is missing there.
  runId?: number | null,
  // Add a NEW instance copied from this saved row, atomically with the save.
  newInstanceFrom?: number | null,
): Promise<number> {
  const res = await fetch(`${BASE}/api/history`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ template, inputs, job_info: jobInfo, ...summary,
      ...(sourceRunId ? { source_run_id: sourceRunId } : {}),
      ...(runId != null ? { run_id: runId } : {}),
      ...(newInstanceFrom != null ? { new_instance_from: newInstanceFrom } : {}) }),
  })
  if (!res.ok) throw await apiError(res)
  return (await res.json()).id as number
}

// Review & Correct -> Done: persist the complete approved rows with the saved
// structure. The server validates them exactly like an export (stale inputs /
// engine version -> error) and never touches the engine's own result.
export async function approveRun(req: {
  template: string
  inputs: FormState
  jobInfo: Record<string, string>
  bars: Bar[]
  sourceRunId: string
  sourceInputRevision?: string
  reviewId?: number | null
  approvedBy: string
  summary: { mark_count: number; total_bars: number; total_weight_lb: number }
  runId?: number | null
}): Promise<{ id: number; approved_id: string }> {
  const res = await fetch(`${BASE}/api/history/approve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({
      template: req.template, inputs: req.inputs, job_info: req.jobInfo, call_ai: false,
      bars: req.bars, edited_by: req.approvedBy,
      source_run_id: req.sourceRunId, source_input_revision: req.sourceInputRevision,
      review_id: req.reviewId ?? null, ...req.summary,
      ...(req.runId != null ? { run_id: req.runId } : {}),
    }),
  })
  if (!res.ok) throw await apiError(res)
  return res.json()
}

export async function listHistory(): Promise<HistoryEntry[]> {
  const data = await getJSON<{ runs: HistoryEntry[] }>('/api/history')
  return data.runs
}

export async function loadHistory(id: number): Promise<HistoryRun> {
  return getJSON<HistoryRun>(`/api/history/${id}`)
}

export async function deleteHistory(id: number): Promise<void> {
  const res = await fetch(`${BASE}/api/history/${id}`, { method: 'DELETE', headers: await authHeaders() })
  if (!res.ok) throw await apiError(res)
}

// ── Correction reviews (the flywheel store) ──────────────────────────────────
// Dane corrects a barlist (classic engine run or PRO extraction) and explains
// why; each review stores the corrected rows as (original, corrected, note)
// pairs. Classic corrections queue engine-rule fixes; PRO ones grade the
// extraction. The corrected list itself exports as gold CSV via export_bars.

export type ReviewRowStatus = 'edited' | 'added' | 'deleted'

export interface ReviewRowIn {
  mark: string
  status: ReviewRowStatus
  note: string
  original: Record<string, string> | null   // null for added rows
  corrected: Record<string, string> | null  // null for deleted rows
  source_row_id?: string                     // engine row identity ('' for added rows)
}

export interface SaveReviewPayload {
  id?: number | null            // pass a prior id to update the same review
  // One correction session per engine run: every Save / Export / Done upserts
  // the same stored review by this key, so Weekly Review gets it exactly once.
  session_key?: string
  source_run_id?: string
  source: 'classic' | 'pro'
  template: string              // template name (classic) or source PDF (pro)
  job_info: Record<string, string>
  inputs?: FormState
  pro_job_id?: string
  overall_note: string
  row_count: number
  rows: ReviewRowIn[]
}

export interface ReviewSummary {
  id: number
  created_at: string
  source: string
  template: string
  project: string
  job_number: string
  detailer: string
  row_count: number
  correction_count: number
  overall_note: string
}

export interface ReviewDetail extends ReviewSummary {
  job_info: Record<string, string>
  pro_job_id: string
  inputs: FormState
  rows: ReviewRowIn[]
}

export async function saveReview(payload: SaveReviewPayload): Promise<number> {
  const res = await fetch(`${BASE}/api/reviews`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw await apiError(res)
  return (await res.json()).id as number
}

export async function listReviews(): Promise<ReviewSummary[]> {
  const data = await getJSON<{ reviews: ReviewSummary[] }>('/api/reviews')
  return data.reviews
}

export async function loadReview(id: number): Promise<ReviewDetail> {
  return getJSON<ReviewDetail>(`/api/reviews/${id}`)
}

export async function deleteReview(id: number): Promise<void> {
  const res = await fetch(`${BASE}/api/reviews/${id}`, { method: 'DELETE', headers: await authHeaders() })
  if (!res.ok) throw await apiError(res)
}

// ── Feedback flywheel over the review store ──────────────────────────────────
// The Weekly Feedback Review / Bug List panels triage corrections from BOTH
// backends: this one (classic Review & correct edits, flattened server-side
// into the PRO shapes) and CnstructPRO (extraction edits, proApi.ts). Classic
// job_ids are "classic-{reviewId}", which is how triage calls get routed.
// Shapes intentionally mirror proApi's FeedbackCorrection/JobFeedback/BugItem.

import type { BugItem, BugStatus, FeedbackCorrection, FeedbackCorrectionKey, JobFeedback, TriageStatus } from './proApi'

export async function listClassicFeedback(): Promise<{ corrections: FeedbackCorrection[]; jobFeedback: JobFeedback[] }> {
  const data = await getJSON<{ corrections: FeedbackCorrection[]; job_feedback: JobFeedback[] }>(
    '/api/feedback/corrections',
  )
  return { corrections: data.corrections, jobFeedback: data.job_feedback }
}

export async function triageClassicFeedback(
  items: FeedbackCorrectionKey[],
  status: TriageStatus,
): Promise<number> {
  const res = await fetch(`${BASE}/api/feedback/corrections/triage`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ items, status }),
  })
  if (!res.ok) throw await apiError(res)
  return (await res.json()).updated as number
}

export async function listClassicBugs(status?: BugStatus): Promise<{ bugs: BugItem[]; open: number }> {
  const qs = status ? `?status=${status}` : ''
  const data = await getJSON<{ bugs: BugItem[]; open: number }>(`/api/bugs${qs}`)
  return { bugs: data.bugs, open: data.open }
}

export async function setClassicBugStatus(
  items: FeedbackCorrectionKey[],
  status: BugStatus,
  resolution = '',
): Promise<number> {
  const res = await fetch(`${BASE}/api/bugs/status`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ items, status, resolution }),
  })
  if (!res.ok) throw await apiError(res)
  return (await res.json()).updated as number
}

// ── Caltrans standard-plan picker table ──────────────────────────────────────

export interface TableAxis { key: string; label: string; field: string; fmt: 'ft' | 'ftin' | 'str' }
export interface TableRowDef { key: string; label: string }
export interface TableColumn {
  values: Record<string, string>
  [axisKey: string]: number | string | Record<string, string>
}
export interface StandardTable {
  template: string
  title: string
  note: string
  axes: TableAxis[]
  rows: TableRowDef[]
  columns: TableColumn[]
}

export async function fetchStandardTable(template: string): Promise<StandardTable | null> {
  try {
    const data = await getJSON<{ table: StandardTable | null }>(
      `/api/standard-table/${encodeURIComponent(template)}`,
    )
    return data.table
  } catch {
    return null
  }
}

// Custom mascot image (static/mascot/ray.*) as a data URI, or null to use the
// built-in drawing.
export async function fetchMascot(): Promise<string | null> {
  try {
    const data = await getJSON<{ image: string | null }>('/api/mascot')
    return data.image
  } catch {
    return null
  }
}

// ── Rebar Detailing Assistant ─────────────────────────────────────────────────

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
}

export async function assistantStatus(): Promise<boolean> {
  try {
    const data = await getJSON<{ enabled: boolean }>('/api/assistant/status')
    return data.enabled
  } catch {
    return false
  }
}

export async function assistantSetKey(key: string): Promise<void> {
  const res = await fetch(`${BASE}/api/assistant/key`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ key }),
  })
  if (!res.ok) throw await apiError(res)
}

export async function assistantChat(
  template: string,
  inputs: FormState,
  messages: ChatMessage[],
): Promise<string> {
  const res = await fetch(`${BASE}/api/assistant/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ template, inputs, messages }),
  })
  if (!res.ok) throw await apiError(res)
  return (await res.json()).reply as string
}

// PRO-mode Ray: grounded in the plan set instead of the engine. The client
// holds the extraction (the PRO backend is a separate service), so it sends
// the context up: job metadata, per-page sheet index, compact rows.
export interface ProChatSheet {
  page: number
  sheet: string
  structures?: string
}

export interface ProChatRow {
  page: string
  sheet: string
  structure: string
  mark: string
  size: string
  qty: string
  length: string
  shape: string
  spacing: string
  location: string
  detail_ref: string
  review: string
  evidence: string
}

export async function assistantProChat(
  job: { filename?: string | null; job_id?: string },
  sheets: ProChatSheet[],
  rows: ProChatRow[],
  messages: ChatMessage[],
): Promise<string> {
  const res = await fetch(`${BASE}/api/assistant/pro/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ job, sheets, rows, messages }),
  })
  if (!res.ok) throw await apiError(res)
  return (await res.json()).reply as string
}

// Ray's plain-language, educational walkthrough of the current barlist. The
// backend regenerates deterministically to feed Ray the exact bars + trace, so
// this takes a few seconds. Rejects on an HTTP error (e.g. no key configured).
export async function assistantExplain(
  template: string,
  inputs: FormState,
): Promise<string> {
  const res = await fetch(`${BASE}/api/assistant/explain`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ template, inputs }),
  })
  if (!res.ok) throw await apiError(res)
  return (await res.json()).explanation as string
}

// Read a text/event-stream response, invoking onText for each chunk as it
// arrives. Errors that happen after the response has started can't use an HTTP
// status, so the server sends them as an in-band {error} frame — rethrown here
// so callers see one consistent failure path.
async function streamSSE(
  path: string,
  body: unknown,
  onText: (chunk: string) => void,
): Promise<void> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw await apiError(res)
  if (!res.body) throw new Error('This browser cannot stream responses.')

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    // SSE frames are separated by a blank line; a chunk can split mid-frame,
    // so only consume whole frames and keep the remainder buffered.
    let split: number
    while ((split = buf.indexOf('\n\n')) !== -1) {
      const frame = buf.slice(0, split)
      buf = buf.slice(split + 2)
      for (const line of frame.split('\n')) {
        if (!line.startsWith('data: ')) continue
        const payload = line.slice(6)
        if (payload === '[DONE]') return
        let parsed: { text?: string; error?: string }
        try {
          parsed = JSON.parse(payload)
        } catch {
          continue
        }
        if (parsed.error) throw new Error(parsed.error)
        if (parsed.text) onText(parsed.text)
      }
    }
  }
}

// Streaming twin of assistantExplain: same walkthrough, delivered as Ray writes
// it. Throws ApiError(404) against an API build that predates the route, which
// callers use to fall back to the non-streaming version.
export async function assistantExplainStream(
  template: string,
  inputs: FormState,
  onText: (chunk: string) => void,
): Promise<void> {
  return streamSSE('/api/assistant/explain/stream', { template, inputs }, onText)
}

// Ray's "what changed and why" between the previously generated inputs and the
// current ones, streamed the same way.
export async function assistantChangesStream(
  template: string,
  inputs: FormState,
  prevInputs: FormState,
  onText: (chunk: string) => void,
): Promise<void> {
  return streamSSE(
    '/api/assistant/changes/stream',
    { template, inputs, prev_inputs: prevInputs },
    onText,
  )
}

export interface BarChange {
  label: string
  source_rule: string
  mark: string
  size: string
  fields: Record<string, { old: unknown; new: unknown }>
}

export interface BarlistDiff {
  added: { label: string; size: string; qty: number }[]
  removed: { label: string; size: string; qty: number }[]
  changed: BarChange[]
  unchanged: number
}

// The structured diff on its own — no model call, so the UI can decide whether a
// re-generate is worth explaining before spending one.
export async function assistantChangesDiff(
  template: string,
  inputs: FormState,
  prevInputs: FormState,
): Promise<BarlistDiff> {
  const res = await fetch(`${BASE}/api/assistant/changes/diff`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ template, inputs, prev_inputs: prevInputs }),
  })
  if (!res.ok) throw await apiError(res)
  return (await res.json()).diff as BarlistDiff
}

// ── Contractor orders (public order link → in-app inbox) ─────────────────────
// The owner shares /order/<token>; a contractor fills the structure's
// questionnaire there and the submission lands in the Orders inbox. The
// order-form calls run unauthenticated (the token is the gate); the inbox
// calls are session-authed like history.

export type OrderStatus = 'new' | 'opened' | 'quoted' | 'done'

// Per-template contractor guidance: questions to answer in the notes plus
// tips that explain the inputs (served from api/orders.CONTRACTOR_QUESTIONS).
export interface OrderGuidance {
  questions?: string[]
  tips?: string[]
}

export interface OrderFormInfo {
  business_name: string
  templates: string[]
  guidance?: Record<string, OrderGuidance>
}

// A named share link: one per GC/project, so orders say where they came from
// and one relationship's link can be killed without rotating everyone's.
export interface OrderLink {
  id: number
  token: string
  label: string        // '' = the default link
  created_at: string
}

export interface OrderContact {
  name: string
  company: string
  email: string
  phone: string
}

export interface OrderFileMeta {
  id: number
  filename: string
  size_bytes: number
}

// One attachment as sent from the public form: base64 data URI, PDF only.
export interface OrderFileIn {
  name: string
  data: string
}

export interface OrderSummary {
  id: number
  created_at: string
  status: OrderStatus
  template: string
  contact_name: string
  company: string
  email: string
  phone: string
  project: string
  needed_by: string          // YYYY-MM-DD or ''
  caltrans_year: string      // plan-set year, '' = not sure
  link_label: string         // which named link it came through ('' = default)
  total_weight_lb: number    // engine summary captured at submit time
  total_bars: number
  mark_count: number
  files: OrderFileMeta[]
}

export interface OrderDetail extends OrderSummary {
  inputs: FormState
  notes: string
}

export async function fetchOrderForm(token: string): Promise<OrderFormInfo> {
  return getJSON<OrderFormInfo>(`/api/order-form/${encodeURIComponent(token)}`)
}

export async function submitOrder(
  token: string,
  template: string,
  inputs: FormState,
  contact: OrderContact,
  project: string,
  notes: string,
  neededBy = '',
  caltransYear = '',
  files: OrderFileIn[] = [],
): Promise<void> {
  const res = await fetch(`${BASE}/api/order-form/${encodeURIComponent(token)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      template, inputs, contact, project, notes,
      needed_by: neededBy, caltrans_year: caltransYear, files,
    }),
  })
  if (!res.ok) throw await apiError(res)
}

// Live diagram gallery for the public order form: same views as the
// generator's fetchDiagram, but through the token-gated order-form route
// (the /api/diagram endpoint itself is Pro-gated).
export async function fetchOrderFormDiagram(
  token: string,
  template: string,
  inputs: FormState,
): Promise<DiagramView[]> {
  return cachedDiagram(`order:${token}`, template, inputs, (signal) =>
    fetch(`${BASE}/api/order-form/${encodeURIComponent(token)}/diagram`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ template, inputs, call_ai: false }),
      signal,
    }),
  )
}

// Fetch one order attachment as a Blob (authed; the owner's own orders only).
export async function fetchOrderFileBlob(
  orderId: number,
  fileId: number,
): Promise<Blob> {
  const res = await fetch(`${BASE}/api/orders/${orderId}/files/${fileId}`, {
    headers: await authHeaders(),
  })
  if (!res.ok) throw await apiError(res)
  return res.blob()
}

// Download one order attachment via a temporary object URL.
export async function downloadOrderFile(
  orderId: number,
  file: OrderFileMeta,
): Promise<void> {
  const blob = await fetchOrderFileBlob(orderId, file.id)
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = file.filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

export async function fetchOrderLinks(): Promise<OrderLink[]> {
  const data = await getJSON<{ links: OrderLink[] }>('/api/orders/links')
  return data.links
}

export async function createOrderLink(label: string): Promise<OrderLink[]> {
  const res = await fetch(`${BASE}/api/orders/links`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ label }),
  })
  if (!res.ok) throw await apiError(res)
  return (await res.json()).links as OrderLink[]
}

export async function deleteOrderLink(id: number): Promise<void> {
  const res = await fetch(`${BASE}/api/orders/links/${id}`, {
    method: 'DELETE', headers: await authHeaders(),
  })
  if (!res.ok) throw await apiError(res)
}

export async function listOrders(): Promise<{ orders: OrderSummary[]; newCount: number }> {
  const data = await getJSON<{ orders: OrderSummary[]; new: number }>('/api/orders')
  return { orders: data.orders, newCount: data.new }
}

export async function loadOrder(id: number): Promise<OrderDetail> {
  return getJSON<OrderDetail>(`/api/orders/${id}`)
}

export async function setOrderStatus(id: number, status: OrderStatus): Promise<void> {
  const res = await fetch(`${BASE}/api/orders/${id}/status`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ status }),
  })
  if (!res.ok) throw await apiError(res)
}

export async function deleteOrder(id: number): Promise<void> {
  const res = await fetch(`${BASE}/api/orders/${id}`, { method: 'DELETE', headers: await authHeaders() })
  if (!res.ok) throw await apiError(res)
}

// ── Bend shape geometry ───────────────────────────────────────────────────────
// Leg geometry for every bar shape, with each leg's Caltrans dimension letter.
// Static reference data: fetched once per session and drawn client-side, so
// expanding a barlist row is instant.

export interface BendSegment {
  kind: 'line' | 'arc' | 'quad' | 'circle'
  pts: number[]
  letter: string | null
}

export interface BendShape {
  // False when this shape's drawing has not been checked against the bar-bend
  // chart yet — the client then draws it without letters rather than risk
  // labelling the wrong leg.
  lettered: boolean
  segments: BendSegment[]
}

export interface BendType {
  // Plain-language name, e.g. "U-bar open top (A, B, G)". Some entries trail a
  // long per-leg explanation after an em dash.
  desc: string
  // The dimension letters this bend type defines. A bar filling anything
  // outside this set is a data error worth showing.
  dims: string[]
}

// One leg of a shape's ordered walk: the dimension letter it carries and the
// direction it runs, as a unit vector in screen coordinates (y down). Walking
// these with a bar's own leg values draws that bar to its own proportions.
export interface BendLeg {
  letter: string
  dx: number
  dy: number
  // Straight bars carry no leg dimension; label the run with the bar length.
  use_length?: boolean
  // A leg that laps back alongside the bar instead of continuing the outline.
  inset?: boolean
  // Not a straight leg. "diameter" draws a ring of this dimension with the
  // value across its middle; "side" labels a dimension beside the ring (a lap).
  kind?: 'diameter' | 'side'
}

export interface BendShapes {
  canvas: { w: number; h: number }
  // Shapes whose leg order has been checked against a real barlist, and can
  // therefore be drawn to proportion with each value on the correct side.
  paths?: Record<string, BendLeg[]>
  // Shapes whose own drawing must win over their bend type's figure, because
  // that figure is the wrong picture (a ring is typed bend 10, but the type 10
  // figure is a D-shape half-circle hoop).
  path_first?: string[]
  // Bend types whose own leg path beats the shape's: a type 17 bar is still
  // shape "U" or "L", but its legs are lettered B, C, D rather than A, B, G.
  type_first?: string[]
  // Where each dimension letter sits on its bend-type figure, as a fraction of
  // the image. The letters are drawn into the artwork; these say where to put
  // this bar's value so it lands beside the matching letter.
  anchors?: Record<string, Record<string, [number, number]>>
  // Figures whose artwork already has the dimension letters drawn in. For any
  // other figure the app draws the letter next to the value, since the picture
  // is bare line art.
  figure_letters_drawn?: string[]
  // Bend types whose artwork beats the drawn vector (custom details).
  figure_wins?: string[]
  // Content hash per figure, for cache busting. See bendFigureUrl.
  figure_versions?: Record<string, string>
  // Bend types with a ready-made chart figure (static/shapes/Type<N>.png).
  // Those already carry their dimension letters, drawn from the chart itself,
  // so the expanded row prefers them over our own geometry. Optional: during a
  // rolling deploy the app can be newer than the API serving it.
  figures?: string[]
  shapes: Record<string, BendShape>
  bend_types: Record<string, BendType>
}

// URL of the bar-bend chart figure for a bend type. Pass the content hash from
// BendShapes.figure_versions: a redrawn figure keeps its filename, so the hash
// is what changes the URL and gets the new artwork past the browser cache.
// Without it the API falls back to revalidating on every load.
export function bendFigureUrl(bendType: string, version?: string): string {
  const url = `${BASE}/api/bend-figure/${encodeURIComponent(bendType)}`
  return version ? `${url}?v=${encodeURIComponent(version)}` : url
}

let bendShapesPromise: Promise<BendShapes> | null = null

export function fetchBendShapes(): Promise<BendShapes> {
  if (!bendShapesPromise) {
    bendShapesPromise = (async () => {
      const res = await fetch(`${BASE}/api/bend-shapes`, { headers: await authHeaders() })
      if (!res.ok) throw await apiError(res)
      return (await res.json()) as BendShapes
    })().catch((err) => {
      bendShapesPromise = null   // let a later expand retry after a blip
      throw err
    })
  }
  return bendShapesPromise
}

// A clickable dimension on a diagram page. The rect is in 0..1 coordinates of
// the PNG, so it tracks the image however the CSS scales it.
export interface DiagramHotspot {
  field: string          // form field the edit writes to
  // "interior" => exterior = typed + 2*T; "zone" => replace one comma-separated
  // zone of a schedule string (see zone_index), leaving the others alone
  mode: 'direct' | 'interior' | 'zone'
  zone_index?: number    // which zone, for mode 'zone'
  label: string          // what the editor calls it
  value: string          // current value, prefilled into the editor
  x: number
  y: number
  w: number
  h: number
  // Present only when this view DRAWS a dimension line for the field: the
  // line's two ends in 0..1 of the PNG and the inches it spans, so a pointer
  // drag can be turned into inches. A view with no such line for the field
  // has no drag and the label stays click-to-type.
  drag?: { axis: 'x' | 'y'; inches: number; x0: number; y0: number; x1: number; y1: number }
}

// A named point on a rendered diagram, in 0..1 of the PNG. The backend records
// one per zone the drawing declared (web/diagram_gen.py zone()); bar tags hang
// their leaders off these.
export interface DiagramZone {
  x: number
  y: number
  // What the anchor sits on ("dot", "hline", "vline", "ink"), when the
  // renderer resolved it on the drawn steel (web/ink_anchors.py).
  kind?: string
  // A detailer's approach hint on the anchor ("above", "right", "below-left"
  // ...), when the view's spec carries one. The placer holds to it.
  from?: string
}

// Where a zone's tag should hang: a unit direction (y down, PNG frame) and
// a reach as a fraction of the PNG width. Decided server-side with the same
// rules the PDF sheets use (web/pdf_shopdrawings.suggest_tag_layout). The app
// takes the direction as its first choice; the reach is sized on screen
// (components/tagPlacement.ts) so the leader stays readable at any width.
export interface TagLayout {
  ux: number
  uy: number
  reach: number
}

// One paged diagram view: a base64 PNG data URI plus its display name.
export interface DiagramView {
  name: string
  image: string
  hotspots?: DiagramHotspot[]
  // zone name -> point. Absent on views that declare no zones, which is the
  // normal state for a template not yet converted.
  zones?: Record<string, DiagramZone>
  // "source_rule|rule_mark" -> [zone name, note]. Usually the template's one
  // map, but a view whose cut places a bar differently sends its own.
  barZones?: Record<string, [string, string]>
  // Server field name for the above, when the view overrides the template map.
  bar_zones?: Record<string, [string, string]>
  // zone name -> suggested tag direction/reach; absent on older servers.
  tag_layout?: Record<string, TagLayout>
  // "source_rule|rule_mark" -> every [zone, note] the bar takes on this view.
  // A mark repeats where its steel is drawn twice; bar_zones is the first pair.
  bar_zones_all?: Record<string, [string, string][]>
  // Server view policy (web/view_policy.py). false = ZERO bar marks on this
  // view: no tags, and no fallback to the template-wide bar_zones map.
  supports_bar_marks?: boolean
  steel_evidence?: 'EXPLICIT' | 'NONE' | 'AMBIGUOUS' | 'UNREVIEWED'
}

// Thrown when a diagram request is superseded by a newer one. Callers should
// swallow it: it means "a fresher render is already on its way", not a failure.
export class DiagramSuperseded extends Error {
  constructor() {
    super('superseded')
    this.name = 'DiagramSuperseded'
  }
}

// A gallery is several server-rendered PNGs (up to ~450KB). Keep the ones this
// session has already paid for, so paging back to a template the user just left
// is instant instead of a fresh round trip. Bounded: the entries are large.
const DIAGRAM_CACHE = new Map<string, DiagramView[]>()
const DIAGRAM_CACHE_MAX = 24

// Only one diagram request may be in flight. The gallery re-fires on every
// input change, so without this a burst of typing queues N full renders behind
// the server's render lock and the user waits for all of them — the last one is
// the only one whose result is still wanted.
let diagramInFlight: AbortController | null = null
let diagramRequest = 0

function diagramKey(scope: string, template: string, inputs: FormState): string {
  // Sorted so the key never depends on how the form object happened to be built.
  const keys = Object.keys(inputs).sort()
  return JSON.stringify([scope, template, keys.map((k) => [k, inputs[k]])])
}

// Shared core for both gallery routes: serve from cache, otherwise fetch while
// cancelling whatever older gallery request is still outstanding.
async function cachedDiagram(
  scope: string,
  template: string,
  inputs: FormState,
  doFetch: (signal: AbortSignal) => Promise<Response>,
): Promise<DiagramView[]> {
  const request = ++diagramRequest
  diagramInFlight?.abort()
  const key = diagramKey(scope, template, inputs)
  const hit = DIAGRAM_CACHE.get(key)
  if (hit) {
    // Refresh recency so the active working set survives eviction.
    DIAGRAM_CACHE.delete(key)
    DIAGRAM_CACHE.set(key, hit)
    return hit
  }

  const ctl = new AbortController()
  diagramInFlight = ctl

  try {
    const res = await doFetch(ctl.signal)
    if (request !== diagramRequest) throw new DiagramSuperseded()
    if (!res.ok) throw await apiError(res)
    const data = (await res.json()) as {
      image?: string | null
      iso?: string | null
      views?: DiagramView[]
      bar_zones?: Record<string, [string, string]>
    }
    if (request !== diagramRequest) throw new DiagramSuperseded()
    let views: DiagramView[]
    if (data.views && data.views.length) {
      // A view may carry its own map: the same bar reads as a different
      // zone depending on which cut is on screen.
      const bz = data.bar_zones
      views = data.views.map((v) => (v.supports_bar_marks === false
        ? { ...v, zones: {}, barZones: {}, bar_zones_all: {} }
        : { ...v, barZones: v.bar_zones ?? bz }))
    } else {
      // Legacy image/iso shape, for older API builds.
      views = []
      if (data.image) views.push({ name: '2D Detail', image: data.image })
      if (data.iso) views.push({ name: 'Isometric View', image: data.iso })
    }
    DIAGRAM_CACHE.set(key, views)
    while (DIAGRAM_CACHE.size > DIAGRAM_CACHE_MAX) {
      DIAGRAM_CACHE.delete(DIAGRAM_CACHE.keys().next().value as string)
    }
    return views
  } catch (err) {
    if (ctl.signal.aborted || request !== diagramRequest) throw new DiagramSuperseded()
    throw err
  } finally {
    if (diagramInFlight === ctl) diagramInFlight = null
  }
}

// Returns the ordered gallery of diagram views for a template (live 2D detail,
// then the 3D isometric). Empty array when the template has no renderer.
export async function fetchDiagram(
  template: string,
  inputs: FormState,
): Promise<DiagramView[]> {
  return cachedDiagram('app', template, inputs, async (signal) =>
    fetch(`${BASE}/api/diagram`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
      body: JSON.stringify({ template, inputs, call_ai: false }),
      signal,
    }),
  )
}

// ── Whole-job package (one PDF for several approved structures) ──────────────
// A job = the caller's saved structures sharing Project + Job #. Only current
// approvals go in; the server renumbers every bar job-wide on copies (saved
// and approved records are never changed) and records the mark mapping.

export interface StructureMeta {
  structure_label: string
  bid_item: string
  sub_code: string
}

export interface JobInstance extends StructureMeta {
  /** Unit as typed with the job ("" when none). */
  unit?: string
  run_id: number
  structure_instance_id: string
  template: string
  inputs: FormState
  duplicated_from: string | null
  created_at: string
  eligible: boolean
  reason: string
  approved_at: string | null
  approved_by: string | null
  row_count: number | null
  /** Has an approval (current or awaiting re-approval): the server refuses to delete it. */
  delete_protected?: boolean
}

export interface JobMarkMapping {
  structure_instance_id: string
  row_index: number
  source_row_id: string
  original_mark: string
  exported_mark: string
}

export interface JobPackagePreview {
  project: string
  job_number: string
  structures: (StructureMeta & {
    run_id: number; structure_instance_id: string; template: string
    row_count: number; marks: string[]; weight_lb: number
  })[]
  mark_map: JobMarkMapping[]
  takeoff: { size: string; bars: number; lin_ft: number; weight_lb: number }[]
}

export interface JobPackageProblem { run_id: number | null; structure_instance_id?: string; reason: string }

// 422 from preview/export: the package cannot be built, per-structure reasons.
export class JobPackageBlocked extends Error {
  problems: JobPackageProblem[]
  constructor(problems: JobPackageProblem[], message = 'Job package blocked') {
    super(message)
    this.problems = problems
    this.name = 'JobPackageBlocked'
  }
}

async function jobPackageError(res: Response): Promise<Error> {
  let body: unknown = null
  try { body = await res.json() } catch { /* not JSON */ }
  const detail = (body as { detail?: unknown } | null)?.detail
  if (res.status === 422 && detail && typeof detail === 'object' && Array.isArray((detail as { problems?: unknown }).problems)) {
    const d = detail as { message?: string; problems: JobPackageProblem[] }
    return new JobPackageBlocked(d.problems, d.message)
  }
  return new ApiError(res.status, typeof detail === 'string' ? detail : `${res.status} ${res.statusText}`)
}

export interface JobPackageRequest {
  project: string; jobNumber: string; runIds: number[]; detailer?: string
  /** Who the package is for; typed at export and printed on the cover. */
  customer?: string; shipTo?: string
}

const jobPackageBody = (r: JobPackageRequest) => JSON.stringify({
  project: r.project, job_number: r.jobNumber, run_ids: r.runIds, detailer: r.detailer ?? '',
  customer: r.customer ?? '', ship_to: r.shipTo ?? '',
})

export async function listJobInstances(project: string, jobNumber: string): Promise<JobInstance[]> {
  const q = new URLSearchParams({ project, job_number: jobNumber })
  const data = await getJSON<{ structures: JobInstance[] }>(`/api/jobs/package?${q}`)
  return data.structures
}

export async function previewJobPackage(r: JobPackageRequest): Promise<JobPackagePreview> {
  const res = await fetch(`${BASE}/api/jobs/package/preview`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: jobPackageBody(r),
  })
  if (!res.ok) throw await jobPackageError(res)
  return res.json()
}

export async function exportJobPdf(r: JobPackageRequest): Promise<string> {
  const res = await fetch(`${BASE}/api/export/job-pdf`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: jobPackageBody(r),
  })
  if (!res.ok) throw await jobPackageError(res)
  const blob = await res.blob()
  const filename = filenameFromDisposition(res.headers.get('Content-Disposition')) ?? 'job_barlist.pdf'
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
  return filename
}

export async function setStructureMeta(runId: number, meta: StructureMeta): Promise<void> {
  const res = await fetch(`${BASE}/api/history/${runId}/meta`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify(meta),
  })
  if (!res.ok) throw await apiError(res)
}

// Name unnamed saved structures (no Project and no Job # yet) so they can be
// exported together as one job. The server refuses a structure that already
// belongs to a job, so this never moves work between jobs.
export async function assignJob(runIds: number[], project: string, jobNumber: string): Promise<void> {
  const res = await fetch(`${BASE}/api/history/assign-job`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ run_ids: runIds, project, job_number: jobNumber }),
  })
  if (!res.ok) throw await apiError(res)
}

// "Add another instance": a new saved structure of the same template in the
// same job, with copied inputs and no approval. Returns the new run id.
export async function duplicateStructure(runId: number): Promise<number> {
  const res = await fetch(`${BASE}/api/history/${runId}/duplicate`, {
    method: 'POST', headers: await authHeaders(),
  })
  if (!res.ok) throw await apiError(res)
  return (await res.json()).id as number
}

// ── Units of a job ───────────────────────────────────────────────────────────
// A job's unit roster (the contractor's own unit labels, manual-bar sections
// and the pointer to the Front Desk order) joined with its saved structures.
// Each unit keeps its own barlist, approval and PDF; the summary is optional
// and never replaces a unit's barlist. Mirrors api/job_units.py.

export interface RosterUnit {
  label: string
  structure: string       // as the documents name it
  template: string        // matched template, '' until someone recognizes it
  source_note: string
  open_items: string[]
}

export interface ManualBar {
  qty: number
  size: string
  length_in: number
  shape: string | null
  grade: string | null    // null = not stated in the documents
  mark: string
  as_written: string
}

export interface RosterSection {
  label: string
  route: 'barlist_inputter'
  unit: string
  bars: ManualBar[]
  open_items: string[]
  /** The Bar Entry job these bars were sent to ('' = not sent). */
  bar_entry_job?: string
}

/** One Front Desk request that belongs to this job (oldest first). */
export interface RosterSourceOrder { frontdesk_order_id: string; subject: string; received: string }
export interface RosterSource {
  frontdesk_order_id: string
  subject: string
  received: string
  /** rev_label: the drawing revision as a person typed it ("Rev B"). */
  attachments: { filename: string; sha256: string; rev_label?: string }[]
  note: string
  /** The customer as the request names it; prefilled, always editable. */
  customer?: string
  customer_key?: string
  orders?: RosterSourceOrder[]
}

export interface JobRoster {
  version: number
  units: RosterUnit[]
  sections: RosterSection[]
  source: RosterSource
}

/** One input of a saved structure, as entered, with the field's own label. */
export interface UnitDim { field: string; label: string; text: string }
export interface UnitDims { size: UnitDim[]; height: UnitDim[]; thickness: UnitDim[] }

export interface TakeoffRow { size: string; bars: number; lin_ft: number; weight_lb: number }

export interface UnitStructure {
  run_id: number
  structure_instance_id: string
  template: string
  structure_label: string
  dims?: UnitDims
  status: 'approved' | 'stale' | 'draft'
  reason: string
  approved_at: string | null
  approved_by: string | null
  row_count: number | null
  takeoff: TakeoffRow[]
  weight_lb: number | null
  saved_bars: number
  saved_weight_lb: number
  /** Who last saved it ("" when not known). Shown, never a key. */
  saved_by?: string
}

export type UnitState = 'approved' | 'needs_review' | 'unresolved'

export interface BoardUnit extends RosterUnit {
  declared: boolean
  structures: UnitStructure[]
  state: UnitState
}

export interface BoardSection extends Omit<RosterSection, 'bars'> {
  bars: (ManualBar & { weight_lb: number; open_items: string[] })[]
  route_label: string
  state: 'needs_review'
  takeoff: TakeoffRow[]
  weight_lb: number
}

export interface JobUnitSummary {
  units: number
  approved: number
  needs_review: number
  unresolved: number
  complete: boolean
  per_unit: { label: string; state: UnitState; bars: number | null; weight_lb: number | null }[]
  approved_takeoff: TakeoffRow[]
  approved_bars: number
  approved_weight_lb: number
  manual_takeoff: TakeoffRow[]
  manual_bars: number
  manual_weight_lb: number
  note: string
}

export interface JobUnitBoard {
  project: string
  job_number: string
  revision: number
  roster: JobRoster
  units: BoardUnit[]
  no_unit: UnitStructure[]
  sections: BoardSection[]
  source: RosterSource
  summary: JobUnitSummary
}

export async function getJobUnits(project: string, jobNumber: string): Promise<JobUnitBoard> {
  const q = new URLSearchParams({ project, job_number: jobNumber })
  return getJSON<JobUnitBoard>(`/api/jobs/units?${q}`)
}

/** Replace the roster. 409 (ApiError) when it changed elsewhere since `revision`. */
export async function saveJobRoster(project: string, jobNumber: string, roster: JobRoster,
  revision: number): Promise<JobUnitBoard> {
  const res = await fetch(`${BASE}/api/jobs/units`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ project, job_number: jobNumber, roster, revision }),
  })
  if (!res.ok) throw await apiError(res)
  return res.json()
}

/** Download one unit's own PDF (its approved rows, its own marks). */
export async function exportUnitPdf(project: string, jobNumber: string, runId: number,
  detailer = ''): Promise<string> {
  const res = await fetch(`${BASE}/api/export/unit-pdf`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ project, job_number: jobNumber, run_id: runId, detailer }),
  })
  if (!res.ok) throw await apiError(res)
  const blob = await res.blob()
  const filename = filenameFromDisposition(res.headers.get('Content-Disposition')) ?? 'unit_barlist.pdf'
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
  return filename
}

/** Relabel a unit (the label only): its structures and approvals follow it. */
export async function renameJobUnit(project: string, jobNumber: string, unit: string, newLabel: string,
  revision: number): Promise<JobUnitBoard> {
  const res = await fetch(`${BASE}/api/jobs/units/rename`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ project, job_number: jobNumber, unit, new_label: newLabel, revision }),
  })
  if (!res.ok) throw await apiError(res)
  return res.json()
}

/** Download ONE XML holding the selected units, each with its own rows and marks. */
export async function exportUnitsXml(project: string, jobNumber: string, runIds: number[],
  detailer = ''): Promise<string> {
  const res = await fetch(`${BASE}/api/export/units-xml`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ project, job_number: jobNumber, run_ids: runIds, detailer }),
  })
  if (!res.ok) throw await apiError(res)
  const blob = await res.blob()
  const filename = filenameFromDisposition(res.headers.get('Content-Disposition')) ?? 'units.xml'
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
  return filename
}
