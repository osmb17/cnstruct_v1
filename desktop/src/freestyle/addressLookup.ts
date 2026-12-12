// Bar Entry: Google address lookup for the Ship-to field.
//
// Owner 2026-11-28: "google lookup adresses". As the detailer types, Google
// suggests addresses; picking one fills the field with Google's full address.
// It uses Places API (New) through the Maps JavaScript API, and it runs only
// when VITE_GOOGLE_MAPS_API_KEY holds a browser key (Maps JavaScript API and
// Places API (New) enabled, restricted to the app's own sites). Without a key,
// or if Google does not load, Ship-to is the plain text field it always was.
// Only what is typed in Ship-to goes to Google; nothing else from the job.

export interface AddressSuggestion { id: string; text: string }
export interface AddressLookup {
  /** Up to five addresses for what has been typed so far. */
  suggest(input: string): Promise<AddressSuggestion[]>
  /** The full address of a picked suggestion. Ends Google's lookup session. */
  resolve(id: string): Promise<string>
}

/** Suggestions are US addresses only: Vista Steel ships within the US. */
export const LOOKUP_REGIONS = ['us']
export const MAX_SUGGESTIONS = 5

/** Google's address as a ship-to line: the country is left off ("..., CA 93001"). */
export const shipToText = (address: string): string => address.trim().replace(/,\s*(USA|United States)$/, '')

// The part of Places API (New) used here, typed locally (no @types/google.maps).
interface PlacePrediction { placeId: string; text: { text: string }; toPlace(): GooglePlace }
interface GooglePlace { formattedAddress?: string | null; fetchFields(req: { fields: string[] }): Promise<unknown> }
interface PlacesLibrary {
  AutocompleteSessionToken: new () => object
  AutocompleteSuggestion: {
    fetchAutocompleteSuggestions(req: { input: string; sessionToken: object; includedRegionCodes: string[] }):
      Promise<{ suggestions: { placePrediction: PlacePrediction | null }[] }>
  }
}
type MapsWindow = Window & Record<string, unknown> & { google?: { maps?: { importLibrary?: (name: string) => Promise<unknown> } } }

export const MAPS_SCRIPT_ID = 'cnstruct-google-maps'
export const MAPS_READY_CALLBACK = '__cnstructMapsReady'
let places: Promise<PlacesLibrary> | null = null

/** Loads the Maps JavaScript API once per page. A failed load stays failed: the
 *  field falls back to plain text instead of adding a script on every keystroke. */
function loadPlaces(key: string): Promise<PlacesLibrary> {
  places ??= new Promise<PlacesLibrary>((resolve, reject) => {
    const w = window as unknown as MapsWindow
    w[MAPS_READY_CALLBACK] = () => {
      const importLibrary = w.google?.maps?.importLibrary
      if (!importLibrary) { reject(new Error('Google Maps loaded without importLibrary')); return }
      importLibrary('places').then((lib) => resolve(lib as PlacesLibrary), reject)
    }
    const s = document.createElement('script')
    s.id = MAPS_SCRIPT_ID
    s.async = true
    s.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&v=weekly&loading=async&callback=${MAPS_READY_CALLBACK}`
    s.onerror = () => reject(new Error('Google Maps did not load'))
    document.head.appendChild(s)
  })
  return places
}

/** The lookup against Google. One session token covers the typing up to a pick,
 *  which is how Google groups (and bills) one address lookup. */
export function googleAddressLookup(key: string): AddressLookup {
  let token: object | null = null
  const listed = new Map<string, PlacePrediction>()
  return {
    async suggest(input) {
      const lib = await loadPlaces(key)
      token ??= new lib.AutocompleteSessionToken()
      const { suggestions } = await lib.AutocompleteSuggestion.fetchAutocompleteSuggestions({
        input, sessionToken: token, includedRegionCodes: LOOKUP_REGIONS,
      })
      return suggestions.flatMap((s) => (s.placePrediction ? [s.placePrediction] : [])).slice(0, MAX_SUGGESTIONS).map((p) => {
        listed.set(p.placeId, p)
        return { id: p.placeId, text: shipToText(p.text.text) }
      })
    },
    async resolve(id) {
      const p = listed.get(id)
      if (!p) throw new Error('That address is no longer in the list.')
      const place = p.toPlace()
      await place.fetchFields({ fields: ['formattedAddress'] })
      token = null                                   // the pick ends this session; the next lookup starts a new one
      listed.clear()
      return shipToText(place.formattedAddress || p.text.text)
    },
  }
}

/** The lookup this build runs with, or null when no key is set. */
export function addressLookupFromEnv(): AddressLookup | null {
  const key = ((import.meta.env.VITE_GOOGLE_MAPS_API_KEY as string | undefined) ?? '').trim()
  return key ? googleAddressLookup(key) : null
}
