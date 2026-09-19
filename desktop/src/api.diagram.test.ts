// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { fetchDiagram, DiagramSuperseded } from './api'
afterEach(() => vi.unstubAllGlobals())
const response = (name: string) => Response.json({ views: [{ name, image: name }] })
it('cancels an older render when returning to cached dimensions', async () => {
  let finish!: (r: Response) => void
  const fetcher = vi.fn().mockResolvedValueOnce(response('cached'))
    .mockImplementationOnce(() => new Promise<Response>(resolve => { finish = resolve }))
  vi.stubGlobal('fetch', fetcher)
  const inputs = { inlet_type: 'G4', x_dim_ft: '5.25' }
  await fetchDiagram('G Inlet', inputs)
  const pending = fetchDiagram('G Inlet', { ...inputs, x_dim_ft: '6.5' })
  const rejected = expect(pending).rejects.toBeInstanceOf(DiagramSuperseded)
  await vi.waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2))
  expect((await fetchDiagram('G Inlet', inputs))[0].name).toBe('cached')
  expect(fetcher.mock.calls[1][1].signal.aborted).toBe(true)
  finish(response('obsolete'))
  await rejected
})
it('discards old data even when response headers arrived before the next edit', async () => {
  let finish!: (data: unknown) => void
  const json = vi.fn(() => new Promise(resolve => { finish = resolve }))
  vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce({ ok: true, json })
    .mockResolvedValueOnce(response('new')))
  const pending = fetchDiagram('G Inlet', { inlet_type: 'G6', y_dim_ft: '4.25' })
  const rejected = expect(pending).rejects.toBeInstanceOf(DiagramSuperseded)
  await vi.waitFor(() => expect(json).toHaveBeenCalled())
  expect((await fetchDiagram('G Inlet', { inlet_type: 'G6', y_dim_ft: '5.5' }))[0].name).toBe('new')
  finish({ views: [{ name: 'old', image: 'old' }] })
  await rejected
})
