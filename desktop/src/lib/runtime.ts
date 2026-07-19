// Runtime environment flags.

// Dev-server-only layout preview (main.tsx renders <App/> without the Clerk
// provider, so Clerk components must not mount). Never true in prod builds.
export const IS_LAYOUT_PREVIEW =
  import.meta.env.DEV && import.meta.env.VITE_LAYOUT_PREVIEW === '1'
