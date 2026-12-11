import { describe, expect, it } from 'vitest'
import { readableReason, humanStatus, type Line } from './reviewText'

// Shape of the engine's flag text on a rectangular pedestal cage held for a
// minimum-only footing depth. Detail names are synthetic.
const CHAIN = 'vertical run footing bottom 2\'-0" below grade, direct (DRAWING); footing top 0\'-6" below grade + thickness 1\'-0" = 1\'-6", indirect (DRAWING); controlling chain selected by input: direct (2\'-0"); pedestal top 0\'-8" above grade (DRAWING); overall 0\'-8" + 2\'-0" = 2\'-8" (DERIVED); vertical run 2\'-8" - top cover 0\'-3" (ENGINE_ASSUMPTION: existing 3" cage end clear) - footing bottom cover 0\'-3" (ENGINE_ASSUMPTION: existing 3" cage end clear) = 2\'-2" (DERIVED) is derived from printed parts (pedestal top above grade 8" (1 PAD DETAIL); footing top below grade 6" Min. (1 PAD DETAIL); footing thickness 12" Min. (1 PAD DETAIL); footing bottom below grade 24" Min. (1 PAD DETAIL)); both routes are minimums to the same footing bottom (24" Min. to the footing bottom, and 6" Min. to the footing top plus 12" Min. footing thickness); a depth of 24" or more satisfies both, so the larger is the governing lower bound. It is a minimum, not an installed depth; it rests on a minimum, so the height is a lower bound, not an installed dimension — tie count withheld until an exact fabrication height is authorized'
const TIE_FLAG = `missing_or_bad_cut_length missing_or_bad_structure_dims zero_length unverified_dimension: ${CHAIN} | ESTIMATE / NOT FOR FABRICATION: 2-0 is the engine length built on unverified dimensions (footing_bottom_below_grade_in); it may change once they are verified | engine: closed tie emitted as T1/T2; per-leg chart mapping (B/C/D/E sides, G inner, A tail) pending the bend chart | unresolved: cover_in — cover note "3" Cover - dimensioned at bottom of footing to footing bottom reinforcement (1 PAD DETAIL)" names another component, not the cage ties; the cage's own cover is not stated — engine default runs, tie cut withheld; engine default used | company_standard: top_clear_in — top clear to longs not stated; engine default 3" | company_standard: bot_clear_in — bottom clear to longs not stated; engine default 3" | company_standard: tie_ear_in — tie hook ears not stated; engine default 4" | unresolved: tie_bend_type — closed-tie chart (T1/T2) not established by the drawing; engine default T1`
const BRACE_FLAG = 'missing_or_bad_cut_length missing_or_bad_structure_dims zero_length shop_default_not_on_drawing: brace_count is a shop default, not on the drawing — cut length withheld until an estimator accepts the shop practice for this job | company_standard: brace_count — rack braces are a shop default, not a drawing item | company_standard: brace_type — rack brace shape is a shop default engine_row_evidence_unavailable'

const text = (l: Line) => l.map((p) => (typeof p === 'string' ? p : `[${p.text}]`)).join(' ').replace(/\s+/g, ' ')

describe('readableReason', () => {
  it('splits a held-cut flag into titled blocks, worst first, codes as plain words', () => {
    const r = readableReason(TIE_FLAG)
    expect(r.codes).toEqual(['No cut length yet', 'Structure size incomplete', 'Length is zero'])
    expect(r.blocks.map((b) => [b.title, b.tone])).toEqual([
      ['A dimension is not confirmed', 'held'],
      ['Estimate only, not for fabrication', 'estimate'],
      ['Not settled by the drawing', 'open'],
      ['Shop standards filled in', 'assumed'],
      ['Engine notes', 'engine'],
    ])
  })

  it('puts one step per line, provenance as tags, and lifts out what releases the cut', () => {
    const held = readableReason(TIE_FLAG).blocks[0]
    const lines = held.lines.map(text)
    expect(lines[0]).toBe('Vertical run footing bottom 2\'-0" below grade, direct [drawing]')
    expect(lines).toContain('Overall 0\'-8" + 2\'-0" = 2\'-8" [worked out]')
    expect(lines.find((l) => l.startsWith('Vertical run 2\'-8"'))).toContain('[assumed: existing 3" cage end clear]')
    // the "printed parts" recap repeats the steps above and is dropped from the lines
    expect(lines.join(' ')).not.toContain('printed parts')
    expect(held.need).toBe('Tie count withheld until an exact fabrication height is authorized')
  })

  it('writes shop defaults as "Field — what was said", in plain field names', () => {
    const assumed = readableReason(TIE_FLAG).blocks.find((b) => b.tone === 'assumed')!
    expect(assumed.lines.map(text)).toEqual([
      'Top clearance — top clear to longs not stated · engine default 3"',
      'Bottom clearance — bottom clear to longs not stated · engine default 3"',
      'Tie hook ears — tie hook ears not stated · engine default 4"',
    ])
    expect(readableReason(TIE_FLAG).blocks[1].lines.map(text)[0]).toContain('(footing bottom below grade)')
  })

  it('reads long code labels and a code glued to the end', () => {
    const r = readableReason(BRACE_FLAG)
    expect(r.codes).toContain('No drawing box for this row')
    expect(r.blocks[0].title).toBe('Shop default, not on the drawing')
    expect(r.blocks[0].need).toBe('Cut length withheld until an estimator accepts the shop practice for this job')
  })

  it('a plain-words label becomes the title; text after the condition stays a line', () => {
    const r = readableReason('cage height not established: ' + CHAIN.replace('tie count', 'cut length')
      + '. The verticals and ties are in the barlist as estimates; none is released')
    expect(r.blocks[0].title).toBe('Cage height not established')
    expect(r.blocks[0].need).toBe('Cut length withheld until an exact fabrication height is authorized')
    expect(r.blocks[0].lines.map(text)).toContain('None is released')
  })

  it('plain text with no codes comes back as one note, nothing lost', () => {
    const r = readableReason('Cage inputs failed validation; Classic was not run.')
    expect(r.blocks).toEqual([{ title: 'Note', tone: 'note', lines: [['Cage inputs failed validation'], ['Classic was not run']] }])
    expect(r.codes).toEqual([])
  })

  it('words status codes', () => {
    expect(humanStatus('CAGE_LENGTH_WITHHELD')).toBe('Cage length withheld')
    expect(humanStatus('CAGE_RECTANGULAR')).toBe('Rectangular cage')
    expect(humanStatus('Already words')).toBe('Already words')
  })
})
