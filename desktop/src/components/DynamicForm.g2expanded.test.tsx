// @vitest-environment jsdom
// Dane 2026-07-09 (CL-15): the expanded G2 forms read X ext, Y ext, T, X int,
// Y int, H. Renders the real DynamicForm with the real layout and the schemas
// the API serves (fixture captured from /api/templates/<name>), then reads the
// labels in on-screen order.
import { afterEach, expect, it } from 'vitest'
import { cleanup, render } from '@testing-library/react'
import DynamicForm from './DynamicForm'
import { TEMPLATE_LAYOUTS } from '../templateLayouts'
import type { InputField } from '../types'
import schemas from '../__fixtures__/g2ExpandedSchemas.json'

afterEach(cleanup)

function labelsInOrder(name: 'G2 Expanded Inlet' | 'G2 Expanded Inlet Top') {
  const fields = schemas[name] as unknown as InputField[]
  const values = Object.fromEntries(fields.map(f => [f.name, f.default == null ? '' : String(f.default)]))
  const { container } = render(
    <DynamicForm fields={fields} values={values} onChange={() => {}} layout={TEMPLATE_LAYOUTS[name]} />)
  return Array.from(container.querySelectorAll('.field > label'))
    .map(l => {
      const aside = l.querySelector('.field-aside')?.textContent ?? ''
      return (l.textContent ?? '').replace(aside, '').replace(/\s+/g, ' ').trim()
    })
}

const indexOf = (labels: string[], prefix: string) => {
  // EngineeringLabel splits the symbol from the words ("X" + "Exterior"), so
  // compare with whitespace removed.
  const squash = (t: string) => t.replace(/\s+/g, '')
  const i = labels.findIndex(l => squash(l).startsWith(squash(prefix)))
  expect(i, `${prefix} not rendered in ${JSON.stringify(labels)}`).toBeGreaterThanOrEqual(0)
  return i
}

it.each(['G2 Expanded Inlet', 'G2 Expanded Inlet Top'] as const)(
  '%s reads X ext, Y ext, T, X int, Y int, H', name => {
    const labels = labelsInOrder(name)
    const seq = ['X Exterior', 'Y Exterior', 'Wall Thickness', 'X Interior', 'Y Interior', 'Wall Height']
      .map(p => indexOf(labels, p === 'Wall Height' && name.endsWith('Top') ? 'Height' : p))
    expect(seq).toEqual([...seq].sort((a, b) => a - b))
  })

it('every expanded G2 input is still on the form (a layout drops unlisted fields)', () => {
  for (const name of ['G2 Expanded Inlet', 'G2 Expanded Inlet Top'] as const) {
    const fields = schemas[name] as unknown as InputField[]
    const listed = new Set(TEMPLATE_LAYOUTS[name].flatMap(g => g.items)
      .flatMap(i => typeof i === 'string' ? [i] : 'kind' in i ? [] : [i.field]))
    expect(fields.map(f => f.name).filter(n => !listed.has(n))).toEqual([])
  }
})

it('a layout never hides an input it does not list, and skips interiors with no exterior', () => {
  const fields = [
    ...(schemas['G2 Expanded Inlet Top'] as unknown as InputField[]),
    { name: 'new_engine_input', dtype: 'float', label: 'New engine input', min: null, max: null,
      choices: null, choice_labels: null, default: 1, hint: '', group: '', is_feet_inches: false },
  ] as InputField[]
  const values = Object.fromEntries(fields.map(f => [f.name, f.default == null ? '' : String(f.default)]))
  const { container } = render(<DynamicForm fields={fields} values={values} onChange={() => {}}
    layout={TEMPLATE_LAYOUTS['G2 Expanded Inlet Top']} />)
  const text = container.textContent ?? ''
  expect(text).toContain('New engine input')
  // The Top has no y_expanded_ft input, and its layout lists no expanded interior.
  expect(text.replace(/\s+/g, '')).not.toContain('YExpandedInterior')

  cleanup()
  // The full-unit layout over a schema WITHOUT y_expanded_ft: that interior is skipped.
  const noExp = (schemas['G2 Expanded Inlet'] as unknown as InputField[]).filter(f => f.name !== 'y_expanded_ft')
  const v2 = Object.fromEntries(noExp.map(f => [f.name, f.default == null ? '' : String(f.default)]))
  const r2 = render(<DynamicForm fields={noExp} values={v2} onChange={() => {}}
    layout={TEMPLATE_LAYOUTS['G2 Expanded Inlet']} />)
  const t2 = (r2.container.textContent ?? '').replace(/\s+/g, '')
  expect(t2).toContain('XInterior')
  expect(t2).not.toContain('YExpandedInterior')
})
