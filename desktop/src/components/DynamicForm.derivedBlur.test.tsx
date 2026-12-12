// @vitest-environment jsdom
// Live bug 2026-11-25: on the G2 Inlet, a wall typo (36") then Tab into
// X Interior and a click elsewhere rebuilt X Exterior as 10'-0". An editable
// derived box must write back only what the user typed.
import { afterEach, expect, it } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import DynamicForm from './DynamicForm'
import type { DerivedField } from '../templateLayouts'
import type { FormState, InputField } from '../types'

const X_EXT = { name: 'x_dim_ft', dtype: 'float', label: 'X Exterior', min: null, max: null, choices: null,
  choice_labels: null, default: 5.5, hint: '', group: '', is_feet_inches: false } as unknown as InputField

afterEach(cleanup)

const xInterior: DerivedField = {
  kind: 'derived', label: 'X Interior', hint: '', field: 'x_dim_ft',
  compute: (v) => `${Number(v.x_dim_ft) * 12 - 2 * Number(v.t)}`,
  toField: (typed, v) => String((Number(typed) + 2 * Number(v.t)) / 12),
}

function Harness({ log }: { log: Array<[string, unknown]> }) {
  const [values, setValues] = useState<FormState>({ x_ext: '5.5', t: '9', x_dim_ft: '5.5' })
  return (
    <>
      <input aria-label="T" value={values.t as string}
        onChange={(e) => setValues((v) => ({ ...v, t: e.target.value }))} />
      <DynamicForm fields={[X_EXT]} values={values}
        onChange={(n, val) => { log.push([n, val]); setValues((v) => ({ ...v, [n]: val })) }}
        layout={[{ name: 'Dims', items: ['x_dim_ft'] }, { name: 'Interior', items: [xInterior] }]} />
    </>
  )
}

it('tabbing through an interior box after a wall change writes nothing back', () => {
  const log: Array<[string, unknown]> = []
  render(<Harness log={log} />)
  const box = screen.getByDisplayValue('48')
  fireEvent.change(screen.getByLabelText('T'), { target: { value: '36' } })
  fireEvent.focus(box); fireEvent.blur(box)          // Tab in, click away
  expect(log).toEqual([])
})

it('a typed interior still drives the exterior', () => {
  const log: Array<[string, unknown]> = []
  render(<Harness log={log} />)
  const box = screen.getByDisplayValue('48')
  fireEvent.focus(box)
  fireEvent.change(box, { target: { value: '60' } })
  fireEvent.blur(box)
  expect(log).toEqual([['x_dim_ft', String((60 + 18) / 12)]])
})
