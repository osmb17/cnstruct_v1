import { SITE } from "@/lib/site";

export default function DownloadSection() {
  return (
    <section id="get-started" className="border-t border-line bg-bg-alt">
      <div className="mx-auto max-w-6xl px-5 py-20 sm:px-8 sm:py-24">
        <div className="relative overflow-hidden rounded-3xl bg-charcoal px-6 py-14 text-center text-white sm:px-12">
          <div className="bg-grid-dark bg-grid-fade pointer-events-none absolute inset-0" />
          <div className="hero-glow pointer-events-none absolute inset-0" />
          <div className="relative mx-auto max-w-2xl">
            <h2 className="text-3xl font-bold tracking-tight sm:text-4xl">
              Get early access to CNSTRUCT.
            </h2>
            <p className="mt-4 text-lg text-white/65">
              Be one of the first teams on CNSTRUCT. Sign up, enter your
              project dimensions, and generate Caltrans-standard barlists and
              shop drawings right in your browser.
            </p>

            <div className="mt-9 flex justify-center">
              <a
                href={SITE.appUrl}
                className="inline-flex items-center justify-center rounded-xl bg-white px-6 py-3.5 text-sm font-semibold text-ink transition-colors hover:bg-white/90"
              >
                Early access
              </a>
            </div>

            <p className="mt-8 font-mono text-xs text-white/60">
              Caltrans-standard barlists & shop drawings · built by {SITE.company}
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
