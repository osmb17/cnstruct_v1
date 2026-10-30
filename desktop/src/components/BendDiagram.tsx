import { useEffect, useState } from 'react'
import { bendFigureUrl, fetchBendShapes } from '../api'
import type { BendSegment, BendShapes } from '../api'
import { LEG_LETTERS } from './legLetters'
import BendOutline from './BendOutline'
import type { Bar } from '../types'

// Large bend detail for one bar: the shape drawn big, with each leg's Caltrans
// dimension letter and that bar's actual value beside it (A = 6'-8").
//
// Geometry comes from the server once per session (web/shapes.py) and is drawn
// here as SVG, so it stays crisp at any size and opening a row costs no fetch.
// Shapes whose drawing has not been reconciled with the bar-bend chart come
// back with lettered=false and render unlabelled — a letter on the wrong leg is
// worse than no letter.

const SCALE = 3.2          // 92x54 canvas -> ~294x173 drawing
// Room for labels outside the shape. Wider than it is tall: side labels sit
// beside a vertical leg and read "A = 1'-0"", far wider than the ones above
// and below the horizontal legs.
const PAD_X = 104
const PAD_Y = 40

// Cached across every expanded row so remounting never refetches.
let cached: BendShapes | null = null

function midpoint(seg: BendSegment): [number, number] {
  const p = seg.pts
  if (seg.kind === 'line') return [(p[0] + p[2]) / 2, (p[1] + p[3]) / 2]
  if (seg.kind === 'quad') return [p[2], p[3]]
  if (seg.kind === 'arc') {
    const [cx, cy, r, a0, a1] = p
    const a = ((a0 + a1) / 2) * (Math.PI / 180)
    return [cx + r * Math.cos(a), cy + r * Math.sin(a)]
  }
  return [p[0], p[1] - p[2]]        // circle: top of the ring
}

function pathFor(seg: BendSegment): string {
  const p = seg.pts
  switch (seg.kind) {
    case 'line':
      return `M ${p[0]} ${p[1]} L ${p[2]} ${p[3]}`
    case 'quad':
      return `M ${p[0]} ${p[1]} Q ${p[2]} ${p[3]} ${p[4]} ${p[5]}`
    case 'arc': {
      const [cx, cy, r, a0, a1] = p
      const rad = (d: number) => d * (Math.PI / 180)
      const sx = cx + r * Math.cos(rad(a0)); const sy = cy + r * Math.sin(rad(a0))
      const ex = cx + r * Math.cos(rad(a1)); const ey = cy + r * Math.sin(rad(a1))
      const large = Math.abs(a1 - a0) > 180 ? 1 : 0
      return `M ${sx} ${sy} A ${r} ${r} 0 ${large} 1 ${ex} ${ey}`
    }
    case 'circle': {
      const [cx, cy, r] = p
      return `M ${cx - r} ${cy} a ${r} ${r} 0 1 0 ${r * 2} 0 a ${r} ${r} 0 1 0 ${-r * 2} 0`
    }
  }
}

