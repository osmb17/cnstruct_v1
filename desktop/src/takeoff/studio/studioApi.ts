// PDF Studio in Takeoff: the job's original PDF and its marked copies on the
// PRO backend (switch CNSTRUCT_TAKEOFF_PDF_STUDIO there; off = every route
// here answers 404). Each save is a new version of a marked copy; the original
// never changes, and the AI reads only the original.
import { PRO_BASE, ProApiError, proErrorText, proHeaders } from '../../proApi'

/** One stored save. Who saved it arrives only as a label, never a raw user id. */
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
  copies: MarkedCopy[]
  /** The newest save on the job, across its copies; null before the first save. */
  latest: { copy: number; version: number } | null
  /** What was current when the job last went to AI takeoff (copy and version
   *  are null when nothing had been saved); null when it was never sent. */
  sent: { copy: number | null; version: number | null; sent_at: string } | null
}
export interface MarkedSave { copy: number; version: number; conflict: boolean; label: string }

const jobBase = (jobId: string) => `${PRO_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}`

/** The job's marked copies, or null when PDF Studio is off on this server (or
 *  the job is not there): 404, or an answer without `enabled: true`, is the
 *  feature probe saying "off", not an error. */
export async function getMarkedCopies(jobId: string): Promise<MarkedCopies | null> {
  const res = await fetch(`${jobBase(jobId)}/marked-copies`, { headers: await proHeaders() })
  if (res.status === 404) return null
  if (!res.ok) throw new ProApiError(res.status, await proErrorText(res))
  const d = await res.json() as Partial<MarkedCopies> & { enabled?: unknown } | null
  // Only the route's own answer counts as "on": some other JSON body does not.
  if (d?.enabled !== true || !Array.isArray(d.copies)) return null
  return { copies: d.copies, latest: d.latest ?? null, sent: d.sent ?? null }
}

// The last PDF opened, kept for this tab only: big sets take a while to
// download, and Takeoff Results <-> Back to PDF Studio reopens the same file.
// Safe to keep: the original never changes and a stored version is never
// rewritten. One entry, in memory (a Blob, so the browser may page it out);
// gone on reload. Each read hands out fresh bytes: the bridge transfers the
// buffer to the frame, which detaches it.
let kept: { key: string; blob: Blob } | null = null

/** Refuses anything that does not start like a PDF, so nothing else reaches the viewer. */
async function pdfBytes(key: string, what: string, load: () => Promise<Response>): Promise<ArrayBuffer> {
  if (kept?.key === key) return kept.blob.arrayBuffer()
  const res = await load()
  if (!res.ok) throw new ProApiError(res.status, `${what} could not be opened: ${await proErrorText(res)}`)
  const blob = await res.blob()
  const head = new TextDecoder('latin1').decode(await blob.slice(0, 1024).arrayBuffer())
  if (!head.includes('%PDF-')) throw new Error(`${what} is not a PDF, so it is not shown here.`)
  kept = { key, blob }
  return blob.arrayBuffer()
}

/** Forget the kept PDF (tests; a sign-out reloads the page anyway). */
export function forgetKeptPdf(): void { kept = null }

/** The job's original PDF. */
export async function fetchSourcePdf(jobId: string): Promise<ArrayBuffer> {
  return pdfBytes(`${jobId}:source`, 'The drawing',
    async () => fetch(`${jobBase(jobId)}/source`, { headers: await proHeaders() }))
}

/** One stored version of a marked copy. */
export async function fetchMarkedPdf(jobId: string, copy: number, version: number): Promise<ArrayBuffer> {
  return pdfBytes(`${jobId}:${copy}:${version}`, 'The marked copy',
    async () => fetch(`${jobBase(jobId)}/marked-copies/${copy}/file?version=${version}`, { headers: await proHeaders() }))
}

/** Why a save was refused, in plain words. */
export function saveErrorText(status: number, detail: string): string {
  if (status === 507) return 'Not saved: storage is almost full. Nothing was changed.'
  if (status === 413) return 'Not saved: this drawing is too large to save here.'
  if (status === 403) return 'Not saved: you are signed out. Sign in again, then save.'
  return `Not saved: ${detail}`
}

/** Save the markups as a new version of a marked copy, on top of `baseVersion`
 *  (0 = the copy's first save). `conflict` means the copy had moved on and the
 *  server kept this save as a separate copy; nothing is ever overwritten. */
export async function saveMarkedVersion(jobId: string, copy: number, baseVersion: number,
  bytes: ArrayBuffer): Promise<MarkedSave> {
  const res = await fetch(`${jobBase(jobId)}/marked-copies/${copy}/versions?base_version=${baseVersion}`, {
    method: 'POST', headers: await proHeaders({ 'Content-Type': 'application/pdf' }), body: bytes,
  })
  if (!res.ok) throw new ProApiError(res.status, saveErrorText(res.status, await proErrorText(res)))
  return res.json() as Promise<MarkedSave>
}
