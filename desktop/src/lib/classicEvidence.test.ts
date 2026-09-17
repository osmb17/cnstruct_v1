import { describe, expect, it } from 'vitest'
import { sameClassicInputs } from './classicEvidence'

describe('Classic input invalidation', () => {
  it('ignores key insertion order but rejects changed inputs and types', () => {
    expect(sameClassicInputs({ height: '4', width: 2 }, { width: 2, height: '4' })).toBe(true)
    expect(sameClassicInputs({ height: '4' }, { height: '8' })).toBe(false)
    expect(sameClassicInputs({ height: '4' }, { height: 4 })).toBe(false)
    expect(sameClassicInputs({ height: '4' }, {})).toBe(false)
  })
})
