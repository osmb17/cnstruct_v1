// Client for VistaProgram's Cnstruct extraction API — "CnstructPRO": upload a
// bid PDF, the Vision pipeline + deterministic solvers do the rest.
//
// This is a SEPARATE backend from api.ts / api/main.py (the manual
// template-input engine). Local dev: run it from the VistaProgram repo with
//   python3 -m src.cli api          # defaults to 127.0.0.1:8081, no Redis needed
// Point VITE_PRO_API_BASE at it if you run it elsewhere.

const PRO_BASE = (import.meta.env.VITE_PRO_API_BASE as string | undefined) ?? 'http://127.0.0.1:8081'

export class ProApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
    this.name = 'ProApiError'
  }
}

async function proErrorText(res: Response): Promise<string> {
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

export type ProJobStatus = 'queued' | 'processing' | 'completed' | 'failed' | string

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
}

export async function uploadProJob(file: File, opts: UploadProJobOpts = {}): Promise<ProJob> {
  const fd = new FormData()
  fd.append('file', file)
  fd.append('model', opts.model ?? 'claude-sonnet-4-5-20250929')
  fd.append('ocr', opts.ocr ? 'true' : 'false')
  fd.append('pages', opts.pages ?? '')
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/upload`, { method: 'POST', body: fd })
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<ProJob>
}

export async function getProJob(jobId: string): Promise<ProJob> {
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}`)
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<ProJob>
}

export async function listProJobs(limit = 20): Promise<ProJob[]> {
  const res = await fetch(`${PRO_BASE}/api/v1/jobs?limit=${limit}`)
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<ProJob[]>
}

export async function getProArtifacts(jobId: string): Promise<ProArtifact[]> {
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/artifacts`)
  if (!res.ok) throw await proError(res)
  const data = (await res.json()) as { artifacts: ProArtifact[] }
  return data.artifacts
}

export async function getProRows(jobId: string): Promise<{ total: number; rows: ProRow[] }> {
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/rows`)
  if (!res.ok) throw await proError(res)
  return res.json() as Promise<{ total: number; rows: ProRow[] }>
}

// download_url from the API is a relative path (e.g.
// "/api/v1/jobs/CN_.../download/barlist.csv") — resolve it against PRO_BASE.
export function proArtifactUrl(downloadUrl: string): string {
  return `${PRO_BASE}${downloadUrl}`
}

// Rendered page image (page is 1-based) — the source drawing for the
// evidence-linked review view.
export function proPageImageUrl(jobId: string, page: number): string {
  return `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/pages/${page}`
}

// On-the-fly Excel export of the barlist (openpyxl server-side).
export function proXlsxUrl(jobId: string): string {
  return `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/export/xlsx`
}

// Override one field of one barlist row. Overrides persist in the job store
// and are merged into GET /rows. `feedToGold` marks the correction as a
// (predicted, corrected) training pair for the retrieval-memory flywheel.
export async function overrideProRow(
  jobId: string,
  rowIdx: number,
  field: string,
  newValue: string,
  feedToGold = false,
): Promise<void> {
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/rows/${rowIdx}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ field, new_value: newValue, feed_to_gold: feedToGold }),
  })
  if (!res.ok) throw await proError(res)
}

// Clear NeedsReview flags — all rows, or only the currently-flagged ones.
export async function acceptProRows(jobId: string, reviewedOnly: boolean): Promise<{ accepted: number }> {
  const res = await fetch(
    `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/accept?reviewed_only=${reviewedOnly}`,
    { method: 'POST' },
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
    if (job.status === 'completed' || job.status === 'failed') return job
    if (Date.now() - start > timeoutMs) {
      throw new ProApiError(0, 'Timed out waiting for the job to finish.')
    }
    await new Promise((r) => setTimeout(r, intervalMs))
  }
}
