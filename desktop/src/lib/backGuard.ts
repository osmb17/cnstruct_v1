// Backspace never leaves CNSTRUCT by accident.
//
// Outside a text box a plain Backspace is always stopped here, so the browser
// (or a stale shortcut) cannot navigate on its own. What it does instead:
//   1. A tool that claimed the key (Takeoff: back to PDF Studio) gets it.
//   2. With a CNSTRUCT step behind this one, it goes back one step.
//   3. At the first CNSTRUCT step the next Back would leave the app, so it
//      takes five presses in a row; the first four only show a small hint.
//
// "A CNSTRUCT step behind" is known from a depth counter kept in
// history.state: every pushState made in this tab stamps depth + 1 and every
// replaceState keeps the depth it had. All other state keys pass through.

export const DEPTH_KEY = 'cnDepth'
export const LEAVE_PRESSES = 5
export const LEAVE_WINDOW_MS = 3000

type HistoryFn = History['pushState']
type Stamped = HistoryFn & { __cnDepth?: true }

/** CNSTRUCT steps behind the current one (0 = the next Back leaves the app). */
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

/** A tool's own Backspace action. Return false to pass (the guard then does its default). */
export type BackspaceHandler = () => boolean | void

const claims: BackspaceHandler[] = []
let installs = 0
let presses = 0
let lastPress = 0
let hintEl: HTMLElement | null = null
let hintTimer: ReturnType<typeof setTimeout> | null = null

function isTextTarget(t: EventTarget | null): boolean {
  const el = t as HTMLElement | null
  return !!el && typeof el.tagName === 'string'
    && (el.isContentEditable || el.contentEditable === 'true' || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName))
}

function hideHint() {
  if (hintTimer) { clearTimeout(hintTimer); hintTimer = null }
  hintEl?.remove()
  hintEl = null
}

function showHint(left: number) {
  if (!hintEl) {
    hintEl = document.createElement('div')
    hintEl.className = 'cn-back-hint'
    hintEl.setAttribute('role', 'status')
    document.body.appendChild(hintEl)
  }
  hintEl.textContent = `Press Backspace ${left} more time${left === 1 ? '' : 's'} to leave CNSTRUCT`
  if (hintTimer) clearTimeout(hintTimer)
  hintTimer = setTimeout(hideHint, LEAVE_WINDOW_MS)
}

function resetLeave() { presses = 0; hideHint() }

function onKeyDown(e: KeyboardEvent) {
  if (e.key !== 'Backspace' || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return
  if (isTextTarget(e.target) || e.defaultPrevented) return
  e.preventDefault()
  if (e.repeat) return                     // holding the key is one press
  const owner = claims[claims.length - 1]
  if (owner && owner() !== false) { resetLeave(); return }
  if (historyDepth() > 0) { resetLeave(); window.history.back(); return }
  const now = Date.now()
  presses = now - lastPress <= LEAVE_WINDOW_MS ? presses + 1 : 1
  lastPress = now
  if (presses >= LEAVE_PRESSES) { resetLeave(); window.history.back(); return }
  showHint(LEAVE_PRESSES - presses)
}

/** Install the guard (App does this once). The returned function removes it. */
export function installBackGuard(): () => void {
  trackHistoryDepth()
  if (installs++ === 0) window.addEventListener('keydown', onKeyDown)
  let done = false
  return () => {
    if (done) return
    done = true
    if (--installs === 0) { window.removeEventListener('keydown', onKeyDown); resetLeave(); lastPress = 0 }
  }
}

/** A tool takes Backspace while it applies; the latest claim wins. Call the
 *  returned function to give it back. */
export function claimBackspace(handler: BackspaceHandler): () => void {
  const uninstall = installBackGuard()
  claims.push(handler)
  return () => {
    const i = claims.lastIndexOf(handler)
    if (i >= 0) claims.splice(i, 1)
    uninstall()
  }
}

trackHistoryDepth()
