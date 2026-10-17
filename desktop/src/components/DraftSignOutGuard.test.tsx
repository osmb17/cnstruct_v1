// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render } from '@testing-library/react'
import { DRAFT_TTL_MS, listDrafts, writeDraft } from '../lib/drafts'

const clerk = vi.hoisted(() => ({ isLoaded: true, user: null as null | { id: string }, sessionId: null as string | null }))
vi.mock('@clerk/clerk-react', () => ({
  useUser: () => ({ isLoaded: clerk.isLoaded, user: clerk.user }),
  useAuth: () => ({ sessionId: clerk.sessionId }),
}))

beforeEach(() => { localStorage.clear(); clerk.isLoaded = true; clerk.user = null; clerk.sessionId = null })
afterEach(() => { cleanup(); vi.useRealTimers() })

const seed = (user: string, key = 'run-1', updatedAt = Date.now()) => writeDraft({ v: 1, user, key, tab: 't', createdAt: 1, updatedAt,
  baseRunId: 1, baseSavedAt: null, baseline: null, template: 'T', values: {}, job: { detailer: '', project: '', jobNo: '' },
  result: null, edited: false, reviewId: null, reviewing: false, review: null }, undefined)

async function mount() {
  const { default: Guard } = await import('./DraftSignOutGuard')
  const view = render(<>
    <Guard />
    <button className="cl-userButtonPopoverActionButton__signOut">Sign out</button>
  </>)
  const as = (user: string | null, session: string | null) => {
    clerk.user = user ? { id: user } : null
    clerk.sessionId = session
    view.rerender(<>
      <Guard />
      <button className="cl-userButtonPopoverActionButton__signOut">Sign out</button>
    </>)
  }
  const clickSignOut = () => fireEvent.click(view.getByText('Sign out'))
  return { as, clickSignOut }
}

describe('DraftSignOutGuard', () => {
  it('keeps drafts when the session expires, and shows them again after re-authentication', async () => {
    seed('user_a')
    clerk.user = { id: 'user_a' }; clerk.sessionId = 'sess_1'
    const { as } = await mount()
    as(null, null)                                   // expired: Clerk reports signed out
    expect(listDrafts('user_a')).toHaveLength(1)
    as('user_a', 'sess_2')                           // same user signs back in
    expect(listDrafts('user_a')).toHaveLength(1)
  })

  it('deletes the user’s drafts after an explicit sign-out', async () => {
    seed('user_a'); seed('user_b')
    clerk.user = { id: 'user_a' }; clerk.sessionId = 'sess_1'
    const { as, clickSignOut } = await mount()
    clickSignOut()
    expect(listDrafts('user_a')).toHaveLength(1)     // not before the sign-out happens
    as(null, null)
    expect(listDrafts('user_a')).toEqual([])
    expect(listDrafts('user_b')).toHaveLength(1)     // another account untouched
  })

  it('honours a sign-out that redirected away before the app saw it', async () => {
    seed('user_a')
    clerk.user = { id: 'user_a' }; clerk.sessionId = 'sess_1'
    const first = await mount()
    first.clickSignOut()
    cleanup()                                        // page left for the sign-out redirect
    clerk.user = { id: 'user_a' }; clerk.sessionId = 'sess_2'
    await mount()                                    // next visit: signed in again, new session
    expect(listDrafts('user_a')).toEqual([])
  })

  it('keeps drafts when a sign-out click did not sign out', async () => {
    seed('user_a')
    clerk.user = { id: 'user_a' }; clerk.sessionId = 'sess_1'
    const { as, clickSignOut } = await mount()
    clickSignOut()
    expect(listDrafts('user_a')).toHaveLength(1)     // still signed in: nothing deleted
    vi.useFakeTimers({ now: Date.now() + 5 * 60_000 })
    act(() => as(null, null))                        // minutes later the session expires
    expect(listDrafts('user_a')).toHaveLength(1)     // an expiry is not that sign-out
    act(() => as('user_a', 'sess_2'))
    expect(listDrafts('user_a')).toHaveLength(1)
  })

  it('switching accounts: each user sees only their own drafts; one sign-out clears only its own', async () => {
    seed('user_a', 'run-1'); seed('user_b', 'run-2')
    clerk.user = { id: 'user_a' }; clerk.sessionId = 'sess_a1'
    const { as, clickSignOut } = await mount()
    as(null, null)                                   // A's session expires
    as('user_b', 'sess_b1')                          // B signs in on the same browser
    expect(listDrafts('user_a')).toHaveLength(1)     // A's kept, never listed for B
    expect(listDrafts('user_b').map(d => d.draft?.user)).toEqual(['user_b'])
    clickSignOut()
    as(null, null)                                   // B signs out explicitly
    expect(listDrafts('user_b')).toEqual([])
    as('user_a', 'sess_a2')                          // A comes back
    expect(listDrafts('user_a')).toHaveLength(1)
  })

  it('removes drafts older than 14 days for every user', async () => {
    seed('user_a', 'run-old', Date.now() - DRAFT_TTL_MS - 1000)
    seed('user_b', 'run-new')
    await mount()
    expect(Object.keys(localStorage).filter(k => k.startsWith('cnstruct.draft.v1:'))).toHaveLength(1)
  })
})
