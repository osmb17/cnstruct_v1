import { useState } from 'react'
import type { Bar } from '../../types'
import BendDiagram from '../BendDiagram'

// Phone presentation of the SAME schedule BarlistTable shows on desktop. One
// card per bar; collapsed, it carries what a detailer reads off a tag at the
// rack (mark, size, count, cut length, the bend picture) and nothing else.
// Tapping opens the rest of the row: bend type, every leg dimension the bar
// has, the notes, the review flag, and the large bend detail. No column is
// dropped from the data; it is only folded.
//
// Selection is the same index the drawing's tags use, so a tag tapped on the
// drawing lights up its card here and a card tapped here lights its tag.

interface Props {
  bars: Bar[]
  selectedIndex: number | null
  onSelect: (index: number) => void
  onAskRay?: (bar: Bar) => void
}

const LEG_KEYS = ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'j', 'k', 'o', 'r'] as const

export default function MobileBarlist({ bars, selectedIndex, onSelect, onAskRay }: Props) {
  const [expanded, setExpanded] = useState<Set<number>>(new Set())
  // Selecting a tag on the drawing does NOT scroll the page down here: the
  // mark sheet answers the tap where the finger is, and its "In barlist"
  // button is the deliberate jump to the card (App scrolls to .is-selected).

  if (bars.length === 0) return <div className="empty-hint">No bars generated.</div>

  const toggle = (i: number) => setExpanded((prev) => {
    const next = new Set(prev)
    if (!next.delete(i)) next.add(i)
    return next
  })

  return (
    <div className="m-barlist" role="list" aria-label="Bar schedule">
      {bars.map((b, i) => {
        const open = expanded.has(i)
        const selected = selectedIndex === i
        const legs = LEG_KEYS.filter((k) => b.legs[k]?.fmt)
        const bend = b.bend_num || b.bend_type
        return (
          <div
            key={i}
            role="listitem"
            className={'m-bar'
              + (selected ? ' is-selected' : '')
              + (open ? ' is-open' : '')
              + (b.review_flag ? ' is-review' : '')}
          >
            <button
              type="button"
              className="m-bar-head"
              aria-expanded={open}
              onClick={() => { onSelect(i); toggle(i) }}
            >
              <span className="m-bar-main">
                <span className="m-bar-line1">
                  <span className="m-bar-mark">{b.mark}</span>
                  <span className="m-bar-size">{b.size}</span>
                  <span className="m-bar-qty">×{b.qty}</span>
                </span>
                <span className="m-bar-length">{b.length}</span>
              </span>
              <span className="m-bar-shape" aria-hidden="true">
                {b.shape_uri
                  ? <img className="m-bar-shape-img" src={b.shape_uri} alt="" />
                  : <span className="m-bar-shape-txt">{b.shape}</span>}
              </span>
              <span className={'m-bar-chev' + (open ? ' is-open' : '')} aria-hidden="true">›</span>
            </button>

            {open && (
              <div className="m-bar-body">
                <dl className="m-bar-facts">
                  <div><dt>Type</dt><dd>{b.shape || '—'}</dd></div>
                  <div><dt>Bend #</dt><dd>{bend || '—'}</dd></div>
                  {legs.map((k) => (
                    <div key={k}><dt>{k.toUpperCase()}</dt><dd>{b.legs[k]?.fmt}</dd></div>
                  ))}
                </dl>
                {b.notes && <p className="m-bar-notes">{b.notes}</p>}
                {b.review_flag && <p className="m-bar-flag">Review: {b.review_flag}</p>}
                {b.ref && <p className="m-bar-ref">Ref {b.ref}</p>}
                <div className="m-bar-bend">
                  <BendDiagram bar={b} />
                </div>
                {onAskRay && (
                  <button type="button" className="m-bar-ask" onClick={() => onAskRay(b)}>
                    Ask Ray about MK {b.mark}
                  </button>
                )}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}
