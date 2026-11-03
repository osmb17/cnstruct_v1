// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import BidSearchPanel, { BidSearchButton } from './BidSearchPanel'
import type { Opportunity, OpportunityList } from './bidsApi'
import * as api from './bidsApi'

vi.mock('./bidsApi', () => ({ listOpportunities: vi.fn(), setReview: vi.fn() }))

// Shapes mirror the server's dashboard view for real Caltrans projects.
const advertised: Opportunity = {
  id: 3, project_id: 'caltrans:05-1K680', display_id: '05-1K6804', title: 'Construct maintenance station.',
  agency: 'Caltrans District 05', county: 'San Luis Obispo', cross_county: false, route: null,
  ad_state: 'advertised', status_text: 'Advertised',
  key_date: { kind: 'bids_open', date: '2026-11-18', text: '2026-11-18' },
  rebar: { pounds: null, short_tons: null, established: false, label: 'Rebar quantity not established', basis: 'no quantity published' },
  structural_concrete_cy: null, estimate_text: null,
  confidence: { tier: 'unknown', reasons: [] },
  priority: { label: 'High', points: 50, reasons: ['advertised now: bids open in 27 days', 'existing customer GRANITE CONSTRUCTION COMPANY listed as plan holder (not proof they will bid)'] },
  contractors: [{ name: 'GRANITE CONSTRUCTION COMPANY', role: 'plan_holder', role_label: 'Plan holder', relationship: 'Existing customer',
                  is_customer: true, evidence_url: 'https://cdotprod.service-now.com/cc?id=cc_advertisement_details&ad_id=05-1K6804&active=true',
                  evidence_text: 'Plan Holders list', observed_at: '2026-10-12' }],
  contractor_note: '', review: { status: 'reviewed', updated_at: '2026-10-22T19:00:00+00:00' },
  updated_since_review: true, changes_since_review: ['due_date'],
  official_url: 'https://cdotprod.service-now.com/cc?id=cc_advertisement_details&ad_id=05-1K6804&active=true',
  official_url_kind: 'advertisement', sources: [{ platform: 'caltrans-ccop', source_url: 'https://ccop.dot.ca.gov/allProjects', last_verified_at: '2026-10-22T19:08:46+00:00' }],
  location: null, distance_miles: null, within_radius: null,
  links: {
    official: { url: 'https://cdotprod.service-now.com/cc?id=cc_advertisement_details&ad_id=05-1K6804&active=true',
                kind: 'advertisement', label: 'official advertisement', is_project_page: true, platforms: ['caltrans-ccop'] },
    official_missing_reason: '',
    sources: [{ url: 'https://ccop.dot.ca.gov/allProjects', kind: 'advertisement', label: 'official advertisement', is_project_page: true, platforms: ['caltrans-ccop'] }],
    documents: [],
  },
}
const planned: Opportunity = {
  ...advertised, id: 1, project_id: 'caltrans:07-2913A', display_id: '07-2913A', title: 'Scour mitigation and bridge rail upgrade',
  agency: 'Caltrans District 07', county: 'Ventura', route: '033', ad_state: 'planned', status_text: 'Planned (24-month advertise look-ahead)',
  key_date: { kind: 'expected_advertise', date: '2027-04-27', text: '4/27/2027 5:00:00 PM' },
  rebar: { pounds: 207640, short_tons: 103.82, established: true, label: '207,640 lb (~103.8 short tons)', basis: 'Caltrans planning estimate' },
  confidence: { tier: 'confirmed', reasons: ['Caltrans look-ahead lists 207,640 lb'] },
  priority: { label: 'Medium', points: 40, reasons: ['Caltrans publishes 207,640 lb'] },
  contractors: [], contractor_note: 'None until Caltrans advertises the project.',
  review: { status: 'new', updated_at: null }, updated_since_review: false, changes_since_review: [],
  official_url: 'https://tableau-public.dot.ca.gov/t/ProjectManagement/views/24-MonthAdvertiseLookAhead/ProjectList',
  official_url_kind: 'look-ahead list',
  location: { label: 'Ojai, Ventura County', basis: 'listing_place', is_project_site: true,
              evidence: 'listing names Ojai', precision_note: 'city-level centroid, not the job site',
              lat: 34.4480, lon: -119.2429 },
  distance_miles: 41.2, within_radius: true,
  links: {
    official: { url: 'https://tableau-public.dot.ca.gov/t/ProjectManagement/views/24-MonthAdvertiseLookAhead/ProjectList',
                kind: 'list', label: 'source list (no per-project page)', is_project_page: false, platforms: ['caltrans-lookahead'] },
    official_missing_reason: '', sources: [], documents: [],
  },
}
const list = (opps: Opportunity[]): OpportunityList => ({
  opportunities: opps, counties: ['San Luis Obispo', 'Ventura'],
  counts: { new: 1, reviewed: 1, interested: 0, not_interested: 0, all: 2, excluded: 0, location_unknown: 1 },
  origin: null, default_origin_zip: '93101', default_radius_miles: 60,
})

