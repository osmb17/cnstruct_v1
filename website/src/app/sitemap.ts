import type { MetadataRoute } from "next";

/** Canonical host: the apex redirects to www, so all indexed URLs use www. */
const BASE_URL = "https://www.cnstruct.io";

/**
 * Fixed timestamp so builds are deterministic (no Date.now()); bump it when
 * page content changes meaningfully.
 */
const LAST_MODIFIED = "2026-07-07T00:00:00.000Z";

/**
 * Every indexable page on the site. Append new entries here as pages ship,
 * e.g. legal pages:
 *   { url: `${BASE_URL}/privacy`, lastModified: LAST_MODIFIED, changeFrequency: "yearly", priority: 0.3 },
 *   { url: `${BASE_URL}/terms`,   lastModified: LAST_MODIFIED, changeFrequency: "yearly", priority: 0.3 },
 */
const PAGES: MetadataRoute.Sitemap = [
  {
    url: BASE_URL,
    lastModified: LAST_MODIFIED,
    changeFrequency: "weekly",
    priority: 1,
  },
  {
    url: `${BASE_URL}/privacy`,
    lastModified: "2026-12-03T00:00:00.000Z",
    changeFrequency: "yearly",
    priority: 0.3,
  },
];

export default function sitemap(): MetadataRoute.Sitemap {
  return PAGES;
}
