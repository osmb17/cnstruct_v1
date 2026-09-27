// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { cleanup, render } from '@testing-library/react'
import DiagramBarTags, { type Props } from './DiagramBarTags'

let width = 375
const height = 400
const views = {
  'C-C': {
    marks: ['S501', '503', '400', 'S500', '501', 'S400', 'S401'],
    rows: { S501: [.01, .08], '503': [.61, .08], '400': [.34, .25],
      S500: [.61, .39], '501': [.61, .57], S400: [.01, .74], S401: [.61, .74] },
  },
  'H-H': {
    marks: ['S501', 'S500', '500', '400', '502'],
    rows: { S501: [.01, .10], S500: [.01, .31], '500': [.01, .52],
      '400': [.61, .15], '502': [.61, .59] },
  },
} as const

beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(height)
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
  vi.stubGlobal('matchMedia', () => ({ matches: width === 375 }))
})
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

function capture(view: keyof typeof views, named = true) {
  const marks: string[] = [...views[view].marks]
  const points = marks.map((_, i) => [.15 + i * .07, .16 + i * .09])
  const props: Props = {
    bars: marks.map(mark => ({ mark, source_rule: 'rule_g4_fixture', rule_mark: mark,
      qty: 1, size: '#4', length: "4'-0\"", notes: '' })) as Props['bars'],
    barZones: Object.fromEntries(marks.map(m => [`rule_g4_fixture|${m}`, [m, `bar ${m}`]])),
    zones: Object.fromEntries(marks.map((m, i) => [m, {
      x: points[i][0], y: points[i][1], kind: ['503', '400', '502', 'S400'].includes(m) ? 'vline' : 'dot',
    }])),
    hoveredIndex: null, selectedIndex: null, showAll: true,
    viewName: named ? `Section ${view} (D72B)` : undefined,
  }
  const { container, unmount } = render(<div><DiagramBarTags {...props} /></div>)
  const lines = [...container.querySelectorAll('.bar-tag-leaders line')]
  const result = Object.fromEntries([...container.querySelectorAll<HTMLElement>('.bar-tag')].map((el, i) => {
    const mark = el.querySelector('.bar-tag-mark')!.textContent!.trim().replace('MK ', '')
    return [mark, [parseFloat(el.style.left), parseFloat(el.style.top),
      Number(lines[i].getAttribute('x2')), Number(lines[i].getAttribute('y2'))]]
  }))
  unmount()
  return { result, marks, points }
}

it.each(['C-C', 'H-H'] as const)('freezes approved G4 %s phone labels and landings', view => {
  width = 375
  const { result, marks, points } = capture(view)
  for (const [mark, [x, y]] of Object.entries(views[view].rows)) {
    const i = marks.indexOf(mark)
    expect(result[mark]).toEqual([x * width, y * height, points[i][0] * width, points[i][1] * height])
  }
})

it.each(['C-C', 'H-H'] as const)('keeps G4 %s desktop on the existing placer', view => {
  width = 900
  expect(capture(view).result).toEqual(capture(view, false).result)
})
