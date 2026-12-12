// @vitest-environment jsdom
// The Ship-to field with address suggestions. A stand-in lookup replaces Google:
// no test calls Google.
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useState } from 'react'
import AddressField from './AddressField'
import type { AddressLookup } from './addressLookup'

const LIST = [
  { id: 'p1', text: '1 Example Way, Testville, CA' },
  { id: 'p2', text: '1 Example Ct, Sampletown, CA' },
]
function fakeLookup(over: Partial<AddressLookup> = {}): AddressLookup {
  return {
    suggest: vi.fn(async () => LIST),
    resolve: vi.fn(async (id: string) => (id === 'p1' ? '1 Example Way, Testville, CA 90000' : '1 Example Ct, Sampletown, CA 90001')),
    ...over,
  }
}
function Harness({ lookup, onValue }: { lookup: AddressLookup | null; onValue?: (v: string) => void }) {
  const [v, setV] = useState('')
  return <AddressField className="fs-f fs-w3" label="Ship-to address *" value={v} lookup={lookup}
    onChange={(x) => { setV(x); onValue?.(x) }} />
}
const field = () => screen.getByLabelText('Ship-to address *') as HTMLInputElement
async function typeAndWait(text: string) {
  fireEvent.change(field(), { target: { value: text } })
  await act(async () => { await vi.advanceTimersByTimeAsync(300) })
}

describe('Ship-to address suggestions', () => {
  beforeEach(() => { vi.useFakeTimers() })
  afterEach(() => { cleanup(); vi.useRealTimers() })

  it('suggests addresses after a pause, and Enter fills the full address with its ZIP', async () => {
    const lookup = fakeLookup()
    render(<Harness lookup={lookup} />)
    await typeAndWait('1 Exa')
    expect(lookup.suggest).toHaveBeenCalledTimes(1)
    expect(lookup.suggest).toHaveBeenCalledWith('1 Exa')
    expect(screen.getAllByRole('option').map((o) => o.textContent)).toEqual(LIST.map((s) => s.text))
    expect(screen.getByText('Google Maps')).toBeTruthy()                     // Google's attribution with its suggestions
    fireEvent.keyDown(field(), { key: 'ArrowDown' })
    expect(field().getAttribute('aria-activedescendant')).toBe(screen.getAllByRole('option')[0].id)
    fireEvent.keyDown(field(), { key: 'Enter' })
    expect(screen.queryByRole('listbox')).toBeNull()
    await act(async () => { await vi.runAllTimersAsync() })
    expect(lookup.resolve).toHaveBeenCalledWith('p1')
    expect(field().value).toBe('1 Example Way, Testville, CA 90000')
  })

  it('a click picks a suggestion', async () => {
    const lookup = fakeLookup()
    render(<Harness lookup={lookup} />)
    await typeAndWait('1 Exa')
    fireEvent.mouseDown(screen.getAllByRole('option')[1])
    await act(async () => { await vi.runAllTimersAsync() })
    expect(field().value).toBe('1 Example Ct, Sampletown, CA 90001')
  })

  it('waits for a pause: fast typing makes one lookup, and two letters make none', async () => {
    const lookup = fakeLookup()
    render(<Harness lookup={lookup} />)
    fireEvent.change(field(), { target: { value: '1 E' } })
    fireEvent.change(field(), { target: { value: '1 Ex' } })
    await typeAndWait('1 Exa')
    expect(lookup.suggest).toHaveBeenCalledTimes(1)
    await typeAndWait('1 ')
    expect(lookup.suggest).toHaveBeenCalledTimes(1)
    expect(screen.queryByRole('listbox')).toBeNull()
  })

  it('typing stays free text: Escape closes the list and nothing is filled', async () => {
    const seen: string[] = []
    render(<Harness lookup={fakeLookup()} onValue={(v) => seen.push(v)} />)
    await typeAndWait('PO Box 12')
    fireEvent.keyDown(field(), { key: 'Escape' })
    expect(screen.queryByRole('listbox')).toBeNull()
    expect(field().value).toBe('PO Box 12')
    expect(seen).toEqual(['PO Box 12'])
  })

  it('if Google fails, the field turns into plain text and stops asking', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const lookup = fakeLookup({ suggest: vi.fn(async () => { throw new Error('This API key is not authorized') }) })
    render(<Harness lookup={lookup} />)
    await typeAndWait('1 Exa')
    await typeAndWait('1 Exam')
    expect(lookup.suggest).toHaveBeenCalledTimes(1)
    expect(screen.queryByRole('listbox')).toBeNull()
    expect(field().getAttribute('role')).toBeNull()
    expect(field().value).toBe('1 Exam')
    expect(warn).toHaveBeenCalledTimes(1)
    warn.mockRestore()
  })

  it('does not overwrite what the detailer typed after a pick', async () => {
    let finish: (v: string) => void = () => {}
    const lookup = fakeLookup({ resolve: vi.fn(() => new Promise<string>((r) => { finish = r })) })
    render(<Harness lookup={lookup} />)
    await typeAndWait('1 Exa')
    fireEvent.mouseDown(screen.getAllByRole('option')[0])
    expect(field().value).toBe('1 Example Way, Testville, CA')
    fireEvent.change(field(), { target: { value: '1 Example Way, Suite 4' } })
    await act(async () => { finish('1 Example Way, Testville, CA 90000') })
    expect(field().value).toBe('1 Example Way, Suite 4')
  })

  it('with no lookup it is a plain text field', () => {
    render(<Harness lookup={null} />)
    expect(field().getAttribute('role')).toBeNull()
    fireEvent.change(field(), { target: { value: '1 Example Way' } })
    expect(field().value).toBe('1 Example Way')
  })
})
