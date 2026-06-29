import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { ClerkProvider, SignedIn, SignedOut, SignIn } from '@clerk/clerk-react'
import './index.css'
import App from './App.tsx'

// Clerk publishable key (public — safe to ship in the client bundle).
// Set in .env.local for dev and in the Vercel project env for production.
const PUBLISHABLE_KEY = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY as string | undefined

const root = createRoot(document.getElementById('root')!)

if (!PUBLISHABLE_KEY) {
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
      <ClerkProvider
        publishableKey={PUBLISHABLE_KEY}
        afterSignOutUrl="/"
        appearance={{
          variables: {
            colorPrimary: '#141414',
            borderRadius: '0.5rem',
            fontFamily: 'inherit',
          },
        }}
      >
        {/* Signed in: the full app. Signed out: a centered sign-in card. */}
        <SignedIn>
          <App />
        </SignedIn>
        <SignedOut>
          <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 24 }}>
            <SignIn />
          </div>
        </SignedOut>
      </ClerkProvider>
    </StrictMode>,
  )
}
