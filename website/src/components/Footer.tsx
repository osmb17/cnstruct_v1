import { Wordmark } from "./icons";
import { NAV_LINKS, SITE } from "@/lib/site";

export default function Footer() {
  return (
    <footer className="bg-black text-white">
      <div className="mx-auto flex max-w-6xl flex-col gap-8 px-5 py-12 sm:px-8 md:flex-row md:items-center md:justify-between">
        <div>
          <Wordmark dark />
          <p className="mt-3 max-w-xs text-sm text-white/50">{SITE.tagline}</p>
        </div>

        <nav className="flex flex-wrap gap-x-7 gap-y-2">
          {NAV_LINKS.map((l) => (
            <a
              key={l.href}
              href={l.href}
              className="text-sm text-steel transition-colors hover:text-white"
            >
              {l.label}
            </a>
          ))}
          <a
            href={`mailto:${SITE.contactEmail}`}
            className="text-sm text-steel transition-colors hover:text-white"
          >
            Contact
          </a>
        </nav>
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
