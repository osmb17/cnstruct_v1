// Shared plumbing for the AR flow: the <model-viewer> handoff page
// (/ar/<token>) and the device-aware share entry point (ArShare).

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

// Device detection for the AR flow. iPadOS lies in its UA (claims Mac), so
// touch points break the tie.
export const IS_IOS =
  /iPad|iPhone|iPod/.test(navigator.userAgent) ||
  (navigator.userAgent.includes('Mac') && navigator.maxTouchPoints > 1)
export const IS_MOBILE = IS_IOS || /Android/i.test(navigator.userAgent)
