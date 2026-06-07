import type { StandardTable, TableColumn } from '../api'
import { formatAxisValue } from '../lib/fmt'

type AxisVal = number | string
const axval = (c: TableColumn, key: string) => c[key] as AxisVal

// Compact standard-plan reference shown beside the diagram after the user picks
// dimensions. Shows the columns matching the leading axes (e.g. Height + Span),
// with the leaf axis (e.g. Max Earth Cover) as the variant columns and the
// chosen one highlighted.
export default function StandardRefSlice({ table, selection }: {
  table: StandardTable
  selection: Record<string, AxisVal>
}) {
  const axes = table.axes ?? []
  const columns = table.columns ?? []
  const rows = table.rows ?? []
  if (axes.length === 0) return null

  const lead = axes.slice(0, -1)
  const leaf = axes[axes.length - 1]
  const shown = columns.filter((c) =>
    lead.every((a) => String(axval(c, a.key)) === String(selection[a.key])),
  )
  if (!shown.length) return null

  const isSel = (c: TableColumn) =>
    axes.every((a) => String(axval(c, a.key)) === String(selection[a.key]))

  return (
    <div className="ref-slice-wrap">
      <div className="ref-slice-title">{table.title.split('—')[0].trim()} reference</div>
      <table className="ref-slice">
        <tbody>
          {lead.map((a) => (
            <tr key={a.key}>
              <th className="ref-slice-axis">{a.label}</th>
              <th className="ref-slice-lead" colSpan={shown.length}>
                {formatAxisValue(selection[a.key], a.fmt)}
              </th>
            </tr>
          ))}
          <tr>
            <th className="ref-slice-axis">{leaf.label}</th>
            {shown.map((c, i) => (
              <th key={i} className={`ref-slice-leaf ${isSel(c) ? 'sel' : ''}`}>
                {formatAxisValue(axval(c, leaf.key), leaf.fmt)}
              </th>
            ))}
          </tr>
          {rows.map((r) => (
            <tr key={r.key}>
              <th className="ref-slice-rowlabel">{r.label}</th>
              {shown.map((c, i) => (
                <td key={i} className={`ref-slice-val ${isSel(c) ? 'sel' : ''}`}>
                  {c.values[r.key] ?? ''}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
