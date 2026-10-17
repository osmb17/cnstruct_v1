// @vitest-environment node
//
// Live frontend <-> PRO integration (opt-in). Runs proApi.ts against a REAL
// auth-enabled PRO server with Clerk Bearer tokens and synthetic jobs:
//   PRO_LIVE_TOKENS=<json with tokens> PRO_LIVE_BASE=http://127.0.0.1:8771 npx vitest run src/proApi.live.test.ts
// Skipped in normal runs (no server).
import { readFileSync } from 'node:fs'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const LIVE = process.env.PRO_LIVE_TOKENS && process.env.PRO_LIVE_BASE
const tokens = LIVE ? JSON.parse(readFileSync(process.env.PRO_LIVE_TOKENS as string, 'utf8')) : {}
const BASE = process.env.PRO_LIVE_BASE ?? ''

async function as(user: 'a' | 'b' | 'c') {
  ;(globalThis as unknown as { window: unknown }).window = {
    Clerk: { session: { getToken: async () => tokens[user] } },
    location: { search: '', protocol: 'http:' },
  }
  vi.resetModules()
  vi.stubEnv('VITE_PRO_API_BASE', BASE)
  vi.stubEnv('VITE_API_BASE', 'http://127.0.0.1:9')   // Classic is not running: its fallback must not be needed
  vi.stubEnv('VITE_PRO_API_KEY', '')                  // the release must not need the shared key
  return import('./proApi')
}
const pdf = () => new File([Buffer.from(tokens.pdf, 'base64')], 'Plán (rev 2).pdf', { type: 'application/pdf' })

describe.skipIf(!LIVE)('frontend against auth-enabled PRO (live)', () => {
  let sent: Array<{ url: string; headers: Record<string, string> }> = []
  beforeEach(() => {
    sent = []
    const real = globalThis.fetch
    vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
      sent.push({ url: String(url), headers: { ...(init?.headers as Record<string, string> ?? {}) } })
      return real(url, init)
    })
  })

  it('lists only the caller\'s jobs and never sends the shared key', async () => {
    const api = await as('a')
    const ids = (await api.listProJobs(50)).map(j => j.job_id)
    expect(ids).toContain('CN_A_job')
    expect(ids).not.toContain('CN_B_job')
    expect(ids).not.toContain('CN_LEGACY_job')
    expect(sent.every(s => !s.headers['X-API-Key'] && !s.url.includes('api_key='))).toBe(true)
  })

  it('uploads (render only), owns the job, and can delete it', async () => {
    const api = await as('a')
    const job = await api.uploadProJob(pdf(), { extract: false })
    expect(job.job_id).toMatch(/^[A-Za-z0-9_-]+$/)
    expect((await api.getProJob(job.job_id)).job_id).toBe(job.job_id)
    const b = await as('b')
    await expect(b.getProJob(job.job_id)).rejects.toMatchObject({ status: 404 })
    const del = await fetch(`${BASE}/api/v1/jobs/${job.job_id}`, {
      method: 'DELETE', headers: { Authorization: `Bearer ${tokens.a}` } })
    expect(del.status).toBe(200)
    const again = await as('a')
    await expect(again.getProJob(job.job_id)).rejects.toMatchObject({ status: 404 })
  })

  it('page images, downloads and exports load through per-resource signed links', async () => {
    const api = await as('a')
    await api.primeProJobToken('CN_A_job', { force: true })
    const page = api.proPageImageUrl('CN_A_job', 1)
    const dl = api.proArtifactUrl('/api/v1/jobs/CN_A_job/download/barlist.csv')
    expect(page).toMatch(/sig=/)
    expect((await fetch(page)).status).toBe(200)               // browser-style: no headers
    expect((await fetch(dl)).status).toBe(200)
    // The same signature does not open another resource or a write.
    const sig = page.split('?')[1]
    expect((await fetch(`${BASE}/api/v1/jobs/CN_A_job/download/barlist.csv?${sig}`)).status).toBe(401)
    expect((await fetch(`${BASE}/api/v1/jobs/CN_A_job/pages/1?${sig}`, { method: 'DELETE' })).status).toBe(405)
    expect((await fetch(`${BASE}/api/v1/jobs/CN_A_job/calibration/1?${sig}`, { method: 'DELETE' })).status).toBe(401)
    expect(sent.some(s => s.url.includes('/api/pro/job-token/'))).toBe(false)   // Classic not needed
  })

  it('another user cannot mint or use links for the job', async () => {
    const b = await as('b')
    await b.primeProJobToken('CN_A_job', { force: true })
    const url = b.proPageImageUrl('CN_A_job', 1)
    expect(url).not.toMatch(/sig=/)
    expect((await fetch(url)).status).toBe(401)
  })

  it('Pro entitlement gates paid calls', async () => {
    const free = await as('c')
    await expect(free.extractProJob('CN_C_job')).rejects.toMatchObject({ status: 402 })
    await expect(free.uploadProJob(pdf(), { extract: true })).rejects.toMatchObject({ status: 402 })
    const pro = await as('a')
    expect((await pro.extractProJob('CN_A_job')).job_id).toBe('CN_A_job')
    await expect(pro.extractProJob('CN_B_job')).rejects.toMatchObject({ status: 404 })
  })
})
