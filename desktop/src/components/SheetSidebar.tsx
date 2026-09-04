import { memo, useMemo, useState } from 'react'
import type { SheetEntry } from '../lib/sheets'
import { filterSheets, sheetLabel, sheetSubtitle } from '../lib/sheets'

interface Props {
  sheets: SheetEntry[]
  activePage: number
  onSelect: (page: number) => void
  collapsed: boolean
  onToggleCollapsed: () => void
}

/**
 * Plan-set navigation for real bid sets.
 *
 * Replaces a wrapping row of page buttons, which cost one screen row per ~12
 * sheets — 78 sheets pushed the drawing off the page entirely. This is a fixed
 * column with its OWN scroll area, so the drawing keeps its height no matter
 * how many sheets the set has.
 *
 * The search box's state lives here, not in the parent, so typing filters the
 * list without re-rendering the plan canvas. `memo` keeps the list off the
 * render path entirely while someone pans or zooms the drawing.
 */
function SheetSidebar({ sheets, activePage, onSelect, collapsed, onToggleCollapsed }: Props) {
  const [query, setQuery] = useState('')
  const visible = useMemo(() => filterSheets(sheets, query), [sheets, query])

  if (collapsed) {
    return (
      <nav className="sheet-rail" aria-label="Sheets">
        <button className="sheet-rail-toggle" onClick={onToggleCollapsed}
          title={`Show all ${sheets.length} sheets`} aria-expanded="false">
          <span aria-hidden="true">›</span>
        </button>
        <span className="sheet-rail-count mono" aria-hidden="true">
          {activePage}<span className="sheet-rail-of">/{sheets.length}</span>
        </span>
      </nav>
    )
  }

  return (
    <nav className="sheet-panel" aria-label="Sheets">
      <div className="sheet-panel-head">
        <span className="sheet-panel-title">Sheets</span>
        <span className="mono sheet-panel-count">{sheets.length}</span>
        <button className="sheet-panel-toggle" onClick={onToggleCollapsed}
          title="Collapse the sheet list" aria-expanded="true">‹</button>
      </div>

      <div className="sheet-search">
        <input
          type="search"
          value={query}
          placeholder="Search sheets…"
          aria-label="Search sheets"
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>

      {/* The scroll lives here, not on the page: a 200-sheet set must not make
          the application 200 rows tall. */}
      <ul className="sheet-list">
        {visible.map((s) => {
          const subtitle = sheetSubtitle(s)
          return (
            <li key={s.page}>
              <button
                className={`sheet-item${s.page === activePage ? ' is-active' : ''}`}
                onClick={() => onSelect(s.page)}
                aria-current={s.page === activePage ? 'true' : undefined}
                title={subtitle ? `${sheetLabel(s)} — ${subtitle}` : sheetLabel(s)}
              >
                <span className="sheet-item-page mono">{s.page}</span>
                <span className="sheet-item-text">
                  <span className="sheet-item-label">{sheetLabel(s)}</span>
                  {/* Real extracted structures, not an invented sheet title. */}
                  {subtitle && <span className="sheet-item-sub">{subtitle}</span>}
                </span>
                {/* Subtle, and absent entirely on a sheet with no barlist. */}
                {s.reviewCount > 0 && (
                  <span className="sheet-badge is-review mono"
                    title={`${s.reviewCount} row${s.reviewCount === 1 ? '' : 's'} need review`}>
                    {s.reviewCount}
                  </span>
                )}
                {s.evidenceCount > 0 && (
                  <span className="sheet-badge is-evidence mono"
                    title={`${s.evidenceCount} located evidence region${s.evidenceCount === 1 ? '' : 's'}`}>
                    {s.evidenceCount}
                  </span>
                )}
              </button>
            </li>
          )
        })}
        {!visible.length && (
          <li className="sheet-empty">No sheet matches “{query}”.</li>
        )}
      </ul>
    </nav>
  )
}

export default memo(SheetSidebar)
