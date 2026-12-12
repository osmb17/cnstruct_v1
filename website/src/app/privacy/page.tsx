import type { Metadata } from "next";
import Nav from "@/components/Nav";
import Footer from "@/components/Footer";
import { SITE } from "@/lib/site";

export const metadata: Metadata = {
  title: "Privacy policy",
  description: `How ${SITE.name} handles your information.`,
  alternates: { canonical: `https://www.${SITE.domain}/privacy` },
};

/** Bump REVISION and UPDATED together whenever the policy text changes. */
const REVISION = "1";
const UPDATED = "December 3, 2026";

/** Shop-drawing title block: the policy is issued like any other sheet. */
const TITLE_BLOCK: { k: string; v: string }[] = [
  { k: "Sheet", v: "Privacy policy" },
  { k: "Project", v: SITE.name },
  { k: "Drawn by", v: SITE.company },
  { k: "Rev", v: REVISION },
  { k: "Date", v: UPDATED },
];

const GMAIL_FACTS: { title: string; body: string }[] = [
  {
    title: "Read-only",
    body: "We never send, delete, label or change email.",
  },
  {
    title: "One inbox",
    body: "Only the company inbox the owner connects. We never ask other users for their Gmail.",
  },
  {
    title: "Front Desk only",
    body: "Gmail data is not sold, not used for ads and not used to train AI models.",
  },
];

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
      <>
        Email{" "}
        <a href={`mailto:${SITE.contactEmail}`} className="link">
          {SITE.contactEmail}
        </a>{" "}
        to get a copy of your data or have it deleted.
      </>,
    ],
  },
];

function Row({ heading, children }: { heading: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-4 border-t border-line py-10 first:border-t-0 md:grid-cols-[14rem_1fr] md:gap-10">
      <h2 className="text-xl font-semibold tracking-tight text-ink">{heading}</h2>
      <div>{children}</div>
    </div>
  );
}

function Bullets({ items }: { items: React.ReactNode[] }) {
  return (
    <ul className="space-y-3 text-[1.0625rem] leading-relaxed text-muted">
      {items.map((item, i) => (
        <li key={i} className="relative pl-6">
          {/* a short bar in section, standing in for a bullet */}
          <span aria-hidden="true" className="absolute left-0 top-[0.7em] h-[3px] w-3 rounded-full bg-ink/70" />
          {item}
        </li>
      ))}
    </ul>
  );
}

export default function PrivacyPage() {
  return (
    <>
      <Nav />
      <main className="flex-1">
        {/* Header: title + drawing title block */}
        <section className="relative overflow-hidden bg-bg-alt">
          <div aria-hidden="true" className="hero-bar-bends pointer-events-none absolute inset-0" />
          <div className="relative mx-auto grid max-w-6xl items-end gap-12 px-5 pt-20 pb-24 sm:px-8 sm:pt-28 lg:grid-cols-[1fr_22rem]">
            <div className="animate-rise">
              <h1 className="text-5xl font-bold leading-[1.02] tracking-tight text-ink sm:text-7xl">
                Privacy policy
              </h1>
              <p className="mt-6 max-w-xl text-pretty text-lg leading-relaxed text-muted">
                {SITE.name} is built by {SITE.company}. This sheet says what we
                collect, why, and what we never do with it.
              </p>
            </div>

            <dl className="animate-rise border-2 border-ink bg-panel font-mono text-sm shadow-[6px_6px_0_0_rgba(20,20,20,0.12)]">
              {TITLE_BLOCK.map((r) => (
                <div key={r.k} className="grid grid-cols-[6.5rem_1fr] border-b border-ink/25 last:border-b-0">
                  <dt className="border-r border-ink/25 px-3 py-2 text-faint">{r.k}</dt>
                  <dd className="px-3 py-2 font-semibold text-ink">{r.v}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        {/* The sheet */}
        <section className="bg-bg">
          <div className="mx-auto max-w-6xl px-5 py-16 sm:px-8 sm:py-20">
            <div className="rounded-2xl border border-line bg-panel px-6 sm:px-12">
              <Row heading={SECTIONS[0].heading}>
                <Bullets items={SECTIONS[0].items} />
              </Row>
            </div>

            {/* Gmail: why this page exists, so it gets the dark band */}
            <div className="relative mt-8 overflow-hidden rounded-2xl bg-charcoal px-6 py-12 text-white sm:px-12">
              <div aria-hidden="true" className="bg-grid-dark pointer-events-none absolute inset-0 opacity-60" />
              <div className="relative">
                <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
                  Gmail in Front Desk
                </h2>
                <p className="mt-3 max-w-2xl leading-relaxed text-white/70">
                  The company owner can connect one company Gmail inbox so bid
                  requests and drawings show up in Front Desk.
                </p>

                <div className="mt-8 grid gap-px overflow-hidden rounded-xl bg-white/15 md:grid-cols-3">
                  {GMAIL_FACTS.map((f) => (
                    <div key={f.title} className="bg-charcoal p-6">
                      <p className="text-lg font-semibold">{f.title}</p>
                      <p className="mt-2 text-sm leading-relaxed text-white/70">{f.body}</p>
                    </div>
                  ))}
                </div>

                <p className="mt-8 max-w-3xl text-sm leading-relaxed text-white/70">
                  Our use of data from Google APIs follows the{" "}
                  <a
                    href="https://developers.google.com/terms/api-services-user-data-policy"
                    className="text-white underline underline-offset-4 hover:text-white/80"
                  >
                    Google API Services User Data Policy
                  </a>
                  , including its Limited Use rules. You can disconnect at any
                  time from your Google account settings.
                </p>
              </div>
            </div>

            <div className="mt-8 rounded-2xl border border-line bg-panel px-6 sm:px-12">
              {SECTIONS.slice(1).map((s) => (
                <Row key={s.heading} heading={s.heading}>
                  <Bullets items={s.items} />
                </Row>
              ))}
              <Row heading="Questions">
                <p className="text-[1.0625rem] leading-relaxed text-muted">
                  Email{" "}
                  <a href={`mailto:${SITE.contactEmail}`} className="link">
                    {SITE.contactEmail}
                  </a>
                  .
                </p>
              </Row>
            </div>
          </div>
        </section>
      </main>
      <Footer />
    </>
  );
}
