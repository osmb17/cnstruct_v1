import { describe, expect, it } from 'vitest'
import type { Bar } from '../types'
import { barsToCutTags, describeCutImport, makeCutImport } from './cutHandoff'

const noLegs = () => ({
  a: { in: null, fmt: '' }, b: { in: null, fmt: '' }, c: { in: null, fmt: '' },
  d: { in: null, fmt: '' }, e: { in: null, fmt: '' }, f: { in: null, fmt: '' },
  g: { in: null, fmt: '' }, o: { in: null, fmt: '' }, k: { in: null, fmt: '' },
  j: { in: null, fmt: '' }, r: { in: null, fmt: '' },
})
const bar = (over: Partial<Bar> & { mark: string }): Bar => ({
  size: '#5', qty: 6, length_in: 65.5, length: `5'-5 1/2"`, shape: 'U', bend_type: '2',
  shape_uri: '', bend_num: '2', legs: noLegs(), notes: 'A bars', ref: '', review_flag: '',
  source_rule: 'rule_a', rule_mark: over.mark, ...over,
})

describe('Classic bars → existing CutTag schema', () => {
  it('carries exactly mark, size, length (as printed) and qty', () => {
    expect(barsToCutTags([bar({ mark: '504' })])).toEqual([
      { mark: '504', size: '#5', length: `5'-5 1/2"`, qty: 6 },
    ])
  })

  it('skips what the server cut-plan path skips: zero qty or zero length', () => {
    const tags = barsToCutTags([
      bar({ mark: '504' }),
      bar({ mark: 'ZQ', qty: 0 }),
      bar({ mark: 'ZL', length_in: 0, length: '' }),
      bar({ mark: '400', size: '#4', qty: 5 }),
    ])
    expect(tags.map((t) => t.mark)).toEqual(['504', '400'])
  })

  it('sends the rows it is given, not a regenerated set', () => {
    // A corrected quantity on the on-screen row is what travels.
    const corrected = [bar({ mark: '504', qty: 99 })]
    expect(barsToCutTags(corrected)[0].qty).toBe(99)
  })

  it('describes the import for the Cut Plan note', () => {
    const imp = makeCutImport([bar({ mark: '504' }), bar({ mark: '400' })],
      { template: 'G2 Inlet', project: 'Hwy 99', jobNo: '7788', edited: false })
    expect(describeCutImport(imp)).toBe('2 tags imported from G2 Inlet · Job 7788')
    expect(describeCutImport({ ...imp, jobNo: '' })).toBe('2 tags imported from G2 Inlet · Hwy 99')
    expect(describeCutImport({ ...imp, edited: true }))
      .toBe('2 tags imported from G2 Inlet · Job 7788 · includes review corrections')
    expect(describeCutImport({ ...imp, tags: imp.tags.slice(0, 1), jobNo: '', project: '' }))
      .toBe('1 tag imported from G2 Inlet')
  })
})
