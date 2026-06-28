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
  "CNSTRUCT turns structure geometry into a fabrication-ready, Caltrans-standard rebar barlist: bar marks, sizes, quantities, cut lengths, bend types, and leg dimensions. A deterministic engine for civil and structural detailing teams.";

export const metadata: Metadata = {
  metadataBase: new URL(`https://${SITE.domain}`),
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
  openGraph: {
    title,
    description,
    url: `https://${SITE.domain}`,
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
