import type { Profile } from '../api'

// The name in the top bar, beside the profile circle (owner sketch 2026-11-07:
// "corresponding company's name", not a hard-coded "Vista Steel").
// Business name first; a one-person shop with no business name sees its own
// name; nothing saved yet (or the profile request failed) shows nothing, so
// the bar never claims a company the account does not have. The profile
// arrives asynchronously, so this runs first with EMPTY_PROFILE.
export function companyLabel(profile: Pick<Profile, 'business_name' | 'detailer_name'>): string {
  const clean = (s: string | null | undefined) => (s ?? '').replace(/\s+/g, ' ').trim()
  return clean(profile.business_name) || clean(profile.detailer_name)
}
