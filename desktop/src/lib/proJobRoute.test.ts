// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest'
import { readProJobRoute, writeProJobRoute } from './proJobRoute'

const at = (search: string) => new URL(`https://app.cnstruct.io/${search}`)
afterEach(() => window.history.replaceState(null, '', '/'))

describe('readProJobRoute', () => {
  it('reads job, sheet and row', () => {
    expect(readProJobRoute(at('?cnMode=pro&job=J_abc-1&proPage=3&proRow=0')))
      .toEqual({ job: 'J_abc-1', page: 3, row: 0 })
  })
  it('ignores a malformed job id instead of sending it to the API', () => {
    for (const bad of ['../etc', 'a b', 'x'.repeat(129), '', 'J%2F1']) {
      expect(readProJobRoute(at(`?job=${encodeURIComponent(bad)}`))).toBeNull()
    }
  })
  it('drops an invalid sheet or row but keeps the job', () => {
    expect(readProJobRoute(at('?job=J&proPage=0&proRow=-1'))).toEqual({ job: 'J' })
    expect(readProJobRoute(at('?job=J&proPage=abc&proRow=1.5'))).toEqual({ job: 'J' })
  })
})

describe('writeProJobRoute', () => {
  it('records the job without touching the workspace route or adding history', () => {
    window.history.replaceState({ cnstruct: { version: 1, mode: 'pro' } }, '', '/?cnMode=pro&cnTemplate=G2+Inlet')
    const before = window.history.length
    writeProJobRoute({ job: 'J1', page: 2, row: 5 })
    const u = new URL(window.location.href)
    expect(u.searchParams.get('cnMode')).toBe('pro')
    expect(u.searchParams.get('cnTemplate')).toBe('G2 Inlet')
    expect([u.searchParams.get('job'), u.searchParams.get('proPage'), u.searchParams.get('proRow')])
      .toEqual(['J1', '2', '5'])
    expect(window.history.length).toBe(before)
    expect(window.history.state).toEqual({ cnstruct: { version: 1, mode: 'pro' } })
  })
  it('clears every PRO job key with null', () => {
    window.history.replaceState(null, '', '/?cnMode=pro&job=J1&proPage=2&proRow=5')
    writeProJobRoute(null)
    expect(window.location.search).toBe('?cnMode=pro')
  })
  it('never writes on the public order / AR pages', () => {
    window.history.replaceState(null, '', '/order/tok123')
    writeProJobRoute({ job: 'J1' })
    expect(window.location.search).toBe('')
  })
})
