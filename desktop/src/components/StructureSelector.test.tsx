// @vitest-environment jsdom
import { useState } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import StructureSelector from './StructureSelector'
import {
  expandTemplates, familyStructures, gInletTypes, groupTemplates, locateStructure, supportedSelectorPath,
  variantNameFor, type SelectorPath,
} from '../templateGroups'

// The engine registry as of 3495e37 (GET /api/templates): 28 entries.
const FULL = ['G2 Inlet', 'G2 Expanded Inlet', 'G2 Inlet Top', 'G2 Expanded Inlet Top', 'G Inlet', 'GT1 Inlet',
  'GT2 Inlet', 'GT3 Inlet', 'GO Inlet', 'GDO Inlet', 'OS Inlet', 'OL Inlet', 'GOL Inlet', 'GT4 Inlet',
  'Straight Headwall', 'L Headwall', 'Junction Structure', 'Concrete Pipe Collar', 'Pipe Encasement', 'Box Culvert',
  'Double Box Culvert', 'Retaining Wall Type 1', 'Box Culvert Wingwall', 'Flat Slab', 'Slab on Grade',
  'Circular Cage', 'Rectangular Cage', 'Catch Basin (Draft)',
  // the DRAFT tops (2026-11-20/22), each listed under the inlet it caps
  'G1 Inlet Top', 'G3 Inlet Top', 'G5 Inlet Top', 'G6 Inlet Top', 'GT1 Inlet Top', 'GT2 Inlet Top',
  'GT3 Inlet Top', 'GT4 Inlet Top', 'GO Inlet Top', 'GDO Inlet Top', 'OS Inlet Top', 'OL Inlet Top', 'GOL Inlet Top']
const registry = ['G Inlet', 'G2 Inlet', 'G2 Inlet Top', 'G2 Expanded Inlet', 'G2 Expanded Inlet Top', 'Straight Headwall']
afterEach(cleanup)

function Harness({ templates = registry, onSelect = vi.fn(), start = 'G2 Inlet' }:
  { templates?: string[]; onSelect?: (name: string) => void; start?: string }) {
  const [path, setPath] = useState<SelectorPath | undefined>()
  const [selected, setSelected] = useState(start)
  return <StructureSelector templates={templates} selected={selected} path={path} onBrowse={setPath}
    onSelect={name => { onSelect(name); setSelected(name); setPath(undefined) }} />
}

const menu = () => within(screen.getByRole('navigation', { name: 'Structure selection' }))
const trigger = () => screen.getByRole('button', { name: /^Structure type:/ })
const rowNames = () => menu().getAllByRole('listitem').map(li => li.textContent?.replace(/[✓•›]/g, '').trim())

