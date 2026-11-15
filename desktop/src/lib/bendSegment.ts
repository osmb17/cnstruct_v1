import type { BendSegment } from '../api'

// SVG path data for one segment of the bar-shape geometry web/shapes.py
// serves (/api/bend-shapes), in its own canvas units. Shared by the expanded
// bend detail and the PRO Type-column picture, so both draw the server's
// segments the same way.
export function segmentPath(seg: BendSegment): string {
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
