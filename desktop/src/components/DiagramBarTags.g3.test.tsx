// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { cleanup, render } from '@testing-library/react'
import DiagramBarTags, { type Props } from './DiagramBarTags'

let width = 375
const height = 400
const marks = ['S402', '401', '303', '302', '301', 'S400', 'S401']
const points = [[.19, .18], [.56, .29], [.20, .36], [.55, .48], [.20, .61], [.35, .76], [.45, .76]]

beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(height)
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
  vi.stubGlobal('matchMedia', () => ({ matches: width === 375 }))
})
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

function capture(named = true) {
  const props: Props = {
    bars: marks.map(mark => ({ mark, source_rule: 'rule_g3_fixture', rule_mark: mark,
      qty: 1, size: '#4', length: "4'-0\"", notes: '' })) as Props['bars'],
    barZones: Object.fromEntries(marks.map(m => [`rule_g3_fixture|${m}`, [m, `bar ${m}`]])),
    zones: Object.fromEntries(marks.map((m, i) => [m, {
      x: points[i][0], y: points[i][1], kind: ['303', '302'].includes(m) ? 'vline' : 'dot',
    }])),
    hoveredIndex: null, selectedIndex: null, showAll: true,
    viewName: named ? 'Section B-B (D72B)' : undefined,
  }
  const { container, unmount } = render(<div><DiagramBarTags {...props} /></div>)
  const lines = [...container.querySelectorAll('.bar-tag-leaders line')]
  const result = Object.fromEntries([...container.querySelectorAll<HTMLElement>('.bar-tag')].map((el, i) => {
    const mark = el.querySelector('.bar-tag-mark')!.textContent!.trim().replace('MK ', '')
    return [mark, [parseFloat(el.style.left), parseFloat(el.style.top),
      Number(lines[i].getAttribute('x2')), Number(lines[i].getAttribute('y2'))]]
  }))
  unmount()
  return result
}

it('freezes approved G3 B-B phone labels and physical landings', () => {
  width = 375
  const result = capture()
  const rows = { S402: [.02, .12], '401': [.68, .18], '303': [.02, .30],
    '302': [.68, .36], '301': [.02, .49], S400: [.02, .75], S401: [.68, .82] }
  for (const [mark, [x, y]] of Object.entries(rows)) {
    const i = marks.indexOf(mark)
    expect(result[mark]).toEqual([x * width, y * height, points[i][0] * width, points[i][1] * height])
  }
})

it('keeps G3 B-B desktop on the existing placer', () => {
  width = 900
  expect(capture()).toEqual(capture(false))
})
