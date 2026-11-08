// @vitest-environment jsdom
//
// Cage Callout "Apply to Inputs": fills only what the reader verified, offers
// ambiguous readings as explicit choices, lists what the callout omits, holds
// Generate (onPendingChange) until every item is settled, and re-applies on
// every click (no silent de-duplication).

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import type { CageCalloutResult } from '../api'
import type { FormValue } from '../types'

const api = vi.hoisted(() => ({ parseCageCallout: vi.fn() }))
vi.mock('../api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../api')>()
  return { ...actual, parseCageCallout: api.parseCageCallout }
})

import CageCallout from './CageCallout'

// Example 8 as the engine reader returns it (see test_cage_callout_customer.py).
const EX8: CageCalloutResult = {
  fields: { vert_count: 4, vert_bar_size: '#5', ring_schedule: '3@2, bal@6', ring_bar_size: '#3' },
  understood: ['cage width 2\'-0" (confirm below)', '4 #5 verts', '#3 rings top 3 within 6", then rest @6"'],
  unparsed: '',
  needs_confirmation: [{
    id: 'cage_dims', fields: ['hole_diameter_ft', 'cage_depth_ft'],
    message: 'The callout gives the CAGE size (2\'-0" wide x 5\'-0" tall). The engine needs the HOLE size, so these were not filled. Which is it?',
    options: [
      { label: 'Treat as hole size: hole 2\'-0" dia, 5\'-0" deep', fields: { hole_diameter_ft: 2, cage_depth_ft: 5 } },
      { label: 'Treat as cage size: hole 2\'-6" dia', fields: { hole_diameter_ft: 2.5, cage_depth_ft: 5.5 } },
    ],
  }],
  missing: [],
  notes: [],
  ring_plan: null,
}

// Example 7: extra rings held, ring size not given.
const EX7: CageCalloutResult = {
  fields: { hole_diameter_ft: 2, cage_depth_ft: 6, vert_count: 6, vert_bar_size: '#5' },
  understood: ['2ft diameter', '6ft deep', '6 #5 verts', 'rings top 2 within 2", then rest @9"'],
  unparsed: '',
  needs_confirmation: [{
    id: 'extra_rings', fields: ['ring_schedule'],
    message: '"2 extra rings in the top 2 inches" -- are these 2 rings the top zone, or 2 rings in addition to the regular rings @9"?',
    options: [{ label: 'They are the top zone: 2 rings within the top 2", then rings @9" below (2@1, bal@9)',
                fields: { ring_schedule: '2@1, bal@9' } }],
  }],
  missing: [{ field: 'ring_bar_size', label: 'Ring / Spiral Bar Size',
              message: 'The rings are described but no ring bar size is given -- pick the Ring / Spiral Bar Size.' }],
  notes: [],
  ring_plan: null,
}

const LABELS = {
  vert_count: 'Number of Vertical Bars', vert_bar_size: 'Vertical Bar Size',
  ring_bar_size: 'Ring / Spiral Bar Size', ring_schedule: 'Ring Schedule',
  hole_diameter_ft: 'Hole Diameter (ft)', cage_depth_ft: 'Hole Depth (ft)',
  cover_in: 'Side Clearance / Cover (in)',
}

const START: Record<string, FormValue> = {
  hole_diameter_ft: '3', cage_depth_ft: '5', cover_in: '3', top_clear_in: '3', bot_clear_in: '3',
  ring_bar_size: '#5', ring_schedule: '', vert_count: '4', brace_count: '2',
}

// A stand-in for the App: real form state, with an input to edit by hand that
// records the field as edited (as App does). `initial` starts the form
// somewhere other than the defaults with nothing edited, like a saved job.
function Harness({ onPending, onFillSpy, initial = START }: {
  onPending: (p: string[]) => void; onFillSpy: (f: Record<string, FormValue>) => void
  initial?: Record<string, FormValue>
}) {
  const [values, setValues] = useState<Record<string, FormValue>>(initial)
  const [edited, setEdited] = useState<Record<string, boolean>>({})
  return (
    <>
      <CageCallout values={values} labels={LABELS} defaults={START} edited={edited} onPendingChange={onPending}
        onFill={(f) => { onFillSpy(f); setValues((v) => ({ ...v, ...f })) }} />
      {Object.keys(START).map((k) => (
        <input key={k} aria-label={`form ${k}`} value={String(values[k])}
          onChange={(e) => {
            setValues((v) => ({ ...v, [k]: e.target.value })); setEdited((x) => ({ ...x, [k]: true }))
          }} />
      ))}
    </>
  )
}

