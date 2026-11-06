// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import fixture from '../__fixtures__/proEvidenceContract.pr4.json'
import { EvidenceLookupResult, EvidenceStatusPanel } from './EvidenceReview'
import { evidenceLinksFromRows, linkForEntity } from '../lib/evidence'
import type { RowLike } from '../lib/evidence'

afterEach(cleanup)
const rows = fixture.rows.rows as unknown as Record<string, unknown>[]
const links = evidenceLinksFromRows(rows as RowLike[], { 1: { w: 1000, h: 1000 }, 2: { w: 1000, h: 1000 } })

describe('EvidenceStatusPanel', () => {
  it('shows machine evidence separately from the human review, with AI value and provenance', () => {
    const onGoPage = vi.fn()
    render(<EvidenceStatusPanel link={linkForEntity(links, '0')} row={rows[0]} onGoPage={onGoPage} />)
    expect(screen.getByTestId('evidence-status').textContent).toBe('Located on drawing')
    expect(screen.getByTestId('ai-originals').textContent).toContain('Quantity: 6 → 7')
    const prov = screen.getByTestId('review-provenance').textContent!
    expect(prov).toContain('user_123')
    expect(prov).toContain('evidence then: Located on drawing')
    fireEvent.click(screen.getByRole('button', { name: 'Page 3' }))
    expect(onGoPage).toHaveBeenCalledWith(3)
  })

  it('approximate rows say no box is drawn; ambiguous ones mention dotted candidates', () => {
    render(<EvidenceStatusPanel link={linkForEntity(links, '1')} row={rows[1]} onGoPage={vi.fn()} />)
    expect(screen.getByTestId('evidence-status').textContent).toBe('Approximate — page only')
    expect(screen.getByText(/No box is drawn: page 1/)).toBeTruthy()
    cleanup()
    render(<EvidenceStatusPanel link={linkForEntity(links, '2')} row={rows[2]} onGoPage={vi.fn()} />)
    expect(screen.getByText(/1 possible location\(s\) shown dotted/)).toBeTruthy()
  })

  it('missing evidence is stated, and an unreviewed row shows no review record', () => {
    render(<EvidenceStatusPanel link={linkForEntity(links, '3')} row={rows[3]} onGoPage={vi.fn()} />)
    expect(screen.getByTestId('evidence-status').textContent).toBe('No drawing evidence')
    expect(screen.queryByTestId('review-provenance')).toBeNull()
    expect(screen.queryByTestId('ai-originals')).toBeNull()
  })
})

describe('EvidenceLookupResult', () => {
  const label = (i: number) => `row-${i}`
  it('lists exact hits, ambiguous candidates and page-only rows separately', () => {
    const onSelect = vi.fn()
    render(<EvidenceLookupResult lookup={{ state: 'done', result: fixture.evidence_at_hit as never }}
      rowLabel={label} onSelectRow={onSelect} onClose={vi.fn()} />)
    expect(screen.getByText('Located here')).toBeTruthy()
    expect(screen.getByText('On this page, no box recorded')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'row-1' }))
    expect(onSelect).toHaveBeenCalledWith(1)
    cleanup()
    render(<EvidenceLookupResult lookup={{ state: 'done', result: fixture.evidence_at_page2 as never }}
      rowLabel={label} onSelectRow={vi.fn()} onClose={vi.fn()} />)
    expect(screen.getByText('Possibly here (ambiguous)')).toBeTruthy()
    expect(screen.queryByText('Located here')).toBeNull()
  })

  it('loading, unsupported, error and empty states', () => {
    const props = { rowLabel: label, onSelectRow: vi.fn(), onClose: vi.fn() }
    const { rerender } = render(<EvidenceLookupResult lookup={{ state: 'loading', page: 2 }} {...props} />)
    expect(screen.getByText(/Looking up rows .* page 2/)).toBeTruthy()
    rerender(<EvidenceLookupResult lookup={{ state: 'unsupported' }} {...props} />)
    expect(screen.getByText(/does not support/)).toBeTruthy()
    rerender(<EvidenceLookupResult lookup={{ state: 'error', message: 'boom' }} {...props} />)
    expect(screen.getByText('Lookup failed: boom')).toBeTruthy()
    rerender(<EvidenceLookupResult lookup={{ state: 'done', result: { job_id: 'J', page: 1, x: 0, y: 0, hits: [], candidates: [], page_only: [] } }} {...props} />)
    expect(screen.getByText(/No barlist row has recorded evidence here/)).toBeTruthy()
    rerender(<EvidenceLookupResult lookup={{ state: 'idle' }} {...props} />)
    expect(screen.queryByTestId('evidence-lookup')).toBeNull()
  })
})
