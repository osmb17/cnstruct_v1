import { useState } from 'react'
import type { StandardTable, TableAxis, TableColumn } from '../api'
import { formatAxisValue, fillAxisValue } from '../lib/fmt'

interface Props {
  table: StandardTable
  onPick: (fills: Record<string, string>) => void
  onClose: () => void
}

type AxisVal = number | string
const axval = (c: TableColumn, key: string) => c[key] as AxisVal

// Group columns for axis level i: consecutive columns sharing the same
// axes[0..i] value tuple → one header cell with that colspan.
function levelGroups(cols: TableColumn[], axes: TableAxis[], i: number) {
  const out: { prefix: string; value: AxisVal; count: number; start: number }[] = []
  cols.forEach((c, idx) => {
    const prefix = axes.slice(0, i + 1).map((a) => String(axval(c, a.key))).join('|')
    const last = out[out.length - 1]
    if (last && last.prefix === prefix) last.count++
    else out.push({ prefix, value: axval(c, axes[i].key), count: 1, start: idx })
  })
  return out
}

export default function StandardTablePicker({ table, onPick, onClose }: Props) {
  const { axes, columns: cols, rows } = table
  const [sel, setSel] = useState<Record<string, AxisVal | null>>(
    Object.fromEntries(axes.map((a) => [a.key, null])),
  )

  const ready = axes.every((a) => sel[a.key] != null)
  const matchCol = ready
    ? cols.find((c) => axes.every((a) => axval(c, a.key) === sel[a.key]))
    : undefined

  function commit() {
    if (!ready) return
    const fills: Record<string, string> = {}
    for (const a of axes) fills[a.field] = fillAxisValue(sel[a.key]!, a.fmt)
    onPick(fills)
  }

  return (
    <div className="history-overlay" onClick={onClose}>
      <div className="table-pick" onClick={(e) => e.stopPropagation()}>
        <div className="history-head">
          <h2>{table.title}</h2>
          <button className="history-close" onClick={onClose} aria-label="Close">×</button>
        </div>
        <p className="table-pick-note">
          {table.note} Each row is independent — pick any value per row, even combinations not in
          the standard table.
        </p>

        <div className="table-pick-scroll">
          <table className="pick-table">
            <tbody>
              {axes.map((a, i) => (
                <tr key={a.key}>
                  <th className="pick-axis">{a.label}</th>
                  {levelGroups(cols, axes, i).map((g) => (
                    <th key={`${a.key}-${g.start}`} colSpan={g.count}
                      className={`pick-cell ${sel[a.key] === g.value ? 'sel' : ''}`}
                      onClick={() => setSel((s) => ({ ...s, [a.key]: g.value }))}>
                      {formatAxisValue(g.value, a.fmt)}
                    </th>
                  ))}
                </tr>
              ))}
              {rows.map((r) => (
                <tr key={r.key}>
                  <th className="pick-rowlabel">{r.label}</th>
                  {cols.map((c, i) => (
                    <td key={i} className={`pick-val ${matchCol && c === matchCol ? 'match' : ''}`}>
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
            {axes.map((a) => (
              <span key={a.key}>
                {a.label}: <b>{sel[a.key] != null ? formatAxisValue(sel[a.key]!, a.fmt) : '—'}</b>
                {a !== axes[axes.length - 1] ? ' · ' : ''}
              </span>
            ))}
            {ready && !matchCol && <span className="table-pick-custom"> (custom — no exact standard row)</span>}
          </div>
          <button className="btn-usedims" disabled={!ready} onClick={commit}>
            Use these dimensions
          </button>
        </div>
      </div>
    </div>
  )
}
