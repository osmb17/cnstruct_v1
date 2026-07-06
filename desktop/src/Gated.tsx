import { useEffect, useState } from 'react'
import { UserButton } from '@clerk/clerk-react'
import App from './App'
import { fetchMe, startCheckout } from './api'

type State = 'loading' | 'pro' | 'locked' | 'error'

// The very first /api/me after sign-in can lose a race: Clerk may still be
// minting the session token (esp. for a brand-new OAuth user) and Neon may be
// resuming from idle. Retry with backoff before declaring an error instead of
// walling the user on a transient miss.
const RETRY_DELAYS_MS = [0, 1500, 4000, 8000]

const INK = '#1a1a1a'
const MUTED = '#777777'

/**
 * Web-only gate shown after sign-in. Asks the server (the source of truth) for
 * the user's plan and renders the app only for Pro/admin users. Everyone else
 * gets the upgrade screen (Stripe Checkout, with a request-access fallback).
 * This is UX only; real enforcement is the server's require_plan on every route.
 */
export default function Gated() {
  const [state, setState] = useState<State>('loading')
  const [attempt, setAttempt] = useState(0)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      for (const delay of RETRY_DELAYS_MS) {
        if (delay) await new Promise((r) => setTimeout(r, delay))
        if (cancelled) return
        try {
          const me = await fetchMe()
          if (!cancelled) {
            setState(me.plan === 'pro' || me.is_admin ? 'pro' : 'locked')
          }
          return
        } catch {
          // engine still waking (or transient network) — keep trying
        }
      }
      if (!cancelled) setState('error')
    })()
    return () => {
      cancelled = true
    }
  }, [attempt])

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

  function onRetry() {
    setState('loading')
    setAttempt((a) => a + 1)
  }

  if (state === 'pro') return <App />

  return (
    <GateScreen
      state={state}
      busy={busy}
      err={err}
      onUpgrade={onUpgrade}
      onRetry={onRetry}
      showUserButton
    />
  )
}

/** Dev-only visual preview of the gate states (see main.tsx layout preview). */
export function GatePreview({ state }: { state: 'loading' | 'locked' | 'error' }) {
  return (
    <GateScreen
      state={state}
      busy={false}
      err={null}
      onUpgrade={() => {}}
      onRetry={() => {}}
      showUserButton={false}
    />
  )
}

function GateScreen({
  state,
  busy,
  err,
  onUpgrade,
  onRetry,
  showUserButton,
}: {
  state: 'loading' | 'locked' | 'error'
  busy: boolean
  err: string | null
  onUpgrade: () => void
  onRetry: () => void
  showUserButton: boolean
}) {
  const mailto = `mailto:vistasteelkey@gmail.com?subject=${encodeURIComponent('CNSTRUCT access request')}`

  return (
    <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 24, background: '#f4f4f4', fontFamily: 'system-ui', color: INK }}>
      {showUserButton && (
        <div style={{ position: 'fixed', top: 16, right: 16 }}>
          <UserButton afterSignOutUrl="/" />
        </div>
      )}
      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16, width: '100%', maxWidth: 440 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ background: INK, color: '#fff', borderRadius: 7, padding: '5px 11px', fontWeight: 800, fontSize: '0.95rem', letterSpacing: '0.5px' }}>
            CNSTRUCT
          </span>
          <span style={{ fontWeight: 700, fontSize: '1.05rem' }}>Rebar Detail Generator</span>
        </div>
        <p style={{ margin: 0, color: MUTED, fontSize: '0.85rem', textAlign: 'center', maxWidth: 340 }}>
          Caltrans-standard barlists and shop drawings.
        </p>

        <div style={{ width: '100%', background: '#fff', border: '1px solid #e6e6e6', borderRadius: 14, padding: '28px 26px', textAlign: 'center', boxShadow: '0 4px 18px rgba(0, 0, 0, 0.07)' }}>
          {state === 'loading' && (
            <>
              <h1 style={{ fontSize: 20, fontWeight: 700, margin: 0 }}>Checking your access…</h1>
              <p style={{ color: MUTED, marginTop: 10, marginBottom: 0, lineHeight: 1.6, fontSize: '0.9rem' }}>
                One moment while we confirm your account.
              </p>
            </>
          )}

          {state === 'locked' && (
            <>
              <h1 style={{ fontSize: 22, fontWeight: 700, margin: 0 }}>Upgrade to Pro</h1>
              <p style={{ color: MUTED, marginTop: 10, lineHeight: 1.6, fontSize: '0.92rem' }}>
                Your account is on the free tier. Subscribe to Pro to generate
                Caltrans-standard barlists and shop drawings.
              </p>
              <button
                onClick={onUpgrade}
                disabled={busy}
                style={{ marginTop: 16, width: '100%', background: INK, color: '#fff', padding: '12px 24px', borderRadius: 10, fontWeight: 700, fontSize: '0.9rem', border: 'none', cursor: busy ? 'default' : 'pointer', opacity: busy ? 0.7 : 1 }}
              >
                {busy ? 'Starting checkout…' : 'Upgrade to Pro'}
              </button>
              <p style={{ color: MUTED, marginTop: 14, marginBottom: 0, fontSize: '0.82rem' }}>
                {err ? 'Checkout is not available yet. ' : 'Early access: '}
                <a href={mailto} style={{ color: INK, fontWeight: 600 }}>request access</a> from Vista Steel.
              </p>
            </>
          )}

          {state === 'error' && (
            <>
              <h1 style={{ fontSize: 22, fontWeight: 700, margin: 0 }}>Could not verify your access</h1>
              <p style={{ color: MUTED, marginTop: 10, lineHeight: 1.6, fontSize: '0.92rem' }}>
                We couldn&apos;t reach the CNSTRUCT service to confirm your
                account. Check your connection and try again.
              </p>
              <button
                onClick={onRetry}
                style={{ marginTop: 16, width: '100%', background: INK, color: '#fff', padding: '12px 24px', borderRadius: 10, fontWeight: 700, fontSize: '0.9rem', border: 'none', cursor: 'pointer' }}
              >
                Try again
              </button>
              <p style={{ color: MUTED, marginTop: 14, marginBottom: 0, fontSize: '0.82rem' }}>
                Still having trouble? <a href={mailto} style={{ color: INK, fontWeight: 600 }}>Contact Vista Steel</a>.
              </p>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
