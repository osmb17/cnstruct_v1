// @vitest-environment jsdom
// Leader tails start just off the label's bold MK mark, not on the padded,
// transparent label box (G2 Section C-C, 2026-10-19: tails should go to the
// bold mark and almost touch it).
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { cleanup, render } from '@testing-library/react'
import DiagramBarTags, { type Props } from './DiagramBarTags'

let width = 900
const height = 400
const marks = ['400', '506', '504', '505', '502', '600', '503', '500']
const pts = [[.14961, .14351], [.29415, .16546], [.14962, .20034], [.09142, .22464],
  [.11507, .53667], [.61583, .20376], [.60923, .43292], [.61661, .50068]]
// Text geometry the browser would report, relative to the label's top-left.
const MARK = { left: 3, top: 2, width: 40, height: 12 }
const FAMILY = { left: 3, top: 15, width: 62, height: 11 }

beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(height)
  vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockReturnValue(96)
  vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockReturnValue(30)
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(
    () => ({ left: 0, top: 0, right: 96, bottom: 30, width: 96, height: 30, x: 0, y: 0, toJSON() {} }) as DOMRect)
  Object.defineProperty(Range.prototype, 'getBoundingClientRect', {
    configurable: true,
    value(this: Range) {
      const el = this.startContainer as Element
      const r = el.classList?.contains('bar-tag-mark') ? MARK : FAMILY
      return { ...r, right: r.left + r.width, bottom: r.top + r.height, x: r.left, y: r.top, toJSON() {} }
    },
  })
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
  vi.stubGlobal('matchMedia', () => ({ matches: width === 375 }))
})
afterEach(() => {
  cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals()
  delete (Range.prototype as { getBoundingClientRect?: unknown }).getBoundingClientRect
})

function leaders(named: boolean) {
  const props: Props = {
    bars: marks.map(mark => ({ mark, source_rule: 'rule_g2_fixture', rule_mark: mark,
      qty: 1, size: '#5', length: "5'-0\"", notes: '' })) as Props['bars'],
    barZones: Object.fromEntries(marks.map(m => [`rule_g2_fixture|${m}`, [m, `bar ${m} @5oc`]])),
    zones: Object.fromEntries(marks.map((m, k) => [m, { x: pts[k][0], y: pts[k][1],
      kind: ['505', '502', '503', '506'].includes(m) ? 'vline' : 'dot' }])),
    hoveredIndex: null, selectedIndex: null, showAll: true,
    viewName: named ? 'Section C-C (D72B)' : undefined,
  }
  const { container } = render(<div><DiagramBarTags {...props} /></div>)
  // a tag's leader is one <line>, or a <g> (shoulder + shaft) whose first
  // line starts at the tail
  const svg = container.querySelector('.bar-tag-leaders')!
  const firsts = [...svg.children].filter(n => n.tagName !== 'defs')
    .map(n => (n.tagName === 'g' ? n.querySelector('line')! : n))
  return [...container.querySelectorAll<HTMLElement>('.bar-tag')].map((el, i) => ({
    mark: el.querySelector('.bar-tag-mark')!.textContent!.trim(),
    left: parseFloat(el.style.left), top: parseFloat(el.style.top),
    x1: Number(firsts[i].getAttribute('x1')), y1: Number(firsts[i].getAttribute('y1')),
  }))
}

/** distance from p to the boundary of r (0 = on it) */
function offEdge(px: number, py: number, r: { x: number; y: number; w: number; h: number }) {
  const inside = px > r.x && px < r.x + r.w && py > r.y && py < r.y + r.h
  const dx = Math.max(r.x - px, 0, px - (r.x + r.w)), dy = Math.max(r.y - py, 0, py - (r.y + r.h))
  return inside ? Math.min(px - r.x, r.x + r.w - px, py - r.y, r.y + r.h - py) : Math.hypot(dx, dy)
}

it.each([
  ['desktop', 900, false],
  ['desktop C-C', 900, true],
  ['phone C-C', 375, true],
] as const)('%s: every leader tail starts just off its bold MK mark', (_n, w, named) => {
  width = w
  const got = leaders(named)
  expect(got.length).toBe(marks.length)
  for (const t of got) {
    // on the bold mark's box grown by the 2 px gap: close to it, not on it
    const r = { x: t.left + MARK.left - 2, y: t.top + MARK.top - 2, w: MARK.width + 4, h: MARK.height + 4 }
    expect(offEdge(t.x1, t.y1, r), `${t.mark} tail (${t.x1}, ${t.y1}) vs label at (${t.left}, ${t.top})`)
      .toBeLessThanOrEqual(0.5)
  }
})
