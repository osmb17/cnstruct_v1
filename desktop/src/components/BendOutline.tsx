import type { BendLeg } from '../api'
import type { Bar } from '../types'

// A bar drawn to its own proportions, with each leg's dimension letter and
// value on the correct side. This is the shop-drawing form: Dane's barlists
// print the same thing (his mk 502 hoop reads 1-5 across the top, 0-6.5 down
// the left, 1-5 along the bottom, 0-5.5 up the right), because a fixed picture
// cannot carry a particular bar's numbers.
//
// The shape arrives from the server as an ordered leg walk (which letter each
// leg carries, which way it runs). Walking it here with this bar's values is
// what makes the drawing specific to the bar.

// True proportion, with a floor. Legs are drawn at their real ratio to the
// longest one, so a bar with 18" feet and 5" legs looks like that bar and not
// like some other one. The only adjustment is a minimum length, so a 7" tail on
// a 17' bar stays visible instead of collapsing to a dot.
//
// An earlier version stretched the shortest leg to a minimum and the longest to
// the maximum regardless of their real ratio, which exaggerated badly whenever
// a bar had only two distinct leg lengths: the standee's 18" feet came out
// seven times its 5" legs instead of the true three and a half.
const LONG_PX = 250
const MIN_PX = 30

const LABEL_GAP = 15       // distance from the bar to its label
// Margin for the labels. Far wider than tall: a side label reads the whole way
// out, "C 0'-6 1/2"", where a top or bottom one only needs a line of height.
// Sized from the longest label actually on this bar rather than a guess, so a
// bar with fractions does not clip where a round one fits.
const CHAR_PX = 12         // width of one monospace glyph at the label size
const PAD_Y = 62

interface Pt { x: number; y: number }

export interface OutlineLeg {
  letter: string
  value: string
  from: Pt
  to: Pt
  inset?: boolean
  // Straight bar: the run is the whole bar, labelled with its length alone.
  bare?: boolean
}

// Walk the leg path with this bar's values. Exported so a test can check the
// geometry without rendering.
export function buildOutline(
  path: BendLeg[],
  bar: Bar,
): { legs: OutlineLeg[]; minX: number; minY: number; maxX: number; maxY: number } | null {
  const raw = path.map((leg) => {
    if (leg.use_length) return bar.length_in ?? 0
    return bar.legs[leg.letter.toLowerCase() as keyof typeof bar.legs]?.in ?? 0
  })
  const present = raw.filter((v) => v > 0)
  if (!present.length) return null

  const longest = Math.max(...present)
  const drawLen = (v: number) => {
    if (v <= 0) return 0
    return Math.max(MIN_PX, (v / longest) * LONG_PX)
  }

  const legs: OutlineLeg[] = []
  let x = 0
  let y = 0
  let minX = 0; let minY = 0; let maxX = 0; let maxY = 0
  path.forEach((leg, i) => {
    const inches = raw[i]
    if (inches <= 0) return
    const len = drawLen(inches)
    const from = { x, y }
    const to = { x: x + leg.dx * len, y: y + leg.dy * len }
    const value = leg.use_length
      ? bar.length
      : bar.legs[leg.letter.toLowerCase() as keyof typeof bar.legs]?.fmt || ''
    legs.push({ letter: leg.letter, value, from, to, inset: leg.inset,
                bare: leg.use_length })
    // A lap runs back alongside the bar; it does not advance the walk.
    if (!leg.inset) { x = to.x; y = to.y }
    for (const p of [from, to]) {
      minX = Math.min(minX, p.x); maxX = Math.max(maxX, p.x)
      minY = Math.min(minY, p.y); maxY = Math.max(maxY, p.y)
    }
  })
  if (!legs.length) return null
  return { legs, minX, minY, maxX, maxY }
}

// A ring: O is the diameter, printed across the middle on its own dimension
// line, and K the lap, bracketed alongside. A ring has no legs to walk, so it
// gets its own drawing rather than being forced through the leg path.
function RingOutline({ path, bar }: { path: BendLeg[]; bar: Bar }) {
  const valueOf = (letter: string) =>
    bar.legs[letter.toLowerCase() as keyof typeof bar.legs]?.fmt || ''
  const dia = path.find((l) => l.kind === 'diameter')
  const side = path.find((l) => l.kind === 'side')
  const diaVal = dia ? valueOf(dia.letter) : ''
  const sideVal = side ? valueOf(side.letter) : ''

  const R = 108
  const cx = 0
  const cy = 0
  const tick = 9
  const padR = sideVal ? 190 : 60

  return (
    <svg
      className="bend-outline"
      viewBox={`${-R - 60} ${-R - 46} ${R * 2 + 60 + padR} ${R * 2 + 92}`}
      role="img"
      aria-label={`Ring detail for ${bar.mark || bar.shape}`}
    >
      <g fill="none" stroke="currentColor" strokeLinecap="round">
        <circle cx={cx} cy={cy} r={R} strokeWidth={5} />
        {/* Diameter line with end ticks, drawn on the ring's centreline. */}
        {diaVal && (
          <>
            <line x1={-R} y1={cy} x2={R} y2={cy} strokeWidth={2} />
            <line x1={-R} y1={cy - tick} x2={-R} y2={cy + tick} strokeWidth={2} />
            <line x1={R} y1={cy - tick} x2={R} y2={cy + tick} strokeWidth={2} />
          </>
        )}
        {/* Lap bracket, standing off to the right of the ring. */}
        {sideVal && (
          <>
            <line x1={R + 34} y1={-R * 0.5} x2={R + 34} y2={R * 0.5} strokeWidth={2} />
            <line x1={R + 34 - tick} y1={-R * 0.5} x2={R + 34 + tick} y2={-R * 0.5} strokeWidth={2} />
            <line x1={R + 34 - tick} y1={R * 0.5} x2={R + 34 + tick} y2={R * 0.5} strokeWidth={2} />
          </>
        )}
      </g>
      {diaVal && (
        <text x={cx} y={cy - 12} className="bend-outline-label" textAnchor="middle">
          <tspan className="bend-outline-letter">{dia!.letter}</tspan>
          <tspan dx="7">{diaVal}</tspan>
        </text>
      )}
      {sideVal && (
        <text x={R + 50} y={cy} className="bend-outline-label"
              textAnchor="start" dominantBaseline="middle">
          <tspan className="bend-outline-letter">{side!.letter}</tspan>
          <tspan dx="7">{sideVal}</tspan>
        </text>
      )}
    </svg>
  )
}

