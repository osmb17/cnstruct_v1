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
  /** The marked copy and version sent (storage numbers), or null when the original was sent.
   *  Today's live backend omits both: read them with `?? null`, so such a link is the original's. */
  source_copy?: number | null
  source_version?: number | null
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

/** Upload this attachment's PDF into a new PRO job (sheets only: no AI extraction).
 *  `source` sends a marked copy version instead of the original.
 *  A repeat returns the existing link (`existing: true`). */
export async function sendToProTakeoff(id: string, index: number, source?: { copy: number; version: number }):
Promise<{ link: ProLink; existing: boolean }> {
  const q = source ? `?copy=${source.copy}&version=${source.version}` : ''
  const res = await fetch(`${BASE}/${encodeURIComponent(id)}/attachments/${index}/pro-takeoff${q}`,
    { method: 'POST', headers: await proHeaders() })
  return check<{ link: ProLink; existing: boolean }>(res)
}

// ── Marked copies (Markup view) ──────────────────────────────────────────────
/** One stored save. Who saved it arrives only as a label, never a raw user id (R28). */
export interface MarkedVersion {
  version: number; base_version: number; sha256: string; size_bytes: number
  saved_by_label: string; saved_at: string
}
export interface MarkedCopy {
  copy: number; label: string
  forked_from_copy: number | null; forked_from_version: number | null
  created_at: string; versions: MarkedVersion[]
}
export interface MarkedCopies {
  original: { filename: string | null; size_bytes: number; sha256: string }
  copies: MarkedCopy[]
}
export interface MarkedSave { copy: number; version: number; conflict: boolean; label: string }

const MARKED_ENABLED = `${PRO_BASE}/api/v1/admin/frontdesk/marked-copies/enabled`
const markedBase = (id: string, index: number) =>
  `${BASE}/${encodeURIComponent(id)}/attachments/${index}/marked-copies`

/** Whether this server has marked copies on. Not routed through `check`: a 404 means "off", not an error. */
export async function markupEnabled(): Promise<boolean> {
  const res = await fetch(MARKED_ENABLED, { headers: await proHeaders() })
  if (res.status === 404) return false
  if (!res.ok) throw new ProApiError(res.status, await proErrorText(res))
  return true
}

export async function getMarkedCopies(id: string, index: number): Promise<MarkedCopies> {
  const res = await fetch(markedBase(id, index), { headers: await proHeaders() })
  return check<MarkedCopies>(res)
}

/** The PDF bytes of a marked copy version (no copy = the server's default, the original).
 *  Refuses anything whose first bytes are not a PDF header. */
export async function fetchMarkedBytes(id: string, index: number, copy?: number, version?: number): Promise<ArrayBuffer> {
  const q = copy === undefined ? '' : `?copy=${copy}${version === undefined ? '' : `&version=${version}`}`
  const res = await fetch(`${markedBase(id, index)}/file${q}`, { headers: await proHeaders() })
  if (!res.ok) throw new ProApiError(res.status, await proErrorText(res))
  const buf = await res.arrayBuffer()
  const head = String.fromCharCode(...new Uint8Array(buf, 0, Math.min(1024, buf.byteLength)))
  if (!head.includes('%PDF-')) throw new Error('This file is not a PDF, so it is not shown here. Download it instead.')
  return buf
}

/** Save the estimator's markups as a new version of a marked copy. `conflict`
 *  means the copy moved on and the server kept this as a new copy. */
export async function saveMarkedVersion(id: string, index: number, copy: number, baseVersion: number,
  bytes: ArrayBuffer): Promise<MarkedSave> {
  const res = await fetch(`${markedBase(id, index)}/${copy}/versions?base_version=${baseVersion}`, {
    method: 'POST', headers: await proHeaders({ 'Content-Type': 'application/pdf' }), body: bytes,
  })
  return check<MarkedSave>(res)
}
