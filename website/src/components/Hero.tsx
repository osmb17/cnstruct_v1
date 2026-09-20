import { Check } from "./icons";
import { SITE } from "@/lib/site";

const TRUST = [
  "Every bar calculated, every step explained",
  "Implements Caltrans Standard Plans",
  "Fabrication-ready output",
];

export default function Hero() {
  return (
    <section id="top" className="relative overflow-hidden bg-bg-alt">
      <div aria-hidden="true" className="hero-bar-bends pointer-events-none absolute inset-0" />

      <div className="relative mx-auto max-w-6xl px-5 pt-20 pb-28 sm:px-8 sm:pt-28 sm:pb-40">
        <div className="mx-auto max-w-3xl text-center">
          <span className="animate-rise inline-flex items-center gap-2 rounded-full border border-line-strong bg-white px-3.5 py-1.5 font-mono text-xs tracking-tight text-muted">
            <span className="h-1.5 w-1.5 rounded-full bg-ink" />
            Rebar detailing software for civil & structural teams
          </span>

          <h1 className="animate-rise mt-7 text-balance text-4xl font-bold leading-[1.05] tracking-tight text-ink sm:text-6xl">
            From field dimensions to a fabrication-ready barlist and{" "}
            <span className="relative whitespace-nowrap">
              shop drawing
              <span className="absolute -bottom-1 left-0 h-[3px] w-full bg-ink/15" />
            </span>{" "}
            in seconds.
          </h1>

          <p className="animate-rise mx-auto mt-6 max-w-2xl text-pretty text-lg leading-relaxed text-muted">
            CNSTRUCT transforms field dimensions into accurate Caltrans-standard
            rebar barlists and shop drawings. Select the Caltrans structure you
            need to build, enter your project dimensions, and instantly generate
            a complete barlist with a shop drawing built to Caltrans standards.
          </p>

          <div className="animate-rise mt-9 flex flex-col items-center gap-4">
            <a
              href={SITE.appUrl}
              className="inline-flex items-center justify-center rounded-xl bg-ink px-6 py-3.5 text-sm font-semibold text-white transition-colors hover:bg-black"
            >
              Early access
            </a>
            <a
              href="#how"
              className="text-sm font-medium text-muted underline-offset-4 transition-colors hover:text-ink hover:underline"
            >
              See how it works ↓
            </a>
          </div>

          <ul className="animate-rise mx-auto mt-10 flex max-w-2xl flex-col items-center justify-center gap-x-7 gap-y-2 text-sm text-muted sm:flex-row sm:flex-wrap">
            {TRUST.map((t) => (
              <li key={t} className="inline-flex items-center gap-2">
                <Check className="h-4 w-4 text-ink" />
                {t}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}
