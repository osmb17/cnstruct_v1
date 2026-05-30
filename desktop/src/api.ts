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
