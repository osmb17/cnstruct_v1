import { useEffect, useId, useRef } from 'react'
import {
  expandTemplates, familyStructures, groupTemplates, locateStructure, supportedSelectorPath, variationLabel,
} from '../templateGroups'
import type { SelectorPath } from '../templateGroups'
import './StructureSelector.css'

interface Props {
  templates: string[]
  selected: string
  path?: SelectorPath
  onBrowse: (path: SelectorPath | undefined) => void
  onSelect: (template: string) => void
}

interface Row {
  key: string
  label: string
  open: () => void
  submenu?: boolean     // opens another level
  current?: boolean     // the loaded structure
  onPath?: boolean      // contains the loaded structure
}

// Category → structure → variation. Each level is a SelectorPath (and so a
// history entry, as before); picking a leaf hands the existing picker name to
// onSelect unchanged. No names, IDs or engine inputs are created here.
export default function StructureSelector({ templates, selected, path, onBrowse, onSelect }: Props) {
  const menuId = useId()
  const trigger = useRef<HTMLButtonElement>(null)
  const list = useRef<HTMLUListElement>(null)
  const returnTo = useRef<string | null>(null)

  const location = supportedSelectorPath(path, templates)
  const open = location !== undefined
  const families = groupTemplates(expandTemplates(templates))
  const family = families.find(group => group.label === location?.family)
  const structures = family ? familyStructures(family.label, templates) : []
  const structure = structures.find(s => s.key === location?.type && s.items.length > 1)
  const here = locateStructure(selected, templates)
  const level = structure ? 3 : family ? 2 : 1

  // Keyboard focus follows the level: the row just left when going back,
  // otherwise the first row.
  useEffect(() => {
    if (!open || !list.current) return
    const rows = Array.from(list.current.querySelectorAll<HTMLButtonElement>('button[data-key]'))
    const target = rows.find(row => row.dataset.key === returnTo.current) ?? rows[0]
    returnTo.current = null
    target?.focus()
  }, [open, level, location?.family, location?.type])

  const go = (next: SelectorPath, from?: string) => { returnTo.current = from ?? null; onBrowse(next) }
  const close = () => { onBrowse(undefined); trigger.current?.focus() }
  const pick = (name: string) => { onSelect(name); trigger.current?.focus() }
  const back = () => structure ? go({ family: family!.label }, structure.key) : go({}, family?.label)

  const rows: Row[] = level === 1
    ? families.map(group => ({
      key: group.label, label: group.label, submenu: true, onPath: here?.family === group.label,
      open: () => go({ family: group.label }),
    }))
    : level === 2
      ? structures.map(s => s.items.length > 1
        ? { key: s.key, label: s.label, submenu: true, onPath: here?.family === family!.label && here.structure.key === s.key,
          open: () => go({ family: family!.label, type: s.key }) }
        : { key: s.key, label: s.label, current: s.items[0] === selected, open: () => pick(s.items[0]) })
      : structure!.items.map(name => ({ key: name, label: variationLabel(name), current: name === selected, open: () => pick(name) }))

  const title = level === 1 ? 'Structure categories' : level === 2 ? family!.label : structure!.label

  return (
    <div className="structure-selector"
      onKeyDown={event => { if (event.key === 'Escape' && open) { event.preventDefault(); close() } }}>
      {here && (
        <div className="structure-current-path">
          {here.family}{here.structure.items.length > 1 && <> › {here.structure.label}</>}
        </div>
      )}
      <button ref={trigger} type="button" className="template-select structure-current"
        aria-label={`Structure type: ${selected || 'none selected'}`} data-template={selected}
        aria-expanded={open} aria-controls={open ? menuId : undefined}
        onClick={() => open ? onBrowse(undefined) : onBrowse({})}>
        {selected || 'Choose a structure'}
      </button>
      {open && (
        <nav id={menuId} className="structure-folders" aria-label="Structure selection">
          <div className="structure-menu-head">
            {level > 1
              ? <button type="button" className="structure-back" onClick={back}
                aria-label={`Back to ${level === 3 ? family!.label : 'categories'}`}>
                <span aria-hidden="true">‹</span> Back
              </button>
              : <span className="structure-back-spacer" />}
            <span className="structure-menu-title" id={`${menuId}-title`}>{title}</span>
            <button type="button" className="structure-close" onClick={close} aria-label="Close structure menu">
              <span aria-hidden="true">×</span>
            </button>
          </div>
          <ul className="structure-folder-rows" ref={list} aria-labelledby={`${menuId}-title`}>
            {rows.map(row => (
              <li key={row.key}>
                <button type="button" data-key={row.key} onClick={row.open}
                  aria-current={row.current ? 'true' : undefined}
                  className={row.current || row.onPath ? 'is-current' : undefined}>
                  <span className="structure-row-label">{row.label}</span>
                  <span className="structure-row-mark" aria-hidden="true">
                    {row.current ? '✓' : row.onPath ? '•' : ''}{row.submenu ? ' ›' : ''}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </nav>
      )}
    </div>
  )
}
