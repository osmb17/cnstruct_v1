import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('../proApi', () => ({
  PRO_BASE: 'http://pro.test',
  ProApiError: class extends Error {
    status: number
    constructor(status: number, message: string) { super(message); this.status = status }
  },
  proErrorText: async () => 'refused',
  proHeaders: async (extra: Record<string, string> = {}) => ({ Authorization: 'Bearer t', ...extra }),
}))

import { fetchMarkedBytes, markupEnabled, saveMarkedVersion, sendToProTakeoff } from './frontdeskApi'

const ROOT = 'http://pro.test/api/v1/admin/frontdesk'
const buf = (s: string) => new TextEncoder().encode(s).buffer
const stub = (res: Partial<Response>) => {
  const f = vi.fn(async (..._a: unknown[]) => res as Response)
  vi.stubGlobal('fetch', f)
  return f
}

describe('marked-copy API client', () => {
  afterEach(() => { vi.unstubAllGlobals() })

  it('markupEnabled: 200 true, 404 false, other throws', async () => {
    const f = stub({ ok: true, status: 200 })
    expect(await markupEnabled()).toBe(true)
    expect(f.mock.calls[0][0]).toBe(`${ROOT}/marked-copies/enabled`)
    stub({ ok: false, status: 404 })
    expect(await markupEnabled()).toBe(false)
    stub({ ok: false, status: 500 })
    await expect(markupEnabled()).rejects.toMatchObject({ status: 500 })
  })

  it('fetchMarkedBytes returns PDF bytes and rejects other content', async () => {
    const f = stub({ ok: true, arrayBuffer: async () => buf('%PDF-1.7 synthetic') })
    const out = await fetchMarkedBytes('o', 0, 1, 2)
    expect(out.byteLength).toBe(18)
    expect(String(f.mock.calls[0][0])).toBe(`${ROOT}/orders/o/attachments/0/marked-copies/file?copy=1&version=2`)
    stub({ ok: true, arrayBuffer: async () => buf('<html>nope</html>') })
    await expect(fetchMarkedBytes('o', 0)).rejects.toThrow(/not a PDF/)
    const g = stub({ ok: true, arrayBuffer: async () => buf('%PDF-1.7') })
    await fetchMarkedBytes('o', 0)
    expect(String(g.mock.calls[0][0])).toBe(`${ROOT}/orders/o/attachments/0/marked-copies/file`)
  })

  it('saveMarkedVersion posts the bytes as application/pdf with base_version', async () => {
    const f = stub({ ok: true, status: 200, json: async () => ({ copy: 1, version: 4, conflict: false, label: 'Copy 1' }) })
    const bytes = buf('%PDF-1.7 x')
    const out = await saveMarkedVersion('o', 0, 1, 3, bytes)
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe(`${ROOT}/orders/o/attachments/0/marked-copies/1/versions?base_version=3`)
    expect(init.method).toBe('POST')
    expect(init.body).toBe(bytes)
    expect((init.headers as Record<string, string>)['Content-Type']).toBe('application/pdf')
    expect(out.version).toBe(4)
  })

  it('sendToProTakeoff appends the chosen copy and version', async () => {
    const f = stub({ ok: true, status: 200, json: async () => ({ link: {}, existing: false }) })
    await sendToProTakeoff('o', 0, { copy: 1, version: 2 })
    expect(f.mock.calls[0][0]).toBe(`${ROOT}/orders/o/attachments/0/pro-takeoff?copy=1&version=2`)
    await sendToProTakeoff('o', 0)
    expect(f.mock.calls[1][0]).toBe(`${ROOT}/orders/o/attachments/0/pro-takeoff`)
  })
})
