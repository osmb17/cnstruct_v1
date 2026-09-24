// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { cleanup, render } from '@testing-library/react'
import DiagramBarTags, { type Props } from './DiagramBarTags'

const width = 375
const height = 400
const marks = ['S402', '401', '303', '302', '301', 'S400', 'S401']
const points = [[.19, .18], [.56, .29], [.20, .36], [.55, .48], [.20, .61], [.17, .76], [.40, .76]]

beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(width)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(height)
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
})
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

it('freezes approved G5 D-D phone labels and physical landings', () => {
  const props: Props = {
    bars: marks.map(mark => ({ mark, source_rule: 'rule_g5_fixture', rule_mark: mark,
      qty: 1, size: '#4', length: "4'-0\"", notes: '' })) as Props['bars'],
    barZones: Object.fromEntries(marks.map(m => [`rule_g5_fixture|${m}`, [m, `bar ${m}`]])),
    zones: Object.fromEntries(marks.map((m, i) => [m, {
      x: points[i][0], y: points[i][1], kind: ['302', 'S400'].includes(m) ? 'vline' : 'dot',
    }])),
    hoveredIndex: null, selectedIndex: null, showAll: true,
    viewName: 'Section D-D (D72B)',
  }
  const { container } = render(<div><DiagramBarTags {...props} /></div>)
  const lines = [...container.querySelectorAll('.bar-tag-leaders line')]
  const result = Object.fromEntries([...container.querySelectorAll<HTMLElement>('.bar-tag')].map((el, i) => {
    const mark = el.querySelector('.bar-tag-mark')!.textContent!.trim().replace('MK ', '')
    return [mark, [parseFloat(el.style.left), parseFloat(el.style.top),
      Number(lines[i].getAttribute('x2')), Number(lines[i].getAttribute('y2'))]]
  }))
  const rows = { S402: [.01, .10], '401': [.61, .18], '303': [.01, .32],
    '302': [.61, .43], '301': [.01, .55], S400: [.01, .72], S401: [.61, .72] }
  for (const [mark, [x, y]] of Object.entries(rows)) {
    const i = marks.indexOf(mark)
    expect(result[mark]).toEqual([x * width, y * height, points[i][0] * width, points[i][1] * height])
  }
})
