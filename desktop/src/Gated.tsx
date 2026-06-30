import { useEffect, useState } from 'react'
import { UserButton } from '@clerk/clerk-react'
import App from './App'
import { fetchMe } from './api'

type State = 'loading' | 'pro' | 'locked' | 'error'

/**
 * Web-only gate shown after sign-in. Asks the server (the source of truth) for
 * the user's plan and renders the app only for Pro/admin users. Everyone else
 * gets a request-access screen. This is UX only; the real enforcement is the
 * server's require_plan on every endpoint.
 */
export default function Gated() {
  const [state, setState] = useState<State>('loading')

  useEffect(() => {
    fetchMe()
      .then((me) => setState(me.plan === 'pro' || me.is_admin ? 'pro' : 'locked'))
      .catch(() => setState('error'))
  }, [])

  if (state === 'pro') return <App />

  const mailto = `mailto:vistasteelkey@gmail.com?subject=${encodeURIComponent('CNSTRUCT access request')}`

  return (
    <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 24, fontFamily: 'system-ui', color: '#141414' }}>
      <div style={{ position: 'fixed', top: 16, right: 16 }}>
        <UserButton afterSignOutUrl="/" />
      </div>
      {state === 'loading' ? (
        <p style={{ color: '#565a5e' }}>Checking your access…</p>
      ) : (
        <div style={{ maxWidth: 460, textAlign: 'center' }}>
          <span style={{ fontFamily: 'ui-monospace, monospace', fontSize: 12, letterSpacing: '0.14em', textTransform: 'uppercase', color: '#797d82' }}>
            CNSTRUCT
          </span>
          <h1 style={{ fontSize: 26, fontWeight: 700, marginTop: 10 }}>
            {state === 'error' ? 'Could not verify your access' : 'Your account is not active yet'}
          </h1>
          <p style={{ color: '#565a5e', marginTop: 12, lineHeight: 1.6 }}>
            {state === 'error'
              ? 'Please refresh in a moment. If it keeps happening, contact Vista Steel.'
              : 'CNSTRUCT access is granted by Vista Steel. Request access and we will turn on your account.'}
          </p>
          <a
            href={mailto}
            style={{ display: 'inline-block', marginTop: 22, background: '#141414', color: '#fff', padding: '12px 24px', borderRadius: 10, fontWeight: 600, textDecoration: 'none' }}
          >
            Request access
          </a>
        </div>
      )}
    </div>
  )
}
