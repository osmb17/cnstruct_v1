// PDF Studio in Takeoff: where the Open PDF Studio bundle is hosted (its own
// static host, markup-host/), and whether that address may be framed.
const withSlash = (u: string) => (u && !u.endsWith('/') ? `${u}/` : u)

/** Base URL of the hosted bundle, always ending in "/" ('' when unset). */
export const MARKUP_BUNDLE_URL: string = withSlash(((import.meta.env.VITE_MARKUP_BUNDLE_URL as string | undefined) ?? '').trim())
export const MARKUP_OPS_VERSION: string = ((import.meta.env.VITE_MARKUP_OPS_VERSION as string | undefined) ?? '').trim()
/** Corresponding source of the hosted bundle (AGPL notice). */
export const OPS_SOURCE_URL = `https://github.com/OpenAEC-Foundation/open-pdf-studio/tree/v${MARKUP_OPS_VERSION}`

export function bundleOrigin(url: string): string {
  return new URL(url).origin
}

/** The iframe src: the host page plus a hash telling the bundle who its parent is and which document to open. */
export function frameSrc(bundleUrl: string, parentOrigin: string, ref: string): string {
  const q = new URLSearchParams({ ouder: parentOrigin, app: 'pdf', bestand: ref, taal: 'en' })
  return `${withSlash(bundleUrl)}index.html#${q.toString()}`
}

/** Whether `url` may be framed: an absolute https address, or http on this
 *  computer (localhost, 127.0.0.1) while the page itself is not https. Never
 *  cnstruct's own origin (an empty or relative URL would resolve to it), never a
 *  cnstruct.io host (the bundle lives on its own address), never credentials. */
export function markupBundleUsable(url: string,
  page: Pick<Location, 'origin' | 'protocol'> = window.location): boolean {
  let u: URL
  try {
    u = new URL(url)
  } catch {
    return false
  }
  const host = u.hostname.toLowerCase()
  if (u.username || u.password || u.origin === page.origin) return false
  if (host === 'cnstruct.io' || host.endsWith('.cnstruct.io')) return false
  if (u.protocol === 'https:') return true
  return u.protocol === 'http:' && page.protocol !== 'https:' && (host === 'localhost' || host === '127.0.0.1')
}
