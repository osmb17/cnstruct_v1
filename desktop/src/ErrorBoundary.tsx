import { Component, type ReactNode } from 'react'

/**
 * Catches render/runtime errors anywhere below it and shows a recoverable
 * message instead of a blank white #root. Web safety net; the desktop build
 * benefits too. Wraps the app in main.tsx.
 */
export default class ErrorBoundary extends Component<
  { children: ReactNode },
  { hasError: boolean }
> {
  state = { hasError: false }

  static getDerivedStateFromError() {
    return { hasError: true }
  }

  componentDidCatch(error: unknown) {
    // Visible in the console today; a hook point for an error tracker later.
    console.error('CNSTRUCT UI crashed:', error)
  }

  render() {
    if (!this.state.hasError) return this.props.children
    return (
      <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 24, fontFamily: 'system-ui', color: '#1a1a1a', background: '#f4f4f4' }}>
        <div style={{ maxWidth: 420, textAlign: 'center' }}>
          <span style={{ fontFamily: 'ui-monospace, monospace', fontSize: 12, letterSpacing: '0.14em', textTransform: 'uppercase', color: '#797d82' }}>
            CNSTRUCT
          </span>
          <h1 style={{ fontSize: 22, fontWeight: 700, marginTop: 10 }}>Something went wrong</h1>
          <p style={{ color: '#565a5e', marginTop: 12, lineHeight: 1.6 }}>
            The app hit an unexpected error. Reloading usually fixes it.
          </p>
          <button
            onClick={() => window.location.reload()}
            style={{ marginTop: 20, background: '#141414', color: '#fff', padding: '12px 24px', borderRadius: 10, fontWeight: 600, border: 'none', cursor: 'pointer' }}
          >
            Reload
          </button>
        </div>
      </div>
    )
  }
}
