import { describe, expect, it } from 'vitest'
import { jobKey, keyPart } from './jobKey'

// The same cases as VistaProgram tests/test_frontdesk_job_link.py KEY_CASES:
// the browser and the server must agree on what "the same job" means.
const KEY_CASES: [string | null, string][] = [
  ['T-1001', 't-1001'],
  ['  Sample   Rd  ', 'sample rd'],
  ['Sample Builders Inc.', 'sample builders inc'],
  ['#T-1001.', 't-1001'],
  ['T 1001', 't 1001'],
  ['', ''],
  [null, ''],
]

describe('job key', () => {
  it.each(KEY_CASES)('%s -> %s', (raw, key) => {
    expect(keyPart(raw)).toBe(key)
  })
  it('keys all three parts', () => {
    expect(jobKey('Sample Builders Inc.', 'SAMPLE RD', 't-1001')).toEqual(
      { customer_key: 'sample builders inc', project_key: 'sample rd', job_number_key: 't-1001' })
  })
})
