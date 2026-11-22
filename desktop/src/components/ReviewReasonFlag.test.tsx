// @vitest-environment jsdom
// The review flag under the selected PRO bar: one plain line, the estimate, and
// every clause of the note under a closed "Details" (VistaProgram PR #57,
// GET /rows `_review_reason`). Nothing may be hidden, so anything short of a
// complete split shows the whole note, as before.
//
// The fixture is the real GET /rows response of PR #57 on hand-written rows in
// the pipeline's shapes (no job's values): 400 a withheld cage tie, 401 a
// generic row held by a PDF comment, 402 a clean bar, 403 flagged but not held.
import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import fixture from '../__fixtures__/proReviewReasonContract.pr57.json'
import { ReviewReasonFlag } from './ReviewReasonFlag'

afterEach(cleanup)

type Row = Record<string, unknown>
type View = { summary: string; details: { kind: string; text: string }[] }
const rows = fixture.rows.rows as unknown as Row[]
const [tie, pdfComment, , padNote] = rows
const view = (row: Row) => row._review_reason as View
const note = (row: Row) => String(row.NeedsReviewReason)

function showFlag(row: Row) {
  render(<ReviewReasonFlag row={row} note={note(row)} />)
}
const line = () => screen.getByTestId('review-flag-line').textContent
const detailsEl = () => screen.queryByTestId('review-flag-details') as HTMLDetailsElement | null

describe('ReviewReasonFlag: one line, details one click away', () => {
  it('shows the rule that holds the bar in one line, not the whole note', () => {
    showFlag(tie)
    expect(line()).toBe(`⚠ ${view(tie).summary}`)
    expect(line()).not.toContain('investigation (conflict)')
  })

  it('keeps every clause under a closed Details, verbatim and in order', () => {
    showFlag(tie)
    const details = detailsEl()!
    expect(details.open).toBe(false)
    expect(within(details).getByText('Details (6)')).toBeTruthy()
    const items = within(details).getAllByRole('listitem')
    expect(items.map((li) => li.lastElementChild?.textContent)).toEqual(note(tie).split(' | '))
    expect(items.map((li) => li.firstElementChild?.textContent)).toEqual(
      ['On hold', 'Estimate', 'Engine', 'Open input', 'Company standard', 'Question'])
  })

  it('lists the PDF comment and the field reasons the panel never showed', () => {
    showFlag(pdfComment)
    expect(line()).toBe(`⚠ ${view(pdfComment).summary}`)
    const items = within(detailsEl()!).getAllByRole('listitem')
    expect(items.map((li) => li.lastElementChild?.textContent)).toEqual([
      'missing_structure_ref placeholder_bar_mark pdf_comment_pending',
      'PDF comment (reviewer, 20220816) not applied: "Make the bars 48 long"',
      "length: the callout names 'TIES', but no shape was drawn or read",
    ])
    expect(items.map((li) => li.firstElementChild?.textContent)).toEqual(['On hold', 'Conflict', 'Field'])
  })

  it('shows the estimate outside Details, marked not for fabrication', () => {
    showFlag(tie)
    const estimate = screen.getByTestId('review-flag-estimate')
    expect(estimate.textContent).toBe(`Estimate 7'-1": NOT FOR FABRICATION`)
    expect(estimate.closest('details')).toBeNull()
  })

  it('shows no estimate when the bar is not held or the API gives none', () => {
    showFlag(pdfComment)          // held, no estimate served
    expect(screen.queryByTestId('review-flag-estimate')).toBeNull()
    cleanup()
    showFlag(padNote)             // flagged for review, not held
    expect(screen.queryByTestId('review-flag-estimate')).toBeNull()
    expect(line()).toBe('⚠ placeholder_bar_mark Switchboard pad: no PRO solver for its hooked double mat')
  })
})

describe('ReviewReasonFlag: the whole note whenever the split could hide something', () => {
  function without(row: Row, key: string): Row {
    const copy = { ...row }
    delete copy[key]
    return copy
  }

  it('an API without the split (before PR #57) shows the whole note, as before', () => {
    showFlag(without(tie, '_review_reason'))
    expect(line()).toBe(`⚠ ${note(tie)}`)
    expect(detailsEl()).toBeNull()
    // The estimate line reads _fabrication, which that API already serves.
    expect(screen.getByTestId('review-flag-estimate').textContent).toBe(`Estimate 7'-1": NOT FOR FABRICATION`)
  })

  it('a split that does not carry every clause of the note shows the whole note', () => {
    const longer = { ...tie, NeedsReviewReason: `${note(tie)} | engine: a clause the split never saw` }
    showFlag(longer)
    expect(line()).toBe(`⚠ ${note(longer)}`)
    expect(detailsEl()).toBeNull()
  })

  it.each([
    ['not an object', 'unverified_dimension: cover_in'],
    ['no summary', { details: view(tie).details }],
    ['a blank summary', { summary: '  ', details: view(tie).details }],
    ['details not a list', { summary: view(tie).summary, details: 'x' }],
    ['an added item that is not text', {
      summary: view(tie).summary, details: [...view(tie).details, { kind: 'conflict', text: { a: 1 } }] }],
  ])('a malformed split (%s) shows the whole note', (_label, bad) => {
    showFlag({ ...tie, _review_reason: bad })
    expect(line()).toBe(`⚠ ${note(tie)}`)
    expect(detailsEl()).toBeNull()
  })

  it('a kind this panel does not know is shown by its own name', () => {
    const extra = { ...view(tie), details: [...view(tie).details, { kind: 'new_kind', text: 'a later fact' }] }
    showFlag({ ...tie, _review_reason: extra })
    const last = within(detailsEl()!).getAllByRole('listitem').at(-1)!
    expect(last.firstElementChild?.textContent).toBe('new_kind')
    expect(last.lastElementChild?.textContent).toBe('a later fact')
  })
})
