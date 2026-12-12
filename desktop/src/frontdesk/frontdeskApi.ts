// Front Desk API client (PRO backend, /api/v1/admin/frontdesk). Admin-only:
// the server allows these routes only for Vista staff with a Front Desk role,
// and registers them only when CNSTRUCT_FRONTDESK_ENABLED=1. Nothing here
// replies to a customer or submits an order anywhere.
import { PRO_BASE, ProApiError, proErrorText, proHeaders } from '../proApi'

const BASE = `${PRO_BASE}/api/v1/admin/frontdesk/orders`

export type Severity = 'error' | 'review'
export interface Issue { code: string; severity: Severity; field: string; message: string }

export interface Attachment {
  index: number
  filename: string | null
  content_type: string | null
  size_bytes: number | null
  sha256: string | null
  read_status: 'read' | 'not_read' | 'unsupported' | null
  read_note: string | null
  text_chars: number | null
}

export interface Item {
  line_no: number
  quantity: number | null
  bar_size: string | null
  grade: string | null
  length_in: number | null
  length_text: string | null
  straight: boolean | null
  shape_code: string | null
  bend_dims_in: Record<string, number>
  mark: string | null
  notes: string | null
  raw_text: string | null
}

export interface Draft {
  source: {
    kind: string; source_ref: string | null; received_at: string | null
    raw_text: string | null; subject: string | null; attachments: Attachment[]
  }
  customer: { name: string | null; account_number: string | null }
  contact: { name: string | null; phone: string | null; email: string | null }
  project: { job_name: string | null; job_number: string | null; po_number: string | null }
  fulfillment: {
    method: 'delivery' | 'pickup' | null; requested_date: string | null
    requested_date_text: string | null; time_window: string | null
    address: string | null; site_contact: string | null
  }
  items: Item[]
  special_instructions: string | null
  provenance: Record<string, { method: string; evidence?: string | null; actor?: string | null }>
  /** 'rfq' = quote request, 'order' = purchase, null = not clear yet (absent on older drafts). */
  request_type?: RequestType
  /** How many assemblies are asked for, each with where it was read. Never multiplied. */
  requested_counts?: { count: string | null; what: string | null; where: string | null; evidence: string | null }[]
  /** What each attachment page says (AI page reader): suggestions, never approved data. */
  attachment_readings?: PageReading[]
  /** Outcome of the latest AI read: what was and was NOT read. */
  ai_read?: AiReadSummary
}

// ── AI page reading ──────────────────────────────────────────────────────────
export interface PageReading {
  attachment: string; attachment_index: number; page: number; pages: number
  kind: string; summary: string | null; method: string; model: string | null
  parties: { role: string; name: string; phone: string | null; evidence: string | null }[]
  project: { name: string | null; number: string | null; site: string | null; evidence: string | null }
  request: { type: string | null; evidence: string | null }
  assemblies: {
    name: string | null; count: number | null; count_evidence: string | null
    /** qty is PER the unit named in `per`; it is never multiplied by `count`. */
    reinforcement: { text: string; qty: number | null; per: 'assembly' | 'job' | 'unclear'; bar_size: string | null; note: string | null }[]
    dimensions: { label: string | null; value: string }[]
  }[]
  printed_totals: { text: string }[]
  delivery: { method: string | null; address: string | null; date: string | null; evidence: string | null }
  unreadable: { what: string; where: string | null }[]
  conflicts: { text: string }[]
  reduced_resolution?: boolean
  sheet_in?: [number, number]
  from_cache?: boolean
}
export interface PagesNotRead { attachment_index: number; filename: string; pages: (number | string)[]; reason: string }
export interface AiReadSummary {
  status?: AiReadState; job_id?: string; finished_at?: string; model?: string | null
  pages_read?: { attachment_index: number; filename: string; page: number }[]
  pages_new?: number; pages_cached?: number; pages_not_read?: PagesNotRead[]
  failed_pages?: { attachment_index: number; filename: string; page: number; reason: string }[]
  reasons?: string[]; cost_usd?: number; max_pages?: number
}
export type AiReadState = 'queued' | 'reading' | 'completed' | 'needs_review' | 'failed'
export interface AiReadJob {
  job_id: string; order_id: string; status: AiReadState; trigger: 'auto' | 'manual'; force: boolean
  pages_new: number; pages_cached: number; pages_failed: number; cost_usd: number; note: string | null
  created_at: string; started_at: string | null; finished_at: string | null
}
export interface AiReadEstimate {
  pages: { attachment_index: number; filename: string; page: number; of: number; why: string[]; large_sheet: boolean }[]
  pages_stored: number; pages_to_read: number; pages_not_read: PagesNotRead[]
  estimated_cost_usd: number; max_pages: number
  budget: { daily_usd: number; spent_today_usd: number; remaining_usd: number; pages_affordable: number }
}
export interface AiReadStatus { enabled: boolean; job: AiReadJob | null; estimate: AiReadEstimate }

