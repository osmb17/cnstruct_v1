import { useEffect, useState } from 'react'
import { UserButton } from '@clerk/clerk-react'
import App from './App'
import { fetchMe, startCheckout } from './api'

type State = 'loading' | 'pro' | 'locked' | 'error'

/**
 * Web-only gate shown after sign-in. Asks the server (the source of truth) for
 * the user's plan and renders the app only for Pro/admin users. Everyone else
 * gets an upgrade screen (Stripe Checkout, with a request-access fallback).
 * This is UX only; real enforcement is the server's require_plan on every route.
 */
export default function Gated() {
  const [state, setState] = useState<State>('loading')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    fetchMe()
      .then((me) => setState(me.plan === 'pro' || me.is_admin ? 'pro' : 'locked'))
      .catch(() => setState('error'))
  }, [])

  async function onUpgrade() {
    setBusy(true)
    setErr(null)
    try {
      window.location.href = await startCheckout()
    } catch (e) {
      setErr((e as Error).message)
      setBusy(false)
    }
  }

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
            {state === 'error' ? 'Could not verify your access' : 'Upgrade to Pro'}
          </h1>
          <p style={{ color: '#565a5e', marginTop: 12, lineHeight: 1.6 }}>
            {state === 'error'
              ? 'Please refresh in a moment. If it keeps happening, contact Vista Steel.'
              : 'Your account is on the free tier. Subscribe to Pro to generate and export barlists.'}
          </p>
          {state === 'locked' && (
            <button
              onClick={onUpgrade}
              disabled={busy}
              style={{ marginTop: 22, background: '#141414', color: '#fff', padding: '12px 24px', borderRadius: 10, fontWeight: 600, border: 'none', cursor: busy ? 'default' : 'pointer' }}
            >
              {busy ? 'Starting checkout…' : 'Upgrade to Pro'}
            </button>
          )}
          {(err || state === 'error') && (
            <p style={{ color: '#565a5e', marginTop: 16, fontSize: 14 }}>
              {err ? 'Checkout is not available yet. ' : ''}
              <a href={mailto} style={{ color: '#141414', fontWeight: 600 }}>Request access</a> from Vista Steel.
            </p>
          )}
        </div>
      )}
    </div>
  )
}
