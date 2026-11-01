import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { ClerkProvider, SignedIn, SignedOut, SignIn } from '@clerk/clerk-react'
import './index.css'
import App from './App.tsx'
import Gated, { GatePreview } from './Gated'
import ErrorBoundary from './ErrorBoundary'
import DraftSignOutGuard from './components/DraftSignOutGuard'
import OrderPage from './OrderPage'
import ARPage from './ARPage'

// Clerk publishable key (public — safe to ship in the client bundle).
// Set in .env.local for dev and in the Vercel project env for production.
const PUBLISHABLE_KEY = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY as string | undefined

// A tab that predates the latest deploy holds chunk URLs that no longer exist
// on Vercel; the SPA rewrite answers those with index.html and the dynamic
// import dies with "'text/html' is not a valid JavaScript MIME type" (seen in
// the field, 2026-08-03). Vite fires vite:preloadError for exactly this —
// reload once to pick up the fresh index.html, with a 30s guard so a truly
// broken deploy can't reload-loop.
window.addEventListener('vite:preloadError', (event) => {
  const last = Number(sessionStorage.getItem('cnstruct.reloadAt') ?? 0)
  if (Date.now() - last < 30_000) return
  sessionStorage.setItem('cnstruct.reloadAt', String(Date.now()))
  event.preventDefault()
  window.location.reload()
})

const root = createRoot(document.getElementById('root')!)

// Public contractor order form: /order/<token>. No sign-in — the link token is
// the gate (checked server-side), so this renders outside the Clerk wall.
const orderMatch = /^\/order\/([A-Za-z0-9_-]+)\/?$/.exec(window.location.pathname)

// On-site AR viewer: /ar/<token>. Same gate model as the order form — the
// share token is checked server-side, no sign-in (the phone in the field has
// no Clerk session).
const arMatch = /^\/ar\/([A-Za-z0-9_-]+)\/?$/.exec(window.location.pathname)

if (orderMatch) {
  root.render(
    <StrictMode>
      <ErrorBoundary>
        <OrderPage token={orderMatch[1]} />
      </ErrorBoundary>
    </StrictMode>,
  )
} else if (arMatch) {
  root.render(
    <StrictMode>
      <ErrorBoundary>
        <ARPage token={arMatch[1]} />
      </ErrorBoundary>
    </StrictMode>,
  )
} else if (import.meta.env.DEV && /^\/experiments\/cut-plan\/?$/.test(window.location.pathname)) {
  // Dev-server-only design experiment (never in production bundles): the
  // production Cut Plan and the experimental cut station side by side on one
  // plan. See src/experiments/cut-plan/. Lazy so nothing of it is even parsed
  // on the normal app path.
  import('./experiments/cut-plan/CutPlanExperimentPage').then(({ default: Page }) => {
    root.render(
      <StrictMode>
        <ErrorBoundary>
          <Page />
        </ErrorBoundary>
      </StrictMode>,
    )
  })
} else if (import.meta.env.DEV && import.meta.env.VITE_LAYOUT_PREVIEW === '1') {
  // Dev-server-only layout preview (never in production bundles): renders the
  // shell without the Clerk wall so UI work can be checked in a plain browser.
  // Enable with VITE_LAYOUT_PREVIEW=1 in desktop/.env.development.local.
  // ?screen=gate-loading|gate-locked|gate-error previews the access gate.
  const screen = new URLSearchParams(window.location.search).get('screen')
  const gateState =
    screen === 'gate-locked' ? 'locked' : screen === 'gate-error' ? 'error' : 'loading'
  root.render(
    <StrictMode>
      {screen?.startsWith('gate-') ? <GatePreview state={gateState} /> : <App />}
    </StrictMode>,
  )
} else if (!PUBLISHABLE_KEY) {
  // Fail loud but soft, instead of a blank screen, if the key isn't configured.
  root.render(
    <StrictMode>
      <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 24, fontFamily: 'system-ui', color: '#b91c1c', textAlign: 'center' }}>
        <p>
          Sign-in is not configured yet. Set <code>VITE_CLERK_PUBLISHABLE_KEY</code> in
          the environment to enable it.
        </p>
      </div>
    </StrictMode>,
  )
} else {
  root.render(
    <StrictMode>
      <ErrorBoundary>
      <ClerkProvider
        publishableKey={PUBLISHABLE_KEY}
        afterSignOutUrl="https://cnstruct.io"
        appearance={{
          variables: {
            colorPrimary: '#141414',
            borderRadius: '0.5rem',
            fontFamily: 'inherit',
          },
        }}
      >
        {/* Deletes the signed-out user's Classic drafts (Phase 1E). */}
        <DraftSignOutGuard />
        {/* Signed in: gate on the server-checked plan. Signed out: sign-in card. */}
        <SignedIn>
          <Gated />
        </SignedIn>
        <SignedOut>
          <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 24, background: '#f4f4f4' }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <span style={{ background: '#1a1a1a', color: '#fff', borderRadius: 7, padding: '5px 11px', fontWeight: 800, fontSize: '0.95rem', letterSpacing: '0.5px' }}>
                  CNSTRUCT
                </span>
                <span style={{ fontWeight: 700, fontSize: '1.05rem', color: '#1a1a1a' }}>
                  Rebar Detail Generator
                </span>
              </div>
              <p style={{ margin: 0, color: '#777777', fontSize: '0.85rem', textAlign: 'center', maxWidth: 340 }}>
                Caltrans-standard barlists and shop drawings. Sign in to continue.
              </p>
              <SignIn />
            </div>
          </div>
        </SignedOut>
      </ClerkProvider>
      </ErrorBoundary>
    </StrictMode>,
  )
}