describe('hierarchical structure selector', () => {
  it('shows the seven categories, then structures, then G2 variations', () => {
    const onSelect = vi.fn()
    render(<Harness templates={FULL} onSelect={onSelect} />)
    fireEvent.click(trigger())
    expect(rowNames()).toEqual(['G Inlets', 'GT Inlets', 'O Inlets', 'Headwalls & Walls', 'Culverts',
      'Junction & Pipe', 'Slabs & Cages'])
    fireEvent.click(menu().getByRole('button', { name: 'G Inlets' }))
    expect(rowNames()).toEqual(['G1 Inlet', 'G2 Inlet', 'G3 Inlet', 'G4 Inlet', 'G5 Inlet', 'G6 Inlet'])
    fireEvent.click(menu().getByRole('button', { name: 'G2 Inlet' }))
    expect(rowNames()).toEqual(['G2', 'G2 Top', 'G2 Expanded', 'G2 Expanded Top'])
    expect(onSelect).not.toHaveBeenCalled()
    fireEvent.click(menu().getByRole('button', { name: 'G2 Expanded Top' }))
    expect(onSelect).toHaveBeenCalledExactlyOnceWith('G2 Expanded Inlet Top')
    expect(screen.queryByRole('navigation', { name: 'Structure selection' })).toBeNull()
    expect(trigger().getAttribute('data-template')).toBe('G2 Expanded Inlet Top')
    expect(screen.getByText('G Inlets › G2 Inlet')).toBeTruthy()
  })

  it('loads G4 Inlet straight from level 2 (no invented variations)', () => {
    const onSelect = vi.fn()
    render(<Harness templates={FULL} onSelect={onSelect} />)
    fireEvent.click(trigger())
    fireEvent.click(menu().getByRole('button', { name: 'G Inlets' }))
    fireEvent.click(menu().getByRole('button', { name: 'G4 Inlet' }))
    expect(onSelect).toHaveBeenCalledExactlyOnceWith('G4 Inlet')
  })

  it.each([
    ['G Inlets', 'G1 Inlet', 'G1'], ['G Inlets', 'G3 Inlet', 'G3'], ['G Inlets', 'G5 Inlet', 'G5'],
    ['G Inlets', 'G6 Inlet', 'G6'], ['GT Inlets', 'GT1 Inlet', 'GT1'], ['GT Inlets', 'GT4 Inlet', 'GT4'],
    ['O Inlets', 'OS Inlet', 'OS'], ['O Inlets', 'GDO Inlet', 'GDO'], ['O Inlets', 'GOL Inlet', 'GOL'],
  ])('%s > %s offers the inlet and its Top, like G2', (family, structure, short) => {
    const onSelect = vi.fn()
    render(<Harness templates={FULL} onSelect={onSelect} />)
    fireEvent.click(trigger())
    fireEvent.click(menu().getByRole('button', { name: family }))
    expect(rowNames()).not.toContain(`${structure} Top`)
    fireEvent.click(menu().getByRole('button', { name: structure }))
    expect(rowNames()).toEqual([short, `${short} Top`])
    fireEvent.click(menu().getByRole('button', { name: `${short} Top` }))
    expect(onSelect).toHaveBeenCalledExactlyOnceWith(`${structure} Top`)
  })

  it('lists one row per inlet in GT and O Inlets', () => {
    render(<Harness templates={FULL} />)
    fireEvent.click(trigger())
    fireEvent.click(menu().getByRole('button', { name: 'GT Inlets' }))
    expect(rowNames()).toEqual(['GT1 Inlet', 'GT2 Inlet', 'GT3 Inlet', 'GT4 Inlet'])
    fireEvent.click(menu().getByRole('button', { name: 'Back to categories' }))
    fireEvent.click(menu().getByRole('button', { name: 'O Inlets' }))
    expect(rowNames()).toEqual(['OS Inlet', 'OL Inlet', 'GO Inlet', 'GDO Inlet', 'GOL Inlet'])
  })

  it('every registry structure is reachable and none is added', () => {
    const leaves = groupTemplates(expandTemplates(FULL))
      .flatMap(group => familyStructures(group.label, FULL).flatMap(s => s.items))
    expect(leaves.sort()).toEqual(expandTemplates(FULL).sort())
    expect(groupTemplates(expandTemplates(FULL)).map(g => g.label)).not.toContain('Other')
    const withVariations = groupTemplates(expandTemplates(FULL))
      .flatMap(group => familyStructures(group.label, FULL).filter(s => s.items.length > 1).map(s => s.label))
    expect(withVariations).toEqual(['G1 Inlet', 'G2 Inlet', 'G3 Inlet', 'G5 Inlet', 'G6 Inlet',
      'GT1 Inlet', 'GT2 Inlet', 'GT3 Inlet', 'GT4 Inlet', 'OS Inlet', 'OL Inlet', 'GO Inlet', 'GDO Inlet', 'GOL Inlet'])
  })

  it('selects non-G structures at level 2 with the existing names', () => {
    const onSelect = vi.fn()
    render(<Harness templates={FULL} onSelect={onSelect} />)
    fireEvent.click(trigger())
    fireEvent.click(menu().getByRole('button', { name: 'Slabs & Cages' }))
    expect(rowNames()).toEqual(['Flat Slab', 'Slab on Grade', 'Circular Cage', 'Rectangular Cage'])
    fireEvent.click(menu().getByRole('button', { name: 'Circular Cage' }))
    expect(onSelect).toHaveBeenCalledExactlyOnceWith('Circular Cage')
    expect(screen.getByText('Slabs & Cages')).toBeTruthy()
  })

  it('goes back one level at a time and marks the current structure', () => {
    render(<Harness templates={FULL} start="G2 Inlet Top" />)
    fireEvent.click(trigger())
    expect(menu().getByRole('button', { name: 'G Inlets' }).className).toContain('is-current')
    fireEvent.click(menu().getByRole('button', { name: 'G Inlets' }))
    fireEvent.click(menu().getByRole('button', { name: 'G2 Inlet' }))
    expect(menu().getByRole('button', { name: 'G2 Top' }).getAttribute('aria-current')).toBe('true')
    fireEvent.click(menu().getByRole('button', { name: 'Back to G Inlets' }))
    expect(rowNames()).toContain('G1 Inlet')
    expect(document.activeElement?.textContent).toContain('G2 Inlet')    // focus returns to the row left
    fireEvent.click(menu().getByRole('button', { name: 'Back to categories' }))
    expect(rowNames()).toContain('Culverts')
    expect(menu().queryByRole('button', { name: /^Back/ })).toBeNull()
  })

  it('is keyboard operable: focus moves into each level, Escape closes back to the trigger', () => {
    render(<Harness templates={FULL} />)
    trigger().focus()
    fireEvent.click(trigger())
    expect(document.activeElement?.textContent).toContain('G Inlets')
    fireEvent.click(document.activeElement as HTMLElement)
    expect(document.activeElement?.textContent).toContain('G1 Inlet')
    fireEvent.keyDown(document.activeElement as HTMLElement, { key: 'Escape' })
    expect(screen.queryByRole('navigation', { name: 'Structure selection' })).toBeNull()
    expect(document.activeElement).toBe(trigger())
    expect(trigger().getAttribute('aria-expanded')).toBe('false')
  })

  it('only offers the variations the registry has', () => {
    render(<Harness templates={['G2 Inlet', 'G2 Inlet Top', 'Straight Headwall']} />)
    fireEvent.click(trigger())
    fireEvent.click(menu().getByRole('button', { name: 'G Inlets' }))
    fireEvent.click(menu().getByRole('button', { name: 'G2 Inlet' }))
    expect(rowNames()).toEqual(['G2', 'G2 Top'])
  })

  it('filters types and paths against available registry entries', () => {
    expect(gInletTypes(['G2 Inlet Top'])).toEqual([{ label: 'G2', items: ['G2 Inlet Top'] }])
    expect(gInletTypes([])).toEqual([])
    expect(supportedSelectorPath({ family: 'G Inlets', type: 'G1' }, ['G2 Inlet Top'])).toEqual({ family: 'G Inlets' })
    expect(supportedSelectorPath({ family: 'G Inlets', type: 'G2' }, ['G2 Inlet Top'])).toEqual({ family: 'G Inlets' })
    expect(supportedSelectorPath({ family: 'G Inlets', type: 'G2' }, registry)).toEqual({ family: 'G Inlets', type: 'G2' })
    expect(supportedSelectorPath({ family: 'missing', type: 'G2' }, registry)).toEqual({})
    expect(locateStructure('G2 Expanded Inlet', FULL)?.structure.label).toBe('G2 Inlet')
    expect(locateStructure('Box Culvert', FULL)?.family).toBe('Culverts')
  })

  it('preserves canonical and legacy alias resolution', () => {
    expect(variantNameFor('G Inlet', { inlet_type: 'G4' })).toBe('G4 Inlet')
    expect(variantNameFor('G4 Inlet', {})).toBe('G4 Inlet')
    expect(variantNameFor('G Inlet', {})).toBe('G1 Inlet')
  })
})
