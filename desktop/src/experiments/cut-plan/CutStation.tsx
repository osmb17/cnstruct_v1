import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { CutPlan } from '../../types'
import { buildStation, fmtFtIn, type Segment, type StationRun, type StationTag } from './model'
import './cutStation.css'

// EXPERIMENTAL cut station. A fabrication worksheet: every stock bar drawn to
// one shared scale, cut by cut, with the mark and the cut length on the block
// itself and the job totals in one strip above. Reads the same CutPlan object
// production renders (CutPlanPanel); decides nothing about cutting.
//
// Hierarchy, top to bottom: stock bars → cut sequence → marks and lengths →
// drop (waste hatched, remnant outlined) → utilization → everything else on
// tap. Sizes are stacked in the plan's order; runs in the engine's sequence.

interface Props {
  plan: CutPlan
  tags: StationTag[]
  jobLabel?: string
  onExport?: () => void
  exporting?: boolean
}

// Width, in px, a block needs before its label is drawn. Below `full` the
// block shows the length only; below `min` nothing, and the cut list beside
// the bar carries it. Never shrinks the type to make a label fit.
const LABEL_FULL_PX = 62
const LABEL_MIN_PX = 34

const segKey = (size: string, s: Segment) => `${size}|${s.lengthIn}`

export default function CutStation({ plan, tags, jobLabel, onExport, exporting }: Props) {
  const station = useMemo(() => buildStation(plan, tags), [plan, tags])
  const [selected, setSelected] = useState<string | null>(null)

  // One shared px scale: measure the bar column, every run uses it. A
  // callback ref so the observer follows the element if the tree re-renders
  // around it (a size section remounting must not leave the labels unsized).
  const [barPx, setBarPx] = useState(0)
  const ro = useRef<ResizeObserver | null>(null)
  const scaleRef = useCallback((el: HTMLDivElement | null) => {
    ro.current?.disconnect()
    ro.current = null
    if (!el) return
    const measure = () => setBarPx(el.clientWidth)
    measure()
    ro.current = new ResizeObserver(measure)
    ro.current.observe(el)
  }, [])
  useEffect(() => () => ro.current?.disconnect(), [])
  const pxPerIn = station.stockIn > 0 ? barPx / station.stockIn : 0

  const t = station.totals
  const wastePct = t.stockIn > 0 ? (t.wasteIn / t.stockIn) * 100 : 0
  const remnantPct = t.stockIn > 0 ? (t.remnantIn / t.stockIn) * 100 : 0

  // Every run and block the selected (size, length) is cut in, for the detail.
  const sel = useMemo(() => {
    if (!selected) return null
    const hits: { run: StationRun; seg: Segment }[] = []
    for (const run of station.runs) {
      for (const seg of run.segments) {
        if (seg.kind === 'cut' && segKey(run.size, seg) === selected) hits.push({ run, seg })
      }
    }
    if (!hits.length) return null
    const seg = hits[0].seg
    const size = hits[0].run.size
    const pieces = hits.reduce((n, h) => n + h.seg.count * h.run.bars, 0)
    return { size, seg, hits, pieces }
  }, [selected, station])

  return (
    <div className={'cutx' + (selected ? ' has-selection' : '')}>
      {/* ── Title block ─────────────────────────────────────────────── */}
      <header className="cutx-head">
        <div className="cutx-title">
          <span className="cutx-h">Cut plan</span>
          {jobLabel && <span className="cutx-job">{jobLabel}</span>}
        </div>
        <div className="cutx-setup">
          <span>{plan.stock_len} stock</span>
          <span>{plan.kerf_in > 0 ? `${plan.kerf_in}" kerf` : 'shear · no kerf'}</span>
          <span>remnant ≥ {fmtFtIn(plan.remnant_min_in)}</span>
          {onExport && (
            <button type="button" className="cutx-export" onClick={onExport} disabled={exporting}>
              {exporting ? 'Exporting…' : 'Cut sheet CSV'}
            </button>
          )}
        </div>
      </header>

      {/* ── Job strip ───────────────────────────────────────────────── */}
      <div className="cutx-strip" role="group" aria-label="Job totals">
        <Stat label="Stock" value={`${t.bars} bar${t.bars === 1 ? '' : 's'}`} sub={fmtFtIn(t.stockIn)} />
        <Stat label="Used" value={fmtFtIn(t.usedIn)} />
        <Stat label="Waste" value={fmtFtIn(t.wasteIn)} sub={`${wastePct.toFixed(1)}%`} tone="waste" />
        <Stat label="Back to rack" value={fmtFtIn(t.remnantIn)} sub={`${remnantPct.toFixed(1)}%`} />
        <Stat label="Utilization" value={`${(t.utilization * 100).toFixed(1)}%`} strong />
        <Stat label="Pieces" value={String(t.pieces)} />
        <Stat label="Runs" value={String(t.runs)} sub={`${t.strokes} strokes`} />
        <Stat label="Steel" value={`${Math.round(plan.total_weight_lb).toLocaleString()} lb`}
              sub={plan.scrap_weight_lb > 0 ? `${plan.scrap_weight_lb.toLocaleString()} lb scrap` : undefined} />
      </div>
      <div className="cutx-util" aria-hidden="true">
        <span className="cutx-util-used" style={{ width: `${t.utilization * 100}%` }} />
        <span className="cutx-util-remnant" style={{ width: `${remnantPct}%` }} />
        <span className="cutx-util-waste" style={{ width: `${wastePct}%` }} />
      </div>

      {/* ── Selection detail ────────────────────────────────────────── */}
      {sel && (
        <aside className="cutx-detail" aria-label="Selected cut">
          <div className="cutx-detail-main">
            <span className="cutx-detail-mk">
              {sel.seg.label ? `MK ${sel.seg.label}` : 'Unmarked cut'}
            </span>
            <span className="cutx-detail-len">{sel.seg.length}</span>
            <span className="cutx-detail-spec">
              {sel.size}
              <i /> {sel.pieces} pc in plan
              {sel.seg.marks.length > 0 && (
                <><i /> {sel.seg.marks.reduce((n, m) => n + (Number(m.qty) || 0), 0)} on tags</>
              )}
            </span>
          </div>
          <div className="cutx-detail-runs">
            {sel.hits.map(({ run, seg }) => (
              <span key={run.key} className="cutx-detail-run">
                {run.size} run {run.indexInSize + 1}: {seg.count} × {run.bars} bar{run.bars === 1 ? '' : 's'}
              </span>
            ))}
          </div>
          {sel.seg.marks.map((m) => m.bar && (
            <div key={m.mark} className="cutx-detail-bar">
              {m.bar.shape_uri && <img className="cutx-detail-shape" src={m.bar.shape_uri} alt={m.bar.shape} />}
              <span>{m.bar.shape}{(m.bar.bend_num || m.bar.bend_type) ? ` · bend ${m.bar.bend_num || m.bar.bend_type}` : ''}</span>
              {(['a', 'b', 'c', 'd', 'g'] as const).filter((k) => m.bar!.legs[k]?.fmt).map((k) => (
                <span key={k} className="cutx-detail-leg"><em>{k.toUpperCase()}</em> {m.bar!.legs[k].fmt}</span>
              ))}
              {m.bar.notes && <span className="cutx-detail-notes">{m.bar.notes}</span>}
            </div>
          ))}
          {sel.seg.marks.length > 1 && (
            <p className="cutx-detail-warn">
              {sel.seg.marks.length} tags share this size and length; the engine plans by length, so
              these pieces are interchangeable at the shear.
            </p>
          )}
          <button type="button" className="cutx-detail-close" onClick={() => setSelected(null)} aria-label="Clear selection">×</button>
        </aside>
      )}

      {/* ── Sizes and runs ──────────────────────────────────────────── */}
      <div className="cutx-body">
        {station.sizes.map((sz, si) => (
          <section key={sz.size.size} className="cutx-size">
            <div className="cutx-size-head">
              <span className="cutx-size-name">{sz.size.size}</span>
              <span className="cutx-size-meta">
                <b>{sz.size.bars}</b> bar{sz.size.bars === 1 ? '' : 's'}
                <i /> <b>{sz.size.pieces}</b> pieces
                <i /> <b>{sz.runs.length}</b> run{sz.runs.length === 1 ? '' : 's'}
                <i /> waste <b>{sz.size.waste}</b> ({sz.size.drop_pct}%)
                {sz.size.remnant_in > 0 && <><i /> rack <b>{sz.size.remnant}</b></>}
                {!sz.size.known_capacity && <><i /> <span className="cutx-note">bundle size unknown, planned singly</span></>}
              </span>
            </div>

            {/* Scale ruler, once per size, on the bar column. The first one
                is also the element every run's px scale is read from. */}
            <div className="cutx-run cutx-ruler-row" aria-hidden="true">
              <span className="cutx-gutter" />
              <div className="cutx-ruler" ref={si === 0 ? scaleRef : undefined}>
                {Array.from({ length: Math.floor(plan.stock_len_ft / 10) + 1 }, (_, i) => i * 10).map((ft) => (
                  <span key={ft} className="cutx-tick" style={{ left: `${(ft * 12 / station.stockIn) * 100}%` }}>
                    <em>{ft}′</em>
                  </span>
                ))}
              </div>
              <span className="cutx-side" />
            </div>

            {sz.runs.map((run) => (
              <RunRow
                key={run.key}
                run={run}
                stockIn={station.stockIn}
                pxPerIn={pxPerIn}
                selected={selected}
                onSelect={(k) => setSelected((cur) => (cur === k ? null : k))}
              />
            ))}
          </section>
        ))}
      </div>

    </div>
  )
}

