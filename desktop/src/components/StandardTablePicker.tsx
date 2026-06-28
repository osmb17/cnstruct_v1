import { useState } from 'react'
import type { StandardTable, TableAxis, TableColumn } from '../api'
import { formatAxisValue, fillAxisValue } from '../lib/fmt'

type AxisVal = number | string

interface Props {
  table: StandardTable
  onPick: (fills: Record<string, string>, selection: Record<string, AxisVal>) => void
  onClose: () => void
}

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
  // Selection stores the *clicked group* per axis (its prefix id + value), so a
  // repeated value (e.g. cover "20") highlights only the one cell that was
  // clicked — not every "20" in the row.
  const [sel, setSel] = useState<Record<string, { prefix: string; value: AxisVal } | null>>(
    Object.fromEntries(axes.map((a) => [a.key, null])),
  )
  // Axis key of the most recently clicked header cell — anchors the fallback
  // highlight when the picked combination isn't an exact standard column.
  const [lastKey, setLastKey] = useState<string | null>(null)

  const ready = axes.every((a) => sel[a.key] != null)
  const matchCol = ready
    ? cols.find((c) => axes.every((a) => axval(c, a.key) === sel[a.key]!.value))
    : undefined

  // Custom combination (no exact standard row): still "drill down" a column so
  // the user sees applicable dimensions. Anchor on the latest-clicked axis and
  // pick the column that matches it, breaking ties by most other axes matched.
  const fallbackCol = ready && !matchCol
    ? (() => {
        const anchor = lastKey ?? axes[axes.length - 1].key
        const cands = cols.filter((c) => axval(c, anchor) === sel[anchor]!.value)
        if (!cands.length) return undefined
        let best = cands[0]
        let bestScore = -1
        for (const c of cands) {
          const score = axes.reduce(
            (n, a) => n + (axval(c, a.key) === sel[a.key]!.value ? 1 : 0), 0)
          if (score > bestScore) { bestScore = score; best = c }
        }
        return best
      })()
    : undefined

  const highlightCol = matchCol ?? fallbackCol

  function commit() {
    if (!ready) return
    const fills: Record<string, string> = {}
    const selection: Record<string, AxisVal> = {}
    for (const a of axes) {
      fills[a.field] = fillAxisValue(sel[a.key]!.value, a.fmt)
      selection[a.key] = sel[a.key]!.value
    }
    onPick(fills, selection)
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
                      className={`pick-cell ${sel[a.key]?.prefix === g.prefix ? 'sel' : ''}`}
                      onClick={() => {
                        setSel((s) => ({ ...s, [a.key]: { prefix: g.prefix, value: g.value } }))
                        setLastKey(a.key)
                      }}>
                      {formatAxisValue(g.value, a.fmt)}
                    </th>
                  ))}
                </tr>
              ))}
              {rows.map((r) => (
                <tr key={r.key}>
                  <th className="pick-rowlabel">{r.label}</th>
                  {cols.map((c, i) => (
                    <td key={i} className={`pick-val ${highlightCol && c === highlightCol ? 'match' : ''}`}>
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
                {a.label}: <b>{sel[a.key] != null ? formatAxisValue(sel[a.key]!.value, a.fmt) : '—'}</b>
                {a !== axes[axes.length - 1] ? ' · ' : ''}
              </span>
            ))}
            {ready && !matchCol && <span className="table-pick-custom"> (custom — no exact row; highlighting closest column)</span>}
          </div>
          <button className="btn-usedims" disabled={!ready} onClick={commit}>
            Use these dimensions
          </button>
        </div>
      </div>
    </div>
  )
}
