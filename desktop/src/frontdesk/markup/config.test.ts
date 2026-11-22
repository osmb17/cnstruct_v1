import { afterEach, describe, expect, it, vi } from 'vitest'
import { bundleOrigin, frameSrc } from './config'

describe('markup config', () => {
  afterEach(() => { vi.unstubAllEnvs(); vi.resetModules() })

  it('builds the frame URL with the parent origin and document ref in the hash', () => {
    expect(frameSrc('https://h/ops/v/', 'https://app.cnstruct.io', 'fd:o:0:1')).toBe(
      'https://h/ops/v/index.html#ouder=https%3A%2F%2Fapp.cnstruct.io&app=pdf&bestand=fd%3Ao%3A0%3A1&taal=en')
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
})
