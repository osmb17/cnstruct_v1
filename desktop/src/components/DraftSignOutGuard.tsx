import { useEffect, useRef } from 'react'
import { useAuth, useUser } from '@clerk/clerk-react'
import { clearSignOutMark, clearUserDrafts, markSignOut, purgeExpiredDrafts, readSignOutMark } from '../lib/drafts'

// Clerk's own "Sign out" controls (UserButton, gate screen). Stable
// appearance element classes; data-cnstruct-signout marks any of ours.
const SIGN_OUT_SELECTOR = '.cl-userButtonPopoverActionButton__signOut, '
  + '.cl-userButtonPopoverActionButton__signOutAll, [data-cnstruct-signout]'
const PENDING_MS = 120_000

// Deletes a user's Classic drafts only after an explicit, user-initiated
// sign-out. An expired or briefly missing session never deletes anything: the
// drafts stay keyed to that user id and reappear when the same user signs in.
// Mounted inside ClerkProvider, outside the signed-in wall.
export default function DraftSignOutGuard() {
  const { isLoaded, user } = useUser()
  const { sessionId } = useAuth()
  const who = useRef<{ user: string | null; session: string | null }>({ user: null, session: null })
  // Marks made by THIS page. A sign-out navigates away, so a mark from this
  // page that is still here long after the click means the sign-out failed;
  // a later signed-out state is then an expiry, not that sign-out.
  const markedHere = useRef<number | null>(null)
  useEffect(() => { who.current = { user: user?.id ?? null, session: sessionId ?? null } })

  // Record the intent when a sign-out control is clicked (before Clerk acts).
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      const target = e.target as Element | null
      if (who.current.user && target?.closest?.(SIGN_OUT_SELECTOR)) {
        markedHere.current = Date.now()
        markSignOut(who.current.user, who.current.session, markedHere.current)
      }
    }
    document.addEventListener('click', onClick, true)
    return () => document.removeEventListener('click', onClick, true)
  }, [])

  useEffect(() => {
    if (!isLoaded) return
    purgeExpiredDrafts()
    const mark = readSignOutMark()
    if (!mark) return
    const staleHere = markedHere.current === mark.at && Date.now() - mark.at > PENDING_MS
    if (staleHere) {
      clearSignOutMark()          // that sign-out never happened; keep the drafts
      markedHere.current = null
      return
    }
    if (!user?.id) {
      // The deliberate sign-out completed (here, or before a redirect away).
      clearUserDrafts(mark.user)
      clearSignOutMark()
      return
    }
    if (mark.session && sessionId && mark.session !== sessionId) {
      // Signed out and signed in again since the click: honour the sign-out.
      clearUserDrafts(mark.user)
      clearSignOutMark()
    } else if (Date.now() - mark.at > PENDING_MS) {
      clearSignOutMark()        // the sign-out never happened; keep the drafts
    }
  }, [isLoaded, user?.id, sessionId])
  return null
}