export type RequestType = 'rfq' | 'order' | null

// ── Source & Communication History ───────────────────────────────────────────
export type SourceChannel = 'email' | 'phone' | 'text' | 'document' | 'other' | 'form'
/** verbatim = the customer's own words; summary = someone's account of them
 *  (summary_by says who/what wrote it); not_stated = pasted at intake without saying. */
export type ContentKind = 'verbatim' | 'summary' | 'not_stated'
export interface SourceFile { index: number; filename: string | null; content_type: string | null; size_bytes: number | null; sha256: string | null }
export interface SourceRecord {
  source_id: string
  first: boolean
  channel: SourceChannel
  content_kind: ContentKind
  summary_by: string | null
  occurred_at: string | null
  participants: string | null
  subject: string | null
  body: string
  added_at: string
  added_by: string
  /** What to show for who added it (e.g. "Owner"); the raw id is never displayed. */
  added_by_label?: string
  attachments: SourceFile[]
}
export interface NewSource {
  channel: Exclude<SourceChannel, 'form'>
  content_kind: 'verbatim' | 'summary'
  body?: string
  summary_by?: string | null
  occurred_at?: string | null
  participants?: string | null
  subject?: string | null
}
export interface AuditEvent {
  seq: number; at: string; actor: string; action: string
  /** What to show for the actor (e.g. "Owner"); the raw id is never displayed. */
  actor_label?: string
  from_status: string | null; to_status: string | null
  details: Record<string, unknown>
}

export interface Order {
  order_id: string
  status: string
  version: number
  draft: Draft
  issues: Issue[]
  created_at: string
  updated_at: string
  created_by: string
  approved_by: string | null   // shown only; this screen has no approval step
  approved_at: string | null
}

/** One row of GET /orders: a summary, not the whole order. */
export interface OrderSummary {
  order_id: string
  status: string
  version: number
  customer: string | null
  job: string | null
  items: number
  errors: number
  reviews: number
  updated_at: string
}

export type SourceKind = 'email' | 'message' | 'phone_transcript'
export type Editable = 'customer' | 'contact' | 'project' | 'fulfillment' | 'items' | 'special_instructions'
  | 'request_type'

async function check<T>(res: Response): Promise<T> {
  if (!res.ok) {
    if (res.status === 404 && res.url.endsWith('/orders')) {
      throw new ProApiError(404, 'Front Desk is not enabled on this server.')
    }
    throw new ProApiError(res.status, await proErrorText(res))
  }
  return (await res.json()) as T
}

export async function listOrders(): Promise<OrderSummary[]> {
  const res = await fetch(BASE, { headers: await proHeaders() })
  return (await check<{ orders: OrderSummary[] }>(res)).orders
}

export async function getOrder(id: string): Promise<Order> {
  return check<Order>(await fetch(`${BASE}/${encodeURIComponent(id)}`, { headers: await proHeaders() }))
}

/** A pasted order: email text, a message, or a phone-call transcript. */
export async function intakeText(kind: SourceKind, text: string): Promise<Order> {
  const res = await fetch(BASE, {
    method: 'POST',
    headers: await proHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ source_kind: kind, text }),
  })
  return check<Order>(res)
}

/** A raw .eml file saved from the mail client: body and attachments. */
export async function intakeEml(file: File): Promise<Order> {
  const fd = new FormData()
  fd.append('file', file)
  const res = await fetch(`${BASE}/email`, { method: 'POST', headers: await proHeaders(), body: fd })
  return check<Order>(res)
}

