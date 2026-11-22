import { Fragment, useEffect, useRef, useState } from 'react'
import type { Bar } from '../types'
import type { ReviewStatus } from '../lib/review'
import BendDiagram from './BendDiagram'

interface Props {
  bars: Bar[]
  // Optional interactivity for callers that pair the table with a detail view
  // (CnstructPRO's evidence panel). Classic usage passes none of these and
  // renders exactly as before.
  onRowClick?: (index: number) => void
  selectedIndex?: number | null
  // Row indexes to mark as user-edited (asterisk on the mark).
  editedIndexes?: Set<number>
  /** Human review state per visible row, aligned with `bars`. */
  reviewStatuses?: ReviewStatus[]
  // When given, each row gets an "Ask Ray" button that asks how that specific
  // bar was derived. Omitted by callers that don't pair the table with Ray.
  onAskRay?: (bar: Bar) => void
  // When given, a Ref column renders with each bar's governing detail ref as a
  // clickable pill (CnstructPRO: jump to every row/page under that detail).
  onRefClick?: (ref: string) => void
  // When given, pointing at a row raises that bar's tag on the diagram. Hover is
  // free here: row CLICK is already claimed (bend-detail expander in classic,
  // evidence panel in PRO), so tags ride hover for the transient state and
  // selectedIndex for the sticky one.
  onRowHover?: (index: number | null) => void
  // Fires alongside whatever the row click already does, rather than replacing
  // it, so the bend-detail expander (classic) and the evidence panel (PRO) both
  // keep working while a click also pins the bar's diagram tag.
  onRowSelect?: (index: number) => void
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
  const legs = (['a', 'b', 'c', 'd', 'e', 'f', 'g'] as const)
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
// E and F print between D and G, only when a notched hoop (T14) is on the list
// (Dane 2026-11-21: "You need input E and F", "only when it's for that bend").
// Headwall and wingwall rows keep E/F for internal geometry; they stay hidden.
export const EF_COLUMN_SHAPES = ['T14']
const EF_KEYS = ['e', 'f'] as const
export function efKeys(bars: Bar[]): ('e' | 'f')[] {
  if (!bars.some((b) => EF_COLUMN_SHAPES.includes((b.shape || '').trim()))) return []
  return EF_KEYS.filter((k) => bars.some((b) => b.legs[k]?.fmt))
}
// Extra bend-chart dimensions shown only when at least one bar uses them
// (e.g. a-bars carry J = hook tail; ring/hoop bars carry O = diameter, K = lap).
const OPT_KEYS = ['h', 'j', 'k', 'o'] as const

export default function BarlistTable({
  bars, onRowClick, selectedIndex, editedIndexes, reviewStatuses, onAskRay, onRefClick,
  onRowHover, onRowSelect,
}: Props) {
  // Rows expanded to show their bend detail. Several can be open at once so two
  // bars can be compared side by side.
  const [expanded, setExpanded] = useState<Set<number>>(new Set())

  // Selection can arrive from outside the table — clicking a bar's tag on the
  // structure drawing. In a 150-row barlist the selected row is usually below
  // the fold, so bring it up. `nearest` makes this a no-op when the row is
  // already on screen, which is the case when the click was on the row itself.
  const rowRefs = useRef<Map<number, HTMLTableRowElement>>(new Map())
  const lastScrolled = useRef<number | null>(null)
  useEffect(() => {
    if (selectedIndex == null) { lastScrolled.current = null; return }
    if (lastScrolled.current === selectedIndex) return
    lastScrolled.current = selectedIndex
    rowRefs.current.get(selectedIndex)?.scrollIntoView({ block: 'nearest' })
  }, [selectedIndex])

  if (bars.length === 0) {
    return <div className="empty-hint">No bars generated.</div>
  }
  const optKeys = OPT_KEYS.filter((k) => bars.some((b) => b.legs[k]?.fmt))
  // PRO rows carry a READY / HELD status; Classic rows never do, so Classic
  // gets no Status column and renders exactly as before.
  const showStatus = bars.some((b) => b.fab_status)
  const efCols = efKeys(bars)
  // expander | Mark | Size | Qty | Length | Type | Bend # = 7, then the leg
  // columns, the optional bend-chart columns, Notes, and Ref / Ask Ray when
  // those are wired up. Must stay exact or the detail panel leaves a gap.
  const colSpan = 7 + (showStatus ? 1 : 0) + LEG_KEYS.length + efCols.length + optKeys.length + 1
    + (onRefClick ? 1 : 0) + (onAskRay ? 1 : 0)
  const toggle = (i: number) => setExpanded((prev) => {
    const next = new Set(prev)
    if (!next.delete(i)) next.add(i)
    return next
  })
  return (
    <div className="table-wrap">
      <table className="barlist">
        <thead>
          <tr>
            <th className="col-expand" aria-label="Show bend detail" />
            <th className="col-mark">Mark</th>
            <th className="col-size">Size</th>
            <th className="col-qty">Qty</th>
            <th className="col-length">Length</th>
            {showStatus && <th className="col-status">Status</th>}
            <th>Type</th>
            <th className="col-bend">Bend #</th>
            {LEG_KEYS.map((k) => (
              <Fragment key={k}>
                {k === 'g' && efCols.map((e) => <th key={e}>{e.toUpperCase()}</th>)}
                <th>{k.toUpperCase()}</th>
              </Fragment>
            ))}
            {optKeys.map((k) => <th key={k}>{k.toUpperCase()}</th>)}
            <th className="col-notes">Notes</th>
            {onRefClick && <th className="col-ref">Ref</th>}
            {onAskRay && <th className="col-ask" aria-label="Ask Ray" />}
          </tr>
        </thead>
        <tbody>
          {bars.map((b, i) => (
            <Fragment key={i}>
            <tr
              ref={(el) => {
                if (el) rowRefs.current.set(i, el)
                else rowRefs.current.delete(i)
              }}
              className={`${b.review_flag ? 'row-review' : ''}${onRowClick || onRowSelect ? ' row-click' : ''}${selectedIndex === i ? ' row-selected' : ''}${expanded.has(i) ? ' row-expanded' : ''}`}
              // In PRO the row click already drives the evidence panel, so the
              // chevron is the only way to expand there. In classic nothing
              // else claims the click, so the whole row toggles the detail.
              onClick={() => {
                onRowSelect?.(i)
                if (onRowClick) onRowClick(i)
                else toggle(i)
              }}
              onMouseEnter={onRowHover ? () => onRowHover(i) : undefined}
              onMouseLeave={onRowHover ? () => onRowHover(null) : undefined}
              onFocus={onRowHover ? () => onRowHover(i) : undefined}
              onBlur={onRowHover ? () => onRowHover(null) : undefined}
            >
              <td className="col-expand">
                <button
                  type="button"
                  className="expand-btn"
                  aria-expanded={expanded.has(i)}
                  title={expanded.has(i) ? 'Hide bend detail' : 'Show bend detail'}
                  onClick={(e) => { e.stopPropagation(); toggle(i) }}
                >
                  <span className={expanded.has(i) ? 'chev is-open' : 'chev'} aria-hidden="true">›</span>
                </button>
              </td>
              <td className="mono col-mark">
                {/* Review state: a small dot, not a column. Unreviewed shows
                    nothing at all — the default state should be quiet. */}
                {reviewStatuses?.[i] === 'confirmed' && (
                  <span className="rv-dot is-confirmed" title="Confirmed by a reviewer">●</span>
                )}
                {reviewStatuses?.[i] === 'corrected' && (
                  <span className="rv-dot is-corrected" title="Changed from Vista’s generated value">●</span>
                )}
                {reviewStatuses?.[i] === 'revised' && (
                  <span className="rv-dot is-revised" title="Customer revision — differs from the drawing on purpose">●</span>
                )}
                {b.mark}
                {editedIndexes?.has(i) && (
                  <span className="pro-edited-mark" title="Edited — original extraction preserved underneath">*</span>
                )}
              </td>
              <td className="mono col-size">{b.size}</td>
              <td className="mono num col-qty">{b.qty}</td>
              <td className="mono col-length">
                {b.fab_status === 'held' && !b.length ? (
                  b.length_estimate ? (
                    <span className="len-estimate" title="Estimate from the engine, not for fabrication">
                      {b.length_estimate}
                      <span className="len-estimate-tag">estimate</span>
                    </span>
                  ) : <span className="len-none" title="No cut length yet">—</span>
                ) : b.length}
              </td>
              {showStatus && (
                <td className="col-status">
                  {b.fab_status === 'held' ? (
                    <>
                      <span className="fab-chip is-held">Held</span>
                      {b.hold_reason && (
                        <span className="hold-reason" title={b.hold_reason}>{b.hold_reason}</span>
                      )}
                    </>
                  ) : b.fab_status === 'ready' ? (
                    <span className="fab-chip is-ready">Ready</span>
                  ) : null}
                </td>
              )}
              <td className="col-shape">
                {b.shape_uri ? (
                  <img className="shape-img" src={b.shape_uri} alt={b.shape} title={b.shape} />
                ) : (
                  b.shape
                )}
              </td>
              <td className="mono col-bend">{b.bend_num || b.bend_type}</td>
              {LEG_KEYS.map((k) => (
                <Fragment key={k}>
                  {k === 'g' && efCols.map((e) => (
                    <td key={e} className="mono dim">{b.legs[e]?.fmt || ''}</td>
                  ))}
                  <td className="mono dim">{b.legs[k]?.fmt || ''}</td>
                </Fragment>
              ))}
              {optKeys.map((k) => (
                <td key={k} className="mono dim">{b.legs[k]?.fmt || ''}</td>
              ))}
              <td className="col-notes" title={b.notes || undefined}>{b.notes}</td>
              {onRefClick && (
                <td className="col-ref">
                  {b.ref ? (
                    <button
                      type="button"
                      className="ref-pill"
                      title={`${b.ref}: show every bar governed by it`}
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
            {expanded.has(i) && (
              <tr className="bend-detail-row">
                <td colSpan={colSpan}>
                  <BendDiagram bar={b} />
                </td>
              </tr>
            )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  )
}