export default function BendOutline({ path, bar }: { path: BendLeg[]; bar: Bar }) {
  if (path.some((l) => l.kind === 'diameter')) {
    return <RingOutline path={path} bar={bar} />
  }
  const built = buildOutline(path, bar)
  if (!built) return null
  const { legs, minX, minY, maxX, maxY } = built

  // Centre of mass of the legs, not of the bounding box. On an asymmetric bar
  // the box centre sits wherever the longest leg reaches: the standee's two
  // parallel feet drag it right, putting BOTH verticals to its left, so both
  // their labels got pushed the same way and collided. Averaging the leg
  // midpoints keeps the centre inside the bar, so opposite legs label opposite.
  const cx = legs.reduce((t, l) => t + (l.from.x + l.to.x) / 2, 0) / legs.length
  const cy = legs.reduce((t, l) => t + (l.from.y + l.to.y) / 2, 0) / legs.length

  // Widest label on this bar, so the side ones never clip.
  const widest = Math.max(
    ...legs.map((l) => `${l.letter} ${l.value}`.length),
    6,
  )
  const padX = LABEL_GAP + widest * CHAR_PX

  return (
    <svg
      className="bend-outline"
      viewBox={`${minX - padX} ${minY - PAD_Y} ${maxX - minX + padX * 2} ${maxY - minY + PAD_Y * 2}`}
      role="img"
      aria-label={`Bend detail for ${bar.mark || bar.shape}, drawn to proportion`}
    >
      <g fill="none" stroke="currentColor" strokeWidth={4}
         strokeLinecap="round" strokeLinejoin="round">
        {legs.map((l, i) => {
          // Shift a lap leg toward the middle so it reads as its own leg
          // instead of sitting on top of the one it laps.
          const off = l.inset ? 11 : 0
          const nx = l.to.x - l.from.x
          const ny = l.to.y - l.from.y
          const len = Math.hypot(nx, ny) || 1
          // Perpendicular, pointing at the shape's centre.
          let px = -ny / len
          let py = nx / len
          if ((l.from.x + px - cx) ** 2 + (l.from.y + py - cy) ** 2
              > (l.from.x - cx) ** 2 + (l.from.y - cy) ** 2) { px = -px; py = -py }
          return (
            <line key={i}
                  x1={l.from.x + px * off} y1={l.from.y + py * off}
                  x2={l.to.x + px * off} y2={l.to.y + py * off} />
          )
        })}
      </g>
      {legs.map((l, i) => {
        const mx = (l.from.x + l.to.x) / 2
        const my = (l.from.y + l.to.y) / 2
        const nx = l.to.x - l.from.x
        const ny = l.to.y - l.from.y
        const len = Math.hypot(nx, ny) || 1
        // Push the label to the outside of the bar, away from its centre.
        let px = -ny / len
        let py = nx / len
        if ((mx + px - cx) ** 2 + (my + py - cy) ** 2 < (mx - cx) ** 2 + (my - cy) ** 2) {
          px = -px; py = -py
        }
        // A straight bar is a single segment, so its midpoint IS the centre and
        // "away from the centre" has no direction. Sit the value on top of the
        // line, which is how a barlist prints a straight bar anyway.
        if (legs.length === 1) { px = 0; py = -1 }
        const vertical = Math.abs(ny) > Math.abs(nx)
        const lx = mx + px * LABEL_GAP
        const ly = my + py * LABEL_GAP + (vertical ? 0 : (py > 0 ? 13 : -4))
        return (
          <text key={`t${i}`} x={lx} y={ly}
                className="bend-outline-label"
                textAnchor={vertical ? (px > 0 ? 'start' : 'end') : 'middle'}
                dominantBaseline={vertical ? 'middle' : 'auto'}>
            {!l.bare && <tspan className="bend-outline-letter">{l.letter}</tspan>}
            <tspan dx={l.bare ? 0 : 7}>{l.value}</tspan>
          </text>
        )
      })}
    </svg>
  )
}
