import { useState } from 'react'
import type { StandardTable, TableColumn } from '../api'

export interface PickedDims { height: number; span: number; cover: number }

interface Props {
  table: StandardTable
  onPick: (dims: PickedDims) => void
  onClose: () => void
}

// Colspan groups over the (sorted height,span,cover) columns.
function groups(cols: TableColumn[], key: 'height' | 'span') {
  const out: { value: number; height: number; count: number; start: number }[] = []
  cols.forEach((c, i) => {
    const last = out[out.length - 1]
    const same =
      key === 'span'
        ? last && last.value === c.span && last.height === c.height
        : last && last.value === c.height
    if (last && same) last.count++
    else out.push({ value: c[key], height: c.height, count: 1, start: i })
  })
  return out
}

export default function StandardTablePicker({ table, onPick, onClose }: Props) {
  const cols = table.columns
  // Independent selections per axis — any Height + any Span + any Cover.
  const [selH, setSelH] = useState<number | null>(null)
  const [selS, setSelS] = useState<number | null>(null)
  const [selC, setSelC] = useState<number | null>(null)

  const heightGroups = groups(cols, 'height')
  const spanGroups = groups(cols, 'span')
  const covers = [...new Set(cols.map((c) => c.cover))].sort((a, b) => a - b)

  // The exact standard column for the current combo (if one exists).
  const matchCol = cols.find((c) => c.height === selH && c.span === selS && c.cover === selC)
  const isMatch = (c: TableColumn) => matchCol && c === matchCol

  const [hLabel, sLabel, cLabel] = table.axes.map((a) => a.label)
  const ready = selH != null && selS != null && selC != null

  return (
    <div className="history-overlay" onClick={onClose}>
      <div className="table-pick" onClick={(e) => e.stopPropagation()}>
        <div className="history-head">
          <h2>{table.title}</h2>
          <button className="history-close" onClick={onClose} aria-label="Close">×</button>
        </div>
        <p className="table-pick-note">
          {table.note} Each row is independent — pick any {hLabel}, {sLabel}, and {cLabel} (even
          combinations not in the standard table).
        </p>

        <div className="table-pick-scroll">
          <table className="pick-table">
            <tbody>
              <tr>
                <th className="pick-axis">{hLabel}</th>
                {heightGroups.map((g) => (
                  <th key={`h${g.start}`} colSpan={g.count}
                    className={`pick-cell pick-h ${selH === g.value ? 'sel' : ''}`}
                    onClick={() => setSelH(g.value)}>
                    {g.value}'
                  </th>
                ))}
              </tr>
              <tr>
                <th className="pick-axis">{sLabel}</th>
                {spanGroups.map((g) => (
                  <th key={`s${g.start}`} colSpan={g.count}
                    className={`pick-cell pick-s ${selS === g.value ? 'sel' : ''}`}
                    onClick={() => setSelS(g.value)}>
                    {g.value}'
                  </th>
                ))}
              </tr>
              <tr>
                <th className="pick-axis">{cLabel}</th>
                {cols.map((c, i) => (
                  <th key={`c${i}`}
                    className={`pick-cell pick-c ${selC === c.cover ? 'sel' : ''} ${isMatch(c) ? 'match' : ''}`}
                    onClick={() => setSelC(c.cover)}>
                    {c.cover}'
                  </th>
                ))}
              </tr>
              {table.rows.map((r) => (
                <tr key={r.key}>
                  <th className="pick-rowlabel">{r.label}</th>
                  {cols.map((c, i) => (
                    <td key={i} className={`pick-val ${isMatch(c) ? 'match' : ''}`}>
                      {c.values[r.key] ?? ''}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="table-pick-foot">
          <div className="table-pick-sel">
            {hLabel}: <b>{selH != null ? `${selH}'` : '—'}</b> ·{' '}
            {sLabel}: <b>{selS != null ? `${selS}'` : '—'}</b> ·{' '}
            {cLabel}: <b>{selC != null ? `${selC}'` : '—'}</b>
            {ready && !matchCol && <span className="table-pick-custom"> (custom — no exact standard row)</span>}
          </div>
          <button
            className="btn-usedims"
            disabled={!ready}
            onClick={() => ready && onPick({ height: selH!, span: selS!, cover: selC! })}
          >
            Use these dimensions
          </button>
        </div>
      </div>
    </div>
  )
}
