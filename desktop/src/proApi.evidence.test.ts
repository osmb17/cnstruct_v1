// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import fixture from './__fixtures__/proEvidenceContract.pr4.json'

type Call = { url: string; init?: RequestInit }
function mockFetch(handler: (url: string) => Response) {
  const calls: Call[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, init })
    return handler(url)
  }))
  return calls
}
const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status })

beforeEach(() => {
  vi.resetModules()
  ;(window as unknown as { Clerk: unknown }).Clerk = {
    session: { getToken: async () => 't' }, user: { id: 'user_abc' },
  }
})
afterEach(() => { vi.unstubAllGlobals() })

describe('GET /evidence/at (PR #4)', () => {
  it('sends page/x/y/pad and returns the server contract unchanged', async () => {
    const calls = mockFetch(() => json(fixture.evidence_at_hit))
    const { getProEvidenceAt } = await import('./proApi')
    const res = await getProEvidenceAt('J', 1, 200, 340, 4)
    const u = new URL(calls[0].url)
    expect(u.pathname).toBe('/api/v1/jobs/J/evidence/at')
    expect(Object.fromEntries(u.searchParams)).toEqual({ page: '1', x: '200', y: '340', pad: '4' })
    expect(res!.hits.map((h) => h.row_idx)).toEqual([0])
    expect(res!.page_only).toEqual([1])
  })

  it('returns null when the server predates the endpoint', async () => {
    mockFetch(() => json({ detail: 'Not Found' }, 404))
    const { getProEvidenceAt } = await import('./proApi')
    expect(await getProEvidenceAt('J', 1, 1, 1)).toBeNull()
  })

  it('a missing job is an error, not "unsupported"', async () => {
    mockFetch(() => json(fixture.evidence_at_missing_job, 404))
    const { getProEvidenceAt } = await import('./proApi')
    await expect(getProEvidenceAt('NOPE', 1, 1, 1)).rejects.toThrow()
  })
})

describe('review provenance', () => {
  it('reviewer id is the Clerk user id, never an email', async () => {
    const { proReviewerId } = await import('./proApi')
    expect(proReviewerId()).toBe('user_abc')
  })

  it('review body matches the PR #4 RowReviewIn shape', async () => {
    const calls = mockFetch(() => json(fixture.review_response))
    const { reviewProRow } = await import('./proApi')
    const res = await reviewProRow('J', 0, { action: 'correct', fields: { Quantity: '7' }, note: 'schedule', corrector: 'user_abc' })
    expect(JSON.parse(String(calls[0].init!.body))).toEqual(
      { action: 'correct', fields: { Quantity: '7' }, note: 'schedule', corrector: 'user_abc' })
    expect(res.status).toBe('corrected')
    expect(res.changed).toEqual({ Quantity: { old_value: '6', new_value: '7' } })
    expect(res.recalculated).toEqual({})
  })
})