function Stat({ label, value, sub, tone, strong }: {
  label: string; value: string; sub?: string; tone?: 'waste'; strong?: boolean
}) {
  return (
    <div className={'cutx-stat' + (tone ? ` is-${tone}` : '') + (strong ? ' is-strong' : '')}>
      <span className="cutx-stat-label">{label}</span>
      <span className="cutx-stat-value">{value}</span>
      {sub && <span className="cutx-stat-sub">{sub}</span>}
    </div>
  )
}

function RunRow({ run, stockIn, pxPerIn, selected, onSelect }: {
  run: StationRun
  stockIn: number
  pxPerIn: number
  selected: string | null
  onSelect: (key: string) => void
}) {
  return (
    <div className={'cutx-run' + (run.fullBundle ? ' is-full' : '')}>
      <div className="cutx-gutter">
        <span className="cutx-run-n">Run {run.indexInSize + 1}</span>
        <span className="cutx-run-bars" title={run.fullBundle ? 'Full bundle' : undefined}>
          ×{run.bars} bar{run.bars === 1 ? '' : 's'}{run.fullBundle ? ' ●' : ''}
        </span>
      </div>

      <div className="cutx-bar" role="img"
           aria-label={`${run.size} run ${run.indexInSize + 1}: ${run.load.cuts}${run.dropIn > 0 ? `, ${run.load.drop} ${run.isRemnant ? 'back to rack' : 'waste'}` : ''}`}>
        {run.segments.map((seg, i) => {
          const px = seg.spanIn * pxPerIn
          const w = `${(seg.spanIn / stockIn) * 100}%`
          if (seg.kind !== 'cut') {
            return (
              <div key={i} className={`cutx-seg is-${seg.kind}`} style={{ width: w }}
                   title={`${seg.length} ${seg.kind === 'remnant' ? 'back to rack' : 'waste'}`}>
                {px >= LABEL_MIN_PX && (
                  <span className="cutx-seg-drop">
                    {px >= LABEL_FULL_PX && <em>{seg.kind === 'remnant' ? 'RACK' : 'WASTE'}</em>}
                    {seg.length}
                  </span>
                )}
              </div>
            )
          }
          const key = segKey(run.size, seg)
          const isSel = selected === key
          return (
            <button key={i} type="button"
                    className={'cutx-seg is-cut' + (isSel ? ' is-selected' : '')}
                    style={{ width: w }}
                    onClick={() => onSelect(key)}
                    title={`${seg.label ? `MK ${seg.label} · ` : ''}${seg.count} × ${seg.length}`}>
              {/* One hairline per piece, so a block of six reads as six cuts. */}
              <span className="cutx-pieces" aria-hidden="true">
                {Array.from({ length: seg.count }, (_, p) => <i key={p} />)}
              </span>
              {px >= LABEL_MIN_PX && (
                <span className="cutx-seg-label">
                  {px >= LABEL_FULL_PX && (
                    <span className="cutx-seg-mk">
                      {seg.label || '—'}
                      {seg.count > 1 && <small> ×{seg.count}</small>}
                    </span>
                  )}
                  <span className="cutx-seg-len">{seg.length}</span>
                </span>
              )}
            </button>
          )
        })}
      </div>

      <div className="cutx-side">
        <span className="cutx-side-pcs"><b>{run.load.pieces}</b> pc</span>
        <span className="cutx-side-strokes">{run.load.strokes} strokes</span>
        {run.dropIn > 0
          ? <span className={'cutx-side-drop' + (run.isRemnant ? ' is-remnant' : ' is-waste')}>
              {run.load.drop} {run.isRemnant ? 'rack' : 'waste'}
            </span>
          : <span className="cutx-side-drop is-none">no drop</span>}
      </div>
    </div>
  )
}
