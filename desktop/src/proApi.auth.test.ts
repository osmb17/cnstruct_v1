// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// PRO calls authenticate with the signed-in user's Clerk session, and sheet
// images / downloads use a read-only link minted by PRO for the job owner.
type Call = { url: string; headers: Record<string, string> }

function mockFetch(routes: Record<string, () => Response>) {
  const calls: Call[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, headers: { ...(init?.headers as Record<string, string> ?? {}) } })
    const hit = Object.keys(routes).find(k => url.includes(k))
    return hit ? routes[hit]() : new Response('{"detail":"Not Found"}', { status: 404 })
  }))
  return calls
}
const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200 })

beforeEach(() => {
  vi.resetModules()
  ;(window as unknown as { Clerk: unknown }).Clerk = { session: { getToken: async () => 'clerk-session-token' } }
})
afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs() })

describe('PRO requests carry the Clerk session', () => {
  it('sends the session as a Bearer token and no shared key when none is configured', async () => {
    vi.stubEnv('VITE_PRO_API_KEY', '')
    const calls = mockFetch({ '/api/v1/jobs/J1': () => json({ job_id: 'J1', status: 'rendered' }) })
    const { getProJob } = await import('./proApi')
    await getProJob('J1')
    expect(calls[0].headers.Authorization).toBe('Bearer clerk-session-token')
    expect(calls[0].headers['X-API-Key']).toBeUndefined()
  })

  it('still sends a configured legacy key alongside the session (pre-auth PRO compatibility)', async () => {
    vi.stubEnv('VITE_PRO_API_KEY', 'legacy')
    const calls = mockFetch({ '/api/v1/jobs/J1': () => json({ job_id: 'J1', status: 'rendered' }) })
    const { getProJob } = await import('./proApi')
    await getProJob('J1')
    expect(calls[0].headers.Authorization).toBe('Bearer clerk-session-token')
    expect(calls[0].headers['X-API-Key']).toBe('legacy')
  })
})

describe('signed read links', () => {
  it('uses the per-resource links minted by PRO, one signature per exact resource', async () => {
    vi.stubEnv('VITE_PRO_API_KEY', '')
    const calls = mockFetch({
      '/api/v1/jobs/J1/link-token': () => json({ enabled: true, links: {
        'pages/1': 'exp=9&u=user_a&a=0&sig=p1',
        'pages/2': 'exp=9&u=user_a&a=0&sig=p2',
        'download/barlist.csv': 'exp=9&u=user_a&a=0&sig=dl',
        'export/xlsx': 'exp=9&u=user_a&a=0&sig=xl',
      } }),
    })
    const { primeProJobToken, proPageImageUrl, proArtifactUrl, proXlsxUrl } = await import('./proApi')
    await primeProJobToken('J1')
    expect(calls).toHaveLength(1)
    expect(calls[0].headers.Authorization).toBe('Bearer clerk-session-token')
    expect(proPageImageUrl('J1', 2)).toMatch(/\/api\/v1\/jobs\/J1\/pages\/2\?exp=9&u=user_a&a=0&sig=p2$/)
    expect(proPageImageUrl('J1', 1)).toMatch(/sig=p1$/)
    expect(proArtifactUrl('/api/v1/jobs/J1/download/barlist.csv')).toMatch(/sig=dl$/)
    expect(proXlsxUrl('J1')).toMatch(/sig=xl$/)
  })

  it('leaves an unsigned resource unsigned (no key, no other resource\'s signature)', async () => {
    vi.stubEnv('VITE_PRO_API_KEY', 'legacy')
    mockFetch({ '/api/v1/jobs/J1/link-token': () => json({ enabled: true, links: { 'pages/1': 'sig=p1' } }) })
    const { primeProJobToken, proPageImageUrl } = await import('./proApi')
    await primeProJobToken('J1')
    expect(proPageImageUrl('J1', 9)).toMatch(/\/pages\/9$/)
  })

  it('falls back to the main API only when PRO has no link route (pre-auth PRO release)', async () => {
    vi.stubEnv('VITE_PRO_API_KEY', '')
    const calls = mockFetch({ '/api/pro/job-token/J1': () => json({ enabled: true, query: 'exp=1&sig=old' }) })
    const { primeProJobToken, proPageImageUrl } = await import('./proApi')
    await primeProJobToken('J1')
    expect(calls.map(c => c.url)).toEqual([
      expect.stringContaining('/api/v1/jobs/J1/link-token'),
      expect.stringContaining('/api/pro/job-token/J1'),
    ])
    expect(proPageImageUrl('J1', 1)).toContain('exp=1&sig=old')
  })

  it('never puts a key in the URL when no key is configured and no link is available', async () => {
    vi.stubEnv('VITE_PRO_API_KEY', '')
    mockFetch({ '/api/pro/job-token/J1': () => json({ enabled: false, retired: true }) })
    const { primeProJobToken, proPageImageUrl } = await import('./proApi')
    await primeProJobToken('J1')
    expect(proPageImageUrl('J1', 1)).not.toMatch(/api_key=|sig=/)
  })
})

describe('final build (VITE_PRO_API_KEY removed)', () => {
  it('no PRO request or URL carries the shared key', async () => {
    vi.stubEnv('VITE_PRO_API_KEY', '')
    const calls = mockFetch({ '/api/v1/': () => json({ job_id: 'J1', status: 'rendered', rows: [], total: 0 }) })
    const api = await import('./proApi')
    const attempts: Array<() => Promise<unknown>> = [
      () => api.getProJob('J1'), () => api.extractProJob('J1'), () => api.getProArtifacts('J1'),
      () => api.getProRows('J1'), () => api.listProMarkups('J1'), () => api.getProCalibrations('J1'),
      () => api.getJobFeedback('J1'), () => api.primeProJobToken('J1', { force: true }),
    ]
    for (const attempt of attempts) await attempt().catch(() => undefined)
    expect(calls.length).toBeGreaterThan(5)
    for (const c of calls) {
      expect(c.headers['X-API-Key']).toBeUndefined()
      expect(c.url).not.toContain('api_key=')
    }
    for (const url of [api.proPageImageUrl('J1', 1), api.proXlsxUrl('J1'),
      api.proArtifactUrl('/api/v1/jobs/J1/download/barlist.csv')]) {
      expect(url).not.toContain('api_key=')
    }
  })
})
