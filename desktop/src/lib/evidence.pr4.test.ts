import { describe, expect, it } from 'vitest'
import fixture from '../__fixtures__/proEvidenceContract.pr4.json'
import type { RowLike } from './evidence'
import { evidenceCoverage, evidenceLinksFromRows, linkForEntity, parseServerEvidence } from './evidence'

// Rows below are the REAL GET /rows response of VistaProgram PR #4
// (captured offline with its FastAPI test client), not a hand-written mock.
const rows = fixture.rows.rows as unknown as RowLike[]
const sizes = { 1: { w: 1000, h: 1000 }, 2: { w: 1000, h: 1000 }, 3: { w: 500, h: 500 } }

describe('evidence links from the PR #4 contract', () => {
  const links = evidenceLinksFromRows(rows, sizes)

  it('uses the server evidence status, never the human review status', () => {
    const st = [0, 1, 2, 3].map((i) => linkForEntity(links, String(i))!.evidence_status)
    expect(st).toEqual(['confirmed', 'approximate', 'approximate', 'missing'])
    // Row 0 is human-corrected but its evidence status is still the machine's.
    expect(fixture.rows.rows[0]._review_status).toBe('corrected')
    expect(linkForEntity(links, '0')!.evidence_status_source).toBe('server')
  })

  it('draws exact boxes only; ambiguous boxes become non-drawn candidates', () => {
    const amb = linkForEntity(links, '2')!
    expect(amb.regions).toEqual([])
    expect(amb.bbox_normalized).toBeNull()
    expect(amb.candidates).toHaveLength(1)
    expect(amb.candidates[0].bbox_normalized).toEqual([0.01, 0.02, 0.03, 0.04])
  })

  it('page-only and missing rows get navigation but no coordinates', () => {
    for (const id of ['1', '3']) {
      const l = linkForEntity(links, id)!
      expect(l.regions).toEqual([])
      expect(l.candidates).toEqual([])
      expect(l.bbox_normalized).toBeNull()
    }
  })

  it('a row recorded on two sheets links to both, primary sheet first', () => {
    const forRow0 = links.filter((l) => l.entity_id === '0')
    expect(forRow0.map((l) => l.page)).toEqual([1, 3])
    expect(forRow0[0].other_pages).toEqual([3])
    expect(forRow0[1].other_pages).toEqual([1])
    expect(forRow0[1].bbox_normalized).toEqual([0.08, 0.12, 0.16, 0.04])
    // coverage counts rows, not links
    expect(evidenceCoverage(links).total).toBe(4)
    expect(evidenceCoverage(links).withBox).toBe(1)
  })

  it('unknown page size yields no box rather than a wrong one', () => {
    const l = linkForEntity(evidenceLinksFromRows(rows, {}), '0')!
    expect(l.regions).toEqual([])
    expect(l.evidence_status).toBe('confirmed')
  })
})

describe('older backend (no _evidence)', () => {
  it('falls back to BBox/EvidenceText and labels the source as client', () => {
    const legacy = [
      { _row_idx: 0, PageNumber: 1, BBox: '10,10,10,10', EvidenceText: 'x' },
      { _row_idx: 1, PageNumber: 1, BBox: '', EvidenceText: '#4 @ 18' },
      { _row_idx: 2, PageNumber: 1, BBox: '', EvidenceText: '' },
    ]
    const links = evidenceLinksFromRows(legacy, { 1: { w: 100, h: 100 } })
    expect(links.map((l) => l.evidence_status)).toEqual(['confirmed', 'approximate', 'missing'])
    expect(links.every((l) => l.evidence_status_source === 'client')).toBe(true)
  })

  it('malformed server evidence is ignored, not trusted', () => {
    expect(parseServerEvidence({ status: 'certain', locations: [] })).toBeNull()
    expect(parseServerEvidence({ status: 'confirmed', locations: [{ page: 1, bbox: [1, 2, 0, 4], exact: true }] })!
      .locations).toEqual([])
  })
})
