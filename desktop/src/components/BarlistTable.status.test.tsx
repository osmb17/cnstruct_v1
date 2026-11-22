// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render, screen, within } from '@testing-library/react'
import BarlistTable from './BarlistTable'
import type { Bar } from '../types'

const empty = { in: null, fmt: '' }
function bar(over: Partial<Bar>): Bar {
  return { mark: '500', size: '#4', qty: 18, length_in: 115, length: "9'-7\"", shape: 'straight',
    bend_type: '', shape_uri: '', bend_num: '', notes: '', ref: '', review_flag: '',
    source_rule: 'r',
    legs: { a: empty, b: empty, c: empty, d: empty, e: empty, f: empty, g: empty,
      o: empty, k: empty, j: empty, r: empty },
    ...over } as Bar
}
const headers = () =>
  within(screen.getByRole('table')).getAllByRole('columnheader').map((h) => h.textContent || '')
const rowOf = (mark: string) => screen.getByText(mark).closest('tr')!
const cellOf = (mark: string, cls: string) => rowOf(mark).querySelector<HTMLElement>(`td.${cls}`)!

describe('BarlistTable READY / HELD status', () => {
  afterEach(cleanup)

  it('Classic bars (no status) get no Status column', () => {
    render(<BarlistTable bars={[bar({})]} />)
    expect(headers()).not.toContain('Status')
  })

  it('a ready PRO bar shows its cut length and READY', () => {
    render(<BarlistTable bars={[bar({ mark: 'S400', fab_status: 'ready' })]} />)
    expect(headers()).toContain('Status')
    expect(cellOf('S400', 'col-length').textContent).toBe(`9'-7"`)
    expect(cellOf('S400', 'col-status').textContent).toBe('Ready')
  })

  it('a held bar shows its estimate labelled as one, HELD, and one line of reason', () => {
    render(<BarlistTable bars={[bar({
      mark: '400', length: '', length_in: 0, shape: 'spiral', fab_status: 'held',
      length_estimate: `270'-11"`, hold_reason: 'Spiral turns at each end are a default',
    })]} />)
    const len = cellOf('400', 'col-length')
    expect(len.querySelector('.len-estimate')!.textContent).toBe(`270'-11"estimate`)
    expect(len.querySelector('.len-estimate')!.getAttribute('title')).toMatch(/not for fabrication/i)
    const status = cellOf('400', 'col-status')
    expect(status.querySelector('.fab-chip')!.textContent).toBe('Held')
    expect(status.querySelector('.hold-reason')!.textContent).toBe('Spiral turns at each end are a default')
  })

  it('a held bar with no estimate shows a dash, never a length', () => {
    render(<BarlistTable bars={[bar({ mark: '401', length: '', length_in: 0, fab_status: 'held',
      length_estimate: '', hold_reason: 'No cut length yet' })]} />)
    expect(cellOf('401', 'col-length').textContent).toBe('—')
  })
})
