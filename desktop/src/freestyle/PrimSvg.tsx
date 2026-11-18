// Paints page primitives as SVG. The PDF writer paints the same list, so this
// component must not add, move or restyle anything of its own.
import type { Prim } from './barDrawing'

const FONT = 'Helvetica, Arial, sans-serif'

export function Prims({ prims }: { prims: Prim[] }) {
  return (
    <>
      {prims.map((p, i) => {
        if (p.t === 'line') {
          return <line key={i} x1={p.x1} y1={p.y1} x2={p.x2} y2={p.y2} stroke={p.gray ? '#6b6b6b' : '#000'}
            strokeWidth={p.w} strokeDasharray={p.dash ? '3 2' : undefined} />
        }
        if (p.t === 'circle') {
          return <circle key={i} cx={p.cx} cy={p.cy} r={p.r} fill="none" stroke="#000" strokeWidth={p.w}
            strokeDasharray={p.dash ? '3 2' : undefined} />
        }
        return (
          <text key={i} x={p.x} y={p.y} fontSize={p.size} textAnchor={p.anchor} fontFamily={FONT}
            fontWeight={p.bold ? 700 : 400} fill={p.gray ? '#6b6b6b' : '#000'}>{p.text}</text>
        )
      })}
    </>
  )
}

export function PageSvg({ prims, width, height, label }: { prims: Prim[]; width: number; height: number; label: string }) {
  return (
    <svg className="fs-page" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
      <rect x={0} y={0} width={width} height={height} fill="#fff" />
      <Prims prims={prims} />
    </svg>
  )
}
