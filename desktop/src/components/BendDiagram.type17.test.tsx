// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render } from '@testing-library/react'
import type { BendShapes } from '../api'
import type { Bar } from '../types'

// A type 17 bar is still shape "U" (or "L"), but its legs are lettered B, C, D
// (Dane, 2026-10-23). The shape's own A/B/G walk would put the body on B and
// drop the D tail, so the type's path has to win for it.
const geo: BendShapes = {
  canvas: { w: 92, h: 54 },
  shapes: { U: { lettered: true, segments: [] } },
  paths: {
    U: [{ letter: 'A', dx: 0, dy: -1 }, { letter: 'B', dx: 1, dy: 0 }, { letter: 'G', dx: 0, dy: 1 }],
    '17': [{ letter: 'B', dx: 0, dy: -1 }, { letter: 'C', dx: 1, dy: 0 }, { letter: 'D', dx: 0, dy: 1 }],
  },
  type_first: ['17'],
} as unknown as BendShapes

vi.mock('../api', () => ({
  fetchBendShapes: () => Promise.resolve(geo),
  bendFigureUrl: () => '',
}))

const leg = (inches: number, fmt: string) => ({ in: inches, fmt })
const none = { in: 0, fmt: '' }
const bar = (bend_type: string, legs: Partial<Bar['legs']>): Bar => ({
  mark: '400', size: '#4', qty: 8, length_in: 52, length: "4'-4\"", shape: 'U',
  bend_type, bend_num: bend_type, shape_uri: '', notes: '', ref: '', review_flag: '',
  source_rule: 'rule_g1_wall_bars',
  legs: { a: none, b: none, c: none, d: none, e: none, f: none, g: none,
          o: none, k: none, j: none, r: none, ...legs } as Bar['legs'],
})

afterEach(() => cleanup())

const letters = (root: HTMLElement) =>
  Array.from(root.querySelectorAll('.bend-outline-letter')).map((n) => n.textContent)

describe('BendDiagram bend type 17', () => {
  it('walks B, C, D for a type 17 U instead of the shape\'s A, B, G', async () => {
    const { container, findByText } = render(<BendDiagramUnderTest bar={bar('17', {
      b: leg(12, "1'-0\""), c: leg(30, "2'-6\""), d: leg(12, "1'-0\""),
    })} />)
    await findByText("2'-6\"")
    expect(letters(container)).toEqual(['B', 'C', 'D'])
  })

  it('keeps the A, B, G walk for a type 2 U', async () => {
    const { container, findByText } = render(<BendDiagramUnderTest bar={bar('2', {
      a: leg(6, "0'-6\""), b: leg(5, "0'-5\""), g: leg(6, "0'-6\""),
    })} />)
    await findByText("0'-5\"")
    expect(letters(container)).toEqual(['A', 'B', 'G'])
  })
})

// Imported after the mock is registered.
import BendDiagramUnderTest from './BendDiagram'
