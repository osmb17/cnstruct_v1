// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest'
import { PRO_OPUS_MODEL, proSessionModel } from '../proApi'

afterEach(() => sessionStorage.clear())

describe('proSessionModel (demo opt-in to Opus 5.5)', () => {
  it('defaults to the backend default for everyone', () => {
    expect(proSessionModel('')).toBeUndefined()
  })
  it('?pro_model=opus opts this session into Opus 5.5 and sticks', () => {
    expect(proSessionModel('?pro_model=opus')).toBe(PRO_OPUS_MODEL)
    expect(proSessionModel('')).toBe(PRO_OPUS_MODEL)
  })
  it('?pro_model=default clears it; anything else cannot pick a model', () => {
    proSessionModel('?pro_model=opus')
    expect(proSessionModel('?pro_model=default')).toBeUndefined()
    expect(proSessionModel('?pro_model=claude-sonnet-4-6')).toBeUndefined()
    sessionStorage.setItem('cnstruct.proModel', 'some-other-model')
    expect(proSessionModel('')).toBeUndefined()
  })
})
