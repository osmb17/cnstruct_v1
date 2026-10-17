// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { readWorkspaceRoute, writeWorkspaceRoute } from './navigation'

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
