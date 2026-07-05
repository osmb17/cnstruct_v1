// Runtime host detection.
//
// The same frontend bundle ships two ways:
//   * Web (Vercel)   — gated behind Clerk sign-in (see main.tsx).
//   * Desktop (Tauri) — a local tool talking to a bundled FastAPI sidecar that
//     requires no auth (api/auth.py: require_user is a no-op without CLERK_DOMAIN).
//
// Clerk cannot initialize inside the Tauri webview (the app CSP intentionally
// allows only 'self' + the local sidecar, not Clerk's script/API domains), so
// on desktop we skip the Clerk provider entirely and render the app directly.
// Tauri v2 injects both `window.isTauri` (official, documented flag) and
// `__TAURI_INTERNALS__` (the IPC bridge) into the webview before app code runs,
// so this is true synchronously at module load. Check both for robustness.
export const IS_TAURI =
  typeof window !== 'undefined' &&
  ('isTauri' in window || '__TAURI_INTERNALS__' in window)

// Dev-server-only layout preview (main.tsx renders <App/> without the Clerk
// provider, so Clerk components must not mount). Never true in prod builds.
export const IS_LAYOUT_PREVIEW =
  import.meta.env.DEV && import.meta.env.VITE_LAYOUT_PREVIEW === '1'
