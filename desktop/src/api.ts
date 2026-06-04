import type { FormState, GenerateResult, TemplateSchema } from './types'

// Empty base = same-origin (dev proxy). In the packaged Tauri app this is set
// to the local sidecar, e.g. VITE_API_BASE=http://127.0.0.1:8000.
const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? ''

async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) throw new Error(await errorText(res))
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

export async function fetchTemplates(): Promise<string[]> {
  const data = await getJSON<{ templates: string[] }>('/api/templates')
  return data.templates
}

// The bundled sidecar can take 20-30s to boot on first launch (Gatekeeper scan
// + PyInstaller onefile extraction), so retry generously (~90s) instead of
// erroring early. onTry fires before each attempt so the UI can show progress.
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

export async function fetchTemplateSchema(name: string): Promise<TemplateSchema> {
  return getJSON<TemplateSchema>(`/api/templates/${encodeURIComponent(name)}`)
}

export async function generateBarlist(
  template: string,
  inputs: FormState,
): Promise<GenerateResult> {
  const res = await fetch(`${BASE}/api/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ template, inputs, call_ai: false }),
  })
  if (!res.ok) throw new Error(await errorText(res))
  return res.json() as Promise<GenerateResult>
}

export type ExportFormat = 'csv' | 'pdf' | 'xml' | 'xlsx'

// Download a generated barlist as CSV or PDF. Fetches the file from the sidecar
// and triggers a browser/Tauri-webview download via a temporary object URL.
export async function downloadExport(
  format: ExportFormat,
  template: string,
  inputs: FormState,
  jobInfo: Record<string, string> = {},
): Promise<void> {
  const res = await fetch(`${BASE}/api/export/${format}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ template, inputs, job_info: jobInfo, call_ai: false }),
  })
  if (!res.ok) throw new Error(await errorText(res))

  const blob = await res.blob()
  const filename = filenameFromDisposition(res.headers.get('Content-Disposition'))
    ?? `${template.replace(/\s+/g, '_')}_barlist.${format}`

  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

function filenameFromDisposition(header: string | null): string | null {
  if (!header) return null
  const m = /filename="?([^"]+)"?/.exec(header)
  return m ? m[1] : null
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
}

export async function saveRun(
  template: string,
  inputs: FormState,
  jobInfo: Record<string, string>,
  summary: { mark_count: number; total_bars: number; total_weight_lb: number },
): Promise<number> {
  const res = await fetch(`${BASE}/api/history`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ template, inputs, job_info: jobInfo, ...summary }),
  })
  if (!res.ok) throw new Error(await errorText(res))
  return (await res.json()).id as number
}

export async function listHistory(): Promise<HistoryEntry[]> {
  const data = await getJSON<{ runs: HistoryEntry[] }>('/api/history')
  return data.runs
}

export async function loadHistory(id: number): Promise<HistoryRun> {
  return getJSON<HistoryRun>(`/api/history/${id}`)
}

export async function deleteHistory(id: number): Promise<void> {
  const res = await fetch(`${BASE}/api/history/${id}`, { method: 'DELETE' })
  if (!res.ok) throw new Error(await errorText(res))
}

// ── Caltrans standard-plan picker table ──────────────────────────────────────

export interface TableAxis { key: string; label: string; field: string; fmt: 'ft' | 'ftin' | 'str' }
export interface TableRowDef { key: string; label: string }
export interface TableColumn {
  values: Record<string, string>
  [axisKey: string]: number | string | Record<string, string>
}

// Reference-table (kind:'ref') shapes — Caltrans Table C inlet reinforcement.
export interface TableCBand { T: number; horiz: string; vert: string; maxH: number | null }
export interface TableCType { type: string; low: TableCBand | null; high: TableCBand | null }

export interface StandardTable {
  template: string
  title: string
  note: string
  kind: 'grid' | 'ref'
  // kind === 'grid'
  axes?: TableAxis[]
  rows?: TableRowDef[]
  columns?: TableColumn[]
  // kind === 'ref'
  fillField?: string
  heightField?: string
  cutoffFt?: number
  highlightType?: string | null
  bandLabels?: { low: string; high: string }
  subCols?: { key: string; label: string }[]
  types?: TableCType[]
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
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ key }),
  })
  if (!res.ok) throw new Error(await errorText(res))
}

export async function assistantChat(
  template: string,
  inputs: FormState,
  messages: ChatMessage[],
): Promise<string> {
  const res = await fetch(`${BASE}/api/assistant/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ template, inputs, messages }),
  })
  if (!res.ok) throw new Error(await errorText(res))
  return (await res.json()).reply as string
}

// Returns a base64 PNG data URI for the structure plan diagram, or null if the
// template has no diagram renderer.
export async function fetchDiagram(
  template: string,
  inputs: FormState,
): Promise<string | null> {
  const res = await fetch(`${BASE}/api/diagram`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ template, inputs, call_ai: false }),
  })
  if (!res.ok) throw new Error(await errorText(res))
  const data = (await res.json()) as { image: string | null }
  return data.image
}
