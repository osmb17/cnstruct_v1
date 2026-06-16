import { Wordmark } from "./icons";
import { SITE } from "@/lib/site";

const COLUMNS: { heading: string; links: { href: string; label: string }[] }[] = [
  {
    heading: "Product",
    links: [
      { href: "#product", label: "Overview" },
      { href: "#how", label: "How it works" },
      { href: "#structures", label: "Structures" },
      { href: "#why", label: "Why CNSTRUCT" },
    ],
  },
  {
    heading: "Company",
    links: [
      { href: "#investors", label: "For investors" },
      { href: `mailto:${SITE.contactEmail}`, label: "Contact" },
    ],
  },
  {
    heading: "Get started",
    links: [
      { href: "#download", label: "Download" },
      {
        href: `mailto:${SITE.contactEmail}?subject=Early%20access%20%E2%80%94%20CNSTRUCT`,
        label: "Request early access",
      },
    ],
  },
];

export default function Footer() {
  return (
    <footer className="bg-black text-white">
      <div className="mx-auto grid max-w-6xl grid-cols-1 gap-12 px-5 py-16 sm:px-8 md:grid-cols-[1.4fr_1fr_1fr_1fr]">
        <div>
          <Wordmark dark />
          <p className="mt-4 max-w-xs text-sm leading-relaxed text-white/55">
            {SITE.tagline}
          </p>
          <p className="mt-4 font-mono text-xs text-white/40">
            Built by {SITE.company}
          </p>
        </div>

        {COLUMNS.map((col) => (
          <div key={col.heading}>
            <h3 className="font-mono text-xs uppercase tracking-widest text-white/40">
              {col.heading}
            </h3>
            <ul className="mt-4 space-y-3">
              {col.links.map((l) => (
                <li key={l.label}>
                  <a
                    href={l.href}
                    className="text-sm text-steel transition-colors hover:text-white"
                  >
                    {l.label}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>

      <div className="border-t border-white/10">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 px-5 py-6 sm:flex-row sm:items-center sm:justify-between sm:px-8">
          <p className="font-mono text-xs text-white/40">
            © {SITE.company}. All rights reserved.
          </p>
          <p className="font-mono text-xs text-white/40">{SITE.domain}</p>
        </div>
      </div>
    </footer>
  );
}