const listMock = vi.mocked(api.listOpportunities)
const reviewMock = vi.mocked(api.setReview)

beforeEach(() => {
  listMock.mockResolvedValue(list([advertised, planned]))
  reviewMock.mockResolvedValue(undefined)
})
const onClose = vi.fn()
afterEach(() => { cleanup(); vi.clearAllMocks() })

describe('Vista Bids dashboard', () => {
  it('separates advertised from planned and shows the decision facts', async () => {
    render(<BidSearchPanel onClose={onClose} />)
    const adv = await screen.findByRole('region', { name: 'Advertised now' })
    const row = within(adv).getByTestId('opp-3')
    expect(row.textContent).toContain('Bids open 2026-11-18')
    expect(row.textContent).toContain('GRANITE CONSTRUCTION COMPANY: Plan holder (existing customer)')
    expect(within(row).getByText(/Updated: date moved/)).toBeTruthy()
    expect(within(row).getByRole('link', { name: /Original official advertisement/ }).getAttribute('href')).toBe(advertised.official_url)
    const plan = screen.getByRole('region', { name: 'Planned' })
    expect(within(plan).getByTestId('opp-1').textContent).toContain('207,640 lb (~103.8 short tons)')
    expect(within(plan).getByTestId('opp-1').textContent).toContain('Expected to advertise ~2027-04-27')
  })

  it('never shows a missing quantity as zero', async () => {
    render(<BidSearchPanel onClose={onClose} />)
    const row = await screen.findByTestId('opp-3')
    expect(row.textContent).toContain('Rebar quantity not established')
    expect(row.textContent).not.toMatch(/\b0 lb\b/)
  })

  it('marks a project Interested and reloads', async () => {
    render(<BidSearchPanel onClose={onClose} />)
    const row = await screen.findByTestId('opp-1')
    const group = within(row).getByRole('group', { name: 'Review status for 07-2913A' })
    expect(within(group).getByRole('button', { name: 'New' }).getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(within(group).getByRole('button', { name: 'Interested' }))
    await waitFor(() => expect(reviewMock).toHaveBeenCalledWith(1, 'interested'))
    await waitFor(() => expect(listMock).toHaveBeenCalledTimes(2))
  })

  it('keeps the old status and says so when saving fails', async () => {
    reviewMock.mockRejectedValueOnce(new Error('Admin only'))
    render(<BidSearchPanel onClose={onClose} />)
    const row = await screen.findByTestId('opp-1')
    fireEvent.click(within(row).getByRole('button', { name: 'Reviewed' }))
    expect((await screen.findByRole('alert')).textContent).toContain('Could not save status for 07-2913A: Admin only')
    expect(listMock).toHaveBeenCalledTimes(1)
  })

  it('passes review filter, county and sort to the API', async () => {
    render(<BidSearchPanel onClose={onClose} />)
    await screen.findByTestId('opp-1')
    fireEvent.click(screen.getByRole('tab', { name: /^Interested/ }))
    await waitFor(() => expect(listMock).toHaveBeenLastCalledWith(
      expect.objectContaining({ review: 'interested', county: '', sort: 'relevance' })))
    fireEvent.change(screen.getByLabelText(/County/), { target: { value: 'Ventura' } })
    await waitFor(() => expect(listMock).toHaveBeenLastCalledWith(
      expect.objectContaining({ review: 'interested', county: 'Ventura' })))
    fireEvent.change(screen.getByLabelText(/^Sort/), { target: { value: 'deadline' } })
    await waitFor(() => expect(listMock).toHaveBeenLastCalledWith(
      expect.objectContaining({ sort: 'deadline' })))
  })

  it('shows an access error from the server instead of an empty list', async () => {
    listMock.mockRejectedValueOnce(new Error('Admin only'))
    render(<BidSearchPanel onClose={onClose} />)
    expect((await screen.findByRole('alert')).textContent).toBe('Admin only')
  })

  it('details explain plan holders and list evidence', async () => {
    render(<BidSearchPanel onClose={onClose} />)
    const row = await screen.findByTestId('opp-3')
    fireEvent.click(within(row).getByRole('button', { name: 'Details' }))
    expect(row.textContent).toContain('a plan holder is not necessarily a bidder')
    expect(within(row).getByRole('link', { name: 'evidence' }).getAttribute('href')).toBe(advertised.contractors[0].evidence_url)
  })
})

describe('Bid Search entry point', () => {
  it('is hidden from non-admins and opens for Vista staff', () => {
    const onOpen = vi.fn()
    const { container, rerender } = render(<BidSearchButton isAdmin={false} compact={false} onOpen={onOpen} />)
    expect(container.textContent).toBe('')
    rerender(<BidSearchButton isAdmin compact={false} onOpen={onOpen} />)
    fireEvent.click(screen.getByRole('button', { name: 'Bid Search' }))
    expect(onOpen).toHaveBeenCalledOnce()
  })

  it('keeps an accessible name when compact on phones', () => {
    render(<BidSearchButton isAdmin compact onOpen={vi.fn()} />)
    const b = screen.getByRole('button', { name: 'Bid Search' })
    expect(b.textContent).toBe('')
  })

  it('closes from the close button', async () => {
    render(<BidSearchPanel onClose={onClose} />)
    await screen.findByTestId('opp-1')
    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(onClose).toHaveBeenCalledOnce()
  })
})

describe('original posting links', () => {
  it('links to the agency page and says when the link is only a list', async () => {
    render(<BidSearchPanel onClose={onClose} />)
    const adv = await screen.findByTestId('opp-3')
    const link = within(adv).getByRole('link', { name: /Original official advertisement/ })
    expect(link.getAttribute('href')).toBe(advertised.links.official!.url)
    expect(link.getAttribute('target')).toBe('_blank')

    const plan = screen.getByTestId('opp-1')
    expect(within(plan).getByRole('link', { name: /source list \(no per-project page\)/ })).toBeTruthy()
  })

  it('prints a reason instead of a dead link when the source published none', async () => {
    const noLink: Opportunity = {
      ...advertised, id: 9, official_url: '',
      links: { official: null, official_missing_reason: 'No usable link published by the source',
               sources: [], documents: [] },
    }
    listMock.mockResolvedValue(list([noLink]))
    render(<BidSearchPanel onClose={onClose} />)
    const row = await screen.findByTestId('opp-9')
    expect(within(row).queryByRole('link', { name: /Original/ })).toBeNull()
    expect(row.textContent).toContain('No usable link published by the source')
  })
})

describe('ZIP and radius search', () => {
  it('sends zip and radius only after the search is submitted', async () => {
    render(<BidSearchPanel onClose={onClose} />)
    await screen.findByTestId('opp-1')
    fireEvent.change(screen.getByLabelText(/Search from ZIP code/), { target: { value: '931' } })
    expect(listMock).toHaveBeenLastCalledWith(expect.objectContaining({ zip: '' }))

    fireEvent.change(screen.getByLabelText(/Search from ZIP code/), { target: { value: '93101' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))
    await waitFor(() => expect(listMock).toHaveBeenLastCalledWith(
      expect.objectContaining({ zip: '93101', radiusMiles: 60 })))

    fireEvent.change(screen.getByLabelText(/^Within/), { target: { value: '100' } })
    await waitFor(() => expect(listMock).toHaveBeenLastCalledWith(
      expect.objectContaining({ zip: '93101', radiusMiles: 100 })))
  })

  it('cannot sort by distance until a ZIP is applied', async () => {
    render(<BidSearchPanel onClose={onClose} />)
    await screen.findByTestId('opp-1')
    const sort = screen.getByLabelText(/^Sort/) as HTMLSelectElement
    expect(within(sort).getByRole('option', { name: /Distance/ }).getAttribute('disabled')).not.toBeNull()

    fireEvent.change(screen.getByLabelText(/Search from ZIP code/), { target: { value: '93101' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))
    await waitFor(() => expect(within(sort).getByRole('option', { name: 'Distance' })
      .getAttribute('disabled')).toBeNull())
  })

  it('shows a distance for a located lead and says so for one without a location', async () => {
    render(<BidSearchPanel onClose={onClose} />)
    const plan = await screen.findByTestId('opp-1')
    expect(plan.textContent).toContain('Ojai, Ventura County')
    expect(plan.textContent).toContain('41.2 mi')
    expect(screen.getByTestId('opp-3').textContent).toContain('Location not published')
  })

  it('marks an agency location as not the job site', async () => {
    const atAgency: Opportunity = {
      ...advertised, id: 8,
      location: { label: 'Oxnard, Ventura County', basis: 'agency_place', is_project_site: false,
                  evidence: 'City of Oxnard is based in Oxnard, Ventura County',
                  precision_note: "agency's own location; the work may be anywhere in its jurisdiction",
                  lat: 34.1517, lon: -119.1701 },
      distance_miles: 35.8, within_radius: true,
    }
    listMock.mockResolvedValue(list([atAgency]))
    render(<BidSearchPanel onClose={onClose} />)
    const row = await screen.findByTestId('opp-8')
    expect(row.textContent).toContain('(agency location)')
  })

  it('keeps unlocated leads unless the estimator opts out', async () => {
    render(<BidSearchPanel onClose={onClose} />)
    await screen.findByTestId('opp-1')
    const box = screen.getByLabelText(/Include leads with no published location/)
    expect((box as HTMLInputElement).checked).toBe(true)
    fireEvent.click(box)
    await waitFor(() => expect(listMock).toHaveBeenLastCalledWith(
      expect.objectContaining({ includeUnknownLocation: false })))
  })
})

describe('relevance filtering', () => {
  it('hides non-construction work by default and says how many', async () => {
    listMock.mockResolvedValue({ ...list([advertised]), counts: {
      new: 1, reviewed: 1, interested: 0, not_interested: 0, all: 2, excluded: 1, location_unknown: 1 } })
    render(<BidSearchPanel onClose={onClose} />)
    await screen.findByTestId('opp-3')
    expect(listMock).toHaveBeenLastCalledWith(expect.objectContaining({ relevance: 'exclude_unrelated' }))
    expect(screen.getByText(/1 listing hidden as not construction work/)).toBeTruthy()
  })

  it('can show everything found', async () => {
    render(<BidSearchPanel onClose={onClose} />)
    await screen.findByTestId('opp-1')
    fireEvent.change(screen.getByLabelText(/Scope/), { target: { value: 'all' } })
    await waitFor(() => expect(listMock).toHaveBeenLastCalledWith(
      expect.objectContaining({ relevance: 'all' })))
  })
})
