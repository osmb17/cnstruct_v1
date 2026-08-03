// Shared plumbing for the two <model-viewer> surfaces: the in-app Viewer3D
// modal and the phone AR handoff page (/ar/<token>).

// <model-viewer> is a web component; declare the tag for React's JSX. Only
// the attributes we actually set are typed.
declare module 'react' {
  namespace JSX {
    interface IntrinsicElements {
      'model-viewer': React.DetailedHTMLProps<
        React.HTMLAttributes<HTMLElement>,
        HTMLElement
      > & {
        src?: string
        alt?: string
        ar?: boolean
        'ar-modes'?: string
        'ar-scale'?: string
        'camera-controls'?: boolean
        'auto-rotate'?: boolean
        'touch-action'?: string
        'shadow-intensity'?: number | string
        exposure?: number | string
      }
    }
  }
}

// Minimal slice of model-viewer's scene-graph API used by the concrete modes.
export interface MVMaterial {
  name: string
  pbrMetallicRoughness: {
    baseColorFactor: number[]
    setBaseColorFactor(rgba: [number, number, number, number]): void
  }
  setAlphaMode?(mode: 'OPAQUE' | 'BLEND' | 'MASK'): void
}
export interface MVElement extends HTMLElement {
  model?: { materials: MVMaterial[] }
  activateAR?(): Promise<void>
  canActivateAR?: boolean
}

export const CONCRETE_ALPHA = 0.3

// ghost: translucent shell (see the cage through it) — matches the GLB file.
// solid: opaque envelope — the fit-check view; steel is hidden by concrete.
// off:   bare cage.
export type ConcreteMode = 'ghost' | 'solid' | 'off'

export function applyConcreteMode(mv: MVElement | null, mode: ConcreteMode) {
  for (const m of mv?.model?.materials ?? []) {
    if (m.name !== 'CONCRETE') continue
    const [r, g, b] = m.pbrMetallicRoughness.baseColorFactor
    if (mode === 'solid') {
      m.setAlphaMode?.('OPAQUE')
      m.pbrMetallicRoughness.setBaseColorFactor([r, g, b, 1])
    } else {
      m.setAlphaMode?.('BLEND')
      m.pbrMetallicRoughness.setBaseColorFactor([
        r, g, b, mode === 'ghost' ? CONCRETE_ALPHA : 0,
      ])
    }
  }
}

// Parse the JSON chunk out of a GLB buffer (12-byte header, then a
// length-prefixed 'JSON' chunk). Returns null on anything that isn't a GLB.
export function parseGlbJson(buf: ArrayBuffer): Record<string, unknown> | null {
  const dv = new DataView(buf)
  if (dv.byteLength < 20 || dv.getUint32(0, true) !== 0x46546c67) return null
  const jsonLen = dv.getUint32(12, true)
  try {
    return JSON.parse(
      new TextDecoder().decode(new Uint8Array(buf, 20, jsonLen)),
    ) as Record<string, unknown>
  } catch {
    return null
  }
}
