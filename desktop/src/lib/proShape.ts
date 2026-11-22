import type { BendSegment, BendShapes } from '../api'
import type { ProRow } from '../proApi'
import { segmentPath } from './bendSegment'
import { fmtInches, parseFtInFeet } from './fmt'

// The picture in a PRO barlist's Type column.
//
// It is the line art Classic shows in the same column: Classic's thumbnails
// are rendered from web/shapes.py shape_segments(), and /api/bend-shapes
// serves those same segments, so drawing them here gives the same picture
// with no second copy of the geometry. It is drawn in the browser rather than
// fetched as Classic's PNG because the PNG is made per bar inside Classic's
// own generate call (no endpoint renders one for a PRO row) and is a fixed
// picture that cannot carry a straight bar's length.
//
// A withheld (held) bent bar is drawn too, as bare line art: the picture says
// which bar it is, and it never carries a number, so it cannot read as a cut
// length. A held STRAIGHT row keeps its name: "straight" is also what PRO
// writes for a bar whose printed bend it does not model (a J-hook vertical),
// so a straight picture would claim a shape PRO has not confirmed.

// Pandas writes an empty cell as "nan".
function cell(v: unknown): string {
  const s = String(v ?? '').trim()
  return s.toLowerCase() === 'nan' ? '' : s
}

/** The cut length the Length column shows: the final one over the raw one. */
export function proCutLength(row: ProRow): { raw: string; inches: number } {
  const raw = cell(row.CutLengthFinal) || cell(row.CutLength)
  const ft = parseFtInFeet(raw || null)
  return { raw, inches: ft != null && ft > 0 ? ft * 12 : 0 }
}

// Released = cleared for fabrication with a cut length that reads as one.
// Either signal alone withholds: the API's fabrication state (restricted while
// a withholding token stays in the note; "Accept flagged" never clears it) or
// a blank cut length. Restricted wins even if a length is present, so an API
// that forgot to blank one still draws nothing.
function released(row: ProRow): boolean {
  const fab: unknown = (row as Record<string, unknown>)._fabrication
  if (fab && typeof fab === 'object' && (fab as { status?: unknown }).status === 'restricted') {
    return false
  }
  return proCutLength(row).inches > 0
}

/**
 * A straight bar by PRO's own rule (VistaProgram derived_recalc._is_straight):
 * no bend to develop, so its cut length IS the bar. Such a row is Classic's
 * "Str" bar. "str" is the Classic spelling hand-written rows use.
 */
export function proIsStraight(row: ProRow): boolean {
  const shape = cell(row.BarShape).toLowerCase()
  const chart = cell(row.BendChartType).toLowerCase()
  return ['', 'straight', 'str'].includes(shape) && ['', '0', 'straight'].includes(chart)
}

// PRO's bent shapes (src/rebar_calculator.py, src/cage_engine.py), and their
// Classic spellings, mapped to the Classic picture of the same bar. Anything
// else keeps its name: the nearest picture would claim a bar PRO has not
// confirmed ("hooked" may be a 180° J, "Tie" does not say rectangular or
// circular, a spiral is not a ring).
const PICTURE: Record<string, string> = {
  u_bar: 'U', u: 'U',
  right_angle: 'L', l: 'L',
  closed_tie: 'Rect', rect: 'Rect',
  ring: 'Rng', rng: 'Rng',
  // Two parallel legs joined by an inclined leg (web/shapes.py "Z").
  z_bar: 'Z', z: 'Z',
}

// A continuous spiral has no Classic picture (Classic has no spiral shape in
// its geometry), so it is drawn here: a coil seen from the side, on the same
// 92 x 54 canvas and in the same line as the other pictures.
const SPIRAL_SHAPES = new Set(['spiral', 'spi', 'sp1'])
function spiralSegments(): BendSegment[] {
  const segs: BendSegment[] = []
  const turns = 5
  const x0 = 14, x1 = 78, yt = 12, yb = 42
  const pitch = (x1 - x0) / turns
  for (let i = 0; i < turns; i++) {
    const a = x0 + i * pitch
    // front stroke down-right, back stroke up-right: a helix in elevation
    segs.push({ kind: 'line', pts: [a, yt, a + pitch / 2, yb], letter: null })
    segs.push({ kind: 'line', pts: [a + pitch / 2, yb, a + pitch, yt], letter: null })
  }
  return segs
}

const INK = '#1a1d23'                 // web/shapes.py _svg_fallback line colour
const STROKE = 1.76                   // its 2.2 * 0.8 pt line, in canvas units
const FONT = "ui-monospace, 'SF Mono', Menlo, Consolas, monospace"   // --mono
const GLYPH_EM = 0.6                  // advance of one monospace glyph, in em
const LABEL_MAX = 14                  // label size on the 92 x 54 canvas

const escapeXml = (s: string) =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

function svgUri(segments: BendSegment[], canvas: { w: number; h: number } | undefined,
                label: string): string {
  const w = canvas?.w || 92
  const h = canvas?.h || 54
  let text = ''
  if (label) {
    // Over the bar, centred, the way a barlist prints a straight bar. A long
    // length shrinks to the room either side of the bar's middle, so it may
    // overhang the bar's ends but never the picture's edge.
    const [x1, y1, x2] = segments[0].pts
    const mid = (x1 + x2) / 2
    const room = 2 * Math.min(mid, w - mid) - 4
    const size = Math.min(LABEL_MAX, room / (GLYPH_EM * label.length))
    text = `<text x="${mid}" y="${y1 - 5}" text-anchor="middle" font-family="${FONT}"`
      + ` font-size="${+size.toFixed(2)}" font-weight="600" fill="${INK}">${escapeXml(label)}</text>`
  }
  const paths = segments.map((s) => `<path d="${segmentPath(s)}"/>`).join('')
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">`
    + `<g fill="none" stroke="${INK}" stroke-width="${STROKE}" stroke-linecap="round" stroke-linejoin="round">`
    + `${paths}</g>${text}</svg>`
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
}

/**
 * The Type-column picture for a PRO row as a data URI, or '' to keep the
 * shape's name. `geo` is the /api/bend-shapes payload; null until it loads.
 */
export function proShapeUri(row: ProRow, geo: BendShapes | null): string {
  if (!geo?.shapes) return ''
  const isReleased = released(row)
  const straight = proIsStraight(row)
  if (straight && !isReleased) return ''
  const shape = cell(row.BarShape).toLowerCase()
  const segments = SPIRAL_SHAPES.has(shape)
    ? spiralSegments()
    : geo.shapes[straight ? 'Str' : PICTURE[shape]]?.segments
  if (!segments?.length) return ''
  // Only a released straight bar carries a number: its cut length.
  return svgUri(segments, geo.canvas, straight ? fmtInches(proCutLength(row).inches) : '')
}
