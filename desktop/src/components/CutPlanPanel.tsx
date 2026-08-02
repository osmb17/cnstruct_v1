import type { CutPlan } from '../types'

// The cut plan, as a shear operator works it: one block per bar size, one row
// per LOAD. A load is one trip to the machine — n stock bars stacked and cut
// together to a single shared pattern.

export default function CutPlanPanel({
  plan,
  onClose,
  onExport,
  exporting,
}: {
  plan: CutPlan
  onClose: () => void
  onExport: () => void
  exporting: boolean
}) {
  const anyUnknownCap = plan.sizes.some((s) => !s.known_capacity)

  return (
    <div className="cutplan">
      <div className="cutplan-head">
        <div>
          <h3 className="cutplan-title">Cut Plan</h3>
          <p className="cutplan-sub">
            {plan.total_bars} stock bar{plan.total_bars === 1 ? '' : 's'} @ {plan.stock_len}
            {' · '}{plan.total_loads} shear load{plan.total_loads === 1 ? '' : 's'}
            {' · '}{plan.scrap_weight_lb.toLocaleString()} lb waste
            {plan.remnant_weight_lb > 0 &&
              ` · ${plan.remnant_weight_lb.toLocaleString()} lb back to rack`}
            {plan.kerf_in > 0 && ` · ${plan.kerf_in}" kerf`}
          </p>
        </div>
        <div className="cutplan-actions">
          <button className="cutplan-btn" onClick={onExport} disabled={exporting}>
            {exporting ? 'Exporting…' : 'Download cut sheet'}
          </button>
          <button className="cutplan-close" onClick={onClose} aria-label="Close cut plan">×</button>
        </div>
      </div>

      {plan.sizes.map((s) => (
        <div key={s.size} className="cutplan-size" data-size={s.size}>
          <div className="cutplan-size-head">
            <span className="cutplan-size-name">{s.size}</span>
            <span className="cutplan-size-stat">
              {s.bars} bar{s.bars === 1 ? '' : 's'}
            </span>
            <span className="cutplan-size-stat">{s.pieces} pieces</span>
            {/* Percentage lives on each load's leftover, not up here. Waste and
                returnable remnant are separate numbers: charging a 46' leftover
                as waste overstates what the job costs in steel. */}
            <span className="cutplan-size-stat">{s.waste} waste</span>
            {s.remnant_in > 0 && (
              <span className="cutplan-size-stat">{s.remnant} back to rack</span>
            )}
            <span className="cutplan-size-stat cutplan-cap">
              {s.bundle_capacity} per bundle
              {!s.known_capacity && ' (unknown size)'}
            </span>
            {/* No "fewest possible" badge here: when a proven floor is reached
                the note under the plan already says so in words, and repeating
                it on every size is noise. `is_minimal` still drives that note. */}
          </div>

          <div className="cutplan-table-wrap">
          <table className="cutplan-table">
            <thead>
              <tr>
                <th>Load</th>
                <th>Stacked bars</th>
                <th>Cut sequence</th>
                <th className="num">Left each</th>
              </tr>
            </thead>
            <tbody>
              {s.loads.map((l) => (
                <tr key={l.seq} className={l.drop_in === 0 ? 'cutplan-nodrop' : undefined}>
                  <td className="cutplan-seq">{l.seq}</td>
                  <td className="cutplan-bars">
                    {l.bars}
                    {l.bars === s.bundle_capacity && <span className="cutplan-full" title="Full bundle"> ●</span>}
                  </td>
                  <td className="cutplan-cuts">
                    {/* Written as instructions, in the order the operator works.
                        One stroke cuts the whole stack, so the yield is cuts x
                        bars — a per-bar count reads as "1 piece" on a 4-bar load
                        that actually drops four. */}
                    <ol className="cutplan-steps">
                      {l.cut_items.map((c, i) => (
                        <li key={i}>
                          {/* Two unbreakable halves, so a narrow column can only
                              wrap BETWEEN them — never mid-phrase as "13 /
                              times". */}
                          <span className="cutplan-what">cut <b>{c.length}</b></span>{' '}
                          <span className="cutplan-yield">
                            {c.cuts > 1 && <>{c.cuts} times </>}
                            → {c.pieces} {c.pieces === 1 ? 'piece' : 'pieces'}
                          </span>
                        </li>
                      ))}
                    </ol>
                  </td>
                  <td className="num">
                    {l.drop}{' '}
                    <span className="cutplan-pct">
                      {l.is_remnant ? 'back to rack' : `waste (${l.drop_pct}%)`}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </div>
      ))}

      {anyUnknownCap && (
        <p className="cutplan-warn">
          A bar size in this list is not in the shear bundle table, so it is planned one bar
          at a time. Cutting is still correct; only the bundling is conservative.
        </p>
      )}

      {plan.notes.length > 0 && (
        <ul className="cutplan-notes">
          {plan.notes.map((n, i) => <li key={i}>{n.replace(/^•\s*/, '')}</li>)}
        </ul>
      )}
    </div>
  )
}