function setup(initial?: Record<string, FormValue>) {
  const onPending = vi.fn()
  const onFill = vi.fn()
  render(<Harness onPending={onPending} onFillSpy={onFill} initial={initial} />)
  const box = screen.getByLabelText('Cage Callout')
  const apply = screen.getByRole('button', { name: 'Apply to Inputs' })
  const form = (k: string) => screen.getByLabelText(`form ${k}`) as HTMLInputElement
  const lastPending = () => onPending.mock.calls.at(-1)?.[0] as string[]
  const run = async (r: CageCalloutResult) => {
    api.parseCageCallout.mockResolvedValue(r)
    fireEvent.change(box, { target: { value: 'callout text' } })
    fireEvent.click(apply)
    await waitFor(() => expect(api.parseCageCallout).toHaveBeenCalled())
    await screen.findByText(/Filled from callout/)
  }
  return { onFill, onPending, box, apply, form, lastPending, run }
}

describe('CageCallout', () => {
  beforeEach(() => { api.parseCageCallout.mockReset() })
  afterEach(cleanup)

  it('fills only verified fields; a cage size never becomes the hole size', async () => {
    const { onFill, form, run } = setup()
    await run(EX8)
    expect(onFill).toHaveBeenCalledTimes(1)
    expect(onFill).toHaveBeenCalledWith({
      vert_count: '4', vert_bar_size: '#5', ring_schedule: '3@2, bal@6', ring_bar_size: '#3',
    })
    expect(api.parseCageCallout).toHaveBeenCalledWith('callout text',
      { cover_in: 3, top_clear_in: 3, bot_clear_in: 3 })
    expect(form('hole_diameter_ft').value).toBe('3')      // untouched
    expect(form('cage_depth_ft').value).toBe('5')
  })

  it('holds Generate while the cage/hole question is open', async () => {
    const { run, lastPending, onPending } = setup()
    await run(EX8)
    await waitFor(() => expect(lastPending()).toEqual(['Cage or hole size']))
    expect(onPending.mock.calls.at(-1)?.[1]).toEqual(['hole_diameter_ft', 'cage_depth_ft'])
    expect(screen.getByText(/1 item to confirm before generating/)).toBeTruthy()
  })

  it.each([
    [0, { hole: '2', depth: '5' }],
    [1, { hole: '2.5', depth: '5.5' }],
  ])('option %i updates exactly the hole inputs and settles the item', async (i, want) => {
    const { run, form, lastPending } = setup()
    await run(EX8)
    const opts = screen.getByTestId('confirm-cage_dims').querySelectorAll('button')
    fireEvent.click(opts[i])
    expect(form('hole_diameter_ft').value).toBe(want.hole)
    expect(form('cage_depth_ft').value).toBe(want.depth)
    // everything else the detailer had is preserved
    expect(form('cover_in').value).toBe('3')
    expect(form('brace_count').value).toBe('2')
    expect(form('vert_count').value).toBe('4')
    await waitFor(() => expect(lastPending()).toEqual([]))
    expect(screen.getByText(/✓ Applied: Treat as/)).toBeTruthy()
  })

  it('editing both hole inputs by hand settles the cage/hole item; one is not enough', async () => {
    const { run, form, lastPending } = setup()
    await run(EX8)
    fireEvent.change(form('hole_diameter_ft'), { target: { value: '2.25' } })
    await waitFor(() => expect(lastPending()).toEqual(['Cage or hole size']))
    fireEvent.change(form('cage_depth_ft'), { target: { value: '5.25' } })
    await waitFor(() => expect(lastPending()).toEqual([]))
    expect(screen.getByText(/Set by hand in the form/)).toBeTruthy()
    expect(form('hole_diameter_ft').value).toBe('2.25')
  })

  it('disables the cage-size reading once the clearances change after Apply', async () => {
    const { run, form } = setup()
    await run(EX8)
    fireEvent.change(form('cover_in'), { target: { value: '4' } })
    const opts = screen.getByTestId('confirm-cage_dims').querySelectorAll('button')
    expect((opts[0] as HTMLButtonElement).disabled).toBe(false)
    expect((opts[1] as HTMLButtonElement).disabled).toBe(true)
    expect(opts[1].textContent).toContain('Apply again')
  })

  it('Example 7: the form ring size is never shown as extracted, and both items hold Generate', async () => {
    const { run, form, lastPending } = setup()
    await run(EX7)
    const filled = screen.getByText(/Filled from callout/).parentElement!
    expect(filled.textContent).not.toContain('Ring / Spiral Bar Size')
    expect(filled.textContent).not.toContain('Ring Schedule')
    const miss = screen.getByTestId('missing-ring_bar_size')
    expect(miss.textContent).toContain("that is the form’s value, not the customer’s")
    await waitFor(() => expect(lastPending()).toEqual(['Extra rings', 'Ring / Spiral Bar Size']))
    expect(form('ring_schedule').value).toBe('')            // extra rings not filled

    fireEvent.click(screen.getByRole('button', { name: /They are the top zone/ }))
    expect(form('ring_schedule').value).toBe('2@1, bal@9')
    await waitFor(() => expect(lastPending()).toEqual(['Ring / Spiral Bar Size']))

    fireEvent.click(screen.getByRole('button', { name: 'Confirm #5 for Ring / Spiral Bar Size' }))
    expect(form('ring_bar_size').value).toBe('#5')
    await waitFor(() => expect(lastPending()).toEqual([]))
  })

  it('Example 7: picking a ring size by hand settles the missing item', async () => {
    const { run, form, lastPending } = setup()
    await run(EX7)
    fireEvent.change(form('ring_bar_size'), { target: { value: '#4' } })
    fireEvent.change(form('ring_schedule'), { target: { value: '2@1, bal@9' } })
    await waitFor(() => expect(lastPending()).toEqual([]))
  })

  it('re-applies on every click and re-opens the questions', async () => {
    const { onFill, apply, run, lastPending } = setup()
    await run(EX8)
    fireEvent.click(screen.getByTestId('confirm-cage_dims').querySelectorAll('button')[0])
    await waitFor(() => expect(lastPending()).toEqual([]))
    fireEvent.click(apply)
    await waitFor(() => expect(onFill).toHaveBeenCalledTimes(3))   // fill, option, fill
    expect(onFill.mock.calls[2][0]).toEqual(onFill.mock.calls[0][0])
    await waitFor(() => expect(lastPending()).toEqual(['Cage or hole size']))
  })

  it('does not apply on blur or plain Enter, and shows reader errors', async () => {
    api.parseCageCallout.mockRejectedValue(new Error('callout too long'))
    const { onFill, box, apply } = setup()
    fireEvent.change(box, { target: { value: 'x' } })
    fireEvent.blur(box)
    fireEvent.keyDown(box, { key: 'Enter' })
    expect(api.parseCageCallout).not.toHaveBeenCalled()
    fireEvent.click(apply)
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(onFill).not.toHaveBeenCalled()
  })

  it('a quantity typed before Apply is kept, not overwritten, and the conflict holds Generate', async () => {
    const { onFill, run, form, lastPending } = setup()
    fireEvent.change(form('vert_count'), { target: { value: '8' } })   // detailer typed 8
    await run(EX8)                                                     // callout says 4
    expect(form('vert_count').value).toBe('8')
    expect(onFill.mock.calls[0][0]).not.toHaveProperty('vert_count')
    const filled = screen.getByText(/Filled from callout/).parentElement!
    expect(filled.textContent).not.toContain('Number of Vertical Bars')
    const kept = screen.getByTestId('kept-vert_count')
    expect(kept.textContent).toContain('The callout says 4; the form keeps your typed 8')
    await waitFor(() => expect(lastPending()).toEqual(
      ['Cage or hole size', 'Number of Vertical Bars (typed vs callout)']))
    expect(form('ring_bar_size').value).toBe('#3')    // an untouched default is still filled
  })

  it.each([
    ['Keep 8 (typed)', '8', /✓ Kept typed 8/],
    ['Use 4 (callout)', '4', /✓ Applied callout 4/],
  ])('the typed-vs-callout choice "%s" settles it', async (button, want, done) => {
    const { run, form, lastPending } = setup()
    fireEvent.change(form('vert_count'), { target: { value: '8' } })
    await run(EX8)
    fireEvent.click(screen.getByRole('button', { name: button }))
    expect(form('vert_count').value).toBe(want)
    expect(screen.getByText(done)).toBeTruthy()
    await waitFor(() => expect(lastPending()).toEqual(['Cage or hole size']))
  })

  it('a typed value equal to the callout (4.0 vs 4) is not a conflict', async () => {
    const { onFill, run, form } = setup()
    fireEvent.change(form('vert_count'), { target: { value: '4.0' } })
    await run(EX8)
    expect(screen.queryByTestId('kept-vert_count')).toBeNull()
    expect(onFill.mock.calls[0][0]).toHaveProperty('vert_count', '4')
    expect(form('vert_count').value).toBe('4')
  })

  it('editing the kept field by hand after Apply settles the conflict', async () => {
    const { run, form, lastPending } = setup()
    fireEvent.change(form('vert_count'), { target: { value: '8' } })
    await run(EX8)
    fireEvent.change(form('vert_count'), { target: { value: '10' } })
    await waitFor(() => expect(lastPending()).toEqual(['Cage or hole size']))
    expect(form('vert_count').value).toBe('10')
  })

  it('clears the pending list when it unmounts (template switched away)', async () => {
    const { run, lastPending } = setup()
    await run(EX8)
    await waitFor(() => expect(lastPending()).toEqual(['Cage or hole size']))
    cleanup()
    expect(lastPending()).toEqual([])
  })
})

