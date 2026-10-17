import { useUser } from '@clerk/clerk-react'
import { IS_LAYOUT_PREVIEW } from './runtime'

// Drafts are scoped to the authenticated Clerk user. With no signed-in user
// there is no identity, so nothing is stored (never a shared anonymous slot).
// The dev-only layout preview (no Clerk at all, never in production builds)
// uses a fixed local identity so the feature can be exercised there.
function useClerkUserId(): string | null {
  const { isLoaded, user } = useUser()
  return isLoaded && user?.id ? user.id : null
}
function usePreviewUserId(): string | null {
  return import.meta.env.DEV ? 'layout-preview' : null
}

// Chosen once at module load (IS_LAYOUT_PREVIEW is a build-time constant), so
// the hook order never changes between renders.
export const useDraftUser = IS_LAYOUT_PREVIEW ? usePreviewUserId : useClerkUserId
