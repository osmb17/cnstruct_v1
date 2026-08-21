import { useMemo, useState } from 'react'
import type { CutPlan, CutPlanSize, CutLoad } from '../types'

// The cut plan as the shear operator works it, not as the optimiser reports it.
//
// One RUN is one trip to the machine: n stock bars stacked and cut together to
// a single shared pattern (the backend calls it a load). The screen is built so
// the operator can answer "what do I do next" without reading a table —
// what to load, what length to cut, how many strokes, what drops off the end.
// Every number here comes from the plan the backend already computed; nothing
// on this screen re-derives or invents cutting logic.

type RunKey = string
const runKey = (size: string, seq: number): RunKey => `${size}#${seq}`

// The operator's own sequence: every run of every size, in cutting order.
type Run = { size: CutPlanSize; load: CutLoad; key: RunKey; indexInSize: number }

function flattenRuns(plan: CutPlan): Run[] {
  return plan.sizes.flatMap((size) =>
    size.loads.map((load, i) => ({ size, load, key: runKey(size.size, load.seq), indexInSize: i })),
  )
}

// A run is a physical pattern down one bar: each stroke in order, then whatever
// is left. `cuts` is strokes per bar — one stroke parts the whole stack — so
// this is the pattern on a SINGLE bar, which is what the operator sets up.
type Seg = { label: string; in: number; drop?: boolean; remnant?: boolean }

