// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { pushPanelRoute, readPanelRoute, readWorkspaceRoute, writeWorkspaceRoute } from './navigation'

afterEach(() => { vi.restoreAllMocks(); window.history.replaceState({}, '', '/') })

describe('workspace History API boundary', () => {
  it('round trips folder routes without losing the active template or unrelated parameters', () => {
    window.history.replaceState({}, '', '/?job=J&checkout=success#drawing')
    const route = { mode: 'classic' as const, template: 'G2 Inlet', selector: { family: 'G Inlets', type: 'G2' } }
    writeWorkspaceRoute(route, 'push')
    expect(readWorkspaceRoute(new URL(window.location.href))).toEqual(route)
    expect(new URLSearchParams(window.location.search).get('job')).toBe('J')
    writeWorkspaceRoute({ mode: 'classic', template: 'G2 Inlet Top' }, 'push')
    expect(new URLSearchParams(window.location.search).has('cnSelect')).toBe(false)
    expect(new URLSearchParams(window.location.search).has('cnFamily')).toBe(false)
    expect(new URLSearchParams(window.location.search).has('cnType')).toBe(false)
    expect(new URLSearchParams(window.location.search).get('checkout')).toBe('success')
  })
  it('preserves pathname, query parameters, hash and foreign history state', () => {
    window.history.replaceState({ clerk: 'keep' }, '', '/?job=J&checkout=success&redirect_url=%2Fapp&pro_model=sonnet#review')
    writeWorkspaceRoute({ mode: 'classic', template: 'G2 Inlet Top' }, 'replace')
    const url = new URL(window.location.href)
    expect(Object.fromEntries(url.searchParams)).toEqual({
      job: 'J', checkout: 'success', redirect_url: '/app', pro_model: 'sonnet',
      cnMode: 'classic', cnTemplate: 'G2 Inlet Top',
    })
    expect(url.hash).toBe('#review')
    expect(window.history.state.clerk).toBe('keep')
    expect(readWorkspaceRoute(url)).toEqual({ mode: 'classic', template: 'G2 Inlet Top' })
  })

  it('normalizes only the direct-entry record and does not manufacture parents or duplicate steps', () => {
    window.history.replaceState({}, '', '/?cnMode=pro&job=J')
    const push = vi.spyOn(window.history, 'pushState')
    const before = window.history.length
    const route = readWorkspaceRoute(new URL(window.location.href))
    writeWorkspaceRoute(route, 'replace')
    writeWorkspaceRoute(route, 'push')
    expect(window.history.length).toBe(before)
    expect(push).not.toHaveBeenCalled()
    writeWorkspaceRoute({ ...route, mode: 'cuts' }, 'push')
    expect(push).toHaveBeenCalledTimes(1)
  })

  it.each(['/order/TOKEN', '/ar/TOKEN'])('leaves public %s routing untouched', path => {
    window.history.replaceState({ public: true }, '', path + '?job=J#anchor')
    const push = vi.spyOn(window.history, 'pushState')
    const replace = vi.spyOn(window.history, 'replaceState')
    writeWorkspaceRoute({ mode: 'classic', template: 'G2 Inlet' }, 'replace')
    writeWorkspaceRoute({ mode: 'pro', template: '' }, 'push')
    expect(push).not.toHaveBeenCalled()
    expect(replace).not.toHaveBeenCalled()
    expect(window.location.pathname).toBe(path)
  })

  it('validates modes and reads refreshed routes from the URL without history state', () => {
    expect(readWorkspaceRoute(new URL('https://cnstruct.test/?cnMode=bad'), 'cuts').mode).toBe('cuts')
    expect(readWorkspaceRoute(new URL('https://cnstruct.test/?cnMode=classic&cnTemplate=G2%20Inlet')))
      .toEqual({ mode: 'classic', template: 'G2 Inlet' })
  })
})

describe('panel history steps', () => {
  const here = () => new URL(window.location.href)
  it('opening and leaving Front Desk are each one step, and repeats write nothing', () => {
    window.history.replaceState({}, '', '/?cnMode=classic&cnTemplate=G2+Inlet')
    const push = vi.spyOn(window.history, 'pushState')
    pushPanelRoute('frontdesk'); pushPanelRoute('frontdesk')
    expect(readPanelRoute(here())).toBe('frontdesk')
    expect(here().searchParams.get('cnTemplate')).toBe('G2 Inlet')
    pushPanelRoute(null); pushPanelRoute(null)
    expect(readPanelRoute(here())).toBeNull()
    expect(push).toHaveBeenCalledTimes(2)
  })
  it('picking a tool leaves the panel in the same step; a plain route write keeps it', () => {
    window.history.replaceState({}, '', '/?cnMode=classic&cnPanel=frontdesk')
    writeWorkspaceRoute({ mode: 'classic', template: '' }, 'replace')
    expect(readPanelRoute(here())).toBe('frontdesk')
    const push = vi.spyOn(window.history, 'pushState')
    writeWorkspaceRoute({ mode: 'classic', template: '' }, 'push', true)
    expect(readPanelRoute(here())).toBeNull()
    expect(push).toHaveBeenCalledTimes(1)
  })
  it('ignores a panel name it does not know', () => {
    expect(readPanelRoute(new URL('http://x/?cnPanel=admin'))).toBeNull()
  })
})

describe('the History page route', () => {
  it('is its own history step, read back from the address, and replaces Front Desk in it', () => {
    window.history.replaceState({ clerk: 'keep' }, '', '/?cnMode=pro&job=J1')
    const steps = window.history.length
    pushPanelRoute('history')
    expect(window.history.length).toBe(steps + 1)
    expect(readPanelRoute(new URL(window.location.href))).toBe('history')
    expect(new URL(window.location.href).searchParams.get('job')).toBe('J1')
    expect(window.history.state.clerk).toBe('keep')
    pushPanelRoute('history')                                   // already there: nothing is written
    expect(window.history.length).toBe(steps + 1)
    pushPanelRoute('frontdesk')
    expect(readPanelRoute(new URL(window.location.href))).toBe('frontdesk')
    pushPanelRoute(null)
    expect(readPanelRoute(new URL(window.location.href))).toBeNull()
  })
})
