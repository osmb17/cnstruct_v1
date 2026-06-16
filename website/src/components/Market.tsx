import { SITE } from "@/lib/site";
import { ArrowRight } from "./icons";

const ROADMAP = [
  { phase: "Now", label: "Caltrans standard plans", note: "18 structure templates" },
  { phase: "Next", label: "Multi-DOT coverage", note: "WSDOT · ODOT · TxDOT" },
  { phase: "Pro", label: "PDF intake → barlist", note: "Plan sheet to parametric model" },
];

export default function Market() {
  return (
    <section id="investors" className="bg-black text-white">
      <div className="reveal mx-auto max-w-6xl px-5 py-20 sm:px-8 sm:py-28">
        <div className="max-w-3xl">
          <span className="font-mono text-xs uppercase tracking-widest text-white/40">
            For investors & partners
          </span>
          <h2 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">
            A wedge into a market that still runs on spreadsheets.
          </h2>
          <p className="mt-5 text-lg leading-relaxed text-white/70">
            Every cast-in-place concrete structure on a public-works job needs a
            rebar barlist, and most are still produced by hand by a small number
            of specialists. CNSTRUCT turns that specialized, error-prone work
            into software — starting with California&apos;s Caltrans standard
            plans as a deep, defensible beachhead, then expanding state by state.
          </p>
        </div>

        <div className="mt-14 grid gap-4 sm:grid-cols-3">
          {ROADMAP.map((r, i) => (
            <div
              key={r.label}
              className="relative rounded-2xl border border-white/15 bg-white/[0.04] p-6"
            >
              <span className="font-mono text-xs uppercase tracking-widest text-white/40">
                {r.phase}
              </span>
              <h3 className="mt-3 text-lg font-semibold">{r.label}</h3>
              <p className="mt-1.5 text-sm text-white/55">{r.note}</p>
              {i < ROADMAP.length - 1 && (
                <ArrowRight className="absolute -right-3 top-1/2 hidden h-5 w-5 -translate-y-1/2 text-white/25 sm:block" />
              )}
            </div>
          ))}
        </div>

        <div className="mt-14 flex flex-col items-start gap-4 border-t border-white/10 pt-10 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-lg font-medium">
            Investing, partnering, or piloting CNSTRUCT on a project?
          </p>
          <a
            href={`mailto:${SITE.contactEmail}?subject=${encodeURIComponent(
              "CNSTRUCT — investor / partnership inquiry",
            )}`}
            className="inline-flex items-center gap-2 rounded-xl bg-white px-6 py-3.5 text-sm font-semibold text-ink transition-colors hover:bg-white/90"
          >
            Request the investor deck
            <ArrowRight className="h-4 w-4" />
          </a>
        </div>
      </div>
    </section>
  );
}