/** Save corrections. `changes` replaces whole sections; `reason` goes in the audit log. */
export async function editOrder(id: string, expectedVersion: number,
  changes: Partial<Record<Editable, unknown>>, reason: string): Promise<Order> {
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    headers: await proHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ expected_version: expectedVersion, changes, reason: reason || null }),
  })
  return check<Order>(res)
}

/** Every source on the order: the first message, then each added one. */
export async function listSources(id: string): Promise<SourceRecord[]> {
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}/sources`, { headers: await proHeaders() })
  return (await check<{ sources: SourceRecord[] }>(res)).sources
}

/** A pasted transcript / text message / email text / note, exactly as given. */
export async function addSourceText(id: string, src: NewSource): Promise<SourceRecord> {
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}/sources`, {
    method: 'POST',
    headers: await proHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(src),
  })
  return check<SourceRecord>(res)
}

/** A further .eml (channel 'email') or a document / drawing, kept byte-for-byte. */
export async function addSourceFile(id: string, file: File, meta: NewSource): Promise<SourceRecord> {
  const fd = new FormData()
  fd.append('file', file)
  for (const [k, v] of Object.entries(meta)) if (v !== undefined && v !== null && v !== '') fd.append(k, String(v))
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}/sources/file`,
    { method: 'POST', headers: await proHeaders(), body: fd })
  return check<SourceRecord>(res)
}

/** Review history: who did what, when (no customer content beyond what was edited). */
export async function getAudit(id: string): Promise<AuditEvent[]> {
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}/audit`, { headers: await proHeaders() })
  return (await check<{ events: AuditEvent[] }>(res)).events
}

/** Download an original attachment (never opened inline). */
export async function downloadAttachment(id: string, a: { index: number; filename: string | null }): Promise<void> {
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}/attachments/${a.index}`,
    { headers: await proHeaders() })
  if (!res.ok) throw new ProApiError(res.status, await proErrorText(res))
  const url = URL.createObjectURL(await res.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = a.filename || `attachment-${a.index}`
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/** A local blob URL for an attached PDF, for the in-app viewer. Refuses
 *  anything whose first bytes are not a PDF header; the blob is always typed
 *  application/pdf so the browser can never treat it as a web page. The
 *  caller revokes the URL. */
export async function fetchAttachmentPdf(id: string, index: number): Promise<string> {
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}/attachments/${index}`,
    { headers: await proHeaders() })
  if (!res.ok) throw new ProApiError(res.status, await proErrorText(res))
  const bytes = new Uint8Array(await res.arrayBuffer())
  const head = String.fromCharCode(...bytes.slice(0, 1024))
  if (!head.includes('%PDF-')) throw new Error('This file is not a PDF, so it is not shown here. Download it instead.')
  return URL.createObjectURL(new Blob([bytes], { type: 'application/pdf' }))
}

// ── Send to PRO Takeoff ──────────────────────────────────────────────────────
/** PRO's own job status, read live. Front Desk never reads the job's bars. */
export interface ProJobStatus {
  status: string        // queued | processing | rendered | completed | failed | missing
  label: string
  message: string | null
  page_count: number | null
  updated_at: string | null
}
/** The permanent link between this order, one original attachment and a PRO job. */
export interface ProLink {
  link_id: string
  order_id: string
  attachment_idx: number
  attachment_sha256: string
  filename: string | null
  /** linked = the PRO job's input matched the attachment's SHA-256. */
  status: 'pending' | 'linked' | 'failed'
  pro_job_id: string | null
  pro_input_sha256: string | null
  requested_by: string
  requested_by_label?: string
  requested_at: string
  finished_at: string | null
  failure: string | null
  pro: ProJobStatus | null
}

/** The latest AI read of this draft and what a new one would do and roughly cost. No model call. */
export async function getAiRead(id: string, force = false): Promise<AiReadStatus> {
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}/ai-read${force ? '?force=true' : ''}`,
    { headers: await proHeaders() })
  return check<AiReadStatus>(res)
}

/** Queue an AI read after the person has seen the estimate. `force` re-reads stored pages;
 *  `pages` ({attachment index: [page numbers]}) reads only those. */
export async function startAiRead(id: string, opts: { force?: boolean; pages?: Record<string, number[]> } = {}):
Promise<{ job: AiReadJob; existing: boolean }> {
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}/ai-read`, {
    method: 'POST', headers: await proHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ confirmed: true, force: !!opts.force, pages: opts.pages ?? null }),
  })
  return check<{ job: AiReadJob; existing: boolean }>(res)
}

