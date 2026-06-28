import { SITE } from "@/lib/site";

export default function DownloadSection() {
  const earlyAccess = `mailto:${SITE.contactEmail}?subject=${encodeURIComponent(
    "CNSTRUCT early access",
  )}`;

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
              We&apos;re rolling out access to detailing teams. Tell us about the
              work you do and we&apos;ll get you set up.
            </p>

            <div className="mt-9 flex justify-center">
              <a
                href={earlyAccess}
                className="inline-flex items-center justify-center rounded-xl bg-white px-6 py-3.5 text-sm font-semibold text-ink transition-colors hover:bg-white/90"
              >
                Request early access
              </a>
            </div>

            <p className="mt-8 font-mono text-xs text-white/60">
              Caltrans-standard barlists · built by {SITE.company}
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