export default function BendDiagram({ bar }: { bar: Bar }) {
  const [geo, setGeo] = useState<BendShapes | null>(cached)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (cached) return
    let live = true
    fetchBendShapes()
      .then((g) => { cached = g; if (live) setGeo(g) })
      .catch(() => { if (live) setFailed(true) })
    return () => { live = false }
  }, [])

  if (failed) return <div className="bend-detail-msg">Bend geometry unavailable.</div>
  if (!geo) return <div className="bend-detail-msg">Loading bend detail…</div>

  const { w, h } = geo.canvas
  const cx = w / 2
  const cy = h / 2
  const legFor = (letter: string) =>
    bar.legs[letter.toLowerCase() as keyof typeof bar.legs]?.fmt || ''

  // What this bend type is, and whether the bar respects its dimension set.
  const typeNum = bar.bend_num || bar.bend_type || ''
  // Optional chaining, not geo.bend_types[n]: during a rolling deploy the app
  // can be new while the API still serves the older payload with no
  // bend_types, and an unguarded index there takes the whole barlist down.
  const bt = geo.bend_types?.[typeNum]
  // Trim the trailing "(A, B, G)" (the dims are listed separately) and any long
  // per-leg explanation after the em dash, so the header stays one line.
  const typeName = bt
    ? bt.desc.split(' — ')[0].replace(/\s*\([^)]*\)\s*$/, '').trim()
    : ''
  const filled = LEG_LETTERS.filter((L) => legFor(L))
  // Letters this bar populates that its own bend type does not define. Always a
  // data error — the dimension will not mean what a fabricator reads it as.
  const stray = bt ? filled.filter((L) => !bt.dims.includes(L)) : []

  // Prefer the ready-made chart figure for this bend type. It carries its
  // dimension letters from the chart itself, so it is correct for every type
  // we have a file for, where our own drawing is only correct for the handful
  // reconciled leg by leg. The figure is generic, so the bar's actual values
  // go in a list beside it rather than on the drawing.
  // First choice: draw this bar to its own proportions with every value on the
  // correct side. Only shapes with a checked leg order have a path, and it is
  // the only option that shows THIS bar rather than a picture of its type.
  // Shape first, then bend type: a shape can mean different geometry under
  // different types (C is a hooked straight bar under type 1, a hairpin under
  // type 11), so the type-keyed path is the tie-breaker. Types listed in
  // type_path_first (17) win outright: their rows keep shape U/L, whose paths
  // are lettered A/B/G, but the values sit under B/C/D.
  const typeFirst = !!typeNum && (geo.type_path_first?.includes(typeNum) ?? false)
  const path = (typeFirst ? geo.paths?.[typeNum] : undefined)
    ?? geo.paths?.[bar.shape] ?? (typeNum ? geo.paths?.[typeNum] : undefined)

  const hasFigure = !!typeNum && (geo.figures?.includes(typeNum) ?? false)
  const shape = geo.shapes[bar.shape]
  // Letter types (S6, T14, T1 …) have no Type<N>.png, but most do have their own
  // uploaded artwork already driving the Type column, and it is a better
  // picture of the bar than our unlettered geometry. It arrives on the bar, so
  // showing it costs nothing extra.
  const useShapeArt = !hasFigure && !shape?.lettered && !!bar.shape_uri

  if (!hasFigure && !useShapeArt && !shape) {
    return <div className="bend-detail-msg">No bend drawing for shape “{bar.shape}”.</div>
  }

  const typeHead = bt && (
    <div className="bend-type-head">
      <span className="bend-type-num">BEND TYPE {typeNum}</span>
      {typeName && <span className="bend-type-name">{typeName}</span>}
      <span className="bend-type-dims">defines {bt.dims.join(', ')}</span>
      {stray.length > 0 && (
        <span className="bend-type-stray">
          this bar also fills {stray.join(', ')}, which type {typeNum} does not define
        </span>
      )}
    </div>
  )

  // Best of all: the drawn figure for this bend type, with its letters already
  // in the artwork, and this bar's values printed beside the matching letter.
  // The letters are right because they were drawn in, not inferred by us.
  // A figure can be keyed by bend type ("11") or, for shapes with no numeric
  // type, by shape name ("S6"). The shape-keyed one wins: it was drawn for
  // this exact bar, where the type figure is generic to the family.
  const shapeFigure = geo.figures?.includes(bar.shape) ? bar.shape : ''
  // A custom detail (bend type 0) is artwork drawn for this exact bar, with no
  // chart entry behind it, so it beats the vector the same way shape artwork
  // does. Without this the dowel fell through to the generic leg path.
  const typeFigureWins = !!typeNum && (geo.figure_wins?.includes(typeNum) ?? false)
  const figKey = shapeFigure || typeNum
  const anchors = figKey ? geo.anchors?.[figKey] : undefined
  const hasKeyedFigure = !!figKey && (geo.figures?.includes(figKey) ?? false)

  // A shape's own leg path beats a bend-type figure. The figure is generic to
  // the type and can be the wrong picture outright: ring bars are typed bend
  // 10, but the type 10 figure is a D-shape half-circle hoop. Artwork drawn
  // for this exact shape still wins over both.
  // The drawn vector wins over a bend-type figure. A figure is one fixed
  // picture of the whole type, so a value pinned to it sits wherever the letter
  // happens to be rather than on this bar's leg; the vector draws THIS bar to
  // its own proportions with each value on its own leg. Artwork drawn for the
  // exact shape (S6, T14) still wins over both.
  if (path && !shapeFigure && !typeFigureWins) {
    return (
      <div className="bend-detail">
        {typeHead}
        <BendOutline path={path} bar={bar} />
      </div>
    )
  }

  if (hasKeyedFigure && anchors) {
    const placed = filled.filter((L) => anchors[L])
    // Bare artwork needs the letter too; lettered artwork already has it.
    const lettersDrawn = geo.figure_letters_drawn?.includes(figKey) ?? true
    return (
      <div className="bend-detail">
        {typeHead}
        <div className="bend-figure-plot">
          <img
            className="bend-figure"
            src={bendFigureUrl(figKey, geo.figure_versions?.[figKey])}
            alt={`Bend detail for ${bar.mark || bar.shape} with its dimensions`}
          />
          {placed.map((L) => {
            const [fx, fy] = anchors[L]
            return (
              <span key={L} className="bend-figure-value"
                    style={{ left: `${fx * 100}%`, top: `${fy * 100}%` }}>
                {lettersDrawn ? legFor(L) : `${L} ${legFor(L)}`}
              </span>
            )
          })}
        </div>
      </div>
    )
  }

  if (hasFigure || useShapeArt) {
    return (
      <div className="bend-detail">
        {typeHead}
        <div className="bend-figure-row">
          {/* No loading="lazy": the panel only mounts when a row is expanded,
              so the request is already deferred, and an unloaded image here has
              zero height, which can stop the lazy observer ever firing. */}
          <img
            className="bend-figure"
            src={hasFigure ? bendFigureUrl(typeNum, geo.figure_versions?.[typeNum]) : bar.shape_uri}
            alt={hasFigure
              ? `Bar bend chart figure for bend type ${typeNum}`
              : `Shape drawing for a ${bar.shape} bar`}
          />
          {filled.length > 0 && (
            <dl className="bend-values">
              {filled.map((L) => (
                <div key={L} className="bend-value">
                  <dt>{L}</dt>
                  <dd>{legFor(L)}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>
      </div>
    )
  }

  return (
    <div className="bend-detail">
      {bt && (
        <div className="bend-type-head">
          <span className="bend-type-num">BEND TYPE {typeNum}</span>
          {typeName && <span className="bend-type-name">{typeName}</span>}
          <span className="bend-type-dims">
            defines {bt.dims.join(', ')}
          </span>
          {stray.length > 0 && (
            <span className="bend-type-stray">
              this bar also fills {stray.join(', ')}, which type {typeNum} does
              not define
            </span>
          )}
        </div>
      )}
      <svg
        className="bend-detail-svg"
        viewBox={`${-PAD_X} ${-PAD_Y} ${w * SCALE + PAD_X * 2} ${h * SCALE + PAD_Y * 2}`}
        role="img"
        aria-label={`Bend detail for ${bar.mark || bar.shape}`}
      >
        <g transform={`scale(${SCALE})`} fill="none"
           stroke="currentColor" strokeWidth={2.4 / SCALE}
           strokeLinecap="round" strokeLinejoin="round">
          {shape.segments.map((s, i) => <path key={i} d={pathFor(s)} />)}
        </g>
        {shape.lettered && shape.segments.map((s, i) => {
          if (!s.letter) return null
          const [mx, my] = midpoint(s)
          // Push the label off the leg, away from the shape's centre. A leg
          // that runs vertically gets pushed sideways and anchored on its
          // inner edge, so a wide label like "A = 1'-0"" never crosses the bar.
          const p = s.pts
          const vertical = s.kind === 'line' && Math.abs(p[2] - p[0]) < Math.abs(p[3] - p[1])
          const dx = mx - cx
          const dy = my - cy
          const gap = 14
          let x = mx * SCALE
          let y = my * SCALE
          let anchor: 'start' | 'middle' | 'end' = 'middle'
          if (vertical) {
            const right = dx >= 0
            x += right ? gap : -gap
            anchor = right ? 'start' : 'end'
          } else {
            y += dy >= 0 ? gap + 8 : -(gap + 8)
          }
          const value = legFor(s.letter)
          return (
            <text key={`l${i}`} x={x} y={y} className="bend-detail-label"
                  textAnchor={anchor} dominantBaseline="middle">
              {value ? `${s.letter} = ${value}` : s.letter}
            </text>
          )
        })}
      </svg>
      {!shape.lettered && (
        <p className="bend-detail-note">
          Dimension letters for this shape are not confirmed against the bar
          bend chart yet, so the legs are shown unlabelled. The A–G values are
          in the table row above.
        </p>
      )}
    </div>
  )
}
