// Vista Bids API client. Uses the app's Clerk token helper; the server limits
// every route to Vista staff (admins).
import { API_BASE, ApiError, authHeaders } from '../api'

export type ReviewStatus = 'new' | 'reviewed' | 'interested' | 'not_interested'
export type ReviewFilter = ReviewStatus | 'all'
export type SortKey = 'value' | 'relevance' | 'deadline'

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
  confidence: { tier: 'confirmed' | 'likely' | 'unknown' | 'low'; reasons: string[] }
  priority: { label: 'High' | 'Medium' | 'Low'; points: number; reasons: string[] }
  contractors: Contractor[]
  contractor_note: string
  review: { status: ReviewStatus; updated_at: string | null }
  updated_since_review: boolean
  changes_since_review: string[]
  official_url: string
  official_url_kind: string
  sources: { platform: string; source_url: string; last_verified_at: string | null }[]
}

export interface OpportunityList {
  opportunities: Opportunity[]
  counts: Record<ReviewFilter, number>
  counties: string[]
  last_collected_at?: string | null   // last collector run that finished without an error
}

async function fail(res: Response): Promise<never> {
  let msg = `${res.status} ${res.statusText}`
  try { msg = (await res.json()).detail ?? msg } catch { /* keep status text */ }
  throw new ApiError(res.status, msg)
}

export async function listOpportunities(review: ReviewFilter, county: string, sort: SortKey): Promise<OpportunityList> {
  const q = new URLSearchParams({ review, sort })
  if (county) q.set('county', county)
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
