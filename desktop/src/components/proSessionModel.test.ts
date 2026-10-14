// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { PRO_DEFAULT_MODEL, PRO_OPUS_MODEL, PRO_SONNET_TEST_MODEL, proSessionModel, uploadProJob } from '../proApi'

afterEach(() => { sessionStorage.clear(); vi.unstubAllGlobals() })

describe('PRO model selection', () => {
  it('defaults to Claude Opus 5.5 with no URL parameter', () => {
    expect(PRO_DEFAULT_MODEL).toBe('claude-opus-5-5')
    expect(proSessionModel('')).toBe(PRO_OPUS_MODEL)
  })

  it('?pro_model=sonnet is an explicit testing override that survives reloads/navigation in the tab', () => {
    expect(proSessionModel('?pro_model=sonnet')).toBe(PRO_SONNET_TEST_MODEL)
    expect(proSessionModel('')).toBe(PRO_SONNET_TEST_MODEL)            // later page loads, no param
    expect(proSessionModel('?job=CN_123')).toBe(PRO_SONNET_TEST_MODEL)  // opening a job
  })

  it('?pro_model=default (or opus) returns to Opus', () => {
    proSessionModel('?pro_model=sonnet')
    expect(proSessionModel('?pro_model=default')).toBe(PRO_OPUS_MODEL)
    proSessionModel('?pro_model=sonnet')
    expect(proSessionModel('?pro_model=opus')).toBe(PRO_OPUS_MODEL)
    expect(proSessionModel('')).toBe(PRO_OPUS_MODEL)
  })

  it('no other value or stored string can select a model', () => {
    expect(proSessionModel('?pro_model=claude-sonnet-4-6')).toBe(PRO_OPUS_MODEL)
    sessionStorage.setItem('cnstruct.proModel', 'some-other-model')
    expect(proSessionModel('')).toBe(PRO_OPUS_MODEL)
    sessionStorage.setItem('cnstruct.proModel', PRO_OPUS_MODEL)          // value left by the old opt-in
    expect(proSessionModel('')).toBe(PRO_OPUS_MODEL)
  })
})

describe('uploadProJob sends the model to the backend', () => {
  function stub() {
    const sent: string[] = []
    vi.stubGlobal('fetch', vi.fn(async (_url: string, init?: RequestInit) => {
      sent.push(String((init?.body as FormData).get('model')))
      return { ok: true, status: 200, json: async () => ({ job_id: 'J', status: 'queued' }) } as Response
    }))
    return sent
  }
  const pdf = () => new File([new Uint8Array([37, 80, 68, 70])], 'g.pdf', { type: 'application/pdf' })

  it('a normal upload (no model given, no override) sends Opus 5.5', async () => {
    const sent = stub()
    await uploadProJob(pdf(), { extract: false })
    expect(sent).toEqual([PRO_OPUS_MODEL])
  })

  it('the Sonnet testing override reaches the backend; an explicit model wins', async () => {
    const sent = stub()
    proSessionModel('?pro_model=sonnet')
    await uploadProJob(pdf())
    await uploadProJob(pdf(), { model: PRO_OPUS_MODEL })
    expect(sent).toEqual([PRO_SONNET_TEST_MODEL, PRO_OPUS_MODEL])
  })
})
