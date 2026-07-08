import type { MetadataRoute } from "next";

/** Canonical host: the apex redirects to www, so all crawler URLs use www. */
const BASE_URL = "https://www.cnstruct.io";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: "/",
    },
    sitemap: `${BASE_URL}/sitemap.xml`,
    host: BASE_URL,
  };
}
