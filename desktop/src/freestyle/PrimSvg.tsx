// Paints page primitives as SVG. The PDF writer paints the same list, so this
// component must not add, move or restyle anything of its own.
import type { Prim } from './barDrawing'

const FONT = 'Helvetica, Arial, sans-serif'

export function Prims({ prims }: { prims: Prim[] }) {
  return (
    <>
      {prims.map((p, i) => {
        if (p.t === 'line') {
          return <line key={i} x1={p.x1} y1={p.y1} x2={p.x2} y2={p.y2} stroke={p.gray ? '#b3b3b3' : '#000'}
            strokeWidth={p.w} strokeDasharray={p.dash ? '4 3' : undefined} />
        }
        if (p.t === 'poly') {
          return <polyline key={i} points={p.pts.map((q) => q.join(',')).join(' ')} fill="none" stroke="#000" strokeWidth={p.w}
            strokeLinejoin="round" strokeLinecap="round" strokeDasharray={p.dash ? '4 3' : undefined} />
        }
        if (p.t === 'rect') {
          const v = Math.round(p.shade * 255)
          return <rect key={i} x={p.x} y={p.y} width={p.w} height={p.h} fill={`rgb(${v},${v},${v})`} />
        }
        if (p.t === 'circle') {
          return <circle key={i} cx={p.cx} cy={p.cy} r={p.r} fill="none" stroke="#000" strokeWidth={p.w}
            strokeDasharray={p.dash ? '4 3' : undefined} />
        }
        return (
          <text key={i} x={p.x} y={p.y} fontSize={p.size} textAnchor={p.anchor} fontFamily={FONT}
            fontWeight={p.bold ? 700 : 400} fill={p.white ? '#fff' : p.gray ? '#6b6b6b' : '#000'}>{p.text}</text>
        )
      })}
    </>
  )
}

/** One page. `rows` adds a screen-only layer over the sheet: the selected bar
 *  is tinted and any row can be clicked to select its bar. The sheet itself
 *  (what the PDF holds) is the primitives and nothing else. */
export function PageSvg({ prims, width, height, label, rows = [], selected, onSelect }: {
  prims: Prim[]; width: number; height: number; label: string
  rows?: { id: string; y: number; h: number }[]; selected?: string | null; onSelect?: (id: string) => void
}) {
  return (
    <svg className="fs-page" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
      <rect x={0} y={0} width={width} height={height} fill="#fff" />
      {rows.filter((r) => r.id === selected).map((r) => (
        <g key={r.id} className="fs-rowsel">
          <rect x={36} y={r.y} width={width - 72} height={r.h} />
          <rect x={36} y={r.y} width={3} height={r.h} className="fs-rowsel-bar" />
        </g>
      ))}
      <Prims prims={prims} />
      {onSelect && rows.map((r) => (
        <rect key={r.id} data-fs-row={r.id} x={36} y={r.y} width={width - 72} height={r.h} className="fs-rowhit"
          onClick={() => onSelect(r.id)} />
      ))}
    </svg>
  )
}
