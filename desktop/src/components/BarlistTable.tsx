import type { Bar } from '../types'

interface Props {
  bars: Bar[]
}

const LEG_KEYS = ['a', 'b', 'c', 'd', 'g'] as const

export default function BarlistTable({ bars }: Props) {
  if (bars.length === 0) {
    return <div className="empty-hint">No bars generated.</div>
  }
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
            <th className="col-notes">Notes</th>
          </tr>
        </thead>
        <tbody>
          {bars.map((b, i) => (
            <tr key={i} className={b.review_flag ? 'row-review' : ''}>
              <td className="mono">{b.mark}</td>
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
              <td className="col-notes">{b.notes}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
