// Markup view configuration: where the Open PDF Studio bundle is hosted.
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
