// CNSTRUCT history steps.
//
// Every CNSTRUCT screen change is a browser history step, so the browser's own
// Back / Forward buttons walk through CNSTRUCT (owner 2026-12-08: that is what
// "backspace" meant; the Backspace key does not navigate).
//
// Where a step sits is kept in history.state: every pushState made in this tab
// stamps depth + 1 and every replaceState keeps the depth it had. All other
// state keys pass through. Takeoff reads the depth to tell whether its PDF
// Studio view is really the step behind the pages.

export const DEPTH_KEY = 'cnDepth'

type HistoryFn = History['pushState']
type Stamped = HistoryFn & { __cnDepth?: true }

/** CNSTRUCT steps behind the current one (0 = Back would leave the app). */
export function historyDepth(): number {
  const st = window.history.state as Record<string, unknown> | null
  const d = st && typeof st === 'object' ? Number(st[DEPTH_KEY]) : 0
  return Number.isInteger(d) && d > 0 ? d : 0
}

function stamp(state: unknown, depth: number): unknown {
  if (state == null) return { [DEPTH_KEY]: depth }
  if (typeof state !== 'object' || Array.isArray(state)) return state
  return { ...(state as Record<string, unknown>), [DEPTH_KEY]: depth }
}

/** Start counting history steps. Safe to call any number of times. */
export function trackHistoryDepth(): void {
  const h = window.history
  if ((h.pushState as Stamped).__cnDepth) return
  const push = h.pushState, replace = h.replaceState
  const pushStamped: Stamped = function (this: History, state, unused, url) {
    return push.call(this, stamp(state, historyDepth() + 1), unused, url)
  }
  const replaceStamped: Stamped = function (this: History, state, unused, url) {
    return replace.call(this, stamp(state, historyDepth()), unused, url)
  }
  pushStamped.__cnDepth = true
  replaceStamped.__cnDepth = true
  h.pushState = pushStamped
  h.replaceState = replaceStamped
}

trackHistoryDepth()
