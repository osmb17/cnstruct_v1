// Leaving Front Desk while Markup is open: every exit (tool tabs, the logo,
// the Takeoff jobs tray, Back/Forward, another attachment or order) asks the
// open Markup view first, so unsaved markups are never dropped silently.
// One view at a time registers its check; with none open, exits run at once.
type LeaveCheck = () => Promise<boolean>

let check: LeaveCheck | null = null
let pending = false
let passing = false

/** Markup registers its "may we leave?" check; the returned function removes it. */
export function setLeaveCheck(c: LeaveCheck): () => void {
  check = c
  return () => { if (check === c) check = null }
}

/** Whether an open Markup view must be asked before leaving. */
export function leaveCheckActive(): boolean {
  return check !== null && !passing
}

/** Run `go` once leaving is allowed: at once with no Markup open (or inside an
 *  exit already allowed), else after the view's check says yes. A second exit
 *  while one check is still waiting does nothing. */
export function guardLeave(go: () => void): void {
  const c = check
  if (!c || passing) {
    go()
    return
  }
  if (pending) return
  pending = true
  c().then((ok) => {
    pending = false
    if (!ok) return
    passing = true
    try {
      go()
    } catch (e) {
      console.error('Front Desk: leaving failed', e)
    } finally {
      passing = false
    }
  }, (e: unknown) => {
    pending = false
    console.error('Front Desk: the Markup check failed, so Front Desk stays open', e)
  })
}
