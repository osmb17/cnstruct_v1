// @vitest-environment jsdom
// The PRO barlist's Type column draws the bar shape the way Classic does,
// driving the real component against a fake PRO API (rows are the real
// GET /rows of VistaProgram 4fac311) and a fake Classic /api/bend-shapes.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react'
import rowsFixture from '../__fixtures__/proShapeRows.4fac311.json'
import geoFixture from '../__fixtures__/bendShapes.4417eec.json'

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { 'Content-Type': 'application/json' } })

function fakeApis(bendShapes: () => Response) {
  vi.stubGlobal('fetch', vi.fn(async (input: string | URL | Request) => {
    const path = new URL(String(input instanceof Request ? input.url : input), 'http://127.0.0.1:8081').pathname
    if (path === '/api/bend-shapes') return bendShapes()
    if (path === '/api/v1/health') return json({ ok: true })
    if (path === '/api/v1/jobs/J') return json({ job_id: 'J', status: 'completed', filename: 'plans.pdf', page_count: 1 })
    if (path === '/api/v1/jobs/J/rows') return json(rowsFixture)
    if (path.endsWith('/artifacts')) return json({ artifacts: [] })
    if (path.endsWith('/markups') || path.endsWith('/calibration')) return json([])
    if (path.endsWith('/sheets')) return json({ sheets: [] })
    if (path.endsWith('/feedback')) return json({ low_confidence: false, comment: '' })
    if (/\/pages\/\d+\/info$/.test(path)) return json({ width: 1000, height: 800 })
    return json({})
  }))
}

async function mount() {
  window.history.replaceState(null, '', '/?cnMode=pro&job=J')
  vi.resetModules()
  const { default: CnstructPro } = await import('./CnstructPro')
  return render(<CnstructPro seedJobId="J" />)
}

// The barlist row with this mark, and its cells.
function rowEl(mark: string): HTMLElement {
  const tr = Array.from(document.querySelectorAll<HTMLElement>('table.barlist tbody tr'))
    .find((r) => r.querySelector('td.col-mark')?.textContent?.trim().endsWith(mark))
  if (!tr) throw new Error(`no barlist row ${mark}`)
  return tr
}
const typeCell = (mark: string) => rowEl(mark).querySelector<HTMLElement>('td.col-shape')!
const bendCell = (mark: string) => rowEl(mark).querySelector<HTMLElement>('td.col-bend')!

// Open a row's bend detail and wait for the drawing (not the loading line).
async function expand(mark: string): Promise<HTMLElement> {
  fireEvent.click(rowEl(mark).querySelector('button.expand-btn')!)
  let detail: HTMLElement | null = null
  await waitFor(() => {
    detail = rowEl(mark).nextElementSibling as HTMLElement | null
    expect(detail?.classList.contains('bend-detail-row')).toBe(true)
    expect(detail!.textContent).not.toMatch(/loading bend detail/i)
  })
  return detail!
}

function textsDrawnIn(td: HTMLElement): string[] {
  const src = td.querySelector('img')!.getAttribute('src')!
  const doc = new DOMParser().parseFromString(
    decodeURIComponent(src.slice(src.indexOf(',') + 1)), 'image/svg+xml')
  return Array.from(doc.querySelectorAll('text')).map((t) => t.textContent ?? '')
}

beforeEach(() => {
  Element.prototype.scrollIntoView = () => {}
  ;(window as unknown as { Clerk: unknown }).Clerk = {
    session: { getToken: async () => 't' }, user: { id: 'user_a' },
  }
})
afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.history.replaceState(null, '', '/') })

describe('PRO barlist Type column', () => {
  it('draws released bars and leaves withheld ones as text', async () => {
    fakeApis(() => json(geoFixture))
    await mount()
    await waitFor(() => expect(typeCell('404').querySelector('img.shape-img')).not.toBeNull())

    // Straight bars: the straight-bar picture with the length the Length column shows.
    expect(textsDrawnIn(typeCell('404'))).toEqual([`12'-6"`])
    expect(textsDrawnIn(typeCell('402'))).toEqual([`8'-0"`])
    // A released U-bar: its picture, no length on it.
    expect(textsDrawnIn(typeCell('405'))).toEqual([])

    // Withheld bars keep today's text and carry no picture, so no length.
    for (const [mark, name] of [['400', 'Tie'], ['406', 'straight'], ['407', 'u_bar']]) {
      const td = typeCell(mark)
      expect(td.querySelector('img')).toBeNull()
      expect(td.textContent).toBe(name)
    }
    // A shape with no faithful picture keeps its name.
    expect(typeCell('411').querySelector('img')).toBeNull()
    expect(typeCell('411').textContent).toBe('spiral')
  })

  // PRO writes bend chart "0" for "no chart" (VistaProgram schema: straight
  // bars). In Classic, bend type "0" is a custom detail, the G-inlet curb
  // dowel, whose artwork beats every drawing. PRO's "0" must not reach it.
  it('a straight bar expands to itself, not to Classic\'s custom-detail dowel', async () => {
    fakeApis(() => json(geoFixture))
    await mount()
    await waitFor(() => expect(typeCell('404').querySelector('img.shape-img')).not.toBeNull())
    const detail = await expand('404')                  // straight, chart "0", 12-6
    expect(detail.querySelector('img[src*="/api/bend-figure/0"]')).toBeNull()
    expect(detail.textContent).not.toMatch(/bend type 0|custom detail/i)
    const art = detail.querySelector<HTMLImageElement>('img')!
    expect(art.getAttribute('src')).toBe(typeCell('404').querySelector('img')!.getAttribute('src'))
    // PRO's "0" is not a bend type, so the Bend # cell is blank, as Classic's straight bars are.
    expect(bendCell('404').textContent).toBe('')
  })

  it('a withheld straight bar expands with no length and no dowel', async () => {
    fakeApis(() => json(geoFixture))
    await mount()
    await waitFor(() => expect(typeCell('404').querySelector('img.shape-img')).not.toBeNull())
    const detail = await expand('406')                  // J-hook vertical, estimate 9-6
    expect(detail.querySelector('img')).toBeNull()
    expect(detail.textContent).not.toMatch(/bend type 0|custom detail|9'-6|9-6/i)
    expect(detail.textContent).toMatch(/no bend drawing/i)
  })

  it('a ring whose bend chart is "0" does not expand to the dowel either', async () => {
    fakeApis(() => json(geoFixture))
    await mount()
    await waitFor(() => expect(typeCell('404').querySelector('img.shape-img')).not.toBeNull())
    const detail = await expand('415')
    expect(detail.querySelector('img[src*="/api/bend-figure/0"]')).toBeNull()
    expect(detail.textContent).not.toMatch(/bend type 0|custom detail/i)
    // A blank chart falls back to BendType, as it always has ("ring" here).
    expect(bendCell('415').textContent).not.toBe('0')
  })

  it('keeps every shape as text when the bar-shape geometry cannot load', async () => {
    fakeApis(() => json({ detail: 'upstream down' }, 503))
    await mount()
    await waitFor(() => expect(typeCell('404').textContent).toBe('straight'))
    // Give the failed geometry request time to settle; nothing may change.
    await new Promise((r) => setTimeout(r, 30))
    expect(document.querySelectorAll('table.barlist td.col-shape img')).toHaveLength(0)
    expect(typeCell('405').textContent).toBe('u_bar')
  })
})
