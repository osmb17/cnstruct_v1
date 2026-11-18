// Freestyle Barlist Builder: saved jobs and revisions (Classic API, Vista staff only).
// The server stores the document as it is given; every number on a barlist
// comes from barModel.ts, never from the server.
import { API_BASE, ApiError, authHeaders } from '../api'
import type { BarlistDoc } from './barModel'

export type JobStatus = 'draft' | 'review' | 'approved'
export interface JobSummary {
  id: string; title: string; customer: string; job_number: string; status: JobStatus
  version: number; updated_at: string; updated_by: string; bars: number
}
export interface Revision { rev: number; kind: 'approved' | 'exported'; status: JobStatus; created_at: string; created_by: string }
export interface Job extends Omit<JobSummary, 'bars'> { doc: BarlistDoc; created_at: string; revisions: Revision[] }

const BASE = `${API_BASE}/api/freestyle/jobs`

async function call<T>(url: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(url, {
    ...init, headers: { ...(init.body ? { 'Content-Type': 'application/json' } : {}), ...(await authHeaders()) },
  })
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`
    try { const d = (await res.json()).detail; if (typeof d === 'string') msg = d } catch { /* keep the status text */ }
    throw new ApiError(res.status, msg)
  }
  return res.json() as Promise<T>
}

export const listJobs = async (): Promise<JobSummary[]> => (await call<{ jobs: JobSummary[] }>(BASE)).jobs
export const getJob = (id: string): Promise<Job> => call<Job>(`${BASE}/${id}`)
export const createJob = (doc: BarlistDoc): Promise<Job> => call<Job>(BASE, { method: 'POST', body: JSON.stringify({ doc }) })
export const saveJob = (id: string, doc: BarlistDoc, expectedVersion: number, status?: 'draft' | 'review'): Promise<Job> =>
  call<Job>(`${BASE}/${id}`, { method: 'PUT', body: JSON.stringify({ doc, expected_version: expectedVersion, status }) })
export const addRevision = (id: string, kind: 'approved' | 'exported', expectedVersion: number): Promise<Job> =>
  call<Job>(`${BASE}/${id}/revisions`, { method: 'POST', body: JSON.stringify({ kind, expected_version: expectedVersion }) })
export const getRevision = (id: string, rev: number): Promise<{ rev: number; kind: string; created_at: string; doc: BarlistDoc }> =>
  call(`${BASE}/${id}/revisions/${rev}`)
export const deleteJob = (id: string): Promise<{ deleted: boolean }> => call(`${BASE}/${id}`, { method: 'DELETE' })
