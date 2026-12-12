// @vitest-environment jsdom
// The Google side of the Ship-to lookup, against a fake Places library: how the
// Maps script is loaded, what is asked of Places API (New), and what comes back.
// Nothing here reaches Google.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

type Mod = typeof import('./addressLookup')
const prediction = (placeId: string, text: string, formattedAddress: string) => ({
  placeId, text: { text },
  toPlace: () => {
    const place = { formattedAddress: null as string | null, fetchFields: vi.fn(async () => { place.formattedAddress = formattedAddress }) }
    return place
  },
})

let mod: Mod
let tokens = 0
const fetchSuggestions = vi.fn()
beforeEach(async () => {
  vi.resetModules()                                    // a fresh module: the Maps script loads once per page
  mod = await import('./addressLookup')
  tokens = 0
  fetchSuggestions.mockReset()
  fetchSuggestions.mockResolvedValue({
    suggestions: [
      { placePrediction: prediction('p1', '1 Example Way, Testville, CA, USA', '1 Example Way, Testville, CA 90000, USA') },
      { placePrediction: null },                       // a query prediction, not an address: skipped
    ],
  })
})
afterEach(() => {
  document.getElementById(mod.MAPS_SCRIPT_ID)?.remove()
  delete (window as unknown as Record<string, unknown>).google
})

/** What Google's script does once it has loaded: install importLibrary, call back. */
function googleLoads() {
  class AutocompleteSessionToken { n = ++tokens }
  ;(window as unknown as Record<string, unknown>).google = {
    maps: { importLibrary: async (name: string) => (name === 'places'
      ? { AutocompleteSessionToken, AutocompleteSuggestion: { fetchAutocompleteSuggestions: fetchSuggestions } } : {}) },
  }
  ;((window as unknown as Record<string, () => void>)[mod.MAPS_READY_CALLBACK])()
}

describe('Google address lookup', () => {
  it('drops the country from a US address', () => {
    expect(mod.shipToText('1 Example Way, Testville, CA 90000, USA')).toBe('1 Example Way, Testville, CA 90000')
    expect(mod.shipToText(' 1 Example Way, Testville, CA, United States ')).toBe('1 Example Way, Testville, CA')
    expect(mod.shipToText('1 Example Way')).toBe('1 Example Way')
  })

  it('is off when no key is set', () => {
    expect(mod.addressLookupFromEnv()).toBeNull()
  })

  it('loads the Maps script once, asks Places for US addresses, and lists only addresses', async () => {
    const lookup = mod.googleAddressLookup('test-key')
    const first = lookup.suggest('1 Exa')
    const script = document.getElementById(mod.MAPS_SCRIPT_ID) as HTMLScriptElement
    expect(script.src).toContain('https://maps.googleapis.com/maps/api/js?key=test-key')
    expect(script.src).toContain('loading=async')
    googleLoads()
    expect(await first).toEqual([{ id: 'p1', text: '1 Example Way, Testville, CA' }])
    expect(fetchSuggestions).toHaveBeenCalledWith(expect.objectContaining({ input: '1 Exa', includedRegionCodes: ['us'] }))
    await lookup.suggest('1 Exam')
    expect(document.querySelectorAll(`#${mod.MAPS_SCRIPT_ID}`)).toHaveLength(1)
  })

  it('keeps one session token up to a pick, then starts a new one', async () => {
    const lookup = mod.googleAddressLookup('test-key')
    const first = lookup.suggest('1 Exa')
    googleLoads()
    await first
    await lookup.suggest('1 Exam')
    const [a, b] = fetchSuggestions.mock.calls.map((c) => c[0].sessionToken)
    expect(a).toBe(b)
    expect(await lookup.resolve('p1')).toBe('1 Example Way, Testville, CA 90000')     // the full address, with the ZIP
    await expect(lookup.resolve('p1')).rejects.toThrow(/no longer in the list/)       // the pick closed that list
    await lookup.suggest('2 Sam')
    expect(fetchSuggestions.mock.calls[2][0].sessionToken).not.toBe(a)
  })

  it('a script that fails to load stays failed: no second script', async () => {
    const lookup = mod.googleAddressLookup('test-key')
    const first = lookup.suggest('1 Exa')
    document.getElementById(mod.MAPS_SCRIPT_ID)!.dispatchEvent(new Event('error'))
    await expect(first).rejects.toThrow(/did not load/)
    await expect(lookup.suggest('1 Exam')).rejects.toThrow(/did not load/)
    expect(document.querySelectorAll(`#${mod.MAPS_SCRIPT_ID}`)).toHaveLength(1)
  })
})
