// @vitest-environment jsdom
// The selected bar's review flag in the real PRO view, against a fake PRO API
// serving the real GET /rows of VistaProgram PR #57 (see ReviewReasonFlag.test.tsx
// for the fixture). With the split the flag is one line plus a closed Details;
// without it (an API before PR #57) the flag is the whole note, as before.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import fixture from '../__fixtures__/proReviewReasonContract.pr57.json'

type Row = Record<string, unknown>
const JOB = 'J_REASON'
const served = fixture.rows as unknown as { rows: Row[] } & Record<string, unknown>
const tie = served.rows[0]
const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { 'Content-Type': 'application/json' } })

function fakeApi(rows: Row[]) {
  vi.stubGlobal('fetch', vi.fn(async (input: string | URL | Request) => {
    const url = new URL(String(input instanceof Request ? input.url : input), 'http://127.0.0.1:8081')
    const path = url.pathname
    if (path === '/api/v1/health') return json({ ok: true })
    if (path === `/api/v1/jobs/${JOB}`) {
      return json({ job_id: JOB, status: 'completed', filename: 'plans.pdf', page_count: 1 })
    }
    if (path === `/api/v1/jobs/${JOB}/rows`) return json({ ...served, job_id: JOB, rows })
    if (path.endsWith('/artifacts')) return json({ artifacts: [] })
    if (path.endsWith('/markups') || path.endsWith('/calibration')) return json([])
    if (path.endsWith('/sheets')) return json({ sheets: [] })
    if (path.endsWith('/feedback')) return json({ low_confidence: false, comment: '' })
    if (/\/pages\/\d+\/info$/.test(path)) return json({ width: 1000, height: 800 })
    return json({})
  }))
}

async function openBar(rows: Row[], rowIdx: number) {
  fakeApi(rows)
  window.history.replaceState(null, '', `/?cnMode=pro&job=${JOB}&proPage=1&proRow=${rowIdx}`)
  vi.resetModules()
  const { default: CnstructPro } = await import('./CnstructPro')
  render(<CnstructPro seedJobId={JOB} />)
  return waitFor(() => screen.getByTestId('review-flag-line'))
}

beforeEach(() => {
  Element.prototype.scrollIntoView = () => {}
  ;(window as unknown as { Clerk: unknown }).Clerk = {
    session: { getToken: async () => 't' }, user: { id: 'user_a' },
  }
})
afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.history.replaceState(null, '', '/') })

describe('PRO selected bar: review flag', () => {
  it('shows the one-line summary and keeps the note under a closed Details', async () => {
    const lineEl = await openBar(served.rows, 0)
    const summary = (tie._review_reason as { summary: string }).summary
    expect(lineEl.textContent).toBe(`⚠ ${summary}`)
    expect(screen.getByTestId('review-flag-estimate').textContent).toBe(`Estimate 7'-1": NOT FOR FABRICATION`)
    const details = screen.getByTestId('review-flag-details') as HTMLDetailsElement
    expect(details.open).toBe(false)
    expect(within(details).getAllByRole('listitem')).toHaveLength(6)
  })

  it('opens each bar with its Details closed', async () => {
    await openBar(served.rows, 0)
    ;(screen.getByTestId('review-flag-details') as HTMLDetailsElement).open = true
    const next = Array.from(document.querySelectorAll('table.barlist tbody tr'))
      .find((tr) => tr.textContent?.includes('401'))!
    fireEvent.click(next)
    const summary = (served.rows[1]._review_reason as { summary: string }).summary
    await waitFor(() => expect(screen.getByTestId('review-flag-line').textContent).toBe(`⚠ ${summary}`))
    expect((screen.getByTestId('review-flag-details') as HTMLDetailsElement).open).toBe(false)
  })

  it('shows the whole note when the API serves no split', async () => {
    const older = served.rows.map((r) => {
      const copy = { ...r }
      delete copy._review_reason
      return copy
    })
    const lineEl = await openBar(older, 0)
    expect(lineEl.textContent).toBe(`⚠ ${String(tie.NeedsReviewReason)}`)
    expect(screen.queryByTestId('review-flag-details')).toBeNull()
  })
})