export async function listProTakeoffs(id: string): Promise<ProLink[]> {
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}/pro-takeoffs`, { headers: await proHeaders() })
  return (await check<{ links: ProLink[] }>(res)).links
}

/** Upload this original PDF into a new PRO job (sheets only: no AI extraction).
 *  A repeat returns the existing link (`existing: true`). */
export async function sendToProTakeoff(id: string, index: number): Promise<{ link: ProLink; existing: boolean }> {
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}/attachments/${index}/pro-takeoff`,
    { method: 'POST', headers: await proHeaders() })
  return check<{ link: ProLink; existing: boolean }>(res)
}

// ── Gmail inbox health ───────────────────────────────────────────────────────
export type GmailState = 'off' | 'starting' | 'running' | 'failing' | 'stopped'
export interface GmailStatus {
  state: GmailState
  since: string | null
  last_ok_at: string | null
  last_poll_at: string | null
  failures: number
  reason_code: string | null
  reason: string | null
}

/** null when the server predates this route (nothing to show). */
export async function getGmailStatus(): Promise<GmailStatus | null> {
  const res = await fetch(`${PRO_BASE}/api/v1/admin/frontdesk/gmail-status`, { headers: await proHeaders() })
  if (res.status === 404) return null
  if (!res.ok) throw new ProApiError(res.status, await proErrorText(res))
  return (await res.json()) as GmailStatus
}

// ── Open job (one job, one record) ───────────────────────────────────────────
/** Which Caltrans Structures job this order belongs to. `pending` = claimed
 *  here, job roster not yet confirmed there; `failed` rows are history. */
export interface JobLink {
  link_id: string
  order_id: string
  customer: string
  project: string
  job_number: string
  status: 'pending' | 'linked' | 'failed'
  requested_by_label?: string
  requested_at: string
  finished_at: string | null
  failure: string | null
}
export interface JobFields { customer: string; project: string; job_number: string }
export interface NearJob { customer: string; project: string; job_number: string }

/** A close job is already open: nothing was written; a person confirms first. */
export class NearMatchError extends ProApiError {
  matches: NearJob[]
  constructor(message: string, matches: NearJob[]) {
    super(409, message)
    this.matches = matches
    this.name = 'NearMatchError'
  }
}

/** This order's active job link, or null when it has not opened one. */
export async function getJobLink(id: string): Promise<JobLink | null> {
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}/job`, { headers: await proHeaders() })
  if (res.status === 404 && !res.url.endsWith('/orders')) {
    // "has not opened a job" -- but a server without this route also says 404.
    const body = await res.json().catch(() => null) as { detail?: unknown } | null
    if (typeof body?.detail === 'string' && body.detail.includes('not opened a job')) return null
    throw new ProApiError(404, 'Open job is not available on this server yet.')
  }
  return (await check<{ link: JobLink }>(res)).link
}

/** Claim the job. Throws NearMatchError until `confirmNearMatch`. A repeat
 *  returns the order's existing link (`existing: true`). */
export async function claimJob(id: string, fields: JobFields, confirmNearMatch = false):
Promise<{ link: JobLink; existing: boolean; job_existed: boolean }> {
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}/job`, {
    method: 'POST', headers: await proHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ ...fields, confirm_near_match: confirmNearMatch }),
  })
  if (res.status === 409) {
    const body = await res.json().catch(() => null) as { detail?: { code?: string; message?: string; matches?: NearJob[] } | string } | null
    const d = body?.detail
    if (d && typeof d === 'object' && d.code === 'near_match') {
      throw new NearMatchError(d.message ?? 'A similar job is already open.', d.matches ?? [])
    }
    throw new ProApiError(409, typeof d === 'string' ? d : 'Conflict')
  }
  return check(res)
}

/** Tell Front Desk whether the job roster was written in Caltrans Structures. */
export async function finishJob(id: string, ok: boolean, failure?: string): Promise<JobLink> {
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}/job/done`, {
    method: 'POST', headers: await proHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ ok, failure: failure ?? null }),
  })
  return (await check<{ link: JobLink }>(res)).link
}
