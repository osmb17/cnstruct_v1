import { useEffect, useRef } from 'react'
import { expandTemplates, gInletTypes, groupTemplates, supportedSelectorPath } from '../templateGroups'
import type { SelectorPath } from '../templateGroups'
import './StructureSelector.css'

interface Props {
  templates: string[]
  selected: string
  path?: SelectorPath
  onBrowse: (path: SelectorPath | undefined) => void
  onSelect: (template: string) => void
}

const G_FOLDER = '__g_inlets_folder__'

export default function StructureSelector({ templates, selected, path, onBrowse, onSelect }: Props) {
  const groups = groupTemplates(expandTemplates(templates))
  const types = gInletTypes(templates)
  const location = supportedSelectorPath(path, templates)
  const crumbs = useRef<HTMLDivElement>(null)
  const browsing = location !== undefined
  useEffect(() => {
    if (browsing) crumbs.current?.focus()
  }, [browsing, location?.family, location?.type])
  const family = groups.find(group => group.label === location?.family)
  const type = types.find(item => item.label === location?.type)
  const gGroup = groups.find(group => group.label === 'G Inlets')
  const rows = !family
    ? groups.map(group => ({ label: group.label, open: () => onBrowse({ family: group.label }) }))
    : family.label === 'G Inlets' && !type
      ? types.map(item => ({ label: item.label, open: () => onBrowse({ family: family.label, type: item.label }) }))
      : (type?.items ?? family.items).map(name => ({ label: name, open: () => onSelect(name) }))

  return (
    <div className="structure-selector">
      <div className="structure-selector-head">
        {/* Keep non-G shortcuts; G siblings are selected through folders. The
            one active G leaf here identifies the workspace behind the browser. */}
        <select className="template-select" value={selected} aria-label="Structure type"
          onChange={event => event.target.value === G_FOLDER
            ? onBrowse({ family: 'G Inlets' }) : onSelect(event.target.value)}>
          {gGroup?.items.includes(selected) && <option value={selected}>{selected}</option>}
          {gGroup && <option value={G_FOLDER}>G Inlets ›</option>}
          {groups.filter(group => group.label !== 'G Inlets').map(group => (
            <optgroup key={group.label} label={group.label}>
              {group.items.map(name => <option key={name} value={name}>{name}</option>)}
            </optgroup>
          ))}
        </select>
        <button type="button" className="structure-browse" aria-label="Browse structures"
          aria-expanded={location !== undefined} onClick={() => onBrowse({})}>Browse</button>
      </div>
      {location !== undefined && (
        <nav className="structure-folders" aria-label="Structure selection">
          <div className="structure-crumbs" ref={crumbs} tabIndex={-1}>
            <button type="button" onClick={() => onBrowse({})} aria-current={!family ? 'page' : undefined}>Classic</button>
            {family && <><span>/</span><button type="button" onClick={() => onBrowse({ family: family.label })}
              aria-current={!type ? 'page' : undefined}>{family.label}</button></>}
            {type && <><span>/</span><span aria-current="page">{type.label}</span></>}
          </div>
          <div className="structure-folder-rows">
            {rows.map(row => <button type="button" key={row.label} onClick={row.open}>
              <span>{row.label}</span><span aria-hidden="true">›</span>
            </button>)}
          </div>
          <button type="button" className="structure-return" onClick={() => onBrowse(undefined)}>
            Return to {selected || 'workspace'}
          </button>
        </nav>
      )}
    </div>
  )
}
