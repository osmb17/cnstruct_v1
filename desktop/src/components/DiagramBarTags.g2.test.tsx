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
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); rule505 = G2_INLET_505 })

// G2 Inlet: MK505 is the outside right-angle bar (rule_g2_right_angle, the
// corner line). G2 Inlet Top numbers its hoop MK505 instead (rule_g2_hoops).
const G2_INLET_505 = 'rule_g2_right_angle'
let rule505 = G2_INLET_505
const ruleOf = (m: string) => (m === '505' ? rule505 : 'rule_g2_fixture')

function capture(view: keyof typeof points, named = true) {
  const visible = marks.filter(m => view === 'C-C' || m !== '503')
  const props: Props = {
    bars: visible.map(mark => ({ mark, source_rule: ruleOf(mark), rule_mark: mark,
      qty: 1, size: '#5', length: "5'-0\"", notes: '' })) as Props['bars'],
    barZones: Object.fromEntries(visible.map(m => [`${ruleOf(m)}|${m}`, [m, `bar ${m}`]])),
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
  // 502: label 24px below its own line target, unchanged since approval.
  const [x2, y2] = points['C-C'][marks.indexOf('502')]
  expect(result['502']).toEqual([x2 * width + 32, y2 * height + 24, x2 * width + 32, y2 * height + 24, x2 * width, y2 * height])
  // 505 (e3c701d, 2026-09-25): the tip lands on the corner bar line between
  // two dots (0.055h below the anchor; checked against the rendered G2 Inlet
  // C-C sheet: solid bar ink there), and the label sits 0.019h + 24px below
  // the anchor. Exact values, not a looser check.
  const [x5, y5] = points['C-C'][marks.indexOf('505')]
  const tx = x5 * width
  expect(result['505']).toEqual([tx + 32, y5 * height + .019 * height + 24, tx + 32, y5 * height + .019 * height + 24,
    tx, y5 * height + .055 * height])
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

it('H-H desktop equals the existing placer without mobile overrides', () => {
  width = 900
  expect(capture('H-H')).toEqual(capture('H-H', false))
})

it('C-C desktop equals the existing placer except the 505 corner-line landing', () => {
  width = 900
  const named = capture('C-C'), plain = capture('C-C', false)
  for (const m of Object.keys(plain)) if (m !== '505') expect(named[m]).toEqual(plain[m])
  const [x5, y5] = points['C-C'][marks.indexOf('505')]
  expect(named['505'].slice(0, 4)).toEqual(plain['505'].slice(0, 4))          // label unchanged
  expect(named['505'].slice(4)).toEqual([x5 * width, y5 * height + .055 * height])
})

it('G2 Inlet Top hoop numbered 505 keeps the placer landing on its own ink (desktop and phone)', () => {
  rule505 = 'rule_g2_hoops'
  width = 900
  expect(capture('C-C')).toEqual(capture('C-C', false))
  width = 375
  const [, y5] = points['C-C'][marks.indexOf('505')]
  const phone = capture('C-C')
  expect(phone['505'].slice(5)).not.toEqual([y5 * height + .055 * height])
  expect(phone['505'][5]).toBeCloseTo(y5 * height, 6)
})
