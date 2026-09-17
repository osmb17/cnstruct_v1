import { useSyncExternalStore } from 'react'

// The one phone breakpoint the Classic mobile pass keys on. Matches the
// narrowest tier App.css already uses for the workspace bar (700px), so the
// JS-side choice of component and the CSS-side rules can never disagree about
// what "a phone" is. Tablets and desktops are unaffected: above this width
// every mobile component is simply not rendered.
export const PHONE_QUERY = '(max-width: 700px)'

const canMatch = () => typeof window !== 'undefined' && typeof window.matchMedia === 'function'

function subscribe(onChange: () => void) {
  if (!canMatch()) return () => {}
  const mq = window.matchMedia(PHONE_QUERY)
  mq.addEventListener('change', onChange)
  return () => mq.removeEventListener('change', onChange)
}

const getSnapshot = () => (canMatch() ? window.matchMedia(PHONE_QUERY).matches : false)

export function useIsPhone(): boolean {
  return useSyncExternalStore(subscribe, getSnapshot, () => false)
}
