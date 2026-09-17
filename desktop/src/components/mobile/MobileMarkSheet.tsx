import { useState } from 'react'
import type { Bar } from '../../types'
import BendDiagram from '../BendDiagram'

// Compact bottom sheet for the bar currently selected on the phone, from
// either the drawing (a tag tapped) or the schedule (a card tapped):
//
//     MK 504                              ×
//     #5 · Qty 6 · Type 2
//     5'-5 1/2"
//     [View bend]  [Ask Ray]
//
// Every value is the schedule row's own; nothing is derived here. "View bend"
// unfolds the same BendDiagram the schedule uses.

interface Props {
  bar: Bar
  viewName?: string
  onClose: () => void
  onAskRay: (bar: Bar) => void
  onShowInList: () => void
}

export default function MobileMarkSheet({ bar, viewName, onClose, onAskRay, onShowInList }: Props) {
  const [bend, setBend] = useState(false)
  const bendNo = bar.bend_num || bar.bend_type
  const legs = (['a', 'b', 'c', 'd', 'g'] as const).filter((k) => bar.legs[k]?.fmt)
  return (
    <section className="m-mark" role="dialog" aria-label={`Mark ${bar.mark}`}>
      <div className="m-mark-head">
        <div className="m-mark-ident">
          <span className="m-mark-mk">MK {bar.mark}</span>
          <span className="m-mark-spec">
            {bar.size} · Qty {bar.qty}{bendNo ? ` · Type ${bendNo}` : ''}
            {viewName ? <span className="m-mark-view"> · {viewName}</span> : null}
          </span>
        </div>
        <button type="button" className="m-mark-close" onClick={onClose} aria-label="Close">×</button>
      </div>
      <div className="m-mark-len">{bar.length}</div>
      {legs.length > 0 && (
        <div className="m-mark-legs">
          {legs.map((k) => (
            <span key={k} className="m-mark-leg">
              <span className="m-mark-leg-k">{k.toUpperCase()}</span> {bar.legs[k].fmt}
            </span>
          ))}
        </div>
      )}
      <div className="m-mark-actions">
        <button type="button" className={'m-mark-btn' + (bend ? ' is-on' : '')}
          onClick={() => setBend((b) => !b)} aria-expanded={bend}>
          {bend ? 'Hide bend' : 'View bend'}
        </button>
        <button type="button" className="m-mark-btn" onClick={onShowInList}>In barlist</button>
        <button type="button" className="m-mark-btn m-mark-ray" onClick={() => onAskRay(bar)}>
          Ask Ray
        </button>
      </div>
      {bend && (
        <div className="m-mark-bend">
          <BendDiagram bar={bar} />
          {bar.notes && <p className="m-bar-notes">{bar.notes}</p>}
        </div>
      )}
    </section>
  )
}
