// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render, screen, within } from '@testing-library/react'
import BarlistTable, { efKeys } from './BarlistTable'
import type { Bar } from '../types'

const empty = { in: null, fmt: '' }
function bar(over: Omit<Partial<Bar>, 'legs'> & { legs?: Partial<Bar['legs']> }): Bar {
  const legs = { a: empty, b: empty, c: empty, d: empty, e: empty, f: empty, g: empty,
    o: empty, k: empty, j: empty, r: empty, ...(over.legs || {}) } as Bar['legs']
  return { mark: '500', size: '#5', qty: 4, length_in: 60, length: "5'-0\"", shape: 'U',
    bend_type: '2', shape_uri: '', bend_num: '2', notes: '', ref: '', review_flag: '',
    source_rule: 'r', ...over, legs } as Bar
}
const hoop = bar({ mark: '501', shape: 'T14', bend_type: '', bend_num: 'T14',
  legs: { b: { in: 4, fmt: '0\'-4"' }, c: { in: 10, fmt: '0\'-10"' }, d: { in: 8, fmt: '0\'-8"' },
          e: { in: 13, fmt: '1\'-1"' }, f: { in: 6, fmt: '0\'-6"' }, g: { in: 5, fmt: '0\'-5"' } } })
const headwallLike = bar({ mark: '600', shape: 'C', bend_type: '11',
  legs: { b: { in: 15, fmt: '1\'-3"' }, e: { in: 12, fmt: '1\'-0"' }, f: { in: 15, fmt: '1\'-3"' } } })

function headers() {
  return within(screen.getByRole('table')).getAllByRole('columnheader').map((h) => h.textContent || '')
}

describe('notched hoop E and F columns', () => {
  afterEach(cleanup)
  it('shows E and F between D and G when a notched hoop is listed', () => {
    render(<BarlistTable bars={[bar({}), hoop]} />)
    const h = headers()
    expect(h.indexOf('D')).toBeLessThan(h.indexOf('E'))
    expect(h.indexOf('E')).toBeLessThan(h.indexOf('F'))
    expect(h.indexOf('F')).toBeLessThan(h.indexOf('G'))
    expect(screen.getByText('1\'-1"')).toBeTruthy()
  })

  it('keeps E and F hidden when no notched hoop is listed, even if a row carries them', () => {
    render(<BarlistTable bars={[bar({}), headwallLike]} />)
    const h = headers()
    expect(h).not.toContain('E')
    expect(h).not.toContain('F')
    expect(efKeys([headwallLike])).toEqual([])
  })
})
