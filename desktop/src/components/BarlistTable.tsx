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
  // When given, each row gets an "Ask Ray" button that asks how that specific
  // bar was derived. Omitted by callers that don't pair the table with Ray.
  onAskRay?: (bar: Bar) => void
  // When given, a Ref column renders with each bar's governing detail ref as a
  // clickable pill (CnstructPRO: jump to every row/page under that detail).
  onRefClick?: (ref: string) => void
}

// The question a row's "Ask Ray" button sends. Spelled out with the row's real
// values so the answer stands on its own in the thread, and so Ray can match
// the bar to its line in the computation trace.
export function askRayQuestion(b: Bar): string {
  const bits = [
    b.mark ? `mark ${b.mark}` : null,
    b.size,
    `qty ${b.qty}`,
    `length ${b.length}`,
    b.bend_num || b.bend_type ? `bend type ${b.bend_num || b.bend_type}` : null,
  ].filter(Boolean).join(', ')
  const legs = (['a', 'b', 'c', 'd', 'g'] as const)
    .map((k) => (b.legs[k]?.fmt ? `${k.toUpperCase()}=${b.legs[k]!.fmt}` : null))
    .filter(Boolean).join(', ')
  return (
    `How was this bar derived? ${bits}` +
    (legs ? ` (legs ${legs})` : '') +
    (b.notes ? ` — notes: ${b.notes}` : '') +
    '. Show the formula with my actual input values plugged in, and say which '
    + 'standard plan detail or table it comes from.'
  )
}

const LEG_KEYS = ['a', 'b', 'c', 'd', 'g'] as const
// Extra bend-chart dimensions shown only when at least one bar uses them
// (e.g. a-bars carry J = hook tail; ring/hoop bars carry O = diameter, K = lap).
const OPT_KEYS = ['j', 'k', 'o'] as const

export default function BarlistTable({
  bars, onRowClick, selectedIndex, editedIndexes, onAskRay, onRefClick,
}: Props) {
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
            {onRefClick && <th className="col-ref">Ref</th>}
            {onAskRay && <th className="col-ask" aria-label="Ask Ray" />}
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
              {onRefClick && (
                <td className="col-ref">
                  {b.ref ? (
                    <button
                      type="button"
                      className="ref-pill"
                      title={`Show every bar governed by ${b.ref}`}
                      onClick={(e) => { e.stopPropagation(); onRefClick(b.ref) }}
                    >
                      {b.ref}
                    </button>
                  ) : null}
                </td>
              )}
              {onAskRay && (
                <td className="col-ask">
                  <button
                    type="button"
                    className="ask-ray-btn"
                    title="Ask Ray how this bar was derived"
                    onClick={(e) => { e.stopPropagation(); onAskRay(b) }}
                  >
                    Ask Ray
                  </button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
