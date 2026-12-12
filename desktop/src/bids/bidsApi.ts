// Vista Bids API client. Uses the app's Clerk token helper; the server limits
// every route to Vista staff (admins).
import { API_BASE, ApiError, authHeaders } from '../api'

export type ReviewStatus = 'new' | 'reviewed' | 'interested' | 'not_interested'
export type ReviewFilter = ReviewStatus | 'all'
export type SortKey = 'value' | 'relevance' | 'deadline' | 'distance'
export type RelevanceFilter = 'all' | 'exclude_unrelated' | 'confirmed' | 'likely' | 'unknown' | 'low' | 'excluded'

export interface Link {
  url: string
  kind: 'posting' | 'advertisement' | 'list' | 'document'
  label: string
  is_project_page: boolean
  platforms: string[]
}

export interface LeadLinks {
  official: Link | null              // null = the source published no usable link
  official_missing_reason: string
  sources: Link[]
  documents: Link[]
}

export interface LeadLocation {
  label: string
  basis: 'listing_place' | 'agency_place'
  is_project_site: boolean           // false = the agency's own city, not the job site
  evidence: string
  precision_note: string
  lat: number
  lon: number
}

export interface Contractor {
  name: string
  role: string
  role_label: string            // Plan holder | Confirmed bidder | Low bidder | Awarded contractor
  relationship: string          // Existing customer | Potential prospect
  is_customer: boolean
  evidence_url: string
  evidence_text: string
  observed_at: string | null
}

export interface Opportunity {
  id: number
  project_id: string
  display_id: string
  title: string
  agency: string
  county: string | null
  cross_county: boolean
  route: string | null
  ad_state: 'advertised' | 'planned' | 'other'
  status_text: string
  key_date: { kind: 'bids_open' | 'expected_advertise' | null; date: string | null; text: string | null }
  rebar: { pounds: number | null; short_tons: number | null; established: boolean; label: string; basis: string }
  structural_concrete_cy: number | null
  estimate_text: string | null
  confidence: { tier: 'confirmed' | 'likely' | 'unknown' | 'low' | 'excluded'; reasons: string[] }
  priority: { label: 'High' | 'Medium' | 'Low'; points: number; reasons: string[] }
  contractors: Contractor[]
  contractor_note: string
  review: { status: ReviewStatus; updated_at: string | null }
  updated_since_review: boolean
  changes_since_review: string[]
  location: LeadLocation | null      // null = no location published by any source
  distance_miles: number | null      // null = unknown location, never "far away"
  within_radius: boolean | null
  links: LeadLinks
  official_url: string
  official_url_kind: string
  sources: { platform: string; source_url: string; last_verified_at: string | null }[]
}

export interface OpportunityList {
  opportunities: Opportunity[]
  counts: Record<ReviewFilter | 'excluded' | 'location_unknown', number>
  counties: string[]
  last_collected_at?: string | null   // last collector run that finished without an error
  origin: { zip: string; label: string } | null
  default_origin_zip: string
  default_radius_miles: number
}

export interface SearchQuery {
  review: ReviewFilter
  county: string
  sort: SortKey
  zip?: string
  radiusMiles?: number | null
  includeUnknownLocation?: boolean
  relevance?: RelevanceFilter
}

async function fail(res: Response): Promise<never> {
  let msg = `${res.status} ${res.statusText}`
  try { msg = (await res.json()).detail ?? msg } catch { /* keep status text */ }
  throw new ApiError(res.status, msg)
}

export async function listOpportunities(query: SearchQuery): Promise<OpportunityList> {
  const { review, county, sort, zip, radiusMiles, includeUnknownLocation, relevance } = query
  const q = new URLSearchParams({ review, sort })
  if (county) q.set('county', county)
  if (zip) q.set('zip', zip)
  if (zip && radiusMiles) q.set('radius_miles', String(radiusMiles))
  if (includeUnknownLocation === false) q.set('include_unknown_location', 'false')
  if (relevance && relevance !== 'all') q.set('relevance', relevance)
  const res = await fetch(`${API_BASE}/api/bids/opportunities?${q}`, { headers: await authHeaders() })
  if (!res.ok) await fail(res)
  return res.json()
}

export async function setReview(id: number, status: ReviewStatus): Promise<void> {
  const res = await fetch(`${API_BASE}/api/bids/opportunities/${id}/review`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify({ status }),
  })
  if (!res.ok) await fail(res)
}
