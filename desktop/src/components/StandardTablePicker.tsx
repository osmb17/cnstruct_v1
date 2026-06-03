import { useState } from 'react'
import type { StandardTable, TableColumn } from '../api'

interface Props {
  table: StandardTable
  onPick: (col: TableColumn) => void
  onClose: () => void
}

// Build colspan groups over the (already sorted by height,span,cover) columns.
function groups(cols: TableColumn[], key: 'height' | 'span') {
  const out: { value: number; height: number; count: number; start: number }[] = []
  cols.forEach((c, i) => {
    const last = out[out.length - 1]
    const sameSpan = key === 'span' && last && last.value === c.span && last.height === c.height
    const sameHeight = key === 'height' && last && last.value === c.height
    if (last && (sameSpan || sameHeight)) last.count++
    else out.push({ value: c[key], height: c.height, count: 1, start: i })
  })
  return out
}

export default function StandardTablePicker({ table, onPick, onClose }: Props) {
  const cols = table.columns
  const [pathHeight, setPathHeight] = useState<number | null>(null)
  const [pathSpan, setPathSpan] = useState<number | null>(null)

  const heightGroups = groups(cols, 'height')
  const spanGroups = groups(cols, 'span')

  // A column is "in the active drill-down path" (highlighted).
  const isActive = (c: TableColumn) =>
    pathHeight != null && c.height === pathHeight &&
    (pathSpan == null || c.span === pathSpan)

  const [hLabel, sLabel, cLabel] = table.axes.map((a) => a.label)

  return (
    <div className="history-overlay" onClick={onClose}>
      <div className="table-pick" onClick={(e) => e.stopPropagation()}>
        <div className="history-head">
          <h2>{table.title}</h2>
          <button className="history-close" onClick={onClose} aria-label="Close">×</button>
        </div>
        <p className="table-pick-note">{table.note}</p>

        <div className="table-pick-scroll">
          <table className="pick-table">
            <tbody>
              {/* Height row */}
              <tr>
                <th className="pick-axis">{hLabel}</th>
                {heightGroups.map((g) => (
                  <th
                    key={`h${g.start}`}
                    colSpan={g.count}
                    className={`pick-cell pick-h ${pathHeight === g.value ? 'sel' : ''}`}
                    onClick={() => { setPathHeight(g.value); setPathSpan(null) }}
                  >
                    {g.value}'
                  </th>
                ))}
              </tr>
              {/* Span row */}
              <tr>
                <th className="pick-axis">{sLabel}</th>
                {spanGroups.map((g) => {
                  const active = pathHeight === g.height
                  return (
                    <th
                      key={`s${g.start}`}
                      colSpan={g.count}
                      className={`pick-cell pick-s ${active ? 'inpath' : ''} ${pathHeight === g.height && pathSpan === g.value ? 'sel' : ''}`}
                      onClick={() => { setPathHeight(g.height); setPathSpan(g.value) }}
                    >
                      {g.value}'
                    </th>
                  )
                })}
              </tr>
              {/* Cover row — clicking commits the selection */}
              <tr>
                <th className="pick-axis">{cLabel}</th>
                {cols.map((c, i) => (
                  <th
                    key={`c${i}`}
                    className={`pick-cell pick-c ${isActive(c) ? 'inpath' : ''}`}
                    onClick={() => onPick(c)}
                    title="Use this configuration"
                  >
                    {c.cover}'
                  </th>
                ))}
              </tr>
              {/* Reference data rows */}
              {table.rows.map((r) => (
                <tr key={r.key}>
                  <th className="pick-rowlabel">{r.label}</th>
                  {cols.map((c, i) => (
                    <td key={i} className={`pick-val ${isActive(c) ? 'inpath' : ''}`}>
                      {c.values[r.key] ?? ''}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <p className="table-pick-hint">
          Click {hLabel} → {sLabel} → {cLabel}. Clicking a {cLabel} cell fills the inputs.
        </p>
      </div>
    </div>
  )
}
