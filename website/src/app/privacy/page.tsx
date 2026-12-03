import type { Metadata } from "next";
import Nav from "@/components/Nav";
import Footer from "@/components/Footer";
import { SITE } from "@/lib/site";

export const metadata: Metadata = {
  title: "Privacy policy",
  description: `How ${SITE.name} handles your information.`,
  alternates: { canonical: `https://www.${SITE.domain}/privacy` },
};

const UPDATED = "December 3, 2026";

const SECTIONS: { heading: string; items: React.ReactNode[] }[] = [
  {
    heading: "What we collect",
    items: [
      "Your name and email when you sign in.",
      "The job details, dimensions and structure inputs you enter.",
      "Drawings and files you upload, and the barlists, shop drawings and exports made from them.",
      "Basic logs (time, page, errors) to keep the app working.",
    ],
  },
  {
    heading: "Gmail (Front Desk)",
    items: [
      "The company owner can connect one company Gmail inbox so bid requests and drawings show up in Front Desk.",
      "Access is read-only. We never send, delete, label or change email.",
      "We only read the inbox that was connected. We never ask other users for their Gmail.",
      <>
        Our use of data from Google APIs follows the{" "}
        <a
          href="https://developers.google.com/terms/api-services-user-data-policy"
          className="underline underline-offset-4 hover:text-ink"
        >
          Google API Services User Data Policy
        </a>
        , including its Limited Use rules. Gmail data is used only to run Front
        Desk. It is not sold, not used for ads, and not used to train AI models.
      </>,
      "You can disconnect at any time from your Google account settings.",
    ],
  },
  {
    heading: "How we use it",
    items: [
      "To make your barlists, shop drawings and quotes.",
      "To read drawings and emails, some pages are sent to an AI service (Anthropic). Under its terms that data is not used to train its models.",
      "To fix problems and improve the app.",
    ],
  },
  {
    heading: "Who we share it with",
    items: [
      "Nobody buys your data. We don't sell it or use it for ads.",
      "We use cloud providers to host the app and store files. They only process data to run the service.",
      "We share information if the law requires it.",
    ],
  },
  {
    heading: "Keeping and deleting",
    items: [
      "We keep your data while your account is open.",
      `Email ${SITE.contactEmail} to get a copy of your data or have it deleted.`,
    ],
  },
];

export default function PrivacyPage() {
  return (
    <>
      <Nav />
      <main className="flex-1">
        <section className="mx-auto max-w-3xl px-5 py-20 sm:px-8 sm:py-28">
          <h1 className="text-4xl font-bold tracking-tight text-ink sm:text-5xl">
            Privacy policy
          </h1>
          <p className="mt-4 font-mono text-xs text-muted">Updated {UPDATED}</p>
          <p className="mt-8 text-lg leading-relaxed text-muted">
            {SITE.name} is built by {SITE.company}. This page says what we
            collect, why, and what we never do with it.
          </p>

          {SECTIONS.map((s) => (
            <div key={s.heading} className="mt-12">
              <h2 className="text-2xl font-semibold tracking-tight text-ink">
                {s.heading}
              </h2>
              <ul className="mt-4 list-disc space-y-2 pl-5 leading-relaxed text-muted">
                {s.items.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </div>
          ))}

          <div className="mt-12">
            <h2 className="text-2xl font-semibold tracking-tight text-ink">
              Questions
            </h2>
            <p className="mt-4 leading-relaxed text-muted">
              Email{" "}
              <a
                href={`mailto:${SITE.contactEmail}`}
                className="underline underline-offset-4 hover:text-ink"
              >
                {SITE.contactEmail}
              </a>
              .
            </p>
          </div>
        </section>
      </main>
      <Footer />
    </>
  );
}
