import { afterEach, describe, expect, it, vi } from 'vitest'
import { bundleOrigin, frameSrc, markupBundleUsable } from './config'

describe('PDF Studio config', () => {
  afterEach(() => { vi.unstubAllEnvs(); vi.resetModules() })

  it('builds the frame URL with the parent origin and document ref in the hash', () => {
    expect(frameSrc('https://h/ops/v/', 'https://app.cnstruct.io', 'job:o:1')).toBe(
      'https://h/ops/v/index.html#ouder=https%3A%2F%2Fapp.cnstruct.io&app=pdf&bestand=job%3Ao%3A1&taal=en')
  })

  it('normalizes a bundle URL without a trailing slash', () => {
    expect(frameSrc('https://h/ops/v', 'https://p', 'r')).toContain('https://h/ops/v/index.html#')
  })

  it('reads the bundle origin', () => {
    expect(bundleOrigin('https://h/ops/v/')).toBe('https://h')
  })

  it('forces a trailing slash on the env bundle URL and builds the source URL', async () => {
    vi.stubEnv('VITE_MARKUP_BUNDLE_URL', 'https://h/ops/v')
    vi.stubEnv('VITE_MARKUP_OPS_VERSION', '1.2.3')
    const c = await import('./config')
    expect(c.MARKUP_BUNDLE_URL).toBe('https://h/ops/v/')
    expect(c.MARKUP_OPS_VERSION).toBe('1.2.3')
    expect(c.OPS_SOURCE_URL).toBe('https://github.com/OpenAEC-Foundation/open-pdf-studio/tree/v1.2.3')
  })

  it('is empty when the bundle URL is unset', async () => {
    vi.stubEnv('VITE_MARKUP_BUNDLE_URL', '')
    const c = await import('./config')
    expect(c.MARKUP_BUNDLE_URL).toBe('')
  })

  it('frames only an https bundle on its own address, or http on this computer from an http page', () => {
    const app = { origin: 'https://app.cnstruct.io', protocol: 'https:' }
    const local = { origin: 'http://localhost:5173', protocol: 'http:' }
    expect(markupBundleUsable('https://bundle.example/ops/v/', app)).toBe(true)
    expect(markupBundleUsable('http://localhost:4000/ops/v/', local)).toBe(true)
    expect(markupBundleUsable('http://127.0.0.1:4000/ops/v/', local)).toBe(true)
    for (const bad of ['', '/ops/v/', 'ops/v/', 'https://app.cnstruct.io/ops/', 'https://cnstruct.io/ops/',
      'https://x.cnstruct.io/ops/', 'https://user:pw@bundle.example/ops/', 'http://bundle.example/ops/',
      'http://localhost:4000/ops/', 'javascript:alert(1)', 'data:text/html,x']) {
      expect(markupBundleUsable(bad, app), bad).toBe(false)
    }
    // The page's own origin is never framed, even on this computer.
    expect(markupBundleUsable('http://localhost:5173/ops/', local)).toBe(false)
  })
})
