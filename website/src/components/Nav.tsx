import { Wordmark } from "./icons";
import { NAV_LINKS, SITE } from "@/lib/site";

export default function Nav() {
  return (
    <header className="sticky top-0 z-50 border-b border-white/10 bg-charcoal">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5 sm:px-8">
        <a href="#top" aria-label="CNSTRUCT home">
          <Wordmark dark />
        </a>

        <nav className="hidden items-center gap-8 md:flex">
          {NAV_LINKS.map((l) => (
            <a
              key={l.href}
              href={l.href}
              className="text-sm font-medium text-steel transition-colors hover:text-white"
            >
              {l.label}
            </a>
          ))}
        </nav>

        <div className="flex items-center gap-4">
          <a
            href={SITE.appUrl}
            className="hidden text-sm font-medium text-steel transition-colors hover:text-white sm:inline"
          >
            Log in
          </a>
          <a
            href={SITE.appUrl}
            className="rounded-lg bg-white px-4 py-2 text-sm font-semibold text-ink transition-colors hover:bg-white/90"
          >
            Get early access
          </a>
        </div>
      </div>
    </header>
  );
}
