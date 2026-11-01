// @vitest-environment jsdom
import { useState } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import StructureSelector from './StructureSelector'
import { gInletTypes, supportedSelectorPath, variantNameFor, type SelectorPath } from '../templateGroups'

const registry = ['G Inlet', 'G2 Inlet', 'G2 Inlet Top', 'G2 Expanded Inlet', 'G2 Expanded Inlet Top', 'Straight Headwall']
const leaves = [
  ['G1', 'G1 Inlet'], ['G2', 'G2 Inlet'], ['G2', 'G2 Inlet Top'],
  ['G2', 'G2 Expanded Inlet'], ['G2', 'G2 Expanded Inlet Top'],
  ['G3', 'G3 Inlet'], ['G4', 'G4 Inlet'], ['G5', 'G5 Inlet'], ['G6', 'G6 Inlet'],
]
afterEach(cleanup)

function Harness({ templates = registry, onSelect = vi.fn() }: { templates?: string[]; onSelect?: (name: string) => void }) {
  const [path, setPath] = useState<SelectorPath | undefined>()
  const [selected, setSelected] = useState('G2 Inlet')
  return <StructureSelector templates={templates} selected={selected} path={path} onBrowse={setPath}
    onSelect={name => { onSelect(name); setSelected(name); setPath(undefined) }} />
}

const folders = () => within(screen.getByRole('navigation', { name: 'Structure selection' }))

describe('supported structure folders', () => {
  it.each(leaves)('selects supported %s leaf %s only at the final stage', (type, name) => {
    const onSelect = vi.fn()
    render(<Harness onSelect={onSelect} />)
    fireEvent.click(screen.getByRole('button', { name: 'Browse structures' }))
    fireEvent.click(folders().getByRole('button', { name: 'G Inlets' }))
    fireEvent.click(folders().getByRole('button', { name: type }))
    expect(onSelect).not.toHaveBeenCalled()
    fireEvent.click(folders().getByRole('button', { name }))
    expect(onSelect).toHaveBeenCalledExactlyOnceWith(name)
    expect(screen.queryByRole('navigation', { name: 'Structure selection' })).toBeNull()
    expect((screen.getByLabelText('Structure type') as HTMLSelectElement).value).toBe(name)
  })

  it('does not put G siblings in the flat dropdown or invent unsupported tops', () => {
    render(<Harness />)
    expect(screen.queryByRole('option', { name: 'G2 Inlet Top' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Browse structures' }))
    fireEvent.click(folders().getByRole('button', { name: 'G Inlets' }))
    fireEvent.click(folders().getByRole('button', { name: 'G1' }))
    expect(folders().getByRole('button', { name: 'G1 Inlet' })).toBeTruthy()
    expect(screen.queryByText(/G1.*Top/i)).toBeNull()
  })

  it('filters both types and leaves against available registry entries', () => {
    expect(gInletTypes(['G2 Inlet Top'])).toEqual([{ label: 'G2', items: ['G2 Inlet Top'] }])
    expect(gInletTypes([])).toEqual([])
    expect(supportedSelectorPath({ family: 'G Inlets', type: 'G1' }, ['G2 Inlet Top']))
      .toEqual({ family: 'G Inlets' })
    expect(supportedSelectorPath({ family: 'missing', type: 'G2' }, registry)).toEqual({})
  })

  it('keeps non-G shortcuts and family folders available', () => {
    const onSelect = vi.fn()
    render(<Harness onSelect={onSelect} />)
    fireEvent.change(screen.getByLabelText('Structure type'), { target: { value: 'Straight Headwall' } })
    expect(onSelect).toHaveBeenCalledWith('Straight Headwall')
    fireEvent.click(screen.getByRole('button', { name: 'Browse structures' }))
    fireEvent.click(folders().getByRole('button', { name: 'Headwalls & Walls' }))
    expect(folders().getByRole('button', { name: 'Straight Headwall' })).toBeTruthy()
  })

  it('preserves canonical and legacy alias resolution', () => {
    expect(variantNameFor('G Inlet', { inlet_type: 'G4' })).toBe('G4 Inlet')
    expect(variantNameFor('G4 Inlet', {})).toBe('G4 Inlet')
    expect(variantNameFor('G Inlet', {})).toBe('G1 Inlet')
  })
})