// Which form values Apply to Inputs may replace. Protected: a field the
// detailer edited (even to the default) OR one whose value differs from the
// template default (typed, or loaded from a saved job). Callout EX8 says
// ring size #3 and 4 verticals; the defaults are #5 and 4.
describe('Apply to Inputs: protected values', () => {
  beforeEach(() => { api.parseCageCallout.mockReset() })
  afterEach(cleanup)

  it('untouched default: the callout value applies', async () => {
    const { onFill, run, form } = setup()
    await run(EX8)
    expect(onFill.mock.calls[0][0]).toHaveProperty('ring_bar_size', '#3')
    expect(form('ring_bar_size').value).toBe('#3')
    expect(screen.queryByTestId('kept-ring_bar_size')).toBeNull()
  })

  it('typed non-default: preserved', async () => {
    const { onFill, run, form } = setup()
    fireEvent.change(form('ring_bar_size'), { target: { value: '#4' } })
    await run(EX8)
    expect(form('ring_bar_size').value).toBe('#4')
    expect(onFill.mock.calls[0][0]).not.toHaveProperty('ring_bar_size')
    expect(screen.getByTestId('kept-ring_bar_size').textContent)
      .toContain('The callout says #3; the form keeps your typed #4')
  })

  it('typed exactly the default: preserved', async () => {
    const { onFill, run, form, lastPending } = setup()
    fireEvent.change(form('ring_bar_size'), { target: { value: '' } })
    fireEvent.change(form('ring_bar_size'), { target: { value: '#5' } })   // retyped the default
    await run(EX8)
    expect(form('ring_bar_size').value).toBe('#5')
    expect(onFill.mock.calls[0][0]).not.toHaveProperty('ring_bar_size')
    expect(screen.getByTestId('kept-ring_bar_size').textContent)
      .toContain('The callout says #3; the form keeps your typed #5')
    await waitFor(() => expect(lastPending()).toEqual(
      ['Cage or hole size', 'Ring / Spiral Bar Size (typed vs callout)']))
  })

  it('saved-job non-default quantity (never edited here): preserved', async () => {
    const { onFill, run, form } = setup({ ...START, vert_count: '8' })
    await run(EX8)                                                     // callout says 4
    expect(form('vert_count').value).toBe('8')
    expect(onFill.mock.calls[0][0]).not.toHaveProperty('vert_count')
    expect(screen.getByTestId('kept-vert_count').textContent)
      .toContain('The callout says 4; the form keeps your typed 8')
  })

  it('explicitly confirmed replacement: allowed', async () => {
    const { run, form, lastPending } = setup()
    fireEvent.change(form('ring_bar_size'), { target: { value: '' } })
    fireEvent.change(form('ring_bar_size'), { target: { value: '#5' } })
    await run(EX8)
    fireEvent.click(screen.getByRole('button', { name: 'Use #3 (callout)' }))
    expect(form('ring_bar_size').value).toBe('#3')
    expect(screen.getByText(/✓ Applied callout #3/)).toBeTruthy()
    await waitFor(() => expect(lastPending()).toEqual(['Cage or hole size']))
  })
})
