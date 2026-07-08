import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { SITE } from "@/lib/site";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

const title = `${SITE.name} · ${SITE.tagline}`;
const description =
  "CNSTRUCT transforms field dimensions into accurate Caltrans-standard rebar barlists and shop drawings for civil and structural detailing teams.";
// Canonical host: the apex 308-redirects to www, so www is the URL of record.
const canonicalUrl = `https://www.${SITE.domain}`;

export const metadata: Metadata = {
  metadataBase: new URL(canonicalUrl),
  title: {
    default: title,
    template: `%s · ${SITE.name}`,
  },
  description,
  applicationName: SITE.name,
  keywords: [
    "rebar",
    "rebar detailing",
    "barlist",
    "Caltrans standard plans",
    "reinforcing steel",
    "rebar fabrication",
    "structural detailing",
    "concrete structures",
  ],
  authors: [{ name: SITE.company }],
  alternates: {
    canonical: canonicalUrl,
  },
  openGraph: {
    title,
    description,
    url: canonicalUrl,
    siteName: SITE.name,
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title,
    description,
  },
  robots: { index: true, follow: true },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col bg-bg text-ink">{children}</body>
    </html>
  );
}
