// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { cleanup, render } from '@testing-library/react'
import DiagramBarTags, { type Props } from './DiagramBarTags'

let width = 375
const height = 400
const marks = ['400', '506', '504', '505', '502', '600', '503', '500']
const points = {
  'C-C': [[.14961, .14351], [.29415, .16546], [.14962, .20034], [.09142, .22464],
    [.11507, .53667], [.61583, .20376], [.60923, .43292], [.61661, .50068]],
  'H-H': [[.523, .19235], [.53091, .24265], [.52346, .30968], [.20493, .37201],
    [.24009, .42038], [.22299, .44142], [.60923, .43292], [.22258, .70515]],
}

beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(height)
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
  vi.stubGlobal('matchMedia', () => ({ matches: width === 375 }))
})
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

function capture(view: keyof typeof points, named = true) {
  const visible = marks.filter(m => view === 'C-C' || m !== '503')
  const props: Props = {
    bars: visible.map(mark => ({ mark, source_rule: 'rule_g2_fixture', rule_mark: mark,
      qty: 1, size: '#5', length: "5'-0\"", notes: '' })) as Props['bars'],
    barZones: Object.fromEntries(visible.map(m => [`rule_g2_fixture|${m}`, [m, `bar ${m}`]])),
    zones: Object.fromEntries(visible.map(m => {
      const [x, y] = points[view][marks.indexOf(m)]
      return [m, { x, y, kind: ['505', '502', '503', '506'].includes(m) ? 'vline' : 'dot' }]
    })),
    hoveredIndex: null, selectedIndex: null, showAll: true,
    viewName: named ? `Section ${view} (D72B)` : undefined,
  }
  const { container, unmount } = render(<div><DiagramBarTags {...props} /></div>)
  const lines = [...container.querySelectorAll('.bar-tag-leaders line')]
  const result = Object.fromEntries([...container.querySelectorAll<HTMLElement>('.bar-tag')].map((el, i) => {
    const mark = el.querySelector('.bar-tag-mark')!.textContent!.trim().replace('MK ', '')
    const line = lines[i]
    return [mark, [parseFloat(el.style.left), parseFloat(el.style.top),
      ...['x1', 'y1', 'x2', 'y2'].map(a => Number(line.getAttribute(a)))]]
  }))
  unmount()
  return result
}

it('freezes approved C-C phone labels, angled line contact, and removal of the 503 gap', () => {
  width = 375
  const result = capture('C-C')
  for (const [mark, shift, drop] of [['505', .019, 38], ['502', 0, 24]] as const) {
    const [x, y] = points['C-C'][marks.indexOf(mark)]
    const tx = x * width, ty = y * height + shift * height
    expect(result[mark]).toEqual([tx + 32, ty + drop, tx + 32, ty + drop, tx, ty])
  }
  expect(result['503'].slice(4)).toEqual([.60923 * width, .43292 * height])
})

it('freezes approved H-H phone spacing and preserves each line/dot target', () => {
  width = 375
  const result = capture('H-H')
  const rows = { '400': [.62, .10], '506': [.62, .23], '504': [.62, .36],
    '505': [.36, .48], '502': [.36, .61], '600': [.50, .74] }
  for (const [mark, [x, y]] of Object.entries(rows)) {
    const [ax, ay] = points['H-H'][marks.indexOf(mark)]
    const tx = ax * width, ty = ay * height + (mark === '505' ? .025 * height : 0)
    const left = x * width, top = y * height
    expect(result[mark].slice(0, 2)).toEqual([left, top])
    expect(result[mark].slice(4)).toEqual([tx, ty])
    expect(result[mark].slice(2, 4).every(Number.isFinite)).toBe(true)
  }
})

it.each(['C-C', 'H-H'] as const)('%s desktop equals the existing placer without mobile overrides', view => {
  width = 900
  expect(capture(view)).toEqual(capture(view, false))
})
