// @vitest-environment jsdom
// The job's marked-copy routes on the PRO backend, against a fake fetch.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ProApiError } from '../../proApi'
import { fetchMarkedPdf, fetchSourcePdf, forgetKeptPdf, getMarkedCopies, saveErrorText, saveMarkedVersion } from './studioApi'

const BASE = 'http://127.0.0.1:8081/api/v1/jobs'
const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { 'Content-Type': 'application/json' } })
const pdf = (s: string) => new Response(`%PDF-1.7 ${s}`, { headers: { 'Content-Type': 'application/octet-stream' } })
const text = (b: ArrayBuffer) => new TextDecoder().decode(b)

let calls: { url: string; init?: RequestInit }[] = []
function answer(fn: (url: string, init?: RequestInit) => Response) {
  calls = []
  vi.stubGlobal('fetch', vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
    const url = String(input)
    calls.push({ url, init })
    return fn(url, init)
  }))
}

beforeEach(() => {
  forgetKeptPdf()
  ;(window as unknown as { Clerk: unknown }).Clerk = { session: { getToken: async () => 'tok' }, user: { id: 'user_a' } }
})
afterEach(() => { vi.unstubAllGlobals() })

describe('getMarkedCopies (the feature probe)', () => {
  it('returns the copies, the newest save and the sent record, with the session token', async () => {
    const copies = [{ copy: 1, label: 'plans.pdf', forked_from_copy: null, forked_from_version: null,
      created_at: '2030-01-01T09:00:00-08:00', versions: [{ version: 1, base_version: 0, sha256: 'b'.repeat(64),
        size_bytes: 9, saved_by_label: 'Estimator', saved_at: '2030-01-01T09:00:00-08:00' }] }]
    answer(() => json({ enabled: true, copies, latest: { copy: 1, version: 1 },
      sent: { copy: 1, version: 1, sent_at: '2030-01-02T09:00:00-08:00' } }))
    const m = await getMarkedCopies('J_1')
    expect(m).toEqual({ copies, latest: { copy: 1, version: 1 }, sent: { copy: 1, version: 1, sent_at: '2030-01-02T09:00:00-08:00' } })
    expect(calls[0].url).toBe(`${BASE}/J_1/marked-copies`)
    expect((calls[0].init?.headers as Record<string, string>).Authorization).toBe('Bearer tok')
  })

  it('a job with no saves and never sent reads as empty, not off', async () => {
    answer(() => json({ enabled: true, copies: [], latest: null, sent: null }))
    expect(await getMarkedCopies('J_1')).toEqual({ copies: [], latest: null, sent: null })
  })

  it('404 means the feature is off (or the job is not there): null, not an error', async () => {
    answer(() => json({ detail: 'Not Found' }, 404))
    expect(await getMarkedCopies('J_1')).toBeNull()
  })

  it('an answer that is not the route\'s own does not turn the feature on', async () => {
    for (const body of [{}, { copies: [] }, { enabled: false, copies: [] }, { enabled: true }, null]) {
      answer(() => json(body))
      expect(await getMarkedCopies('J_1'), JSON.stringify(body)).toBeNull()
    }
  })

  it('any other failure is an error', async () => {
    answer(() => json({ detail: 'boom' }, 500))
    await expect(getMarkedCopies('J_1')).rejects.toMatchObject({ status: 500, message: 'boom' })
  })
})

describe('the PDFs', () => {
  it('reads the original and one stored version of a marked copy', async () => {
    answer((url) => pdf(url.endsWith('/source') ? 'original' : 'marked'))
    expect(text(await fetchSourcePdf('J_1'))).toBe('%PDF-1.7 original')
    expect(text(await fetchMarkedPdf('J_1', 2, 3))).toBe('%PDF-1.7 marked')
    expect(calls.map((c) => c.url)).toEqual([`${BASE}/J_1/source`, `${BASE}/J_1/marked-copies/2/file?version=3`])
  })

  it('refuses a file that is not a PDF', async () => {
    answer(() => new Response('<html>sign in</html>'))
    await expect(fetchSourcePdf('J_1')).rejects.toThrow('The drawing is not a PDF, so it is not shown here.')
    await expect(fetchMarkedPdf('J_1', 1, 1)).rejects.toThrow('The marked copy is not a PDF, so it is not shown here.')
  })

  it('says so when the server refuses', async () => {
    answer(() => json({ detail: 'Original PDF is no longer available' }, 404))
    const err = await fetchSourcePdf('J_1').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ProApiError)
    expect((err as ProApiError).message).toBe('The drawing could not be opened: Original PDF is no longer available')
  })

  it('keeps the last PDF for the tab and hands out fresh bytes each time', async () => {
    answer((url) => pdf(url.endsWith('/source') ? 'original' : 'marked'))
    const a = await fetchSourcePdf('J_1')
    const b = await fetchSourcePdf('J_1')
    expect(calls).toHaveLength(1)                     // the second open did not download again
    expect(b).not.toBe(a)                             // the bridge transfers (detaches) each buffer
    expect(text(b)).toBe('%PDF-1.7 original')
    // One entry only: another document replaces it, and another job never reads it.
    await fetchMarkedPdf('J_1', 1, 1)
    await fetchSourcePdf('J_1')
    await fetchSourcePdf('J_2')
    expect(calls).toHaveLength(4)
  })

  it('a refused or non-PDF answer is never kept', async () => {
    answer(() => new Response('nope'))
    await expect(fetchSourcePdf('J_1')).rejects.toThrow()
    answer(() => pdf('original'))
    expect(text(await fetchSourcePdf('J_1'))).toBe('%PDF-1.7 original')
  })
})

describe('saveMarkedVersion', () => {
  const body = new TextEncoder().encode('%PDF-1.7 markup').buffer as ArrayBuffer

  it('posts the raw PDF on top of the base version', async () => {
    answer(() => json({ copy: 1, version: 3, conflict: false, label: 'plans.pdf' }))
    expect(await saveMarkedVersion('J_1', 1, 2, body)).toEqual({ copy: 1, version: 3, conflict: false, label: 'plans.pdf' })
    expect(calls[0].url).toBe(`${BASE}/J_1/marked-copies/1/versions?base_version=2`)
    expect(calls[0].init?.method).toBe('POST')
    expect(calls[0].init?.body).toBe(body)
    expect((calls[0].init?.headers as Record<string, string>)['Content-Type']).toBe('application/pdf')
  })

  it('passes a conflict copy through', async () => {
    answer(() => json({ copy: 2, version: 1, conflict: true, label: 'plans.pdf (conflict 2030-01-05)' }))
    expect(await saveMarkedVersion('J_1', 1, 0, body)).toMatchObject({ copy: 2, version: 1, conflict: true })
  })

  it('says in plain words why a save was refused', async () => {
    const cases: [number, string][] = [
      [507, 'Not saved: storage is almost full. Nothing was changed.'],
      [413, 'Not saved: this drawing is too large to save here.'],
      [403, 'Not saved: you are signed out. Sign in again, then save.'],
      [400, 'Not saved: The file is not a PDF.'],
    ]
    for (const [status, message] of cases) {
      answer(() => json({ detail: 'The file is not a PDF.' }, status))
      await expect(saveMarkedVersion('J_1', 1, 0, body)).rejects.toMatchObject({ status, message })
    }
    expect(saveErrorText(500, 'boom')).toBe('Not saved: boom')
  })
})
