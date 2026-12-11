// @vitest-environment jsdom
// The row review card: navigation in its own strip on top, Show on drawing /
// Correct / Revise top-right, Confirm last, and the engine's flag text laid out
// to be read (ReasonText) instead of one block of codes.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import fixture from '../__fixtures__/proEvidenceContract.pr4.json'

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { 'Content-Type': 'application/json' } })

const OWN = 'J_CARD1'
const FLAG = 'missing_or_bad_cut_length zero_length unverified_dimension: overall 0\'-8" + 2\'-0" = 2\'-8" (DERIVED); '
  + 'it is a minimum, not an installed depth — cut length withheld until an exact fabrication height is authorized'
  + ' | company_standard: top_clear_in — top clear to longs not stated; engine default 3"'

function fakeApi() {
  vi.stubGlobal('fetch', vi.fn(async (input: string | URL | Request) => {
    const path = new URL(String(input instanceof Request ? input.url : input), 'http://127.0.0.1:8081').pathname
    if (path === `/api/v1/jobs/${OWN}`) return json({ job_id: OWN, status: 'completed', filename: 'pad.pdf', page_count: 1 })
    if (path === `/api/v1/jobs/${OWN}/rows`) {
      const rows = fixture.rows.rows.map((r, i) => (i === 0
        ? { ...r, NeedsReview: true, NeedsReviewReason: FLAG, BarShape: 'closed_tie', BendChartType: 'T1', DimA: '0-4', DimB: '0-4' }
        : r))
      return json({ ...fixture.rows, job_id: OWN, rows })
    }
    if (path.endsWith('/artifacts')) return json({ artifacts: [] })
    if (path.endsWith('/markups') || path.endsWith('/calibration')) return json([])
    if (path.endsWith('/sheets')) return json({ sheets: [] })
    if (path.endsWith('/feedback')) return json({ low_confidence: false, comment: '' })
    if (/\/pages\/\d+\/info$/.test(path)) return json({ width: 1000, height: 800 })
    return json({})
  }))
}

beforeEach(() => {
  Element.prototype.scrollIntoView = () => {}
  ;(window as unknown as { Clerk: unknown }).Clerk = { session: { getToken: async () => 't' }, user: { id: 'user_a' } }
})
afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.history.replaceState(null, '', '/') })

describe('PRO row review card', () => {
  it('nav strip first, Correct/Revise up top, no Edit, Confirm last, flags readable', async () => {
    fakeApi()
    window.history.replaceState(null, '', `/?cnMode=pro&job=${OWN}`)
    vi.resetModules()
    const { default: CnstructPro } = await import('./CnstructPro')
    render(<CnstructPro seedJobId={OWN} />)
    const mark = await screen.findByText('500', { selector: 'td span, td' })
    fireEvent.click(mark.closest('tr')!)

    const card = (await screen.findByText(/^Mark 500/)).closest('.pro-evidence') as HTMLElement
    const nav = within(card).getByRole('group', { name: 'Move between rows' })
    expect(within(nav).getByRole('button', { name: '‹ Prev' })).toBeTruthy()
    expect(within(nav).getByRole('button', { name: 'Next unreviewed' })).toBeTruthy()
    expect(nav.textContent).toMatch(/Row 1 of \d+ · \d+ to review/)
    expect(card.firstElementChild).toBe(nav)

    expect(within(card).queryByRole('button', { name: 'Edit' })).toBeNull()
    const buttons = within(card).getAllByRole('button').map((b) => b.textContent)
    expect(buttons.indexOf('Correct')).toBeLessThan(buttons.indexOf('Confirm'))
    expect(buttons[buttons.length - 1]).toBe('Confirm')

    // the flag: codes as words, one titled block per concern, what releases the cut on its own line
    expect(within(card).getByText('No cut length yet')).toBeTruthy()
    expect(within(card).getByText('A dimension is not confirmed')).toBeTruthy()
    expect(within(card).getByText('Cut length withheld until an exact fabrication height is authorized')).toBeTruthy()
    expect(within(card).getByText('Shop standards filled in')).toBeTruthy()
    expect(within(card).getByText('Closed tie · type T1')).toBeTruthy()

    // Correct hides the card's other decisions until saved or cancelled
    fireEvent.click(within(card).getByRole('button', { name: 'Correct' }))
    expect(within(card).queryByRole('button', { name: 'Confirm' })).toBeNull()
    expect(within(card).getByLabelText('What was misread (optional)')).toBeTruthy()
    fireEvent.click(within(card).getByRole('button', { name: 'Cancel' }))
    expect(within(card).getByRole('button', { name: 'Confirm' })).toBeTruthy()
  })
})
