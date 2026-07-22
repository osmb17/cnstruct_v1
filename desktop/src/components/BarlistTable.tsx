import type { Bar } from '../types'

interface Props {
  bars: Bar[]
  // Optional interactivity for callers that pair the table with a detail view
  // (CnstructPRO's evidence panel). Classic usage passes none of these and
  // renders exactly as before.
  onRowClick?: (index: number) => void
  selectedIndex?: number | null
  // Row indexes to mark as user-edited (asterisk on the mark).
  editedIndexes?: Set<number>
}

const LEG_KEYS = ['a', 'b', 'c', 'd', 'g'] as const
// Extra bend-chart dimensions shown only when at least one bar uses them
// (e.g. a-bars carry J = hook tail; ring/hoop bars carry O = diameter, K = lap).
const OPT_KEYS = ['j', 'k', 'o'] as const

export default function BarlistTable({ bars, onRowClick, selectedIndex, editedIndexes }: Props) {
  if (bars.length === 0) {
    return <div className="empty-hint">No bars generated.</div>
  }
  const optKeys = OPT_KEYS.filter((k) => bars.some((b) => b.legs[k]?.fmt))
  return (
    <div className="table-wrap">
      <table className="barlist">
        <thead>
          <tr>
            <th>Mark</th>
            <th>Size</th>
            <th>Qty</th>
            <th>Length</th>
            <th>Type</th>
            <th>Bend #</th>
            {LEG_KEYS.map((k) => <th key={k}>{k.toUpperCase()}</th>)}
            {optKeys.map((k) => <th key={k}>{k.toUpperCase()}</th>)}
            <th className="col-notes">Notes</th>
          </tr>
        </thead>
        <tbody>
          {bars.map((b, i) => (
            <tr
              key={i}
              className={`${b.review_flag ? 'row-review' : ''}${onRowClick ? ' row-click' : ''}${selectedIndex === i ? ' row-selected' : ''}`}
              onClick={onRowClick ? () => onRowClick(i) : undefined}
            >
              <td className="mono">
                {b.mark}
                {editedIndexes?.has(i) && (
                  <span className="pro-edited-mark" title="Edited — original extraction preserved underneath">*</span>
                )}
              </td>
              <td>{b.size}</td>
              <td className="num">{b.qty}</td>
              <td className="mono">{b.length}</td>
              <td className="col-shape">
                {b.shape_uri ? (
                  <img className="shape-img" src={b.shape_uri} alt={b.shape} title={b.shape} />
                ) : (
                  b.shape
                )}
              </td>
              <td>{b.bend_num || b.bend_type}</td>
              {LEG_KEYS.map((k) => (
                <td key={k} className="mono dim">{b.legs[k]?.fmt || ''}</td>
              ))}
              {optKeys.map((k) => (
                <td key={k} className="mono dim">{b.legs[k]?.fmt || ''}</td>
              ))}
              <td className="col-notes">{b.notes}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