function segments(load: CutLoad): Seg[] {
  const segs: Seg[] = []
  for (const c of load.cut_items) {
    for (let i = 0; i < c.cuts; i++) segs.push({ label: c.length, in: c.length_in })
  }
  if (load.drop_in > 0) {
    segs.push({ label: load.drop, in: load.drop_in, drop: true, remnant: load.is_remnant })
  }
  return segs
}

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
  const [done, setDone] = useState<Set<RunKey>>(() => new Set())
  // Started but not finished. Without it the big button would say "start run"
  // and then mark the run finished — the operator would be ticking off work
  // they are only about to begin.
  const [started, setStarted] = useState<Set<RunKey>>(() => new Set())
  const [detailsOpen, setDetailsOpen] = useState(false)

  const runs = useMemo(() => flattenRuns(plan), [plan])
  const anyUnknownCap = plan.sizes.some((s) => !s.known_capacity)

  // The next thing to do is simply the first run not yet marked complete. An
  // operator who works out of order can tick runs off in any order; the header
  // follows them rather than insisting on the optimiser's sequence.
  const current = runs.find((r) => !done.has(r.key)) ?? null
  const piecesDone = runs.reduce((n, r) => (done.has(r.key) ? n + r.load.pieces : n), 0)
  const piecesTotal = runs.reduce((n, r) => n + r.load.pieces, 0)
  const pct = piecesTotal > 0 ? Math.round((piecesDone / piecesTotal) * 100) : 0

  function toggle(key: RunKey) {
    setDone((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  function start(key: RunKey) {
    setStarted((prev) => new Set(prev).add(key))
  }

  return (
    <div className="cutplan">
      <div className="cutplan-head">
        <div>
          <h3 className="cutplan-title">Cut Plan</h3>
          <p className="cutplan-sub">
            {piecesDone} / {piecesTotal} piece{piecesTotal === 1 ? '' : 's'} cut
            {' · '}{runs.length} run{runs.length === 1 ? '' : 's'}
          </p>
        </div>
        <div className="cutplan-actions">
          <button className="cutplan-btn" onClick={onExport} disabled={exporting}>
            {exporting ? 'Exporting…' : 'Download cut sheet'}
          </button>
          <button className="cutplan-close" onClick={onClose} aria-label="Close cut plan">×</button>
        </div>
      </div>

      <div className="cutplan-progress" role="img" aria-label={`${pct}% of pieces cut`}>
        <div className="cutplan-progress-fill" style={{ width: `${pct}%` }} />
      </div>

      {/* NEXT ACTION. The one thing the operator has to be able to read across
          the shop: size, how many bars to load, the length, the stroke count. */}
      {current ? (
        <NextAction
          plan={plan}
          run={current}
          running={started.has(current.key)}
          onStart={() => start(current.key)}
          onFinish={() => toggle(current.key)}
        />
      ) : (
        <div className="cutplan-next is-done">
          <span className="cutplan-next-flag">✓ Job complete</span>
          <span className="cutplan-next-line">
            {piecesTotal} pieces cut · {plan.total_bars} stock bars used
          </span>
        </div>
      )}

      {plan.sizes.map((s) => {
        const sizeRuns = runs.filter((r) => r.size.size === s.size)
        const sizeDone = sizeRuns.filter((r) => done.has(r.key)).length
        return (
          <section key={s.size} className="cutplan-size" data-size={s.size}>
            <div className="cutplan-size-head">
              <span className="cutplan-size-name">{s.size} REBAR</span>
              <span className="cutplan-size-stat">
                {s.bars} stock bar{s.bars === 1 ? '' : 's'}
              </span>
              <span className="cutplan-size-stat">{s.pieces} pieces</span>
              <span className="cutplan-size-stat cutplan-size-runs">
                {sizeDone} / {sizeRuns.length} run{sizeRuns.length === 1 ? '' : 's'} complete
              </span>
            </div>

            <div className="cutplan-runs">
              {sizeRuns.map((r) => (
                <RunCard
                  key={r.key}
                  plan={plan}
                  run={r}
                  n={r.indexInSize + 1}
                  of={sizeRuns.length}
                  complete={done.has(r.key)}
                  running={started.has(r.key) && !done.has(r.key)}
                  isCurrent={current?.key === r.key}
                  onToggle={() => toggle(r.key)}
                />
              ))}
            </div>
          </section>
        )
      })}

      {/* Optimisation lives below the work, collapsed. It is what the estimator
          and the yard need; it is not what the operator needs mid-cut. */}
      <div className="cutplan-details">
        <button
          className="cutplan-details-toggle"
          onClick={() => setDetailsOpen((o) => !o)}
          aria-expanded={detailsOpen}
        >
          Job details
          <span className={`cutplan-details-chev${detailsOpen ? ' is-open' : ''}`} aria-hidden>▾</span>
        </button>
        <p className="cutplan-details-now">
          {plan.total_bars} stock bar{plan.total_bars === 1 ? '' : 's'} @ {plan.stock_len}
          {' · '}{plan.total_loads} run{plan.total_loads === 1 ? '' : 's'}
          {' · '}{plan.scrap_weight_lb.toLocaleString()} lb waste
          {plan.remnant_weight_lb > 0 &&
            ` · ${plan.remnant_weight_lb.toLocaleString()} lb back to rack`}
          {plan.kerf_in > 0 && ` · ${plan.kerf_in}" kerf`}
        </p>

        {detailsOpen && (
          <div className="cutplan-details-body">
            <table className="cutplan-opt">
              <thead>
                <tr>
                  <th>Size</th>
                  <th className="num">Bars</th>
                  <th className="num">Pieces</th>
                  <th className="num">Waste</th>
                  <th className="num">Back to rack</th>
                  <th className="num">Per bundle</th>
                </tr>
              </thead>
              <tbody>
                {plan.sizes.map((s) => (
                  <tr key={s.size}>
                    <td>{s.size}</td>
                    <td className="num">{s.bars}</td>
                    <td className="num">{s.pieces}</td>
                    <td className="num">{s.waste} ({s.drop_pct}%)</td>
                    <td className="num">{s.remnant_in > 0 ? s.remnant : '—'}</td>
                    <td className="num">
                      {s.bundle_capacity}
                      {!s.known_capacity && ' *'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {anyUnknownCap && (
              <p className="cutplan-warn">
                * A bar size in this list is not in the shear bundle table, so it is planned one
                bar at a time. Cutting is still correct; only the bundling is conservative.
              </p>
            )}

            {plan.notes.length > 0 && (
              <ul className="cutplan-notes">
                {plan.notes.map((n, i) => <li key={i}>{n.replace(/^•\s*/, '')}</li>)}
              </ul>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

// ── Next action ────────────────────────────────────────────────────────────
// Deliberately the largest thing on the screen. Steps read LOAD → CUT → REPEAT
// → OUTPUT → REMAINDER, which is the order the hands do them in.

function NextAction({
  plan,
  run,
  running,
  onStart,
  onFinish,
}: {
  plan: CutPlan
  run: Run
  running: boolean
  onStart: () => void
  onFinish: () => void
}) {
  const { size, load } = run
  const items = load.cut_items
  const single = items.length === 1

  return (
    <div className="cutplan-next">
      <div className="cutplan-next-head">
        <span className="cutplan-next-size">{size.size} REBAR</span>
        <span className="cutplan-next-run">
          {running && <span className="cutplan-next-live">● Cutting · </span>}
          Run {run.indexInSize + 1} / {size.loads.length}
        </span>
      </div>

      <div className="cutplan-next-steps">
        <Step label="Load" value={`${load.bars} × ${plan.stock_len}`} big />
        {single ? (
          <>
            <Step label="Cut" value={items[0].length} big mono />
            <Step
              label="Repeat"
              value={`${items[0].cuts} cut${items[0].cuts === 1 ? '' : 's'} per bar`}
            />
          </>
        ) : (
          <Step label="Cut" value={`${load.pieces_per_bar} cuts per bar`} big />
        )}
        <Step label="Output" value={`${load.pieces} pieces`} big />
        <Step
          label="Remainder"
          value={load.drop_in > 0 ? load.drop : 'none'}
          note={load.drop_in > 0 ? (load.is_remnant ? 'back to rack' : 'waste') : undefined}
          mono={load.drop_in > 0}
        />
      </div>

      <StockBar plan={plan} load={load} />

      {running ? (
        <button className="cutplan-start is-finish" onClick={onFinish}>Run complete</button>
      ) : (
        <button className="cutplan-start" onClick={onStart}>Start run</button>
      )}
    </div>
  )
}

function Step({
  label,
  value,
  note,
  big,
  mono,
}: {
  label: string
  value: string
  note?: string
  big?: boolean
  mono?: boolean
}) {
  return (
    <div className="cutplan-step">
      <span className="cutplan-step-label">{label}</span>
      <span className={`cutplan-step-value${big ? ' is-big' : ''}${mono ? ' is-mono' : ''}`}>
        {value}
      </span>
      {note && <span className="cutplan-step-note">{note}</span>}
    </div>
  )
}

// ── Stock bar ──────────────────────────────────────────────────────────────
// One 60' bar, drawn to scale, cut by cut. It carries what a list of lengths
// cannot: how much bar is left, and where. Widths are proportional, so a plan
// with five different lengths reads as the physical bar it is.

function StockBar({ plan, load, compact }: { plan: CutPlan; load: CutLoad; compact?: boolean }) {
  const total = plan.stock_len_ft * 12
  const segs = segments(load)
  if (total <= 0 || !segs.length) return null

  return (
    <div className={'cutplan-stock' + (compact ? ' is-compact' : '')}>
      <div className="cutplan-stock-cap">{plan.stock_len} stock bar · pattern on each bar</div>
      <div className="cutplan-stock-bar">
        {segs.map((s, i) => {
          // A segment carries its own length when there is room for it. When
          // there is not — a 3'-4" piece is 5.5% of a 60' bar — the legend
          // under the bar names every block instead, so no grey block is ever
          // left for the operator to guess at. In a run card the bar runs
          // compact — shape only — because the list beside it already names
          // every length in words.
          const pct = (s.in / total) * 100
          return (
            <div
              key={i}
              className={
                'cutplan-seg' +
                (s.drop ? (s.remnant ? ' is-remnant' : ' is-waste') : '')
              }
              style={{ width: `${pct}%` }}
              title={s.drop ? `${s.label} ${s.remnant ? 'back to rack' : 'waste'}` : `Cut ${i + 1}: ${s.label}`}
            >
              {!compact && pct >= 9 && <span className="cutplan-seg-len">{s.label}</span>}
              {!compact && pct >= 11 && (
                <span className="cutplan-seg-n">
                  {s.drop ? (s.remnant ? 'RACK' : 'SCRAP') : `CUT ${i + 1}`}
                </span>
              )}
            </div>
          )
        })}
      </div>
      {!compact && <StockLegend load={load} />}
    </div>
  )
}

// Names every block on the bar, left to right, whether or not the block itself
// was wide enough to hold its length. Grouped the way the cuts are grouped, so
// it reads as the same pattern the bar draws.
function StockLegend({ load }: { load: CutLoad }) {
  return (
    <p className="cutplan-legend">
      {load.cut_items.map((c, i) => (
        <span key={i} className="cutplan-legend-item">
          <b>{c.length}</b> × {c.cuts}
        </span>
      ))}
      {load.drop_in > 0 && (
        <span className="cutplan-legend-item is-drop">
          <b>{load.drop}</b> {load.is_remnant ? 'back to rack' : 'waste'}
        </span>
      )}
    </p>
  )
}

// ── Run card ───────────────────────────────────────────────────────────────

function RunCard({
  plan,
  run,
  n,
  of,
  complete,
  running,
  isCurrent,
  onToggle,
}: {
  plan: CutPlan
  run: Run
  n: number
  of: number
  complete: boolean
  running: boolean
  isCurrent: boolean
  onToggle: () => void
}) {
  const { size, load } = run
  const items = load.cut_items

  return (
    <div
      className={
        'cutplan-run' +
        (complete ? ' is-complete' : '') +
        (isCurrent ? ' is-current' : '') +
        (running ? ' is-running' : '')
      }
    >
      <div className="cutplan-run-head">
        <span className="cutplan-run-n">
          {complete && <span className="cutplan-run-tick" aria-hidden>✓ </span>}
          Run {n} <span className="cutplan-run-of">of {of}</span>
          {running && <span className="cutplan-run-live"> ● cutting</span>}
        </span>
        <span className="cutplan-run-bars">
          {load.bars} bar{load.bars === 1 ? '' : 's'}
          {load.bars === size.bundle_capacity && (
            <span className="cutplan-full" title="Full bundle"> ●</span>
          )}
        </span>
      </div>

      <div className="cutplan-run-body">
        <div className="cutplan-run-line">
          <span className="cutplan-run-label">Load</span>
          <span className="cutplan-run-value">{load.bars} × {plan.stock_len}</span>
        </div>
        <div className="cutplan-run-line">
          <span className="cutplan-run-label">Cut</span>
          <span className="cutplan-run-value">
            <ol className="cutplan-cutlist">
              {items.map((c, i) => (
                <li key={i}>
                  <b>{c.length}</b>
                  {c.cuts > 1 && <span className="cutplan-times"> × {c.cuts}</span>}
                </li>
              ))}
            </ol>
          </span>
        </div>
        <div className="cutplan-run-line">
          <span className="cutplan-run-label">Output</span>
          <span className="cutplan-run-value">{load.pieces} pieces</span>
        </div>
        <div className="cutplan-run-line">
          <span className="cutplan-run-label">Remainder</span>
          <span className="cutplan-run-value">
            {load.drop_in > 0 ? (
              <>
                {load.drop}{' '}
                <span className="cutplan-pct">
                  {load.is_remnant ? 'back to rack' : `waste (${load.drop_pct}%)`}
                </span>
              </>
            ) : (
              <>none <span className="cutplan-pct">nothing left over</span></>
            )}
          </span>
        </div>
      </div>

      <StockBar plan={plan} load={load} compact />

      <button className="cutplan-run-btn" onClick={onToggle}>
        {complete ? 'Undo complete' : 'Mark run complete'}
      </button>
    </div>
  )
}
