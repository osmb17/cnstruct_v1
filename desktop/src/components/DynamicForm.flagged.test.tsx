// @vitest-environment jsdom
//
// A field waiting for a Cage Callout decision is marked "to confirm", and the
// "Additional Configuration" display group gets its own section.

import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import DynamicForm from './DynamicForm'
import type { InputField } from '../types'

const f = (name: string, label: string, extra: Partial<InputField> = {}): InputField => ({
  name, label, dtype: 'float', default: 1, min: null, max: null, choices: null,
  hint: '', group: '', optional: false, ...extra,
} as unknown as InputField)

const FIELDS = [
  f('cage_depth_ft', 'Hole Depth (ft)'),
  f('hole_diameter_ft', 'Hole Diameter (ft)'),
  f('ring_bar_size', 'Ring / Spiral Bar Size', { dtype: 'str', choices: ['#3', '#4', '#5'], default: '#5' }),
  f('top_clear_in', 'Top Clearance (in)', { group: 'Additional Configuration' }),
]
const VALUES = { cage_depth_ft: '5', hole_diameter_ft: '3', ring_bar_size: '#5', top_clear_in: '3' }

describe('DynamicForm flagged fields', () => {
  afterEach(cleanup)

  it('marks only the flagged fields', () => {
    const { container } = render(<DynamicForm fields={FIELDS} values={VALUES} onChange={() => {}}
      flagged={new Set(['ring_bar_size'])} />)
    const marked = container.querySelectorAll('.field.needs-confirm')
    expect(marked).toHaveLength(1)
    expect(marked[0].textContent).toContain('Ring / Spiral Bar Size')
    expect(screen.getAllByText('to confirm')).toHaveLength(1)
  })

  it('renders nothing extra without flags, and the additional section after configuration', () => {
    const { container } = render(<DynamicForm fields={FIELDS} values={VALUES} onChange={() => {}} />)
    expect(container.querySelectorAll('.needs-confirm')).toHaveLength(0)
    const sections = [...container.querySelectorAll('.form-group-label')].map((e) => e.textContent)
    expect(sections).toEqual(['Geometry', 'Configuration', 'Additional Configuration'])
  })
})
